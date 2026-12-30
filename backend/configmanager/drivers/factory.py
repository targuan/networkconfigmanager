from configmanager.models import Device, PlatformChoices

from .base import NetworkDriver
from .real_napalm import NapalmDriver
from .real_netmiko import AristaEAPIDriver, NetmikoDriver
from .simulator import SimulatedDriver


def get_driver(device: Device) -> NetworkDriver:
    """Return the appropriate NetworkDriver based on device mode, transport, and platform."""
    if device.connection_mode == Device.ConnectionMode.SIMULATED or device.transport == Device.Transport.SIMULATED:
        return SimulatedDriver(device)

    if device.transport == Device.Transport.EAPI and device.platform == PlatformChoices.EOS:
        return AristaEAPIDriver(device)

    if device.transport == Device.Transport.NAPALM:
        if device.platform != PlatformChoices.EOS:
            raise ValueError(f"Napalm transport is only supported for EOS devices: {device.platform}")
        return NapalmDriver(device)

    return NetmikoDriver(device)
