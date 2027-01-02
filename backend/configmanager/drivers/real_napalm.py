import logging
from contextlib import contextmanager

from django.utils import timezone

from configmanager.models import PlatformChoices

from .base import DriverResult, NetworkDriver

logger = logging.getLogger(__name__)


def _get_network_driver():
    from napalm import get_network_driver

    return get_network_driver


class NapalmDriver(NetworkDriver):
    """Napalm driver currently supporting Arista EOS devices."""

    def _connection_params(self) -> dict:
        if self.device.platform != PlatformChoices.EOS:
            raise ValueError(f"Napalm transport is only supported for EOS devices: {self.device.platform}")
        optional_args = {}
        if self.device.enable_secret:
            optional_args["secret"] = self.device.enable_secret
        return {
            "hostname": self.device.management_ip,
            "username": self.device.username,
            "password": self.device.password,
            "port": self.device.ssh_port or 22,
            "timeout": 15,
            "optional_args": optional_args,
        }

    def _make_connection(self):
        driver_class = _get_network_driver()("eos")
        return driver_class(**self._connection_params())

    @contextmanager
    def _connected(self):
        conn = self._make_connection()
        try:
            conn.open()
            yield conn
        finally:
            try:
                conn.close()
            except Exception:
                logger.warning("Unable to close Napalm connection for %s", self.device.hostname, exc_info=True)

    def test_connection(self) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        try:
            with self._connected() as conn:
                facts = conn.get_facts()
            facts = facts if isinstance(facts, dict) else {}
            return DriverResult(
                success=True,
                message=f"Napalm connection successful to {self.device.hostname}",
                log=(
                    f"[{ts}] [NAPALM] EOS {facts.get('os_version', 'unknown')} — "
                    f"{facts.get('vendor', 'Arista')} {facts.get('model', '')}"
                ),
                metadata=facts,
            )
        except ImportError as exc:
            return DriverResult(
                success=False,
                message="Napalm is not installed in this environment.",
                error=str(exc),
            )
        except Exception as exc:
            return DriverResult(
                success=False,
                message=f"Napalm connection failed to {self.device.hostname}",
                error=str(exc),
                log=f"[{ts}] [NAPALM] ERROR: {exc}",
            )

    def get_running_config(self) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        try:
            with self._connected() as conn:
                result = conn.get_config(retrieve="running")
            if not isinstance(result, dict) or "running" not in result:
                raise ValueError("Napalm returned an invalid running configuration response")
            running = result["running"]
            return DriverResult(
                success=True,
                message=f"Configuration retrieved via Napalm from {self.device.hostname}",
                running_config=running,
                log=f"[{ts}] [NAPALM] get_config(running) ({len(running.splitlines())} lines)",
                metadata={"driver": "napalm", "platform": self.device.platform},
            )
        except ImportError as exc:
            return DriverResult(
                success=False,
                message="Napalm is not installed in this environment.",
                error=str(exc),
            )
        except Exception as exc:
            return DriverResult(
                success=False,
                message=f"Unable to retrieve configuration via Napalm from {self.device.hostname}",
                error=str(exc),
                log=f"[{ts}] [NAPALM] ERROR: {exc}",
            )

    def apply_config(self, config_text: str) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        try:
            with self._connected() as conn:
                conn.load_replace_candidate(config_text or "")
                candidate_diff = conn.compare_config()
                committed = conn.commit_config()
                if committed is False:
                    raise RuntimeError("Napalm refused the configuration commit")
                result = conn.get_config(retrieve="running")
            running = result.get("running", "") if isinstance(result, dict) else ""
            return DriverResult(
                success=True,
                message=f"Configuration applied via Napalm on {self.device.hostname}",
                running_config=running,
                log=f"[{ts}] [NAPALM] candidate diff:\n{candidate_diff}",
            )
        except ImportError as exc:
            return DriverResult(
                success=False,
                message="Napalm is not installed in this environment.",
                error=str(exc),
            )
        except Exception as exc:
            return DriverResult(
                success=False,
                message=f"Napalm deployment failed on {self.device.hostname}",
                error=str(exc),
                log=f"[{ts}] [NAPALM] ERROR: {exc}",
            )

    def download_os(self, image_url: str, filename: str) -> DriverResult:
        try:
            with self._connected() as conn:
                output = conn.cli(f"copy {image_url} flash:{filename}")
            return DriverResult(
                success=True,
                message=f"OS image {filename} downloaded via Napalm on {self.device.hostname}",
                log=str(output),
                metadata={"filename": filename},
            )
        except Exception as exc:
            return DriverResult(
                success=False, message=f"Napalm OS download failed on {self.device.hostname}", error=str(exc)
            )

    def set_boot_variable(self, variable: str, image_name: str) -> DriverResult:
        try:
            with self._connected() as conn:
                output = conn.cli(["configure terminal", f"{variable} flash:{image_name}", "end", "write memory"])
            self.device.boot_image = image_name
            self.device.save(update_fields=["boot_image", "updated_at"])
            return DriverResult(
                success=True,
                message=f"Boot variable set to {image_name} via Napalm on {self.device.hostname}",
                log=str(output),
                metadata={"filename": image_name},
            )
        except Exception as exc:
            return DriverResult(
                success=False, message=f"Napalm boot variable update failed on {self.device.hostname}", error=str(exc)
            )

    def reboot(self, target_version: str = "") -> DriverResult:
        try:
            with self._connected() as conn:
                output = conn.cli("reload")
            return DriverResult(
                success=True,
                message=f"Reload command sent via Napalm to {self.device.hostname}",
                log=str(output),
                metadata={"reboot_wait_seconds": 30},
            )
        except Exception as exc:
            return DriverResult(
                success=False, message=f"Napalm reload failed on {self.device.hostname}", error=str(exc)
            )

    def get_os_version(self) -> DriverResult:
        try:
            with self._connected() as conn:
                facts = conn.get_facts()
            version = facts.get("os_version", "") if isinstance(facts, dict) else ""
            if not version:
                return DriverResult(success=False, message="Unable to parse OS version", error=str(facts))
            return DriverResult(
                success=True,
                message=f"OS version retrieved: {version}",
                log=str(facts),
                metadata={"version": version},
            )
        except Exception as exc:
            return DriverResult(
                success=False,
                message=f"Unable to retrieve Napalm OS version from {self.device.hostname}",
                error=str(exc),
            )
