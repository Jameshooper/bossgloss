"""Choosing the wash program."""

from __future__ import annotations

from typing import Any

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
    async_add_entities([WashProgramSelect(entry.runtime_data)])


class WashProgramSelect(BossGlossEntity, SelectEntity):
    """The wash program of your current subscription. Choosing one changes it on the
    Boss Gloss account, the same as choosing it on oma.bossgloss.fi."""

    _attr_translation_key = "wash_program"
    _attr_icon = "mdi:car-wash"

    def __init__(self, coordinator: BossGlossCoordinator) -> None:
        super().__init__(coordinator, "wash_program")

    def _names(self) -> dict[str, str]:
        """program name -> number, in Boss Gloss's order. Equal names get their number."""
        programs = self.coordinator.data.programs
        named = [(self.coordinator.program_name(p), n) for n, p in programs.items()]
        counts: dict[str, int] = {}
        for name, _ in named:
            counts[name] = counts.get(name, 0) + 1
        return {(name if counts[name] == 1 else f"{name} ({n})"): n for name, n in named}

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.can_change_program

    @property
    def options(self) -> list[str]:
        return list(self._names())

    @property
    def current_option(self) -> str | None:
        current = self.coordinator.data.program
        return next((name for name, n in self._names().items() if n == current), None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        program = data.programs.get(data.program or "")
        return {
            "description": self.coordinator.program_description(program) if program else None,
            "license_plate": (data.plan or {}).get("info"),
        }

    async def async_select_option(self, option: str) -> None:
        number = self._names().get(option)
        if number is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_wash_program",
                translation_placeholders={"option": option},
            )
        if number == self.coordinator.data.program:
            return
        await self.coordinator.async_set_wash_program(number)
