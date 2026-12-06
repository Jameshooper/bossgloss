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
    programs: dict[str, dict[str, Any]] = field(default_factory=dict)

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

    @property
    def program(self) -> str | None:
        """The wash program number of the current subscription (1 when none is set)."""
        plan = self.plan
        if not plan:
            return None
        return valid_number(plan.get("wash_program_id")) or "1"

    @property
    def can_change_program(self) -> bool:
        """oma.bossgloss.fi offers the change only on a subscription that is in use and
        has a license plate."""
        plan = self.plan
        return bool(
            plan
            and valid_number(plan.get("id"))
            and plan.get("info")
            and plan.get("subscription_status") in ("active", "cancelled_active")
        )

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
            customer, subscriptions, washes, stores, programs = await asyncio.gather(
                self.api.async_customer(self.customer),
                self.api.async_subscriptions(self.customer),
                self.api.async_washes(self.customer),
                self.api.async_stores(),
                self.api.async_wash_programs(),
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
        by_program = {
            str(p["product_id"]): p
            for p in programs
            if valid_number(p.get("product_id")) and (p.get("name") or p.get("translations"))
        }
        return BossGlossData(customer, subscriptions, washes, by_number, by_program)

    def program_name(self, program: dict[str, Any]) -> str:
        """The program's name in Home Assistant's language, as the site shows it."""
        language = (self.hass.config.language or "fi").split("-")[0]
        names = program.get("translations") if isinstance(program.get("translations"), dict) else {}
        return str(names.get(language) or program.get("name") or program["product_id"])

    def program_description(self, program: dict[str, Any]) -> str | None:
        language = (self.hass.config.language or "fi").split("-")[0]
        texts = program.get("descriptions") if isinstance(program.get("descriptions"), dict) else {}
        return texts.get(language) or texts.get("fi") or None

    async def async_set_wash_program(self, number: str) -> None:
        """Change the wash program of the current subscription, then read it back."""
        plan = self.data.plan if self.data else None
        if not plan or not self.data.can_change_program:
            raise HomeAssistantError("This subscription's wash program cannot be changed")
        try:
            await self.api.async_set_wash_program(self.customer, str(plan["id"]), number)
        except BossGlossError as err:
            raise HomeAssistantError(f"Boss Gloss did not change the wash program: {err}") from err
        await self.async_request_refresh()
