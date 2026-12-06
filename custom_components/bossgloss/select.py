"""Choosing your home car wash."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BossGlossConfigEntry
from .const import DOMAIN
from .coordinator import BossGlossCoordinator
from .entity import BossGlossEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BossGlossConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([HomeCarWashSelect(entry.runtime_data)])


class HomeCarWashSelect(BossGlossEntity, SelectEntity):
    """The account's home car wash. Choosing one changes it on the Boss Gloss account,
    the same as choosing it on oma.bossgloss.fi."""

    _attr_translation_key = "home_car_wash"
    _attr_icon = "mdi:car-wash"

    def __init__(self, coordinator: BossGlossCoordinator) -> None:
        super().__init__(coordinator, "home_car_wash")

    def _names(self) -> dict[str, str]:
        """car wash name -> number, sorted by name. Equal names get their number."""
        stores = self.coordinator.data.stores
        counts: dict[str, int] = {}
        for store in stores.values():
            counts[store["store_name"]] = counts.get(store["store_name"], 0) + 1
        names = {
            (s["store_name"] if counts[s["store_name"]] == 1 else f"{s['store_name']} ({n})"): n
            for n, s in stores.items()
        }
        return dict(sorted(names.items(), key=lambda kv: kv[0].casefold()))

    @property
    def options(self) -> list[str]:
        return list(self._names())

    @property
    def current_option(self) -> str | None:
        home = self.coordinator.data.home_store
        return next((name for name, n in self._names().items() if n == home), None)

    async def async_select_option(self, option: str) -> None:
        number = self._names().get(option)
        if number is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_car_wash",
                translation_placeholders={"option": option},
            )
        if number == self.coordinator.data.home_store:
            return
        await self.coordinator.async_set_home_store(number)
