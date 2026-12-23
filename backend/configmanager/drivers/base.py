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
