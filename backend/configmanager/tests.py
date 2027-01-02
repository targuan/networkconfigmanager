from datetime import timedelta
from threading import Barrier
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from .drivers.factory import get_driver
from .drivers.real_napalm import NapalmDriver
from .drivers.real_netmiko import AristaEAPIDriver, NetmikoDriver
from .drivers.simulator import SimulatedDriver
from .models import (
    ChangeControl,
    Device,
    ConfigurationRevision,
    ConfigurationRevisionDiff,
    PlatformChoices,
    Role,
    RunningConfigSnapshot,
    Task,
    TaskStep,
    User,
)
from .services.change_control_service import recover_stale_executions, reconcile_change_control_steps
from .services.task_service import update_device_sync_status
from .services import task_step_service


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
)
class NetworkConfigManagerWorkflowTests(TestCase):
    def setUp(self):
        self.operator = User.objects.create_user(username="op1", password="password123")
        self.operator.roles.add(Role.objects.get_or_create(name=Role.Name.OPERATOR)[0])
        self.approver = User.objects.create_user(username="app1", password="password123")
        self.approver.roles.add(Role.objects.get_or_create(name=Role.Name.APPROVER)[0])
        self.admin = User.objects.create_user(username="adm1", password="password123")
        self.admin.roles.add(Role.objects.get_or_create(name=Role.Name.ADMIN)[0])

        self.client = APIClient()

        self.eos_device = Device.objects.create(
            hostname="LEAF-01",
            management_ip="10.0.0.1",
            platform=PlatformChoices.EOS,
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            running_config="hostname LEAF-01\nvlan 10\n   name OLD\n",
        )
        self.ios_device = Device.objects.create(
            hostname="SW-IOS-01",
            management_ip="10.0.0.2",
            platform=PlatformChoices.IOS,
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            running_config="hostname SW-IOS-01\n",
        )
        self.eos_revision = ConfigurationRevision.objects.create(
            device=self.eos_device,
            version=1,
            content="hostname LEAF-01\nvlan 10\n   name NEW\nvlan 20\n   name PROD\n",
            comment="Initial",
            author=self.operator,
        )
        self.eos_device.intended_revision = self.eos_revision
        self.eos_device.save(update_fields=["intended_revision"])
        update_device_sync_status(self.eos_device)

    def _auth(self, user):
        self.client.force_authenticate(user=user)

    def _promote(self, device, revision):
        """Promote a device revision through the API; return created task ids."""
        self._auth(self.operator)
        res = self.client.post(
            f"/api/devices/{device.id}/promote-revision/",
            {"revision_id": revision.id},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        return res.data["created_task_ids"]

    def _create_revision(self, device, content, comment=""):
        self._auth(self.operator)
        res = self.client.post(
            f"/api/devices/{device.id}/revisions/",
            {"content": content, "comment": comment},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        return res.data

    def test_devices_list_is_paginated(self):
        self._auth(self.operator)
        res = self.client.get("/api/devices/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn("count", res.data)
        self.assertIn("results", res.data)
        self.assertEqual(res.data["count"], Device.objects.count())
        self.assertEqual(len(res.data["results"]), Device.objects.count())

        self.eos_device.status = Device.SyncStatus.OUT_OF_SYNC
        self.eos_device.save()
        res = self.client.get("/api/devices/", {"status": Device.SyncStatus.OUT_OF_SYNC})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        hostnames = [d["hostname"] for d in res.data["results"]]
        self.assertIn(self.eos_device.hostname, hostnames)
        self.assertNotIn(self.ios_device.hostname, hostnames)

        res = self.client.get("/api/devices/", {"search": "SW-IOS"})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        hostnames = [d["hostname"] for d in res.data["results"]]
        self.assertEqual(hostnames, [self.ios_device.hostname])

    def test_config_history_list_and_compare(self):
        self._auth(self.operator)
        snap = RunningConfigSnapshot.objects.create(
            device=self.eos_device,
            content="hostname LEAF-01\nvlan 10\n",
            source=RunningConfigSnapshot.Source.SYNC,
        )
        res = self.client.get(f"/api/devices/{self.eos_device.id}/config-history/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data["snapshots"]), 1)
        self.assertEqual(res.data["snapshots"][0]["id"], snap.id)

        res = self.client.get(f"/api/devices/{self.eos_device.id}/config-history/?snapshot_id={snap.id}")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["snapshot"]["id"], snap.id)
        self.assertIn("diff_unified", res.data)
        self.assertIn("diff_rows", res.data)

        res = self.client.get(f"/api/devices/{self.eos_device.id}/config-history/?snapshot_id=99999")
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_detect_drift_task_alerts_on_new_drift(self):
        from .tasks import detect_drift_task

        content = "hostname REAL-01\nvlan 99\n"
        device = Device.objects.create(
            hostname="REAL-01",
            management_ip="10.0.0.99",
            platform=PlatformChoices.EOS,
            connection_mode=Device.ConnectionMode.REAL,
            transport=Device.Transport.SSH_NETMIKO,
            running_config=content,
            intended_config=content,
            status=Device.SyncStatus.IN_SYNC,
        )
        revision = ConfigurationRevision.objects.create(device=device, version=1, content=content, author=self.operator)
        device.intended_revision = revision
        device.save(update_fields=["intended_revision"])
        fake_res = MagicMock(
            success=True,
            running_config="hostname REAL-01\nvlan 100\n",
            message="ok",
            log="",
        )
        with patch("configmanager.tasks.get_driver") as mock_get_driver:
            mock_get_driver.return_value.get_running_config.return_value = fake_res
            result = detect_drift_task()
        self.assertEqual(result["new_drifts"], 1)
        device.refresh_from_db()
        self.assertEqual(device.status, Device.SyncStatus.OUT_OF_SYNC)
        self.assertEqual(device.config_snapshots.count(), 1)
        snapshot = device.config_snapshots.get()
        self.assertEqual(snapshot.source, RunningConfigSnapshot.Source.DRIFT_DETECTION)

    def test_driver_factory_selection(self):
        self.assertIsInstance(get_driver(self.eos_device), SimulatedDriver)

        real_eapi = Device(
            hostname="EAPI-01",
            management_ip="10.0.0.10",
            platform=PlatformChoices.EOS,
            connection_mode=Device.ConnectionMode.REAL,
            transport=Device.Transport.EAPI,
        )
        self.assertIsInstance(get_driver(real_eapi), AristaEAPIDriver)

        real_iosxe = Device(
            hostname="XE-01",
            management_ip="10.0.0.11",
            platform=PlatformChoices.IOSXE,
            connection_mode=Device.ConnectionMode.REAL,
            transport=Device.Transport.SSH_NETMIKO,
        )
        self.assertIsInstance(get_driver(real_iosxe), NetmikoDriver)

    def test_promote_creates_task_and_diff(self):
        self.eos_device.refresh_from_db()
        self.assertEqual(self.eos_device.intended_revision, self.eos_revision)
        self.assertEqual(self.eos_device.intended_config, self.eos_revision.content)
        self.assertEqual(self.eos_device.status, Device.SyncStatus.OUT_OF_SYNC)
        self.assertEqual(Task.objects.count(), 0)

        # Promoting the intended revision triggers the push task.
        task_ids = self._promote(self.eos_device, self.eos_revision)
        self.assertEqual(len(task_ids), 1)
        task = Task.objects.get(id=task_ids[0])
        self.assertEqual(task.status, Task.Status.PENDING)
        self.assertEqual(task.revision, self.eos_revision)
        self.assertEqual(task.revision_version, 1)
        self.assertTrue(task.diff_stats["has_changes"])
        self.assertIn("+   name NEW", task.diff_unified)
        self.assertIn("-   name OLD", task.diff_unified)

    def test_promote_revision_of_other_device_is_rejected(self):
        other_revision = ConfigurationRevision.objects.create(
            device=self.ios_device,
            version=1,
            content="hostname SW-IOS-01\nvlan 5\n",
            author=self.operator,
        )
        self._auth(self.operator)
        res = self.client.post(
            f"/api/devices/{self.eos_device.id}/promote-revision/",
            {"revision_id": other_revision.id},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(Task.objects.count(), 0)

    def test_new_revision_then_promotion_supersedes_old_task(self):
        old_task = Task.objects.get(id=self._promote(self.eos_device, self.eos_revision)[0])

        # Creating a revision does not create any task and does not change intended.
        r2 = self._create_revision(self.eos_device, "hostname LEAF-01\nvlan 30\n   name V30\n", comment="Add VLAN 30")
        self.assertEqual(r2["version"], 2)
        self.assertFalse(r2["is_intended"])
        self.assertEqual(Task.objects.count(), 1)
        self.eos_device.refresh_from_db()
        self.assertEqual(self.eos_device.intended_revision.version, 1)

        # Promoting v2 supersedes the old pending task and creates a new one.
        r4 = self.client.post(
            f"/api/devices/{self.eos_device.id}/promote-revision/",
            {"revision_id": r2["id"]},
            format="json",
        )
        self.assertEqual(r4.status_code, status.HTTP_200_OK)
        old_task.refresh_from_db()
        self.assertEqual(old_task.status, Task.Status.SUPERSEDED)
        new_task = Task.objects.get(id=r4.data["created_task_ids"][0])
        self.assertEqual(new_task.status, Task.Status.PENDING)
        self.assertEqual(new_task.revision_version, 2)
        self.assertEqual(new_task.revision_id, r2["id"])
        self.assertIn("+vlan 30", new_task.diff_unified)
        self.eos_device.refresh_from_db()
        self.assertEqual(self.eos_device.intended_revision.version, 2)

    def test_revision_diff_vs_running_and_vs_revision(self):
        rev1 = self.eos_revision
        r2 = self._create_revision(self.eos_device, "hostname LEAF-01\nvlan 30\n   name V30\n")
        rev2_id = r2["id"]

        # Diff of v2 against the device running config.
        res = self.client.get(f"/api/devices/{self.eos_device.id}/revisions/diff/?revision={rev2_id}&compare=running")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn("running-config", res.data["from_label"])
        self.assertIn(":v2", res.data["to_label"])
        self.assertTrue(res.data["diff_stats"]["has_changes"])
        self.assertTrue(len(res.data["diff_rows"]) > 0)

        # Diff of v2 against v1.
        res = self.client.get(f"/api/devices/{self.eos_device.id}/revisions/diff/?revision={rev2_id}&compare={rev1.id}")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn(":v1", res.data["from_label"])
        self.assertIn(":v2", res.data["to_label"])

        # Comparing a revision with itself is rejected.
        res = self.client.get(f"/api/devices/{self.eos_device.id}/revisions/diff/?revision={rev2_id}&compare={rev2_id}")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

        # Default target is the latest revision.
        res = self.client.get(f"/api/devices/{self.eos_device.id}/revisions/diff/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["revision"]["id"], rev2_id)

    def test_revision_creation_forbidden_for_approver(self):
        self._auth(self.approver)
        res = self.client.post(
            f"/api/devices/{self.eos_device.id}/revisions/",
            {"content": "hostname LEAF-01\n"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        res = self.client.post(
            f"/api/devices/{self.eos_device.id}/promote-revision/",
            {"revision_id": self.eos_revision.id},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_full_change_control_workflow_with_sod(self):
        task_id = self._promote(self.eos_device, self.eos_revision)[0]

        # Create draft CC
        r_cc = self.client.post(
            "/api/change-controls/",
            {"title": "CC Test EOS", "description": "LEAF-01 deployment", "task_ids": [task_id]},
            format="json",
        )
        self.assertEqual(r_cc.status_code, status.HTTP_201_CREATED)
        cc_id = r_cc.data["id"]
        self.assertEqual(Task.objects.get(id=task_id).status, Task.Status.IN_CHANGE_CONTROL)

        # Submit for approval
        r_sub = self.client.post(f"/api/change-controls/{cc_id}/submit/")
        self.assertEqual(r_sub.status_code, status.HTTP_200_OK)
        self.assertEqual(r_sub.data["status"], ChangeControl.Status.PENDING_APPROVAL)

        # Operator cannot approve
        r_op_app = self.client.post(f"/api/change-controls/{cc_id}/approve/", {"comment": "ok"}, format="json")
        self.assertEqual(r_op_app.status_code, status.HTTP_403_FORBIDDEN)

        # Approver cannot execute before approval
        self._auth(self.approver)
        r_exec_early = self.client.post(f"/api/change-controls/{cc_id}/execute/")
        self.assertEqual(r_exec_early.status_code, status.HTTP_400_BAD_REQUEST)

        # Approver approves operator's CC
        r_app = self.client.post(
            f"/api/change-controls/{cc_id}/approve/",
            {"comment": "Diff reviewed and validated"},
            format="json",
        )
        self.assertEqual(r_app.status_code, status.HTTP_200_OK)
        self.assertEqual(r_app.data["status"], ChangeControl.Status.APPROVED)
        self.assertEqual(Task.objects.get(id=task_id).status, Task.Status.APPROVED)

        # Execute approved CC (queued via Celery, executed eagerly in tests)
        r_exec = self.client.post(f"/api/change-controls/{cc_id}/execute/")
        self.assertEqual(r_exec.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(r_exec.data["status"], ChangeControl.Status.COMPLETED)
        self.assertTrue(r_exec.data["celery_task_id"])

        task = Task.objects.get(id=task_id)
        self.assertEqual(task.status, Task.Status.COMPLETED)
        self.eos_device.refresh_from_db()
        self.assertEqual(self.eos_device.status, Device.SyncStatus.IN_SYNC)
        self.assertEqual(self.eos_device.running_config, self.eos_revision.content)

        # Rollback task creation
        self._auth(self.operator)
        r_rb = self.client.post(f"/api/tasks/{task_id}/rollback/")
        self.assertEqual(r_rb.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r_rb.data["action"], Task.Action.ROLLBACK)
        self.assertIn("-   name NEW", r_rb.data["diff_unified"])

    def test_rejection_releases_tasks(self):
        task_id = self._promote(self.eos_device, self.eos_revision)[0]
        r_cc = self.client.post(
            "/api/change-controls/",
            {"title": "CC Rejet", "task_ids": [task_id]},
            format="json",
        )
        cc_id = r_cc.data["id"]
        self.client.post(f"/api/change-controls/{cc_id}/submit/")

        self._auth(self.approver)
        r_rej = self.client.post(
            f"/api/change-controls/{cc_id}/reject/",
            {"comment": "VLAN incorrect"},
            format="json",
        )
        self.assertEqual(r_rej.status_code, status.HTTP_200_OK)
        self.assertEqual(r_rej.data["status"], ChangeControl.Status.REJECTED)
        task = Task.objects.get(id=task_id)
        self.assertEqual(task.status, Task.Status.PENDING)
        self.assertIsNone(task.change_control_id)

    def test_simulated_error_marks_cc_completed_with_errors(self):
        bad_revision = self._create_revision(self.eos_device, "hostname LEAF-01\n__SIMULATE_ERROR__\n")
        task_id = self._promote(self.eos_device, ConfigurationRevision.objects.get(id=bad_revision["id"]))[0]
        r_cc = self.client.post(
            "/api/change-controls/",
            {"title": "CC Erreur", "task_ids": [task_id]},
            format="json",
        )
        cc_id = r_cc.data["id"]
        self.client.post(f"/api/change-controls/{cc_id}/submit/")

        self._auth(self.approver)
        self.client.post(f"/api/change-controls/{cc_id}/approve/", {"comment": "Test err"}, format="json")
        r_exec = self.client.post(f"/api/change-controls/{cc_id}/execute/")
        self.assertEqual(r_exec.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(r_exec.data["status"], ChangeControl.Status.COMPLETED_WITH_ERRORS)
        self.assertEqual(Task.objects.get(id=task_id).status, Task.Status.FAILED)

    def test_change_control_execution_mode_is_validated(self):
        self._auth(self.operator)
        res = self.client.post(
            "/api/change-controls/",
            {"title": "Parallel CC", "execution_mode": "parallel"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["execution_mode"], ChangeControl.ExecutionMode.PARALLEL)
        self.assertEqual(ChangeControl.objects.get(id=res.data["id"]).execution_mode, "parallel")

        res = self.client.post(
            "/api/change-controls/",
            {"title": "Invalid CC", "execution_mode": "invalid"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

        res = self.client.post("/api/change-controls/", {"title": "Default CC"}, format="json")
        self.assertEqual(res.data["execution_mode"], ChangeControl.ExecutionMode.SEQUENTIAL)
        cc_id = res.data["id"]
        res = self.client.patch(
            f"/api/change-controls/{cc_id}/",
            {"execution_mode": "parallel"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(ChangeControl.objects.get(id=cc_id).execution_mode, "parallel")

    def test_reordered_tasks_execute_in_change_control_order(self):
        first_task_id = self._promote(self.eos_device, self.eos_revision)[0]
        second_task = Task.objects.create(
            device=self.ios_device,
            proposed_config="hostname SW-IOS-01\nvlan 20\n",
        )
        res = self.client.post(
            "/api/change-controls/",
            {"title": "Ordered CC", "task_ids": [first_task_id, second_task.id]},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        cc_id = res.data["id"]
        self.assertEqual([task["id"] for task in res.data["tasks"]], [first_task_id, second_task.id])
        self.assertEqual(Task.objects.get(id=first_task_id).change_control_position, 1)
        self.assertEqual(Task.objects.get(id=second_task.id).change_control_position, 2)

        bad_res = self.client.post(
            f"/api/change-controls/{cc_id}/reorder-tasks/",
            {"task_ids": [first_task_id, first_task_id]},
            format="json",
        )
        self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)
        res = self.client.post(
            f"/api/change-controls/{cc_id}/reorder-tasks/",
            {"task_ids": [second_task.id, first_task_id]},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual([task["id"] for task in res.data["tasks"]], [second_task.id, first_task_id])
        self.assertEqual(Task.objects.get(id=second_task.id).change_control_position, 1)
        self.assertEqual(Task.objects.get(id=first_task_id).change_control_position, 2)

        self.client.post(f"/api/change-controls/{cc_id}/submit/")
        self._auth(self.approver)
        self.client.post(f"/api/change-controls/{cc_id}/approve/", {"comment": "OK"}, format="json")
        apply_order = []

        def make_driver(device):
            driver = MagicMock()
            driver.get_running_config.return_value = MagicMock(
                success=True,
                running_config=device.running_config,
                message="ok",
                log="",
            )

            def apply(config_text):
                apply_order.append(device.hostname)
                return MagicMock(success=True, running_config=config_text, message="ok", log="")

            driver.apply_config.side_effect = apply
            return driver

        with patch("configmanager.services.change_control_service.get_driver", side_effect=make_driver):
            res = self.client.post(f"/api/change-controls/{cc_id}/execute/")
        self.assertEqual(res.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(res.data["status"], ChangeControl.Status.COMPLETED)
        self.assertEqual(apply_order, [self.ios_device.hostname, self.eos_device.hostname])

    def test_creator_with_approver_role_can_self_approve(self):
        task_id = self._promote(self.eos_device, self.eos_revision)[0]
        self.approver.roles.add(Role.objects.get(name=Role.Name.OPERATOR))
        self._auth(self.approver)
        res = self.client.post(
            "/api/change-controls/",
            {"title": "Own CC", "task_ids": [task_id]},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        cc_id = res.data["id"]
        self.client.post(f"/api/change-controls/{cc_id}/submit/")
        res = self.client.post(f"/api/change-controls/{cc_id}/approve/", {"comment": "Self review"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        cc = ChangeControl.objects.get(id=cc_id)
        self.assertEqual(cc.status, ChangeControl.Status.APPROVED)
        self.assertEqual(cc.created_by_id, self.approver.id)
        self.assertEqual(cc.reviewed_by_id, self.approver.id)

    def test_submitted_cc_can_return_to_draft(self):
        task_id = self._promote(self.eos_device, self.eos_revision)[0]
        res = self.client.post(
            "/api/change-controls/",
            {"title": "Return to draft", "task_ids": [task_id]},
            format="json",
        )
        cc_id = res.data["id"]
        self.client.post(f"/api/change-controls/{cc_id}/submit/")
        res = self.client.post(f"/api/change-controls/{cc_id}/return-to-draft/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        cc = ChangeControl.objects.get(id=cc_id)
        task = Task.objects.get(id=task_id)
        self.assertEqual(cc.status, ChangeControl.Status.DRAFT)
        self.assertIsNone(cc.submitted_by)
        self.assertIsNone(cc.submitted_at)
        self.assertIsNone(cc.reviewed_by)
        self.assertEqual(task.status, Task.Status.IN_CHANGE_CONTROL)
        self.assertEqual(task.change_control_id, cc.id)
        self.assertTrue(cc.events.filter(event_type="returned_to_draft").exists())

    def test_approved_cc_can_return_to_review(self):
        task_id = self._promote(self.eos_device, self.eos_revision)[0]
        res = self.client.post(
            "/api/change-controls/",
            {"title": "Return to review", "task_ids": [task_id]},
            format="json",
        )
        cc_id = res.data["id"]
        self.client.post(f"/api/change-controls/{cc_id}/submit/")
        self._auth(self.approver)
        self.client.post(f"/api/change-controls/{cc_id}/approve/", {"comment": "OK"}, format="json")
        res = self.client.post(f"/api/change-controls/{cc_id}/return-to-review/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        cc = ChangeControl.objects.get(id=cc_id)
        task = Task.objects.get(id=task_id)
        self.assertEqual(cc.status, ChangeControl.Status.PENDING_APPROVAL)
        self.assertIsNone(cc.reviewed_by)
        self.assertIsNone(cc.reviewed_at)
        self.assertEqual(cc.review_comment, "")
        self.assertEqual(task.status, Task.Status.IN_CHANGE_CONTROL)
        self.assertEqual(task.approved_running_config_hash, "")
        self.assertTrue(cc.events.filter(event_type="returned_to_review").exists())

    def test_running_config_change_after_approval_resubmits_cc(self):
        task_id = self._promote(self.eos_device, self.eos_revision)[0]
        res = self.client.post(
            "/api/change-controls/",
            {"title": "Drift after approval", "task_ids": [task_id]},
            format="json",
        )
        cc_id = res.data["id"]
        self.client.post(f"/api/change-controls/{cc_id}/submit/")
        self._auth(self.approver)
        self.client.post(f"/api/change-controls/{cc_id}/approve/", {"comment": "OK"}, format="json")
        task = Task.objects.get(id=task_id)
        self.assertNotEqual(task.approved_running_config_hash, "")

        drifted = "hostname LEAF-01\nvlan 999\n"
        self.eos_device.running_config = drifted
        self.eos_device.save(update_fields=["running_config"])
        res = self.client.post(f"/api/change-controls/{cc_id}/execute/")
        self.assertEqual(res.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(res.data["status"], ChangeControl.Status.PENDING_APPROVAL)
        cc = ChangeControl.objects.get(id=cc_id)
        task.refresh_from_db()
        self.eos_device.refresh_from_db()
        self.assertEqual(cc.status, ChangeControl.Status.PENDING_APPROVAL)
        self.assertIsNone(cc.reviewed_by)
        self.assertEqual(task.status, Task.Status.IN_CHANGE_CONTROL)
        self.assertEqual(self.eos_device.running_config, drifted)
        self.assertNotEqual(self.eos_device.running_config, task.proposed_config)
        self.assertTrue(cc.events.filter(event_type="resubmitted_for_validation").exists())

    def test_execute_enqueues_celery_task_async(self):
        task_id = self._promote(self.eos_device, self.eos_revision)[0]
        r_cc = self.client.post(
            "/api/change-controls/",
            {"title": "CC Async", "task_ids": [task_id]},
            format="json",
        )
        cc_id = r_cc.data["id"]
        self.client.post(f"/api/change-controls/{cc_id}/submit/")

        self._auth(self.approver)
        self.client.post(f"/api/change-controls/{cc_id}/approve/", {"comment": "OK"}, format="json")

        fake_result = MagicMock()
        fake_result.id = "celery-job-1234"
        with patch("configmanager.tasks.execute_change_control_task.delay", return_value=fake_result) as mock_delay:
            r_exec = self.client.post(f"/api/change-controls/{cc_id}/execute/")
            mock_delay.assert_called_once_with(cc_id, self.approver.id)

        self.assertEqual(r_exec.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(r_exec.data["status"], ChangeControl.Status.EXECUTING)
        self.assertEqual(r_exec.data["celery_task_id"], "celery-job-1234")

    def test_sync_running_config_and_refresh_diff_async_param(self):
        task_id = self._promote(self.eos_device, self.eos_revision)[0]

        fake_sync = MagicMock()
        fake_sync.id = "sync-job-1"
        with patch("configmanager.tasks.sync_device_running_config_task.delay", return_value=fake_sync) as mock_sync:
            r_sync = self.client.post(f"/api/devices/{self.eos_device.id}/sync-running-config/?async=1")
            mock_sync.assert_called_once_with(self.eos_device.id)
        self.assertEqual(r_sync.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(r_sync.data["task_id"], "sync-job-1")

        fake_diff = MagicMock()
        fake_diff.id = "diff-job-1"
        with patch("configmanager.tasks.refresh_task_diff_task.delay", return_value=fake_diff) as mock_diff:
            r_diff = self.client.post(f"/api/tasks/{task_id}/refresh-diff/?async=1")
            mock_diff.assert_called_once_with(task_id)
        self.assertEqual(r_diff.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(r_diff.data["task_id"], "diff-job-1")


@override_settings(
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
    CELERY_TASK_ALWAYS_EAGER=True,
)
class WebSocketRealtimeTests(TestCase):
    def setUp(self):
        self.operator = User.objects.create_user(username="ws_op", password="password123")
        self.operator.roles.add(Role.objects.get_or_create(name=Role.Name.OPERATOR)[0])
        self.device = Device.objects.create(
            hostname="WS-LEAF-01",
            management_ip="10.0.0.50",
            platform=PlatformChoices.EOS,
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            running_config="hostname WS-LEAF-01\n",
        )
        self.task = Task.objects.create(
            device=self.device,
            status=Task.Status.PENDING,
            description="Test WS task",
            created_by=self.operator,
        )

    def test_ws_rejects_unauthenticated_connection(self):
        from asgiref.sync import async_to_sync
        from channels.testing import WebsocketCommunicator
        from ncm_project.asgi import application

        async def run():
            comm = WebsocketCommunicator(application, "/ws/tasks/")
            connected, close_code = await comm.connect()
            self.assertFalse(connected)
            self.assertEqual(close_code, 4401)

        async_to_sync(run)()

    def test_ws_streams_task_status_and_logs_with_jwt(self):
        from asgiref.sync import async_to_sync
        from channels.testing import WebsocketCommunicator
        from rest_framework_simplejwt.tokens import AccessToken
        from ncm_project.asgi import application
        from .services.realtime import broadcast_task_log, broadcast_task_status

        token = str(AccessToken.for_user(self.operator))

        async def run():
            comm = WebsocketCommunicator(application, f"/ws/tasks/{self.task.id}/?token={token}")
            connected, _ = await comm.connect()
            self.assertTrue(connected)

            from asgiref.sync import sync_to_async

            self.task.status = Task.Status.RUNNING
            await sync_to_async(broadcast_task_status)(self.task)
            status_msg = await comm.receive_json_from()
            self.assertEqual(status_msg["type"], "task_status")
            self.assertEqual(status_msg["task_id"], self.task.id)
            self.assertEqual(status_msg["status"], Task.Status.RUNNING)

            await sync_to_async(broadcast_task_log)(self.task, "Applying VLAN 10...")
            log_msg = await comm.receive_json_from()
            self.assertEqual(log_msg["type"], "task_log")
            self.assertEqual(log_msg["log_chunk"], "Applying VLAN 10...")

            await comm.disconnect()

        async_to_sync(run)()


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
)
class UserManagementTests(TestCase):
    def setUp(self):
        self.operator = User.objects.create_user(username="op1", password="password123")
        self.operator.roles.add(Role.objects.get_or_create(name=Role.Name.OPERATOR)[0])
        self.admin = User.objects.create_user(username="adm1", password="password123")
        self.admin.roles.add(Role.objects.get_or_create(name=Role.Name.ADMIN)[0])
        self.client = APIClient()

    def _auth(self, user):
        self.client.force_authenticate(user=user)

    def test_non_admin_cannot_list_users(self):
        self._auth(self.operator)
        res = self.client.get("/api/users/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_non_admin_cannot_list_roles(self):
        self._auth(self.operator)
        res = self.client.get("/api/roles/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_list_users_and_roles(self):
        self._auth(self.admin)
        res = self.client.get("/api/users/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        usernames = [u["username"] for u in res.data["results"]]
        self.assertIn("op1", usernames)

        res = self.client.get("/api/roles/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        names = [r["name"] for r in res.data]
        self.assertEqual(names, ["admin", "approver", "operator"])

    def test_admin_can_create_user_with_multiple_roles(self):
        self._auth(self.admin)
        res = self.client.post(
            "/api/users/",
            {
                "username": "multi1",
                "password": "password123",
                "email": "multi@ncm.local",
                "roles": ["operator", "approver"],
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(username="multi1")
        self.assertTrue(user.can_edit_config)
        self.assertTrue(user.can_approve_cc)
        self.assertFalse(user.is_admin)
        self.assertTrue(user.check_password("password123"))

    def test_admin_can_update_roles_active_and_password(self):
        self._auth(self.admin)
        res = self.client.patch(
            f"/api/users/{self.operator.id}/",
            {"roles": ["approver"], "is_active": False},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.operator.refresh_from_db()
        self.assertFalse(self.operator.can_edit_config)
        self.assertTrue(self.operator.can_approve_cc)
        self.assertFalse(self.operator.is_active)

        res = self.client.patch(
            f"/api/users/{self.operator.id}/",
            {"password": "newpassword123"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.operator.refresh_from_db()
        self.assertTrue(self.operator.check_password("newpassword123"))

    def test_combined_roles_grant_union_of_permissions(self):
        user = User.objects.create_user(username="combo1", password="password123")
        user.roles.add(Role.objects.get(name=Role.Name.OPERATOR))
        user.roles.add(Role.objects.get(name=Role.Name.APPROVER))
        self.assertTrue(user.can_edit_config)
        self.assertTrue(user.can_approve_cc)
        self.assertFalse(user.is_admin)

        self._auth(self.admin)
        res = self.client.patch(
            f"/api/users/{user.id}/",
            {"roles": ["operator"]},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertTrue(user.can_edit_config)
        self.assertFalse(user.can_approve_cc)


@override_settings(ELASTICSEARCH_URL="")
class SearchTests(TestCase):
    def setUp(self):
        self.operator = User.objects.create_user(username="op1", password="password123")
        self.operator.roles.add(Role.objects.get_or_create(name=Role.Name.OPERATOR)[0])
        self.client = APIClient()
        self.client.force_authenticate(user=self.operator)
        self.device = Device.objects.create(
            hostname="LEAF-01",
            management_ip="10.0.0.1",
            platform=PlatformChoices.EOS,
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            running_config="hostname LEAF-01\n",
        )
        self.revision = ConfigurationRevision.objects.create(
            device=self.device,
            version=1,
            content="hostname LEAF-01\nvlan 10\n",
            author=self.operator,
        )
        self.task = Task.objects.create(
            device=self.device,
            revision=self.revision,
            revision_version=1,
            description="Apply revision v1 on LEAF-01",
            proposed_config="hostname LEAF-01\n",
        )
        self.cc = ChangeControl.objects.create(
            title="Q4 deployment",
            description="Core rollout",
            created_by=self.operator,
        )

    def test_search_requires_authentication(self):
        self.client.force_authenticate(user=None)
        res = self.client.get("/api/search/?q=leaf")
        self.assertIn(res.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_search_query_too_short_is_rejected(self):
        res = self.client.get("/api/search/?q=a")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_sql_fallback_search_groups_results(self):
        res = self.client.get("/api/search/?q=leaf")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        groups = {g["type"]: g for g in res.data["groups"]}
        self.assertEqual(set(groups), {"devices", "tasks", "changeControls"})
        self.assertEqual(groups["devices"]["results"][0]["label"], "LEAF-01")
        self.assertEqual(groups["devices"]["results"][0]["detail"], "10.0.0.1")
        self.assertEqual(groups["tasks"]["total"], 1)
        self.assertEqual(groups["tasks"]["results"][0]["label"], f"#{self.task.id}")
        self.assertEqual(groups["changeControls"]["total"], 0)

    def test_search_type_filter(self):
        res = self.client.get("/api/search/?q=deployment&types=changeControls")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data["groups"]), 1)
        self.assertEqual(res.data["groups"][0]["type"], "changeControls")
        self.assertEqual(res.data["groups"][0]["total"], 1)
        self.assertEqual(res.data["groups"][0]["results"][0]["label"], f"CC-{self.cc.id}")

    @override_settings(ELASTICSEARCH_URL="http://elasticsearch:9200")
    def test_elasticsearch_search_is_normalized(self):
        mock_client = MagicMock()
        mock_client.indices.exists.return_value = True
        mock_client.search.return_value = {
            "hits": {
                "total": {"value": 1},
                "hits": [{"_id": "5", "_source": {"label": "LEAF-01", "detail": "10.0.0.1"}}],
            }
        }
        with patch("configmanager.services.search_service.Elasticsearch", return_value=mock_client):
            res = self.client.get("/api/search/?q=leaf&types=devices")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["total"], 1)
        group = res.data["groups"][0]
        self.assertEqual(group["type"], "devices")
        self.assertEqual(group["results"], [{"id": 5, "label": "LEAF-01", "detail": "10.0.0.1"}])
        kwargs = mock_client.search.call_args.kwargs
        self.assertEqual(kwargs["index"], "ncm_devices")
        self.assertEqual(kwargs["query"]["multi_match"]["query"], "leaf")
        self.assertEqual(kwargs["query"]["multi_match"]["fields"][0], "hostname")

    @override_settings(ELASTICSEARCH_URL="http://elasticsearch:9200")
    def test_elasticsearch_failure_falls_back_to_sql(self):
        mock_client = MagicMock()
        mock_client.indices.exists.side_effect = Exception("connection refused")
        with patch("configmanager.services.search_service.Elasticsearch", return_value=mock_client):
            res = self.client.get("/api/search/?q=leaf&types=devices")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["groups"][0]["results"][0]["label"], "LEAF-01")

    @override_settings(ELASTICSEARCH_URL="http://elasticsearch:9200")
    def test_signals_index_documents_on_save(self):
        mock_client = MagicMock()
        mock_client.indices.exists.return_value = True
        with (
            patch("configmanager.services.search_service.Elasticsearch", return_value=mock_client),
            self.captureOnCommitCallbacks(execute=True),
        ):
            Device.objects.create(
                hostname="IDX-01",
                management_ip="10.9.9.9",
                platform=PlatformChoices.EOS,
                connection_mode=Device.ConnectionMode.SIMULATED,
                transport=Device.Transport.SIMULATED,
            )
        self.assertTrue(mock_client.index.called)
        kwargs = mock_client.index.call_args.kwargs
        self.assertEqual(kwargs["index"], "ncm_devices")
        self.assertEqual(kwargs["document"]["label"], "IDX-01")

    @override_settings(ELASTICSEARCH_URL="http://elasticsearch:9200")
    def test_rebuild_search_index_command(self):
        from io import StringIO

        from django.core.management import call_command

        mock_client = MagicMock()
        mock_client.indices.exists.return_value = False
        with patch("configmanager.services.search_service.Elasticsearch", return_value=mock_client):
            call_command("rebuild_search_index", stdout=StringIO())
        self.assertTrue(mock_client.index.called)
        self.assertTrue(mock_client.indices.create.called)


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
)
class TaskActionTests(TestCase):
    def setUp(self):
        self.operator = User.objects.create_user(username="op1", password="password123")
        self.operator.roles.add(Role.objects.get_or_create(name=Role.Name.OPERATOR)[0])
        self.approver = User.objects.create_user(username="app1", password="password123")
        self.approver.roles.add(Role.objects.get_or_create(name=Role.Name.APPROVER)[0])
        self.client = APIClient()
        self.device1 = Device.objects.create(
            hostname="LEAF-01",
            management_ip="10.0.0.1",
            platform=PlatformChoices.EOS,
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            running_config="hostname LEAF-01\n",
        )
        self.device2 = Device.objects.create(
            hostname="LEAF-02",
            management_ip="10.0.0.2",
            platform=PlatformChoices.EOS,
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            running_config="hostname LEAF-02\n",
        )
        self.device_no_rev = Device.objects.create(
            hostname="NO-REV",
            management_ip="10.0.0.3",
            platform=PlatformChoices.EOS,
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
        )
        rev1 = ConfigurationRevision.objects.create(
            device=self.device1, version=1, content="hostname LEAF-01\nvlan 10\n", author=self.operator
        )
        self.device1.intended_revision = rev1
        self.device1.save(update_fields=["intended_revision"])
        rev2 = ConfigurationRevision.objects.create(
            device=self.device2, version=1, content="hostname LEAF-02\nvlan 20\n", author=self.operator
        )
        self.device2.intended_revision = rev2
        self.device2.save(update_fields=["intended_revision"])

    def _auth(self, user):
        self.client.force_authenticate(user=user)

    def _make_task(self, device, **kwargs):
        return Task.objects.create(
            device=device,
            revision=device.intended_revision,
            revision_version=device.intended_revision.version if device.intended_revision else None,
            description="Test task",
            proposed_config="hostname X\n",
            **kwargs,
        )

    def test_cancel_pending_task_without_change_control(self):
        task = self._make_task(self.device1)
        self._auth(self.operator)
        res = self.client.post(f"/api/tasks/{task.id}/cancel/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["status"], Task.Status.CANCELLED)
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.CANCELLED)

    def test_cancel_pending_task_in_change_control_is_rejected(self):
        cc = ChangeControl.objects.create(title="CC", created_by=self.operator)
        task = self._make_task(self.device1, change_control=cc)
        self._auth(self.operator)
        res = self.client.post(f"/api/tasks/{task.id}/cancel/")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.PENDING)

    def test_cancel_non_pending_task_is_rejected(self):
        for task_status in (Task.Status.IN_CHANGE_CONTROL, Task.Status.APPROVED, Task.Status.COMPLETED):
            task = self._make_task(self.device1, status=task_status)
            self._auth(self.operator)
            res = self.client.post(f"/api/tasks/{task.id}/cancel/")
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
            task.refresh_from_db()
            self.assertEqual(task.status, task_status)

    def test_cancel_is_forbidden_for_approver(self):
        task = self._make_task(self.device1)
        self._auth(self.approver)
        res = self.client.post(f"/api/tasks/{task.id}/cancel/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_bulk_apply_intended_creates_tasks(self):
        self._auth(self.operator)
        res = self.client.post(
            "/api/devices/bulk-apply-intended/",
            {"device_ids": [self.device1.id, self.device2.id]},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data["created"]), 2)
        self.assertEqual(res.data["skipped"], [])
        for item in res.data["created"]:
            task = Task.objects.get(id=item["task_id"])
            self.assertEqual(task.status, Task.Status.PENDING)
            self.assertEqual(task.action, Task.Action.APPLY_CONFIGLET)
            self.assertEqual(task.device_id, item["device_id"])
            self.assertEqual(task.revision, task.device.intended_revision)
            self.assertIn("(forced)", task.description)

    def test_bulk_apply_intended_skips_devices_without_revision(self):
        self._auth(self.operator)
        res = self.client.post(
            "/api/devices/bulk-apply-intended/",
            {"device_ids": [self.device1.id, self.device_no_rev.id, 99999]},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data["created"]), 1)
        self.assertEqual(len(res.data["skipped"]), 2)
        reasons = [s["reason"] for s in res.data["skipped"]]
        self.assertTrue(any("no intended revision" in r for r in reasons))
        self.assertTrue(any("not found" in r for r in reasons))

    def test_bulk_apply_intended_supersedes_previous_pending_task(self):
        old_task = self._make_task(self.device1)
        self._auth(self.operator)
        res = self.client.post(
            "/api/devices/bulk-apply-intended/",
            {"device_ids": [self.device1.id]},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        old_task.refresh_from_db()
        self.assertEqual(old_task.status, Task.Status.SUPERSEDED)
        new_task = Task.objects.get(id=res.data["created"][0]["task_id"])
        self.assertEqual(new_task.status, Task.Status.PENDING)

    def test_bulk_apply_intended_forbidden_for_approver(self):
        self._auth(self.approver)
        res = self.client.post(
            "/api/devices/bulk-apply-intended/",
            {"device_ids": [self.device1.id]},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_bulk_apply_intended_requires_device_ids(self):
        self._auth(self.operator)
        res = self.client.post("/api/devices/bulk-apply-intended/", {"device_ids": []}, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
)
class NapalmRevisionDiffTests(TestCase):
    def setUp(self):
        self.operator = User.objects.create_user(username="napalm_op", password="password123")
        self.operator.roles.add(Role.objects.get_or_create(name=Role.Name.OPERATOR)[0])
        self.client = APIClient()
        self.client.force_authenticate(user=self.operator)
        self.device = Device.objects.create(
            hostname="NAPALM-01",
            management_ip="10.0.0.50",
            platform=PlatformChoices.EOS,
            connection_mode=Device.ConnectionMode.REAL,
            transport=Device.Transport.NAPALM,
            running_config="hostname NAPALM-01\nvlan 5\n",
            username="operator",
            password="secret",
        )
        self.revision = ConfigurationRevision.objects.create(
            device=self.device,
            version=1,
            content="hostname NAPALM-01\nvlan 10\n",
            author=self.operator,
        )
        self.device.intended_revision = self.revision
        self.device.save(update_fields=["intended_revision"])

    def test_factory_selects_napalm_only_for_eos(self):
        self.assertIsInstance(get_driver(self.device), NapalmDriver)
        ios_device = Device(
            hostname="NAPALM-IOS",
            management_ip="10.0.0.51",
            platform=PlatformChoices.IOS,
            connection_mode=Device.ConnectionMode.REAL,
            transport=Device.Transport.NAPALM,
        )
        with self.assertRaises(ValueError):
            get_driver(ios_device)

    def test_napalm_driver_retrieves_full_running_config(self):
        connection = MagicMock()
        connection.get_config.return_value = {"running": "hostname NAPALM-01\nvlan 5\n"}
        driver_class = MagicMock(return_value=connection)
        with patch("configmanager.drivers.real_napalm._get_network_driver") as mock_get_driver:
            mock_get_driver.return_value = MagicMock(return_value=driver_class)
            result = NapalmDriver(self.device).get_running_config()
        self.assertTrue(result.success)
        self.assertEqual(result.running_config, "hostname NAPALM-01\nvlan 5\n")
        connection.open.assert_called_once_with()
        connection.get_config.assert_called_once_with(retrieve="running")
        connection.close.assert_called_once_with()

    def test_task_persists_full_diff_and_returns_it(self):
        from .tasks import generate_revision_diff_task

        running_config = "hostname NAPALM-01\nvlan 5\n"
        fake_res = MagicMock(success=True, running_config=running_config, message="ok", log="")
        with patch("configmanager.tasks.get_driver") as mock_get_driver:
            mock_get_driver.return_value.get_running_config.return_value = fake_res
            result = generate_revision_diff_task.apply(args=(self.device.id, self.revision.id)).get()

        self.assertTrue(result["success"])
        self.assertTrue(result["diff_generated"])
        stored = ConfigurationRevisionDiff.objects.get(revision=self.revision)
        self.assertEqual(stored.base_config, running_config)
        self.assertIn("-vlan 5", stored.diff_unified)
        self.assertIn("+vlan 10", stored.diff_unified)
        self.assertTrue(stored.diff_stats["has_changes"])
        self.device.refresh_from_db()
        self.assertEqual(self.device.running_config, running_config)
        self.assertEqual(self.device.config_snapshots.count(), 1)

        res = self.client.get(
            f"/api/devices/{self.device.id}/revisions/diff/?revision={self.revision.id}&compare=running"
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data["stored"])
        self.assertEqual(res.data["stored_diff"]["diff_unified"], stored.diff_unified)

    def test_task_failure_does_not_store_diff(self):
        from .tasks import generate_revision_diff_task

        fake_res = MagicMock(success=False, message="unreachable", error="connection refused", log="")
        with patch("configmanager.tasks.get_driver") as mock_get_driver:
            mock_get_driver.return_value.get_running_config.return_value = fake_res
            result = generate_revision_diff_task.apply(args=(self.device.id, self.revision.id)).get()
        self.assertFalse(result["success"])
        self.assertEqual(ConfigurationRevisionDiff.objects.count(), 0)
        self.device.refresh_from_db()
        self.assertEqual(self.device.status, Device.SyncStatus.UNREACHABLE)

    @patch("configmanager.tasks.generate_revision_diff_task.delay")
    def test_revision_creation_queues_diff(self, mock_delay):
        res = self.client.post(
            f"/api/devices/{self.device.id}/revisions/",
            {"content": "hostname NAPALM-01\nvlan 20\n"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        mock_delay.assert_called_once_with(self.device.id, res.data["id"])

    @patch("configmanager.tasks.generate_revision_diff_task.delay")
    def test_device_creation_queues_diff(self, mock_delay):
        res = self.client.post(
            "/api/devices/",
            {
                "hostname": "NAPALM-02",
                "management_ip": "10.0.0.52",
                "platform": "eos",
                "connection_mode": "real",
                "transport": "napalm",
                "running_config": "hostname NAPALM-02\n",
                "username": "operator",
                "password": "secret",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        device = Device.objects.get(hostname="NAPALM-02")
        mock_delay.assert_called_once_with(device.id, device.intended_revision.id)

    def test_napalm_transport_is_rejected_for_non_eos(self):
        res = self.client.post(
            "/api/devices/",
            {
                "hostname": "IOS-NAPALM",
                "management_ip": "10.0.0.53",
                "platform": "ios",
                "connection_mode": "real",
                "transport": "napalm",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("transport", res.data)


class CeleryOverviewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="celery_admin", password="password123")
        self.admin.roles.add(Role.objects.get_or_create(name=Role.Name.ADMIN)[0])
        self.operator = User.objects.create_user(username="celery_operator", password="password123")
        self.operator.roles.add(Role.objects.get_or_create(name=Role.Name.OPERATOR)[0])
        self.client = APIClient()

    def _inspector(self):
        inspector = MagicMock()
        inspector.ping.return_value = {"celery@worker-1": {"ok": "pong"}}
        inspector.stats.return_value = {
            "celery@worker-1": {
                "pool": {
                    "implementation": "prefork",
                    "max-concurrency": 4,
                    "processes": [1, 2, 3, 4],
                },
                "uptime": 123,
                "pid": 42,
            }
        }
        inspector.active.return_value = {
            "celery@worker-1": [
                {
                    "id": "active-1",
                    "name": "configmanager.tasks.sync_device_running_config",
                    "args": ["sensitive"],
                    "kwargs": {"password": "sensitive"},
                    "retries": 0,
                    "delivery_info": {"routing_key": "celery"},
                }
            ]
        }
        inspector.reserved.return_value = {
            "celery@worker-1": [
                {
                    "id": "reserved-1",
                    "name": "configmanager.tasks.refresh_task_diff",
                    "retries": 1,
                }
            ]
        }
        inspector.scheduled.return_value = {
            "celery@worker-1": [
                {
                    "eta": "2026-12-30T12:00:00+00:00",
                    "request": {
                        "id": "scheduled-1",
                        "name": "configmanager.detect_drift",
                        "retries": 2,
                    },
                }
            ]
        }
        return inspector

    def test_admin_can_view_workers_and_tasks_without_sensitive_arguments(self):
        self.client.force_authenticate(user=self.admin)
        with patch(
            "configmanager.services.celery_service.celery_app.control.inspect",
            return_value=self._inspector(),
        ):
            res = self.client.get("/api/celery/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data["available"])
        self.assertEqual(len(res.data["workers"]), 1)
        worker = res.data["workers"][0]
        self.assertEqual(worker["name"], "celery@worker-1")
        self.assertEqual(worker["status"], "online")
        self.assertEqual(worker["pool"], "prefork")
        self.assertEqual(worker["concurrency"], 4)
        self.assertEqual(worker["active_tasks"], 1)
        self.assertEqual(worker["reserved_tasks"], 1)
        self.assertEqual(worker["scheduled_tasks"], 1)
        self.assertEqual({task["state"] for task in res.data["tasks"]}, {"active", "reserved", "scheduled"})
        for task in res.data["tasks"]:
            self.assertNotIn("args", task)
            self.assertNotIn("kwargs", task)
        self.assertNotIn("sensitive", str(res.data))
        active_task = next(task for task in res.data["tasks"] if task["state"] == "active")
        self.assertEqual(active_task["queue"], "celery")
        scheduled_task = next(task for task in res.data["tasks"] if task["state"] == "scheduled")
        self.assertEqual(scheduled_task["eta"], "2026-12-30T12:00:00+00:00")

    def test_non_admin_cannot_view_celery_overview(self):
        self.client.force_authenticate(user=self.operator)
        with patch("configmanager.services.celery_service.celery_app.control.inspect") as mock_inspect:
            res = self.client.get("/api/celery/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        mock_inspect.assert_not_called()

    def test_unavailable_broker_returns_empty_overview(self):
        self.client.force_authenticate(user=self.admin)
        inspector = MagicMock()
        inspector.ping.side_effect = Exception("broker unavailable")
        with patch("configmanager.services.celery_service.celery_app.control.inspect", return_value=inspector):
            res = self.client.get("/api/celery/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertFalse(res.data["available"])
        self.assertEqual(res.data["workers"], [])
        self.assertEqual(res.data["tasks"], [])
        self.assertEqual(res.data["error"], "Celery workers are unavailable.")


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_STALE_EXECUTION_TIMEOUT=60,
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
)
class ExecutionCancellationTests(TestCase):
    def setUp(self):
        self.operator = User.objects.create_user(username="cancel_op", password="password123")
        self.operator.roles.add(Role.objects.get_or_create(name=Role.Name.OPERATOR)[0])
        self.approver = User.objects.create_user(username="cancel_approver", password="password123")
        self.approver.roles.add(Role.objects.get_or_create(name=Role.Name.APPROVER)[0])
        self.device = Device.objects.create(
            hostname="CANCEL-01",
            management_ip="10.0.0.80",
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
        )
        self.cc = ChangeControl.objects.create(
            title="Stuck execution",
            status=ChangeControl.Status.EXECUTING,
            created_by=self.operator,
            executed_by=self.approver,
            celery_task_id="celery-job-1",
        )
        self.task = Task.objects.create(
            device=self.device,
            change_control=self.cc,
            status=Task.Status.RUNNING,
            proposed_config="hostname CANCEL-01\n",
        )
        self.client = APIClient()

    def test_cancel_running_task_stops_parent_change_control(self):
        self.client.force_authenticate(user=self.approver)
        with patch("configmanager.services.change_control_service.celery_app.control.revoke") as mock_revoke:
            res = self.client.post(f"/api/tasks/{self.task.id}/cancel/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.task.refresh_from_db()
        self.cc.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.CANCELLED)
        self.assertEqual(self.cc.status, ChangeControl.Status.CANCELLED)
        self.assertEqual(self.task.change_control_id, self.cc.id)
        mock_revoke.assert_called_once_with("celery-job-1", terminate=True)

    def test_cancel_executing_cc_preserves_terminal_tasks(self):
        completed = Task.objects.create(
            device=self.device,
            change_control=self.cc,
            status=Task.Status.COMPLETED,
        )
        self.client.force_authenticate(user=self.approver)
        with patch("configmanager.services.change_control_service.celery_app.control.revoke"):
            res = self.client.post(f"/api/change-controls/{self.cc.id}/cancel/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.task.refresh_from_db()
        completed.refresh_from_db()
        self.cc.refresh_from_db()
        self.assertEqual(self.cc.status, ChangeControl.Status.CANCELLED)
        self.assertEqual(self.task.status, Task.Status.CANCELLED)
        self.assertEqual(completed.status, Task.Status.COMPLETED)
        response_tasks = {item["id"]: item["status"] for item in res.data["tasks"]}
        self.assertEqual(response_tasks[self.task.id], Task.Status.CANCELLED)
        self.assertEqual(response_tasks[completed.id], Task.Status.COMPLETED)

    def test_operator_cannot_stop_running_change_control(self):
        self.client.force_authenticate(user=self.operator)
        with patch("configmanager.services.change_control_service.celery_app.control.revoke") as mock_revoke:
            res = self.client.post(f"/api/change-controls/{self.cc.id}/cancel/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.cc.refresh_from_db()
        self.assertEqual(self.cc.status, ChangeControl.Status.EXECUTING)
        mock_revoke.assert_not_called()

    def test_cancel_running_standalone_task(self):
        self.task.change_control = None
        self.task.save(update_fields=["change_control"])
        self.client.force_authenticate(user=self.operator)
        res = self.client.post(f"/api/tasks/{self.task.id}/cancel/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.CANCELLED)
        self.assertIsNotNone(self.task.executed_at)

    def test_queue_failure_restores_approved_state(self):
        self.cc.status = ChangeControl.Status.APPROVED
        self.cc.celery_task_id = ""
        self.cc.save(update_fields=["status", "celery_task_id"])
        self.task.status = Task.Status.APPROVED
        self.task.save(update_fields=["status"])
        self.client.force_authenticate(user=self.approver)
        with patch("configmanager.tasks.execute_change_control_task.delay", side_effect=ConnectionError("broker down")):
            res = self.client.post(f"/api/change-controls/{self.cc.id}/execute/")
        self.assertEqual(res.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.cc.refresh_from_db()
        self.task.refresh_from_db()
        self.assertEqual(self.cc.status, ChangeControl.Status.APPROVED)
        self.assertEqual(self.task.status, Task.Status.APPROVED)
        self.assertIsNone(self.cc.executed_by)

    def test_soft_timeout_marks_execution_failed(self):
        from celery.exceptions import SoftTimeLimitExceeded

        from .tasks import execute_change_control_task

        with patch("configmanager.tasks.execute_change_control", side_effect=SoftTimeLimitExceeded()):
            result = execute_change_control_task(self.cc.id, self.approver.id)
        self.cc.refresh_from_db()
        self.task.refresh_from_db()
        self.assertEqual(result["status"], ChangeControl.Status.COMPLETED_WITH_ERRORS)
        self.assertEqual(self.cc.status, ChangeControl.Status.COMPLETED_WITH_ERRORS)
        self.assertEqual(self.task.status, Task.Status.FAILED)
        self.assertIn("time limit", self.task.error_message)

    def test_unexpected_error_marks_execution_failed(self):
        from .tasks import execute_change_control_task

        with patch("configmanager.tasks.execute_change_control", side_effect=RuntimeError("boom")):
            result = execute_change_control_task(self.cc.id, self.approver.id)
        self.cc.refresh_from_db()
        self.task.refresh_from_db()
        self.assertEqual(result["status"], ChangeControl.Status.COMPLETED_WITH_ERRORS)
        self.assertEqual(self.cc.status, ChangeControl.Status.COMPLETED_WITH_ERRORS)
        self.assertEqual(self.task.status, Task.Status.FAILED)
        self.assertNotIn("boom", self.task.error_message)

    def test_retry_preserves_completed_tasks_and_requeues_failed_tasks(self):
        completed = Task.objects.create(
            device=self.device,
            change_control=self.cc,
            status=Task.Status.COMPLETED,
        )
        self.cc.status = ChangeControl.Status.COMPLETED_WITH_ERRORS
        self.cc.celery_task_id = "old-job"
        self.cc.save(update_fields=["status", "celery_task_id"])
        self.task.status = Task.Status.FAILED
        self.task.error_message = "failed"
        self.task.save(update_fields=["status", "error_message"])
        self.client.force_authenticate(user=self.approver)
        fake_result = MagicMock()
        fake_result.id = "new-job"
        with patch("configmanager.tasks.execute_change_control_task.delay", return_value=fake_result) as mock_delay:
            res = self.client.post(f"/api/change-controls/{self.cc.id}/retry/")
        self.assertEqual(res.status_code, status.HTTP_202_ACCEPTED)
        self.cc.refresh_from_db()
        self.task.refresh_from_db()
        completed.refresh_from_db()
        self.assertEqual(self.cc.status, ChangeControl.Status.EXECUTING)
        self.assertEqual(self.cc.celery_task_id, "new-job")
        self.assertEqual(self.task.status, Task.Status.APPROVED)
        self.assertEqual(self.task.error_message, "")
        self.assertIsNone(self.task.executed_at)
        self.assertEqual(completed.status, Task.Status.COMPLETED)
        mock_delay.assert_called_once_with(self.cc.id, self.approver.id)

    def test_parallel_mode_executes_eager_tasks(self):
        from .services.change_control_service import execute_change_control

        self.cc.execution_mode = ChangeControl.ExecutionMode.PARALLEL
        self.cc.save(update_fields=["execution_mode"])
        self.task.status = Task.Status.APPROVED
        self.task.proposed_config = "hostname CANCEL-01\nvlan 10\n"
        self.task.save(update_fields=["status", "proposed_config"])
        second_device = Device.objects.create(
            hostname="SECOND-01",
            management_ip="10.0.0.81",
            platform=PlatformChoices.EOS,
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            running_config="hostname SECOND-01\n",
        )
        second_task = Task.objects.create(
            device=second_device,
            change_control=self.cc,
            status=Task.Status.APPROVED,
            proposed_config="hostname SECOND-01\nvlan 20\n",
        )
        result = execute_change_control(self.cc, self.approver, already_started=True)
        self.assertEqual(result.status, ChangeControl.Status.COMPLETED)
        self.task.refresh_from_db()
        second_task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.COMPLETED)
        self.assertEqual(second_task.status, Task.Status.COMPLETED)

    def test_execution_resumes_without_reapplying_completed_tasks(self):
        from .services.change_control_service import execute_change_control

        proposed = "hostname CANCEL-01\n"
        self.device.running_config = proposed
        self.device.save(update_fields=["running_config"])
        self.task.status = Task.Status.RUNNING
        self.task.proposed_config = proposed
        self.task.save(update_fields=["status", "proposed_config"])
        completed = Task.objects.create(
            device=self.device,
            change_control=self.cc,
            status=Task.Status.COMPLETED,
            proposed_config="hostname OTHER\n",
        )
        driver = MagicMock()
        driver.get_running_config.return_value = MagicMock(
            success=True,
            running_config=proposed,
            message="ok",
            log="",
        )
        with patch("configmanager.services.change_control_service.get_driver", return_value=driver):
            result = execute_change_control(self.cc, self.approver, already_started=True)
        self.cc.refresh_from_db()
        self.task.refresh_from_db()
        completed.refresh_from_db()
        self.assertEqual(result.status, ChangeControl.Status.COMPLETED)
        self.assertEqual(self.cc.status, ChangeControl.Status.COMPLETED)
        self.assertEqual(self.task.status, Task.Status.COMPLETED)
        self.assertEqual(completed.status, Task.Status.COMPLETED)
        driver.apply_config.assert_not_called()

    def test_device_sync_resubmits_approved_cc(self):
        self.cc.status = ChangeControl.Status.APPROVED
        self.cc.reviewed_by = self.approver
        self.cc.reviewed_at = timezone.now()
        self.cc.save(update_fields=["status", "reviewed_by", "reviewed_at"])
        self.task.status = Task.Status.APPROVED
        self.task.approved_running_config_hash = "old-hash"
        self.task.save(update_fields=["status", "approved_running_config_hash"])
        self.device.running_config = "hostname CHANGED\n"
        self.device.save(update_fields=["running_config"])
        update_device_sync_status(self.device)
        self.cc.refresh_from_db()
        self.task.refresh_from_db()
        self.assertEqual(self.cc.status, ChangeControl.Status.PENDING_APPROVAL)
        self.assertEqual(self.task.status, Task.Status.IN_CHANGE_CONTROL)
        self.assertEqual(self.task.approved_running_config_hash, "")
        self.assertTrue(self.cc.events.filter(event_type="resubmitted_for_validation").exists())

    def test_stale_execution_is_failed_and_revoked(self):
        old = timezone.now() - timedelta(seconds=120)
        ChangeControl.objects.filter(pk=self.cc.pk).update(updated_at=old)
        Task.objects.filter(pk=self.task.pk).update(updated_at=old)
        with patch("configmanager.services.change_control_service.celery_app.control.revoke") as mock_revoke:
            result = recover_stale_executions()
        self.assertEqual(result["recovered"], 1)
        self.cc.refresh_from_db()
        self.task.refresh_from_db()
        self.assertEqual(self.cc.status, ChangeControl.Status.COMPLETED_WITH_ERRORS)
        self.assertEqual(self.task.status, Task.Status.FAILED)
        self.assertIn("timed out", self.task.error_message)
        mock_revoke.assert_called_once_with("celery-job-1", terminate=True)

    def test_recent_execution_is_not_recovered(self):
        with patch("configmanager.services.change_control_service.celery_app.control.revoke") as mock_revoke:
            result = recover_stale_executions()
        self.assertEqual(result["recovered"], 0)
        self.cc.refresh_from_db()
        self.assertEqual(self.cc.status, ChangeControl.Status.EXECUTING)
        mock_revoke.assert_not_called()


@override_settings(CELERY_TASK_ALWAYS_EAGER=False)
class ParallelExecutionTests(SimpleTestCase):
    def test_parallel_execution_overlaps_devices(self):
        from .services.change_control_service import _execute_tasks_parallel

        barrier = Barrier(2)
        cc = MagicMock(pk=42)
        tasks = [MagicMock(device_id=1), MagicMock(device_id=2)]

        def run_device(cc_id, device_tasks, user, preflight=None):
            barrier.wait(timeout=5)
            return False

        with patch(
            "configmanager.services.change_control_service._execute_device_tasks",
            side_effect=run_device,
        ):
            result = _execute_tasks_parallel(cc, tasks, MagicMock())

        self.assertFalse(result)

    def test_parallel_execution_groups_tasks_by_device(self):
        from .services.change_control_service import _execute_tasks_parallel

        cc = MagicMock(pk=42)
        tasks = [
            MagicMock(id=1, device_id=1),
            MagicMock(id=2, device_id=1),
            MagicMock(id=3, device_id=2),
        ]
        groups = []

        def run_device(cc_id, device_tasks, user, preflight=None):
            groups.append(tuple(task.id for task in device_tasks))
            return False

        with patch(
            "configmanager.services.change_control_service._execute_device_tasks",
            side_effect=run_device,
        ):
            result = _execute_tasks_parallel(cc, tasks, MagicMock())

        self.assertFalse(result)
        self.assertCountEqual(groups, [(1, 2), (3,)])


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
)
class TaskStepExecutionTests(TestCase):
    def setUp(self):
        self.operator = User.objects.create_user(username="step_op", password="password123")
        self.operator.roles.add(Role.objects.get_or_create(name=Role.Name.OPERATOR)[0])
        self.device = Device.objects.create(
            hostname="STEP-01",
            management_ip="10.0.0.20",
            platform=PlatformChoices.EOS,
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            running_config="hostname STEP-01\n",
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.operator)

    def test_wait_releases_execution_and_resumes_in_order(self):
        executed = []

        @task_step_service.register_step_handler("test_record_order")
        def record_order(step, payload):
            executed.append(payload["name"])
            return task_step_service.StepResult()

        task = task_step_service.create_stepped_task(
            device=self.device,
            steps=[
                {"kind": "action", "handler": "test_record_order", "payload": {"name": "before"}},
                {"kind": "wait", "wait_condition": "time", "wait_seconds": 60},
                {"kind": "action", "handler": "test_record_order", "payload": {"name": "after"}},
            ],
        )
        with patch("configmanager.services.task_step_service._dispatch_step") as dispatch:
            task = task_step_service.start_task_steps(task)
            first = task.steps.get(position=1)
            task_step_service.execute_task_step(first.id)
            task.refresh_from_db()
            wait = task.steps.get(position=2)
            self.assertEqual(task.status, Task.Status.WAITING)
            self.assertEqual(wait.status, TaskStep.Status.WAITING)
            self.assertGreater(wait.resume_at, timezone.now())
            self.assertEqual(task.steps.get(position=3).status, TaskStep.Status.PENDING)
            self.assertEqual(executed, ["before"])
            self.assertEqual(dispatch.call_count, 2)

            wait.resume_at = timezone.now() - timedelta(seconds=1)
            wait.save(update_fields=["resume_at", "updated_at"])
            task_step_service.execute_task_step(wait.id)
            third = task.steps.get(position=3)
            task_step_service.execute_task_step(third.id)

        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.COMPLETED)
        self.assertEqual(executed, ["before", "after"])
        self.assertEqual(
            list(task.steps.values_list("status", flat=True)),
            [TaskStep.Status.COMPLETED] * 3,
        )

    def test_duplicate_action_execution_is_idempotent(self):
        executed = []

        @task_step_service.register_step_handler("test_once")
        def once(step, payload):
            executed.append(step.id)
            return task_step_service.StepResult()

        task = task_step_service.create_stepped_task(
            device=self.device,
            steps=[{"kind": "action", "handler": "test_once"}],
        )
        with patch("configmanager.services.task_step_service._dispatch_step"):
            task = task_step_service.start_task_steps(task)
            step = task.steps.get()
            task_step_service.execute_task_step(step.id)
            task_step_service.execute_task_step(step.id)
        self.assertEqual(executed, [step.id])
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.COMPLETED)

    def test_device_wait_reschedules_probe_without_blocking(self):
        task = task_step_service.create_stepped_task(
            device=self.device,
            steps=[
                {"kind": "wait", "wait_condition": "device_reachable", "probe_interval_seconds": 5},
                {"kind": "action", "handler": "noop"},
            ],
        )
        driver = MagicMock()
        driver.get_running_config.return_value = MagicMock(success=False, error="down", message="down")
        with (
            patch("configmanager.services.task_step_service._dispatch_step") as dispatch,
            patch("configmanager.services.task_step_service.get_driver", return_value=driver),
        ):
            task = task_step_service.start_task_steps(task)
            wait = task.steps.get(position=1)
            task_step_service.execute_task_step(wait.id)
            wait.refresh_from_db()
            self.assertEqual(wait.status, TaskStep.Status.WAITING)
            self.assertEqual(wait.attempts, 1)
            self.assertGreater(wait.resume_at, timezone.now())
            self.assertEqual(task.steps.get(position=2).status, TaskStep.Status.PENDING)

            driver.get_running_config.return_value = MagicMock(success=True)
            wait.resume_at = timezone.now() - timedelta(seconds=1)
            wait.save(update_fields=["resume_at", "updated_at"])
            task_step_service.execute_task_step(wait.id)
            wait.refresh_from_db()
            self.assertEqual(wait.status, TaskStep.Status.COMPLETED)
            self.assertEqual(dispatch.call_count, 3)

    def test_reconcile_due_steps_and_cancel_wait(self):
        task = task_step_service.create_stepped_task(
            device=self.device,
            steps=[
                {"kind": "wait", "wait_condition": "time", "wait_seconds": 60},
                {"kind": "action", "handler": "noop"},
            ],
        )
        with patch("configmanager.services.task_step_service._dispatch_step"):
            task = task_step_service.start_task_steps(task)
            wait = task.steps.get(position=1)
            wait.resume_at = timezone.now() - timedelta(seconds=1)
            wait.save(update_fields=["resume_at", "updated_at"])
            with patch("configmanager.services.task_step_service._dispatch_step") as dispatch:
                result = task_step_service.reconcile_due_steps()
                self.assertEqual(result["scheduled"], 1)
                dispatch.assert_called_once()
                self.assertEqual(dispatch.call_args.args[0].id, wait.id)

            response = self.client.post(f"/api/tasks/{task.id}/cancel/")
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            task.refresh_from_db()
            wait.refresh_from_db()
            self.assertEqual(task.status, Task.Status.CANCELLED)
            self.assertEqual(wait.status, TaskStep.Status.CANCELLED)

    def test_failed_dispatch_keeps_resume_for_beat(self):
        task = task_step_service.create_stepped_task(
            device=self.device,
            steps=[{"kind": "wait", "wait_condition": "time", "wait_seconds": 60}],
        )
        with patch("configmanager.services.task_step_service._dispatch_step"):
            task = task_step_service.start_task_steps(task)
        wait = task.steps.get()
        wait.resume_at = timezone.now() - timedelta(seconds=1)
        wait.save(update_fields=["resume_at", "updated_at"])
        with (
            self.settings(CELERY_TASK_ALWAYS_EAGER=False),
            patch(
                "configmanager.tasks.execute_task_step_task.apply_async",
                side_effect=ConnectionError("broker down"),
            ),
        ):
            result = task_step_service._dispatch_step(wait)
        self.assertIsNone(result)
        wait.refresh_from_db()
        self.assertIsNotNone(wait.resume_at)

    def test_failed_action_dispatch_is_recoverable_by_beat(self):
        task = task_step_service.create_stepped_task(
            device=self.device,
            steps=[{"kind": "action", "handler": "noop"}],
        )
        with (
            self.settings(CELERY_TASK_ALWAYS_EAGER=False),
            patch(
                "configmanager.tasks.execute_task_step_task.apply_async",
                side_effect=ConnectionError("broker down"),
            ),
        ):
            task = task_step_service.start_task_steps(task)
        step = task.steps.get()
        self.assertEqual(step.status, TaskStep.Status.PENDING)
        self.assertIsNotNone(step.resume_at)

        with (
            self.settings(CELERY_TASK_ALWAYS_EAGER=True),
            patch("configmanager.tasks.execute_task_step_task.delay") as delay,
        ):
            delay.return_value = MagicMock(id="celery-step")
            result = task_step_service.reconcile_due_steps()
        self.assertEqual(result["scheduled"], 1)
        delay.assert_called_once_with(step.id)
        step.refresh_from_db()
        self.assertIsNotNone(step.resume_at)
        task_step_service.execute_task_step(step.id)
        step.refresh_from_db()
        self.assertEqual(step.status, TaskStep.Status.COMPLETED)
        self.assertIsNone(step.resume_at)

    def test_cancellation_during_action_does_not_resurrect_task(self):
        task_reference = {}

        @task_step_service.register_step_handler("test_cancel_during_action")
        def cancel_during_action(step, payload):
            Task.objects.filter(pk=task_reference["task"].pk).update(status=Task.Status.CANCELLED)
            return task_step_service.StepResult(False, "cancelled")

        task = task_step_service.create_stepped_task(
            device=self.device,
            steps=[{"kind": "action", "handler": "test_cancel_during_action", "max_attempts": 2}],
        )
        task_reference["task"] = task
        with patch("configmanager.services.task_step_service._dispatch_step"):
            task = task_step_service.start_task_steps(task)
            step = task.steps.get()
            task_step_service.execute_task_step(step.id)
        task.refresh_from_db()
        step.refresh_from_db()
        self.assertEqual(task.status, Task.Status.CANCELLED)
        self.assertEqual(step.status, TaskStep.Status.CANCELLED)

    def test_eager_wait_resumes_through_beat(self):
        task = task_step_service.create_stepped_task(
            device=self.device,
            steps=[
                {"kind": "action", "handler": "noop"},
                {"kind": "wait", "wait_condition": "time", "wait_seconds": 60},
                {"kind": "action", "handler": "noop"},
            ],
        )
        task = task_step_service.start_task_steps(task)
        task.refresh_from_db()
        wait = task.steps.get(position=2)
        self.assertEqual(task.status, Task.Status.WAITING)
        self.assertEqual(wait.status, TaskStep.Status.WAITING)

        wait.resume_at = timezone.now() - timedelta(seconds=1)
        wait.save(update_fields=["resume_at", "updated_at"])
        task_step_service.reconcile_due_steps()
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.COMPLETED)
        self.assertEqual(
            list(task.steps.values_list("status", flat=True)),
            [TaskStep.Status.COMPLETED] * 3,
        )

    def test_failure_cancels_remaining_steps(self):
        @task_step_service.register_step_handler("test_fail_step")
        def fail_step(step, payload):
            return task_step_service.StepResult(False, "expected failure")

        task = task_step_service.create_stepped_task(
            device=self.device,
            steps=[
                {"kind": "action", "handler": "test_fail_step"},
                {"kind": "action", "handler": "noop"},
            ],
        )
        with patch("configmanager.services.task_step_service._dispatch_step"):
            task = task_step_service.start_task_steps(task)
            task_step_service.execute_task_step(task.steps.get(position=1).id)
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.FAILED)
        self.assertEqual(task.steps.get(position=2).status, TaskStep.Status.CANCELLED)

    def test_stepped_api_creates_task_with_nested_steps(self):
        with patch("configmanager.services.task_step_service._dispatch_step"):
            response = self.client.post(
                "/api/tasks/stepped/",
                {
                    "device": self.device.id,
                    "kind": "custom",
                    "description": "Stepped API task",
                    "steps": [
                        {"kind": "action", "handler": "noop"},
                        {"kind": "wait", "wait_condition": "time", "wait_seconds": 60},
                    ],
                },
                format="json",
            )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(response.data["kind"], "custom")
        self.assertEqual(len(response.data["steps"]), 2)
        task = Task.objects.get(id=response.data["id"])
        self.assertEqual(task.steps.count(), 2)
        self.assertEqual(task.status, Task.Status.RUNNING)


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
)
class ChangeControlStepIntegrationTests(TestCase):
    def setUp(self):
        self.operator = User.objects.create_user(username="cc_step_op", password="password123")
        self.operator.roles.add(Role.objects.get_or_create(name=Role.Name.OPERATOR)[0])
        self.approver = User.objects.create_user(username="cc_step_app", password="password123")
        self.approver.roles.add(Role.objects.get_or_create(name=Role.Name.APPROVER)[0])
        self.eos_device = Device.objects.create(
            hostname="CC-STEP-EOS",
            management_ip="10.0.0.30",
            platform=PlatformChoices.EOS,
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            running_config="hostname CC-STEP-EOS\n",
        )
        self.ios_device = Device.objects.create(
            hostname="CC-STEP-IOS",
            management_ip="10.0.0.31",
            platform=PlatformChoices.IOS,
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            running_config="hostname CC-STEP-IOS\n",
        )
        self.client = APIClient()

    def _config_task(self, device):
        return Task.objects.create(
            device=device,
            action=Task.Action.APPLY_CONFIGLET,
            status=Task.Status.PENDING,
            description="Legacy task in stepped CC",
            previous_config=device.running_config,
            proposed_config=f"{device.running_config}vlan 20\n",
            created_by=self.operator,
        )

    def _make_cc(self, task_ids, execution_mode="sequential"):
        self.client.force_authenticate(user=self.operator)
        response = self.client.post(
            "/api/change-controls/",
            {"title": "Stepped integration", "task_ids": task_ids, "execution_mode": execution_mode},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        cc_id = response.data["id"]
        response = self.client.post(f"/api/change-controls/{cc_id}/submit/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.client.force_authenticate(user=self.approver)
        response = self.client.post(f"/api/change-controls/{cc_id}/approve/", {"comment": "OK"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return cc_id

    def _execute(self, cc_id):
        self.client.force_authenticate(user=self.approver)
        return self.client.post(f"/api/change-controls/{cc_id}/execute/")

    def test_sequential_cc_continues_after_step_wait(self):
        executed = []

        @task_step_service.register_step_handler("test_cc_step_order")
        def record_order(step, payload):
            executed.append(payload["name"])
            return task_step_service.StepResult()

        stepped = task_step_service.create_stepped_task(
            device=self.eos_device,
            steps=[
                {"kind": "action", "handler": "test_cc_step_order", "payload": {"name": "before"}},
                {"kind": "wait", "wait_condition": "time", "wait_seconds": 60},
                {"kind": "action", "handler": "test_cc_step_order", "payload": {"name": "after"}},
            ],
        )
        legacy = self._config_task(self.ios_device)
        cc_id = self._make_cc([stepped.id, legacy.id])
        response = self._execute(cc_id)
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        cc = ChangeControl.objects.get(pk=cc_id)
        stepped.refresh_from_db()
        legacy.refresh_from_db()
        self.assertEqual(cc.status, ChangeControl.Status.EXECUTING)
        self.assertEqual(stepped.status, Task.Status.WAITING)
        self.assertEqual(legacy.status, Task.Status.APPROVED)
        self.assertEqual(executed, ["before"])

        ChangeControl.objects.filter(pk=cc_id).update(updated_at=timezone.now() - timedelta(days=1))
        self.assertEqual(recover_stale_executions()["recovered"], 0)
        wait = stepped.steps.get(position=2)
        wait.resume_at = timezone.now() - timedelta(seconds=1)
        wait.save(update_fields=["resume_at", "updated_at"])
        task_step_service.execute_task_step(wait.id)

        cc.refresh_from_db()
        stepped.refresh_from_db()
        legacy.refresh_from_db()
        self.assertEqual(cc.status, ChangeControl.Status.COMPLETED)
        self.assertEqual(stepped.status, Task.Status.COMPLETED)
        self.assertEqual(legacy.status, Task.Status.COMPLETED)
        self.assertEqual(executed, ["before", "after"])

    def test_parallel_cc_runs_other_device_while_step_waits(self):
        stepped = task_step_service.create_stepped_task(
            device=self.eos_device,
            steps=[{"kind": "wait", "wait_condition": "time", "wait_seconds": 60}],
        )
        legacy = self._config_task(self.ios_device)
        cc_id = self._make_cc([stepped.id, legacy.id], execution_mode="parallel")
        response = self._execute(cc_id)
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        cc = ChangeControl.objects.get(pk=cc_id)
        stepped.refresh_from_db()
        legacy.refresh_from_db()
        self.assertEqual(cc.status, ChangeControl.Status.EXECUTING)
        self.assertEqual(stepped.status, Task.Status.WAITING)
        self.assertEqual(legacy.status, Task.Status.COMPLETED)

        wait = stepped.steps.get()
        wait.resume_at = timezone.now() - timedelta(seconds=1)
        wait.save(update_fields=["resume_at", "updated_at"])
        task_step_service.execute_task_step(wait.id)
        cc.refresh_from_db()
        self.assertEqual(cc.status, ChangeControl.Status.COMPLETED)

    def test_reconcile_schedules_lost_cc_continuation(self):
        stepped = task_step_service.create_stepped_task(
            device=self.eos_device,
            steps=[{"kind": "action", "handler": "noop"}],
        )
        legacy = self._config_task(self.ios_device)
        cc_id = self._make_cc([stepped.id, legacy.id])
        cc = ChangeControl.objects.get(pk=cc_id)
        cc.status = ChangeControl.Status.EXECUTING
        cc.save(update_fields=["status", "updated_at"])
        stepped.status = Task.Status.COMPLETED
        stepped.save(update_fields=["status", "updated_at"])
        stepped.steps.update(status=TaskStep.Status.COMPLETED)
        with patch("configmanager.tasks.continue_change_control_task.delay") as delay:
            result = reconcile_change_control_steps()
        self.assertEqual(result["scheduled"], 1)
        delay.assert_called_once_with(cc_id)
