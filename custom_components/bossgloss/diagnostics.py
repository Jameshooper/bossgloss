"""Diagnostics for Boss Gloss, without the account's details."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import BossGlossConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: BossGlossConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    data = coordinator.data
    return {
        "last_update_success": coordinator.last_update_success,
        "subscriptions": len(data.subscriptions) if data else None,
        "subscription_states": sorted(
            {str(s.get("subscription_status")) for s in data.subscriptions}
        ) if data else None,
        "washes": len(data.washes) if data else None,
        "stores": len(data.stores) if data else None,
        "home_store_known": bool(data and data.home_store),
        "wash_programs": len(data.programs) if data else None,
        "wash_program_known": bool(data and data.program in data.programs),
        "can_change_program": bool(data and data.can_change_program),
        "customer_fields": sorted(data.customer) if data else None,
    }
