import requests
from django.utils import timezone

from configmanager.models import PlatformChoices

from .base import DriverResult, NetworkDriver

NETMIKO_PLATFORM_MAP = {
    PlatformChoices.EOS: "arista_eos",
    PlatformChoices.IOS: "cisco_ios",
    PlatformChoices.IOSXE: "cisco_xe",
}


class NetmikoDriver(NetworkDriver):
    """Real SSH driver using Netmiko for Arista EOS, Cisco IOS, and Cisco IOS XE."""

    def _connection_params(self) -> dict:
        device_type = NETMIKO_PLATFORM_MAP.get(self.device.platform)
        if not device_type:
            raise ValueError(f"Platform not supported by Netmiko: {self.device.platform}")

        params = {
            "device_type": device_type,
            "host": self.device.management_ip,
            "port": self.device.ssh_port or 22,
            "username": self.device.username,
            "password": self.device.password,
            "conn_timeout": 15,
        }
        if self.device.enable_secret:
            params["secret"] = self.device.enable_secret
        return params

    def test_connection(self) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        try:
            from netmiko import ConnectHandler
        except ImportError as exc:
            return DriverResult(
                success=False,
                message="Netmiko is not installed in this environment.",
                error=str(exc),
            )

        try:
            with ConnectHandler(**self._connection_params()) as conn:
                if self.device.enable_secret:
                    conn.enable()
                prompt = conn.find_prompt()
                output = conn.send_command("show version | include Software|Arista|Version", read_timeout=15)
            return DriverResult(
                success=True,
                message=f"SSH connection successful to {self.device.hostname}",
                log=f"[{ts}] [NETMIKO] Prompt: {prompt}\n{output}",
            )
        except Exception as exc:
            return DriverResult(
                success=False,
                message=f"SSH connection failed to {self.device.hostname}",
                error=str(exc),
                log=f"[{ts}] [NETMIKO] ERROR: {exc}",
            )

    def get_running_config(self) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        try:
            from netmiko import ConnectHandler
        except ImportError as exc:
            return DriverResult(
                success=False,
                message="Netmiko is not installed in this environment.",
                error=str(exc),
            )

        try:
            with ConnectHandler(**self._connection_params()) as conn:
                if self.device.enable_secret:
                    conn.enable()
                running = conn.send_command("show running-config", read_timeout=30)
            return DriverResult(
                success=True,
                message=f"Configuration retrieved via SSH from {self.device.hostname}",
                running_config=running,
                log=f"[{ts}] [NETMIKO] show running-config ({len(running.splitlines())} lines)",
            )
        except Exception as exc:
            return DriverResult(
                success=False,
                message=f"Unable to retrieve configuration from {self.device.hostname}",
                error=str(exc),
                log=f"[{ts}] [NETMIKO] ERROR: {exc}",
            )

    def apply_config(self, config_text: str) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        try:
            from netmiko import ConnectHandler
        except ImportError as exc:
            return DriverResult(
                success=False,
                message="Netmiko is not installed in this environment.",
                error=str(exc),
            )

        commands = [
            line.rstrip()
            for line in (config_text or "").splitlines()
            if line.strip() and not line.strip().startswith("!")
        ]

        try:
            with ConnectHandler(**self._connection_params()) as conn:
                if self.device.enable_secret:
                    conn.enable()
                push_output = conn.send_config_set(commands, read_timeout=60)
                save_output = conn.save_config()
                running = conn.send_command("show running-config", read_timeout=30)
            log = (
                f"[{ts}] [NETMIKO] SSH connection to {self.device.management_ip}:{self.device.ssh_port}\n"
                f"{push_output}\n"
                f"[{ts}] [NETMIKO] Saving...\n{save_output}"
            )
            return DriverResult(
                success=True,
                message=f"Configuration applied and saved on {self.device.hostname}",
                running_config=running,
                log=log,
            )
        except Exception as exc:
            return DriverResult(
                success=False,
                message=f"SSH deployment failed on {self.device.hostname}",
                error=str(exc),
                log=f"[{ts}] [NETMIKO] ERROR: {exc}",
            )


class AristaEAPIDriver(NetworkDriver):
    """Real JSON-RPC eAPI driver for Arista EOS devices."""

    def _endpoint(self) -> str:
        port = self.device.api_port or 443
        scheme = "https" if port != 80 else "http"
        return f"{scheme}://{self.device.management_ip}:{port}/command-api"

    def _run_cmds(self, cmds: list[str], format_type: str = "text") -> dict:
        payload = {
            "jsonrpc": "2.0",
            "method": "runCmds",
            "params": {
                "version": 1,
                "cmds": cmds,
                "format": format_type,
            },
            "id": "ncm-1",
        }
        response = requests.post(
            self._endpoint(),
            json=payload,
            auth=(self.device.username, self.device.password),
            verify=self.device.verify_ssl,
            timeout=20,
        )
        response.raise_for_status()
        data = response.json()
        if "error" in data:
            raise RuntimeError(data["error"].get("message", str(data["error"])))
        return data

    def test_connection(self) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        try:
            data = self._run_cmds(["show version"], format_type="json")
            info = data["result"][0]
            model = info.get("modelName", "")
            ver = info.get("version", "")
            return DriverResult(
                success=True,
                message=f"eAPI connection successful to {self.device.hostname}",
                log=f"[{ts}] [eAPI] {model} — EOS {ver}",
                metadata={"model": model, "version": ver},
            )
        except Exception as exc:
            return DriverResult(
                success=False,
                message=f"eAPI connection failed to {self.device.hostname}",
                error=str(exc),
                log=f"[{ts}] [eAPI] ERROR: {exc}",
            )

    def get_running_config(self) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        try:
            data = self._run_cmds(["enable", "show running-config"], format_type="text")
            output = data["result"][1].get("output", "")
            return DriverResult(
                success=True,
                message=f"Configuration retrieved via eAPI from {self.device.hostname}",
                running_config=output,
                log=f"[{ts}] [eAPI] show running-config ({len(output.splitlines())} lines)",
            )
        except Exception as exc:
            return DriverResult(
                success=False,
                message=f"Unable to retrieve eAPI configuration from {self.device.hostname}",
                error=str(exc),
                log=f"[{ts}] [eAPI] ERROR: {exc}",
            )

    def apply_config(self, config_text: str) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        commands = [
            line.rstrip()
            for line in (config_text or "").splitlines()
            if line.strip() and not line.strip().startswith("!")
        ]
        try:
            cmds = ["enable", "configure"] + commands + ["end", "write memory"]
            self._run_cmds(cmds, format_type="text")
            running_res = self.get_running_config()
            return DriverResult(
                success=True,
                message=f"Configuration applied via eAPI on {self.device.hostname}",
                running_config=running_res.running_config if running_res.success else config_text,
                log=f"[{ts}] [eAPI] {len(commands)} commands sent + write memory OK",
            )
        except Exception as exc:
            return DriverResult(
                success=False,
                message=f"eAPI deployment failed on {self.device.hostname}",
                error=str(exc),
                log=f"[{ts}] [eAPI] ERROR: {exc}",
            )
