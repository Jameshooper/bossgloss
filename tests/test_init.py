"""Setup, the entities, and changing the home car wash."""
from __future__ import annotations

import json

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.bossgloss.const import API_URL
from custom_components.bossgloss.diagnostics import async_get_config_entry_diagnostics

from .conftest import CUSTOMER, EMAIL, PASSWORD, TOKEN, boss_gloss, calls

PLAN = "sensor.boss_gloss_plan"
LAST = "sensor.boss_gloss_last_wash"
OPEN = "sensor.boss_gloss_car_wash_open"
SELECT = "select.boss_gloss_wash_program"
HOME = "sensor.boss_gloss_home_car_wash"


async def setup(hass, entry):
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_entities(hass, entry, api):
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED

    plan = hass.states.get(PLAN)
    assert plan.state == "The Wash"  # the active one, not the expired one
    assert plan.attributes["price"] == 39.9
    assert plan.attributes["vehicle"] == "Opel Astra"
    assert plan.attributes["portal_url"] == f"https://oma.bossgloss.fi/{CUSTOMER}"

    last = hass.states.get(LAST)
    assert last.state == "2026-12-04T15:30:00+00:00"  # the newest wash
    assert last.attributes["car_wash"] == "Tampere Lielahti"
    assert last.attributes["lane"] == 2

    select = hass.states.get(SELECT)
    assert select.attributes["options"] == ["The Wash", "Touchless"]  # Boss Gloss's order
    assert select.state == "The Wash"
    assert select.attributes["description"] == "Soft brushes and Ceramic Strike wax"
    assert hass.states.get(HOME).state == "Tampere Lielahti"
    opened = hass.states.get(OPEN)
    assert opened.state == "open"
    assert opened.attributes["opening_time"] == "06:00:00"


async def test_program_names_follow_the_language(hass, entry, api):
    from homeassistant.helpers import entity_registry as er

    hass.config.language = "fi"
    await setup(hass, entry)
    entity_id = er.async_get(hass).async_get_entity_id("select", "bossgloss", f"{CUSTOMER}_wash_program")
    assert hass.states.get(entity_id).attributes["options"] == ["Pesu", "Harjaton"]


async def test_changing_the_program_changes_it_on_the_account(hass, entry, api):
    await setup(hass, entry)
    boss_gloss(api, program=2)  # what Boss Gloss says after
    await hass.services.async_call(
        "select", "select_option", {"entity_id": SELECT, "option": "Touchless"}, blocking=True
    )
    await hass.async_block_till_done()
    patches = calls(api, "patch")
    assert len(patches) == 1
    assert str(patches[0][1]) == f"{API_URL}/public/customers/{CUSTOMER}/2/wash-program"
    assert patches[0][2] == {"wash_program_id": 2}
    assert patches[0][3]["Authorization"] == f"Bearer {TOKEN}"
    assert hass.states.get(SELECT).state == "Touchless"


async def test_choosing_the_same_program_sends_nothing(hass, entry, api):
    await setup(hass, entry)
    await hass.services.async_call(
        "select", "select_option", {"entity_id": SELECT, "option": "The Wash"}, blocking=True
    )
    assert calls(api, "patch") == []


async def test_a_refused_change_is_reported_and_keeps_the_old_one(hass, entry, api):
    await setup(hass, entry)
    for kwargs in ({"patch_status": 500}, {"patch_json": {"success": False, "error": "nope"}}):
        boss_gloss(api, **kwargs)
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                "select", "select_option", {"entity_id": SELECT, "option": "Touchless"}, blocking=True
            )
        assert hass.states.get(SELECT).state == "The Wash"


async def test_an_unknown_program_is_refused(hass, entry, api):
    await setup(hass, entry)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "select", "select_option", {"entity_id": SELECT, "option": "Nowhere"}, blocking=True
        )
    assert calls(api, "patch") == []


async def test_no_change_without_a_license_plate(hass, entry, aioclient_mock):
    """oma.bossgloss.fi only offers the change on a subscription with a license plate."""
    boss_gloss(aioclient_mock)
    await setup(hass, entry)
    entry.runtime_data.data.plan["info"] = None
    entry.runtime_data.async_update_listeners()
    assert hass.states.get(SELECT).state == "unavailable"


async def test_only_the_sign_in_and_the_car_wash_change_write(hass, entry, api):
    await setup(hass, entry)
    posts = calls(api, "post")
    assert [str(c[1]) for c in posts] == [f"{API_URL}/auth/sign-in/email"]
    assert calls(api, "patch") == [] and calls(api, "put") == [] and calls(api, "delete") == []
    for method, url, data, headers in calls(api, "get"):
        assert headers["Authorization"] == f"Bearer {TOKEN}"
        assert PASSWORD not in str(headers)


async def test_no_home_car_wash_yet(hass, entry, aioclient_mock):
    boss_gloss(aioclient_mock, customer={"id": int(CUSTOMER), "store": None})
    await setup(hass, entry)
    assert hass.states.get(HOME).state == "unknown"
    assert hass.states.get(OPEN).state == "unknown"


async def test_down_at_setup_retries(hass, entry, aioclient_mock):
    boss_gloss(aioclient_mock, sign_in_status=503)
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_refused_password_starts_reauth(hass, entry, aioclient_mock):
    boss_gloss(aioclient_mock, sign_in_status=401)
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == ["reauth"]


async def test_expired_token_signs_in_again_once(hass, entry, aioclient_mock):
    boss_gloss(aioclient_mock)
    await setup(hass, entry)
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{API_URL}/auth/sign-in/email", json={}, headers={"set-auth-token": "tok-2"})
    aioclient_mock.get(f"{API_URL}/public/stores", status=401)
    coordinator = entry.runtime_data
    await coordinator.async_refresh()
    assert len(calls(aioclient_mock, "post")) == 1  # one new sign-in, then it gives up
    assert not coordinator.last_update_success


async def test_diagnostics_leave_out_the_account(hass, entry, api):
    await setup(hass, entry)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    text = json.dumps(diag)
    for secret in (EMAIL, PASSWORD, CUSTOMER, TOKEN, "Opel", "Lielahti"):
        assert secret not in text
    assert diag["subscriptions"] == 2 and diag["home_store_known"] is True


async def test_unload(hass, entry, api):
    await setup(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
