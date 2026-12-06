"""Sensors for Boss Gloss: plan, last wash and whether the home car wash is open."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import BossGlossConfigEntry
from .coordinator import BossGlossCoordinator, store_state
from .entity import BossGlossEntity

STORE_STATES = ["open", "closed", "temporarily_closed", "permanently_closed"]
STORE_FIELDS = (
    "address",
    "opening_time",
    "closing_time",
    "opening_times",
    "google_maps_url",
    "max_height",
    "max_width",
    "max_tire_width",
    "ground_clearance_min",
    "store_event",
    "store_event_at",
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BossGlossConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            PlanSensor(coordinator),
            LastWashSensor(coordinator),
            HomeCarWashSensor(coordinator),
            CarWashOpenSensor(coordinator),
        ]
    )


class PlanSensor(BossGlossEntity, SensorEntity):
    """Your wash plan, for example a monthly membership."""

    _attr_translation_key = "plan"
    _attr_icon = "mdi:card-account-details-outline"

    def __init__(self, coordinator: BossGlossCoordinator) -> None:
        super().__init__(coordinator, "plan")

    @property
    def native_value(self) -> str | None:
        plan = self.coordinator.data.plan
        return ((plan or {}).get("plan") or {}).get("id")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        plan = data.plan
        if not plan:
            return {"portal_url": self.coordinator.portal_url}
        details = plan.get("plan") or {}
        vehicle = " ".join(
            str(plan[k]) for k in ("vehicle_make", "vehicle_model") if plan.get(k)
        ) or plan.get("vehicle_name")
        return {
            "status": plan.get("subscription_status"),
            "price": details.get("price"),
            "billing_interval": details.get("billing_interval"),
            "billing_interval_length": details.get("billing_interval_length"),
            "vehicle": vehicle,
            "agreement_end": plan.get("agreement_end"),
            "next_plan": (plan.get("next_plan") or {}).get("id") or plan.get("next_plan_id"),
            "next_plan_from": plan.get("next_plan_transition_at"),
            "plans": len(data.subscriptions),
            "portal_url": self.coordinator.portal_url,
        }


class LastWashSensor(BossGlossEntity, SensorEntity):
    """When the car was last washed."""

    _attr_translation_key = "last_wash"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:car-wash"

    def __init__(self, coordinator: BossGlossCoordinator) -> None:
        super().__init__(coordinator, "last_wash")

    @property
    def native_value(self) -> datetime | None:
        wash = self.coordinator.data.last_wash
        when = dt_util.parse_datetime(wash["started_wash_at"]) if wash else None
        if when is not None and when.tzinfo is None:
            when = when.replace(tzinfo=dt_util.get_default_time_zone())
        return when

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        wash = data.last_wash
        if not wash:
            return {}
        store = wash.get("store_name") or data.store_name(
            wash.get("store_number", wash.get("store"))
        )
        return {
            "car_wash": store,
            "lane": wash.get("lane"),
            "plan": wash.get("plan_id"),
            "recent_washes": len(data.washes),
        }


class HomeCarWashSensor(BossGlossEntity, SensorEntity):
    """The account's home car wash (change it on oma.bossgloss.fi)."""

    _attr_translation_key = "home_car_wash"
    _attr_icon = "mdi:map-marker-outline"

    def __init__(self, coordinator: BossGlossCoordinator) -> None:
        super().__init__(coordinator, "home_car_wash")

    @property
    def native_value(self) -> str | None:
        data = self.coordinator.data
        return data.store_name(data.home_store)


class CarWashOpenSensor(BossGlossEntity, SensorEntity):
    """Whether your home car wash is open now, with its hours."""

    _attr_translation_key = "car_wash_open"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STORE_STATES
    _attr_icon = "mdi:store-clock-outline"

    def __init__(self, coordinator: BossGlossCoordinator) -> None:
        super().__init__(coordinator, "car_wash_open")

    def _store(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        return data.stores.get(data.home_store) if data.home_store else None

    @property
    def native_value(self) -> str | None:
        return store_state(self._store())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        store = self._store()
        if not store:
            return {}
        return {"car_wash": store.get("store_name")} | {
            key: store[key] for key in STORE_FIELDS if store.get(key) is not None
        }
