"""Companion device pairing and authenticated mobile synchronization models."""

from datetime import datetime, timezone
import hashlib
import secrets
from typing import Optional
from pydantic import BaseModel, Field
from app.integrations.base import BaseIntegrationProvider, IntegrationStatus
from app.logging import get_logger

logger = get_logger("integrations.companion")


class PairedDevice(BaseModel):
    device_id: str
    name: str
    device_type: str = "phone"  # phone | tablet | laptop
    token_hash: str
    paired_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    last_seen: Optional[str] = None
    is_active: bool = True


class CompanionDeviceManager(BaseIntegrationProvider):
    """Manages secure, cryptographic pairing with trusted companion devices."""

    def __init__(self):
        self._devices: dict[str, PairedDevice] = {}
        self._pending_pairings: dict[str, dict[str, str]] = {}  # device_id -> {pin, device_name}

    @property
    def name(self) -> str:
        return "companion_device"

    @property
    def service_type(self) -> str:
        return "multi_device"

    def is_available(self) -> bool:
        return True

    def get_status(self) -> IntegrationStatus:
        active_count = sum(1 for d in self._devices.values() if d.is_active)
        return IntegrationStatus(
            name=self.name,
            service_type=self.service_type,
            is_available=True,
            is_authenticated=True,
            details=f"Paired devices: {active_count}",
        )

    def request_pairing(self, device_id: str, device_name: str) -> str:
        """Initiate device pairing by generating a temporary 6-digit confirmation PIN."""
        pin = f"{secrets.randbelow(900000) + 100000}"
        self._pending_pairings[device_id] = {"pin": pin, "name": device_name}
        logger.info(
            f"Companion pairing initiated for '{device_name}' ({device_id}). PIN generated.",
            event="companion_pairing_requested",
        )
        return pin

    def verify_and_complete_pairing(self, device_id: str, submitted_pin: str) -> Optional[str]:
        """Verify user-approved PIN, issue cryptographic auth token, and establish device trust."""
        pending = self._pending_pairings.get(device_id)
        if not pending or pending.get("pin") != submitted_pin:
            logger.warning(f"Failed companion pairing for '{device_id}': invalid PIN", event="companion_pairing_failed")
            return None

        # Generate bearer token and store only its SHA-256 hash
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

        device = PairedDevice(
            device_id=device_id,
            name=pending["name"],
            token_hash=token_hash,
            is_active=True,
        )
        self._devices[device_id] = device
        del self._pending_pairings[device_id]

        logger.info(f"Companion device '{device.name}' paired successfully", event="companion_device_paired")
        return token

    def authenticate_session(self, device_id: str, token: str) -> bool:
        """Authenticate an incoming companion request against stored token hash."""
        device = self._devices.get(device_id)
        if not device or not device.is_active:
            return False

        candidate_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        is_valid = secrets.compare_digest(device.token_hash, candidate_hash)
        if is_valid:
            device.last_seen = datetime.now(timezone.utc).isoformat()
        return is_valid

    def revoke_device(self, device_id: str) -> bool:
        """Immediately sever device trust and revoke all active session tokens."""
        if device_id in self._devices:
            self._devices[device_id].is_active = False
            logger.info(f"Revoked companion device '{device_id}'", event="companion_device_revoked")
            return True
        return False

    def list_devices(self) -> list[PairedDevice]:
        return list(self._devices.values())
