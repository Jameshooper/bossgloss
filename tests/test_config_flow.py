"""Signing in."""
from __future__ import annotations

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from custom_components.bossgloss.const import DOMAIN

from .conftest import CUSTOMER, EMAIL, PASSWORD, boss_gloss


async def start(hass):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})


async def test_sign_in_finds_the_customer_number(hass, api):
    r = await start(hass)
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"email": " Wash@Example.com ", "password": PASSWORD}
    )
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert r["data"] == {"email": EMAIL, "password": PASSWORD, "customer": CUSTOMER}
    assert r["result"].unique_id == CUSTOMER


async def test_wrong_password(hass, aioclient_mock):
    boss_gloss(aioclient_mock, sign_in_status=401)
    r = await start(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"email": EMAIL, "password": "x"})
    assert r["errors"] == {"base": "invalid_auth"}


async def test_cannot_connect(hass, aioclient_mock):
    boss_gloss(aioclient_mock, sign_in_status=503)
    r = await start(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"email": EMAIL, "password": "x"})
    assert r["errors"] == {"base": "cannot_connect"}


async def test_customer_number_must_be_on_the_account(hass, api):
    r = await start(hass)
    for bad in ("99999", "../x"):
        r = await hass.config_entries.flow.async_configure(
            r["flow_id"], {"email": EMAIL, "password": PASSWORD, "customer": bad}
        )
        assert r["errors"] == {"customer": "customer_not_found"}


async def test_same_customer_twice_is_refused(hass, entry, api):
    r = await start(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"email": EMAIL, "password": PASSWORD})
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "already_configured"


async def test_reauth_updates_the_password(hass, entry, api):
    r = await entry.start_reauth_flow(hass)
    assert r["step_id"] == "reauth_confirm"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"password": "new-password"})
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "reauth_successful"
    assert entry.data["password"] == "new-password"
