"""Base entity for Boss Gloss."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import BossGlossCoordinator


class BossGlossEntity(CoordinatorEntity[BossGlossCoordinator]):
    """An entity of one Boss Gloss customer account."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: BossGlossCoordinator, key: str) -> None:
        super().__init__(coordinator)
        customer = coordinator.customer
        self._attr_unique_id = f"{customer}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, customer)},
            name="Boss Gloss",
            manufacturer="Boss Gloss",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=coordinator.portal_url,
        )
