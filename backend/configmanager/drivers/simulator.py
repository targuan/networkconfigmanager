from datetime import timedelta

from django.utils import timezone

from configmanager.models import Device, PlatformChoices

from .base import DriverResult, NetworkDriver
import time


class SimulatedDriver(NetworkDriver):
    """
    Built-in simulator driver for Arista EOS, Cisco IOS, and Cisco IOS XE.
    Stores and updates the device's running_config in the database so the full
    CloudVision workflow (assign -> task -> diff -> CC approval -> execution)
    can be tested end-to-end without physical hardware.
    """

    def _platform_banner(self) -> str:
        if self.device.platform == PlatformChoices.EOS:
            return f"Arista EOS {self.device.os_version or '4.32.1F'} ({self.device.model or 'DCS-7050SX3'})"
        if self.device.platform == PlatformChoices.IOSXE:
            return f"Cisco IOS XE {self.device.os_version or '17.12.3a'} ({self.device.model or 'C9300-48P'})"
        return f"Cisco IOS {self.device.os_version or '15.2(7)E'} ({self.device.model or 'WS-C2960X'})"

    def test_connection(self) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        return DriverResult(
            success=True,
            message=f"Simulated connection successful to {self.device.hostname}",
            log=(
                f"[{ts}] [SIMULATOR] Connecting to {self.device.management_ip}\n"
                f"[{ts}] [SIMULATOR] Detected platform: {self._platform_banner()}\n"
                f"[{ts}] [SIMULATOR] Status: OK"
            ),
            metadata={"mode": "simulated", "platform": self.device.platform},
        )

    def _reboot_pending(self) -> bool:
        pending_until = self.device.reboot_pending_until
        if not pending_until:
            return False
        if timezone.now() < pending_until:
            return True
        self.device.reboot_pending_until = None
        self.device.save(update_fields=["reboot_pending_until", "updated_at"])
        return False

    def get_running_config(self) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        was_rebooting = bool(self.device.reboot_pending_until)
        if self._reboot_pending():
            return DriverResult(
                success=False,
                message=f"{self.device.hostname} is rebooting",
                error="Device is rebooting",
                log=f"[{ts}] [SIMULATOR] Device is unavailable during reboot",
            )
        current = self.device.running_config or ""
        if not was_rebooting:
            time.sleep(5)
        return DriverResult(
            success=True,
            message=f"Current configuration retrieved (simulator) from {self.device.hostname}",
            running_config=current,
            log=f"[{ts}] [SIMULATOR] show running-config ({len(current.splitlines())} lines)",
        )

    def apply_config(self, config_text: str) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        time.sleep(20)
        if "__SIMULATE_ERROR__" in (config_text or ""):
            return DriverResult(
                success=False,
                message="Simulated error while applying configuration",
                error="Simulated SyntaxError: __SIMULATE_ERROR__ directive detected",
                log=(
                    f"[{ts}] [SIMULATOR] Connecting to {self.device.hostname} ({self.device.management_ip})\n"
                    f"[{ts}] [SIMULATOR] Validating configuration session...\n"
                    f"[{ts}] [SIMULATOR] ERROR: % Invalid input detected at '__SIMULATE_ERROR__'\n"
                    f"[{ts}] [SIMULATOR] Session aborted, no changes applied."
                ),
            )

        lines = [line for line in (config_text or "").splitlines() if line.strip() and not line.strip().startswith("!")]
        if self.device.platform == PlatformChoices.EOS:
            transcript = [
                f"[{ts}] [SIMULATOR] SSH/eAPI session -> {self.device.hostname} ({self.device.management_ip})",
                f"[{ts}] {self.device.hostname}#configure session ncm-session",
                f"[{ts}] {self.device.hostname}(config-s-ncm)# ... ({len(lines)} commands applied)",
                f"[{ts}] {self.device.hostname}(config-s-ncm)#commit",
                f"[{ts}] {self.device.hostname}#write memory",
                f"[{ts}] Copy completed successfully.",
            ]
        else:
            transcript = [
                f"[{ts}] [SIMULATOR] SSH session -> {self.device.hostname} ({self.device.management_ip})",
                f"[{ts}] {self.device.hostname}#configure terminal",
                f"[{ts}] Enter configuration commands, one per line. End with CNTL/Z.",
                f"[{ts}] {self.device.hostname}(config)# ... ({len(lines)} commands applied)",
                f"[{ts}] {self.device.hostname}(config)#end",
                f"[{ts}] {self.device.hostname}#write memory",
                f"[{ts}] Building configuration... [OK]",
            ]

        return DriverResult(
            success=True,
            message=f"Configuration applied successfully on {self.device.hostname} (simulated mode)",
            running_config=config_text or "",
            log="\n".join(transcript),
        )

    def download_os(self, image_url: str, filename: str) -> DriverResult:
        return DriverResult(
            success=True,
            message=f"OS image {filename} downloaded in simulator mode",
            log=f"[SIMULATOR] copy {image_url} flash:{filename} [OK]",
            metadata={"filename": filename},
        )

    def set_boot_variable(self, variable: str, image_name: str) -> DriverResult:
        self.device.boot_image = image_name
        self.device.save(update_fields=["boot_image", "updated_at"])
        return DriverResult(
            success=True,
            message=f"Boot variable set to {image_name}",
            log=f"[SIMULATOR] {variable} flash:{image_name} [OK]",
            metadata={"filename": image_name},
        )

    def reboot(self, target_version: str = "") -> DriverResult:
        if target_version:
            self.device.os_version = target_version
        self.device.reboot_pending_until = timezone.now() + timedelta(seconds=5)
        self.device.status = Device.SyncStatus.UNREACHABLE
        self.device.save(update_fields=["os_version", "reboot_pending_until", "status", "updated_at"])
        return DriverResult(
            success=True,
            message=f"Reload command sent to {self.device.hostname}",
            log="[SIMULATOR] reload [OK] — device will return shortly",
            metadata={"reboot_wait_seconds": 5},
        )

    def get_os_version(self) -> DriverResult:
        if self._reboot_pending():
            return DriverResult(
                success=False,
                message=f"{self.device.hostname} is rebooting",
                error="Device is rebooting",
            )
        version = self.device.os_version
        if not version:
            return DriverResult(success=False, message="OS version is unknown", error="OS version is unknown")
        return DriverResult(
            success=True,
            message=f"OS version retrieved: {version}",
            metadata={"version": version},
        )
