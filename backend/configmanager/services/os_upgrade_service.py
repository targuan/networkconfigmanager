import re
from datetime import timedelta
from pathlib import PurePosixPath
from urllib.parse import urlparse

from django.utils import timezone

from configmanager.drivers.factory import get_driver
from configmanager.models import Device, Task, TaskStep

from . import task_step_service

_IMAGE_SCHEMES = {"http", "https", "tftp", "ftp"}
_FILENAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+\-]*$")
_BOOT_VARIABLE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_ ]*$")
_UNSAFE_URL_CHARS = set("\r\n;|$`'\"")


def _validate_upgrade_input(image_url: str, target_version: str, boot_variable: str) -> str:
    image_url = image_url.strip()
    target_version = target_version.strip()
    boot_variable = boot_variable.strip()
    if not image_url or any(char.isspace() for char in image_url) or _UNSAFE_URL_CHARS.intersection(image_url):
        raise task_step_service.TaskStepError("image_url must be a valid URL without spaces or command separators.")
    parsed = urlparse(image_url)
    if parsed.scheme not in _IMAGE_SCHEMES or not parsed.netloc:
        raise task_step_service.TaskStepError("image_url must use HTTP, HTTPS, TFTP or FTP and include a host.")
    if not target_version or not _VERSION_RE.fullmatch(target_version):
        raise task_step_service.TaskStepError("target_version contains invalid characters.")
    if not boot_variable or not _BOOT_VARIABLE_RE.fullmatch(boot_variable):
        raise task_step_service.TaskStepError("boot_variable must be a command prefix such as 'boot system'.")

    filename = PurePosixPath(parsed.path).name
    if not filename or not _FILENAME_RE.fullmatch(filename):
        safe_version = re.sub(r"[^A-Za-z0-9_.-]", "_", target_version)
        filename = f"upgrade-{safe_version}.bin"
    return filename


def _append_log(task: Task, log: str) -> None:
    if not log:
        return
    task.execution_log = f"{task.execution_log}\n{log}".strip()
    task.save(update_fields=["execution_log", "updated_at"])


def _convert_result(step, result) -> task_step_service.StepResult:
    _append_log(step.task, result.log)
    if result.success:
        return task_step_service.StepResult(True, result.message or result.error)
    return task_step_service.StepResult(False, result.error or result.message)


def _download_os_step(step, payload: dict) -> task_step_service.StepResult:
    image_url = payload.get("image_url", "")
    filename = payload.get("filename", "")
    if not image_url or not filename:
        return task_step_service.StepResult(False, "download_os requires image_url and filename.")
    result = get_driver(step.task.device).download_os(image_url, filename)
    converted = _convert_result(step, result)
    if result.success:
        step.payload = {**step.payload, "filename": result.metadata.get("filename", filename)}
        step.save(update_fields=["payload", "updated_at"])
    return converted


def _set_boot_variable_step(step, payload: dict) -> task_step_service.StepResult:
    variable = payload.get("variable") or payload.get("boot_variable", "")
    filename = payload.get("filename", "")
    if not variable or not filename:
        return task_step_service.StepResult(False, "set_boot_variable requires variable and filename.")
    result = get_driver(step.task.device).set_boot_variable(variable, filename)
    converted = _convert_result(step, result)
    if result.success:
        device = step.task.device
        device.boot_image = result.metadata.get("filename", filename)
        device.save(update_fields=["boot_image", "updated_at"])
    return converted


def _request_reboot_step(step, payload: dict) -> task_step_service.StepResult:
    result = get_driver(step.task.device).reboot(target_version=payload.get("target_version", ""))
    converted = _convert_result(step, result)
    if result.success:
        device = step.task.device
        wait_seconds = result.metadata.get("reboot_wait_seconds", 30)
        if not isinstance(wait_seconds, int) or wait_seconds < 1:
            wait_seconds = 30
        now = timezone.now()
        device.status = Device.SyncStatus.UNREACHABLE
        device.reboot_pending_until = now + timedelta(seconds=wait_seconds)
        device.save(update_fields=["status", "reboot_pending_until", "updated_at"])
        next_step = step.task.steps.filter(position=step.position + 1).first()
        if (
            next_step is not None
            and next_step.kind == TaskStep.Kind.WAIT
            and next_step.wait_condition == TaskStep.WaitCondition.DEVICE_REACHABLE
        ):
            next_step.wait_seconds = wait_seconds
            next_step.save(update_fields=["wait_seconds", "updated_at"])
    return converted


def _verify_compliance_step(step, payload: dict) -> task_step_service.StepResult:
    result = get_driver(step.task.device).get_os_version()
    if not result.success:
        return _convert_result(step, result)
    _append_log(step.task, result.log)
    actual_version = result.metadata.get("version", "")
    if not actual_version:
        return task_step_service.StepResult(False, "The device returned an empty OS version.")

    device = step.task.device
    device.os_version = actual_version
    device.reboot_pending_until = None
    device.save(update_fields=["os_version", "reboot_pending_until", "updated_at"])
    from .task_service import update_device_sync_status

    update_device_sync_status(device)
    expected_version = payload.get("target_version", "")
    if expected_version and actual_version != expected_version:
        return task_step_service.StepResult(
            False,
            f"OS compliance failed: expected {expected_version}, got {actual_version}.",
        )
    return task_step_service.StepResult(True, f"OS compliance verified: {actual_version}")


def register_os_upgrade_handlers() -> None:
    register = task_step_service.register_step_handler
    register("download_os")(_download_os_step)
    register("set_boot_variable")(_set_boot_variable_step)
    register("request_reboot")(_request_reboot_step)
    register("verify_compliance")(_verify_compliance_step)


def create_os_upgrade_task(
    *,
    device: Device,
    image_url: str,
    target_version: str,
    boot_variable: str = "boot system",
    description: str = "",
    start: bool = False,
    probe_interval_seconds: int = 5,
    max_wait_seconds: int = 300,
    user=None,
) -> Task:
    if probe_interval_seconds < 1 or max_wait_seconds < 1:
        raise task_step_service.TaskStepError("Probe interval and maximum wait must be positive.")
    filename = _validate_upgrade_input(image_url, target_version, boot_variable)
    image_url = image_url.strip()
    target_version = target_version.strip()
    boot_variable = boot_variable.strip()
    register_os_upgrade_handlers()
    steps = [
        {
            "kind": "action",
            "handler": "download_os",
            "payload": {"image_url": image_url, "filename": filename, "target_version": target_version},
        },
        {
            "kind": "action",
            "handler": "set_boot_variable",
            "payload": {"variable": boot_variable, "filename": filename, "target_version": target_version},
        },
        {"kind": "action", "handler": "request_reboot", "payload": {"target_version": target_version}},
        {
            "kind": "wait",
            "wait_condition": "device_reachable",
            "wait_seconds": 30,
            "probe_interval_seconds": probe_interval_seconds,
            "max_wait_seconds": max_wait_seconds,
        },
        {
            "kind": "action",
            "handler": "verify_compliance",
            "payload": {"target_version": target_version, "filename": filename},
        },
    ]
    task = task_step_service.create_stepped_task(
        device=device,
        kind=Task.Kind.OS_UPGRADE,
        description=description or f"OS upgrade to {target_version} on {device.hostname}",
        steps=steps,
        user=user,
    )
    if start:
        task_step_service.start_task_steps(task)
    return task
