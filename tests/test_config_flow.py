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


async def test_a_refusal_shows_boss_glosss_reason(hass, aioclient_mock):
    """A refusal that is not a wrong password is shown as it is, not as a wrong password."""
    from custom_components.bossgloss.const import API_URL

    boss_gloss(aioclient_mock)
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{API_URL}/auth/sign-in/email", status=403,
                        json={"code": "INVALID_ORIGIN", "message": "Invalid origin"})
    r = await start(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"email": EMAIL, "password": PASSWORD})
    assert r["errors"] == {"base": "refused"}
    assert r["description_placeholders"]["detail"] == "HTTP 403: INVALID_ORIGIN"


async def test_a_wrong_password_code_is_a_wrong_password(hass, aioclient_mock):
    from custom_components.bossgloss.const import API_URL

    aioclient_mock.post(f"{API_URL}/auth/sign-in/email", status=400,
                        json={"code": "INVALID_EMAIL_OR_PASSWORD"})
    r = await start(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"email": EMAIL, "password": "x"})
    assert r["errors"] == {"base": "invalid_auth"}


async def test_sign_in_looks_like_the_website(hass, aioclient_mock):
    """Same origin as oma.bossgloss.fi, and the password only goes in the body."""
    boss_gloss(aioclient_mock)
    r = await start(hass)
    await hass.config_entries.flow.async_configure(r["flow_id"], {"email": EMAIL, "password": PASSWORD})
    method, url, body, headers = [c for c in aioclient_mock.mock_calls if c[0].lower() == "post"][0]
    assert headers["Origin"] == "https://oma.bossgloss.fi"
    assert body == {"email": EMAIL, "password": PASSWORD}
    assert PASSWORD not in str(headers)


async def test_the_session_keeps_no_cookies(hass):
    import aiohttp

    from custom_components.bossgloss.api import create_session

    assert isinstance(create_session(hass).cookie_jar, aiohttp.DummyCookieJar)
