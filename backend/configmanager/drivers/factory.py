from configmanager.models import Device, PlatformChoices

from .base import NetworkDriver
from .real_netmiko import AristaEAPIDriver, NetmikoDriver
from .simulator import SimulatedDriver


def get_driver(device: Device) -> NetworkDriver:
    """Return the appropriate NetworkDriver based on device mode, transport, and platform."""
    if device.connection_mode == Device.ConnectionMode.SIMULATED or device.transport == Device.Transport.SIMULATED:
        return SimulatedDriver(device)

    if device.transport == Device.Transport.EAPI and device.platform == PlatformChoices.EOS:
        return AristaEAPIDriver(device)

    return NetmikoDriver(device)
