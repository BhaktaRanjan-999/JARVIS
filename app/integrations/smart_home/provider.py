"""Smart home and IoT device integration provider abstraction."""

from typing import Any, Optional
from pydantic import BaseModel, Field
from app.integrations.base import BaseIntegrationProvider, IntegrationStatus
from app.logging import get_logger

logger = get_logger("integrations.smarthome")


class SmartDevice(BaseModel):
    id: str
    name: str
    device_type: str  # light | thermostat | switch | sensor
    state: dict[str, Any] = Field(default_factory=dict)
    room: str = "Office"


class SmartHomeProvider(BaseIntegrationProvider):
    """Provider-independent smart home and IoT adapter."""

    def __init__(self):
        self._devices: dict[str, SmartDevice] = {
            "light_desk": SmartDevice(id="light_desk", name="Desk Lamp", device_type="light", state={"power": "on", "brightness": 80, "color": "warm_white"}, room="Office"),
            "light_ceiling": SmartDevice(id="light_ceiling", name="Ceiling Light", device_type="light", state={"power": "off", "brightness": 100}, room="Office"),
            "thermostat": SmartDevice(id="thermostat", name="Office Thermostat", device_type="thermostat", state={"temperature": 21.5, "target": 22.0, "mode": "heat"}, room="Office"),
        }

    @property
    def name(self) -> str:
        return "smart_home"

    @property
    def service_type(self) -> str:
        return "iot_smarthome"

    def is_available(self) -> bool:
        return True

    def get_status(self) -> IntegrationStatus:
        return IntegrationStatus(
            name=self.name,
            service_type=self.service_type,
            is_available=True,
            is_authenticated=True,
            details=f"Devices managed: {len(self._devices)}",
        )

    def list_devices(self) -> list[SmartDevice]:
        return list(self._devices.values())

    def get_device_state(self, device_id: str) -> Optional[dict[str, Any]]:
        dev = self._devices.get(device_id)
        return dev.state if dev else None

    def set_device_state(self, device_id: str, new_state: dict[str, Any]) -> bool:
        dev = self._devices.get(device_id)
        if not dev:
            logger.warning(f"Device '{device_id}' not found")
            return False

        dev.state.update(new_state)
        logger.info(f"Updated smart device '{dev.name}' state: {new_state}", event="smarthome_state_changed")
        return True

    def activate_scene(self, scene_name: str) -> bool:
        logger.info(f"Activated smart home scene '{scene_name}'", event="smarthome_scene_activated")
        return True
