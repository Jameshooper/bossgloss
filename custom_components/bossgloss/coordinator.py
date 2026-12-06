"""Reads the Boss Gloss account every half hour."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import BossGlossApi, BossGlossAuthError, BossGlossError, valid_number
from .const import CONF_CUSTOMER, DOMAIN, PORTAL_URL, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)

# Subscriptions that count as your current plan, best first.
ACTIVE_STATES = ("active", "cancelled_active", "awaiting_payment", "payment_failed")


@dataclass
class BossGlossData:
    """What was read from Boss Gloss."""

    customer: dict[str, Any] = field(default_factory=dict)
    subscriptions: list[dict[str, Any]] = field(default_factory=list)
    washes: list[dict[str, Any]] = field(default_factory=list)
    stores: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def home_store(self) -> str | None:
        """The number of the account's home car wash, if it is a known one."""
        number = valid_number(self.customer.get("store"))
        return number if number in self.stores else None

    @property
    def plan(self) -> dict[str, Any] | None:
        """The current subscription: the first that is in use."""
        for state in ACTIVE_STATES:
            for sub in self.subscriptions:
                if sub.get("subscription_status") == state:
                    return sub
        return self.subscriptions[0] if self.subscriptions else None

    @property
    def last_wash(self) -> dict[str, Any] | None:
        dated = [w for w in self.washes if isinstance(w.get("started_wash_at"), str)]
        return max(dated, key=lambda w: w["started_wash_at"]) if dated else None

    def store_name(self, number: Any) -> str | None:
        store = self.stores.get(str(number)) if number is not None else None
        return store.get("store_name") if store else None


def store_state(store: dict[str, Any] | None) -> str | None:
    """open, closed, temporarily_closed or permanently_closed."""
    if not store:
        return None
    if store.get("permanently_closed"):
        return "permanently_closed"
    if store.get("temporarily_closed"):
        return "temporarily_closed"
    if store.get("closed_whole_day"):
        return "closed"
    is_open = store.get("is_open")
    if isinstance(is_open, bool):
        return "open" if is_open else "closed"
    return None


class BossGlossCoordinator(DataUpdateCoordinator[BossGlossData]):
    """Reads the plan, the latest washes, the car washes and the home car wash."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: BossGlossApi) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL
        )
        self.api = api
        self.customer: str = entry.data[CONF_CUSTOMER]

    @property
    def portal_url(self) -> str:
        """Your own page on oma.bossgloss.fi."""
        return f"{PORTAL_URL}/{self.customer}"

    async def _async_update_data(self) -> BossGlossData:
        try:
            customer, subscriptions, washes, stores = await asyncio.gather(
                self.api.async_customer(self.customer),
                self.api.async_subscriptions(self.customer),
                self.api.async_washes(self.customer),
                self.api.async_stores(),
            )
        except BossGlossAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except BossGlossError as err:
            raise UpdateFailed(f"Boss Gloss could not be read: {err}") from err
        by_number = {
            str(s["store_number"]): s
            for s in stores
            if valid_number(s.get("store_number")) and s.get("store_name")
        }
        return BossGlossData(customer, subscriptions, washes, by_number)

    async def async_set_home_store(self, number: str) -> None:
        """Change the home car wash on the account, then read it back."""
        try:
            await self.api.async_set_home_store(self.customer, number)
        except BossGlossError as err:
            raise HomeAssistantError(f"Boss Gloss did not change the car wash: {err}") from err
        await self.async_request_refresh()
