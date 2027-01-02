from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class DriverResult:
    success: bool
    message: str
    log: str = ""
    running_config: str = ""
    error: str = ""
    metadata: dict = field(default_factory=dict)


class NetworkDriver(ABC):
    """Abstract driver interface for EOS, IOS, and IOS XE devices."""

    def __init__(self, device):
        self.device = device

    @abstractmethod
    def test_connection(self) -> DriverResult:
        """Verify reachability and credentials."""

    @abstractmethod
    def get_running_config(self) -> DriverResult:
        """Fetch the active running configuration from the device."""

    @abstractmethod
    def apply_config(self, config_text: str) -> DriverResult:
        """Push configuration to the device and save startup-config."""

    def _unsupported_upgrade(self, operation: str) -> DriverResult:
        message = f"{operation} is not supported by {type(self).__name__}"
        return DriverResult(success=False, message=message, error=message)

    def download_os(self, image_url: str, filename: str) -> DriverResult:
        return self._unsupported_upgrade("OS image download")

    def set_boot_variable(self, variable: str, image_name: str) -> DriverResult:
        return self._unsupported_upgrade("Boot variable update")

    def reboot(self, target_version: str = "") -> DriverResult:
        return self._unsupported_upgrade("Device reboot")

    def get_os_version(self) -> DriverResult:
        return self._unsupported_upgrade("OS version retrieval")
