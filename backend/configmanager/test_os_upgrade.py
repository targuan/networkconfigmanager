from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from .drivers.real_napalm import NapalmDriver
from .drivers.real_netmiko import AristaEAPIDriver, NetmikoDriver
from .models import Device, PlatformChoices, Role, Task, TaskStep, User
from .services import os_upgrade_service, task_step_service


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
)
class OSUpgradeServiceTests(TestCase):
    def setUp(self):
        self.operator = User.objects.create_user(username="upgrade_op", password="password123")
        self.operator.roles.add(Role.objects.get_or_create(name=Role.Name.OPERATOR)[0])
        self.device = Device.objects.create(
            hostname="UPGRADE-01",
            management_ip="10.0.0.40",
            platform=PlatformChoices.EOS,
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            os_version="4.31.0F",
            running_config="hostname UPGRADE-01\n",
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.operator)

    def _create_task(self, **overrides):
        values = {
            "device": self.device,
            "image_url": "https://images.example.com/eos-4.32.1F.bin",
            "target_version": "4.32.1F",
            "boot_variable": "boot system",
            "probe_interval_seconds": 1,
            "max_wait_seconds": 30,
        }
        values.update(overrides)
        return os_upgrade_service.create_os_upgrade_task(**values)

    def test_template_contains_the_five_ordered_steps(self):
        task = self._create_task()
        self.assertEqual(task.kind, Task.Kind.OS_UPGRADE)
        self.assertEqual(task.action, Task.Action.OS_UPGRADE)
        self.assertEqual(task.status, Task.Status.PENDING)
        steps = list(task.steps.all())
        self.assertEqual(len(steps), 5)
        self.assertEqual(
            [step.handler for step in steps[:3]],
            ["download_os", "set_boot_variable", "request_reboot"],
        )
        self.assertEqual(steps[3].kind, TaskStep.Kind.WAIT)
        self.assertEqual(steps[3].wait_condition, TaskStep.WaitCondition.DEVICE_REACHABLE)
        self.assertEqual(steps[3].wait_seconds, 30)
        self.assertEqual(steps[4].handler, "verify_compliance")
        self.assertEqual(steps[0].payload["filename"], "eos-4.32.1F.bin")
        self.assertEqual(steps[1].payload["variable"], "boot system")

    def test_api_creates_pending_upgrade_and_rejects_unsafe_input(self):
        response = self.client.post(
            "/api/tasks/os-upgrade/",
            {
                "device": self.device.id,
                "image_url": "https://images.example.com/eos-4.32.1F.bin",
                "target_version": "4.32.1F",
                "boot_variable": "boot system",
                "start": False,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["kind"], Task.Kind.OS_UPGRADE)
        self.assertEqual(len(response.data["steps"]), 5)
        self.assertEqual(response.data["status"], Task.Status.PENDING)

        response = self.client.post(
            "/api/tasks/os-upgrade/",
            {
                "device": self.device.id,
                "image_url": "https://images.example.com/image.bin;reload",
                "target_version": "4.32.1F",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_simulated_upgrade_waits_without_sleeping_and_verifies_version(self):
        task = self._create_task()
        with patch("configmanager.services.task_step_service._dispatch_step"):
            task = task_step_service.start_task_steps(task)
            for position in (1, 2, 3):
                result = task_step_service.execute_task_step(task.steps.get(position=position).id)
                self.assertEqual(result["status"], TaskStep.Status.COMPLETED)

            task.refresh_from_db()
            self.device.refresh_from_db()
            wait = task.steps.get(position=4)
            self.assertEqual(task.status, Task.Status.WAITING)
            self.assertEqual(wait.status, TaskStep.Status.WAITING)
            self.assertEqual(task.steps.get(position=5).status, TaskStep.Status.PENDING)
            self.assertEqual(self.device.status, Device.SyncStatus.UNREACHABLE)
            self.assertEqual(self.device.os_version, "4.32.1F")
            self.assertEqual(wait.wait_seconds, 5)
            self.assertGreater(wait.resume_at, timezone.now())
            self.assertEqual(wait.attempts, 0)

            wait.resume_at = timezone.now() - timedelta(seconds=1)
            wait.save(update_fields=["resume_at", "updated_at"])
            result = task_step_service.execute_task_step(wait.id)
            self.assertEqual(result["status"], TaskStep.Status.WAITING)
            wait.refresh_from_db()
            self.assertEqual(wait.attempts, 1)
            self.assertIsNotNone(wait.resume_at)

            wait.resume_at = timezone.now() - timedelta(seconds=1)
            wait.save(update_fields=["resume_at", "updated_at"])
            self.device.reboot_pending_until = timezone.now() - timedelta(seconds=1)
            self.device.save(update_fields=["reboot_pending_until", "updated_at"])
            with patch("configmanager.drivers.simulator.time.sleep") as sleep:
                task_step_service.execute_task_step(wait.id)
                sleep.assert_not_called()

            task.refresh_from_db()
            wait.refresh_from_db()
            verify = task.steps.get(position=5)
            self.assertEqual(wait.status, TaskStep.Status.COMPLETED)
            self.assertEqual(verify.status, TaskStep.Status.PENDING)
            result = task_step_service.execute_task_step(verify.id)
            self.assertEqual(result["status"], TaskStep.Status.COMPLETED)

        task.refresh_from_db()
        self.device.refresh_from_db()
        self.assertEqual(task.status, Task.Status.COMPLETED)
        self.assertEqual(
            list(task.steps.values_list("status", flat=True)),
            [TaskStep.Status.COMPLETED] * 5,
        )
        self.assertEqual(self.device.boot_image, "eos-4.32.1F.bin")
        self.assertEqual(self.device.os_version, "4.32.1F")
        self.assertIsNone(self.device.reboot_pending_until)

    def test_invalid_upgrade_parameters_are_rejected(self):
        with self.assertRaises(task_step_service.TaskStepError):
            self._create_task(target_version="bad version")
        with self.assertRaises(task_step_service.TaskStepError):
            self._create_task(boot_variable="boot system; reload")
        with self.assertRaises(task_step_service.TaskStepError):
            self._create_task(image_url="file:///tmp/image.bin")


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
)
class OSUpgradeDriverTests(TestCase):
    def _device(self, hostname, transport, platform=PlatformChoices.EOS):
        return Device.objects.create(
            hostname=hostname,
            management_ip="10.0.0.50",
            platform=platform,
            connection_mode=Device.ConnectionMode.REAL,
            transport=transport,
            os_version="old",
            running_config="hostname test\n",
        )

    def test_netmiko_upgrade_operations(self):
        device = self._device("NETMIKO-UPGRADE", Device.Transport.SSH_NETMIKO, PlatformChoices.IOSXE)
        driver = NetmikoDriver(device)
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.send_command.side_effect = ["copy ok", "Cisco IOS XE Software\nVersion 17.12.3a"]
        connection.send_config_set.return_value = "boot ok"
        connection.send_command_timing.return_value = "reload ok"
        with patch("netmiko.ConnectHandler", return_value=connection):
            self.assertTrue(driver.download_os("https://images.example.com/xe.bin", "xe.bin").success)
            self.assertTrue(driver.set_boot_variable("boot system", "xe.bin").success)
            self.assertTrue(driver.reboot().success)
            version = driver.get_os_version()
        self.assertTrue(version.success)
        self.assertEqual(version.metadata["version"], "17.12.3a")
        self.assertEqual(device.boot_image, "xe.bin")
        self.assertIn(
            "copy https://images.example.com/xe.bin flash:xe.bin", connection.send_command.call_args_list[0].args[0]
        )
        self.assertIn("boot system flash:xe.bin", connection.send_config_set.call_args.args[0])
        connection.send_command_timing.assert_called_once_with("reload", strip_prompt=False)

    def test_eapi_upgrade_operations(self):
        device = self._device("EAPI-UPGRADE", Device.Transport.EAPI)
        driver = AristaEAPIDriver(device)
        with patch.object(driver, "_run_cmds") as run:
            run.side_effect = [
                {"result": []},
                {"result": []},
                {"result": []},
                {"result": [{"version": "4.32.1F"}]},
            ]
            self.assertTrue(driver.download_os("https://images.example.com/eos.bin", "eos.bin").success)
            self.assertTrue(driver.set_boot_variable("boot system", "eos.bin").success)
            self.assertTrue(driver.reboot().success)
            version = driver.get_os_version()
        self.assertTrue(version.success)
        self.assertEqual(version.metadata["version"], "4.32.1F")
        self.assertEqual(device.boot_image, "eos.bin")
        self.assertEqual(run.call_args_list[0].args[0], ["copy https://images.example.com/eos.bin flash:eos.bin"])
        self.assertIn("boot system flash:eos.bin", run.call_args_list[1].args[0])
        self.assertEqual(run.call_args_list[2].args[0], ["reload"])

    def test_napalm_upgrade_operations(self):
        device = self._device("NAPALM-UPGRADE", Device.Transport.NAPALM)
        driver = NapalmDriver(device)
        connection = MagicMock()
        connection.cli.side_effect = ["copy ok", "boot ok", "reload ok"]
        connection.get_facts.return_value = {"os_version": "4.32.1F"}
        context = MagicMock()
        context.__enter__.return_value = connection
        with patch.object(driver, "_connected", return_value=context):
            self.assertTrue(driver.download_os("https://images.example.com/eos.bin", "eos.bin").success)
            self.assertTrue(driver.set_boot_variable("boot system", "eos.bin").success)
            self.assertTrue(driver.reboot().success)
            version = driver.get_os_version()
        self.assertTrue(version.success)
        self.assertEqual(version.metadata["version"], "4.32.1F")
        self.assertEqual(device.boot_image, "eos.bin")
        self.assertEqual(
            connection.cli.call_args_list[0].args[0], "copy https://images.example.com/eos.bin flash:eos.bin"
        )
        self.assertIn("boot system flash:eos.bin", connection.cli.call_args_list[1].args[0])
