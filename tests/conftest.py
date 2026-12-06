"""Shared fixtures: a fake Boss Gloss API."""
from __future__ import annotations

import copy

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.bossgloss.const import API_URL, DOMAIN

EMAIL = "wash@example.com"
PASSWORD = "not-a-real-password"
CUSTOMER = "53201"
TOKEN = "bg-token-1"

STORES = [
    {"store_number": 3, "store_name": "Tampere Lielahti", "is_open": True, "opening_time": "06:00:00",
     "closing_time": "22:00:00", "address": "Testikatu 1"},
    {"store_number": 7, "store_name": "Espoo Iso Omena", "is_open": False},
    {"store_number": 9, "store_name": "Vantaa", "temporarily_closed": True},
]
SUBSCRIPTIONS = [
    {"id": 1, "subscription_status": "expired", "plan": {"id": "OLD", "price": 10}},
    {"id": 2, "subscription_status": "active", "info": "ABC-123", "wash_program_id": 1, "vehicle_make": "Opel", "vehicle_model": "Astra",
     "plan": {"id": "The Wash", "price": 39.9, "billing_interval": "month", "billing_interval_length": 1}},
]
PROGRAMS = [
    {"product_id": 1, "name": "The Wash", "translations": {"fi": "Pesu", "en": "The Wash"},
     "descriptions": {"en": "Soft brushes and Ceramic Strike wax", "fi": "Pehmoharjat ja vaha"}},
    {"product_id": 2, "name": "Touchless", "translations": {"fi": "Harjaton", "en": "Touchless"},
     "descriptions": {"en": "No brushes"}},
]
WASHES = [
    {"started_wash_at": "2026-12-01T08:00:00+02:00", "lane": 1, "plan_id": "The Wash", "store_number": 7},
    {"started_wash_at": "2026-12-04T17:30:00+02:00", "lane": 2, "plan_id": "The Wash", "store_number": 3},
]


@pytest.fixture(scope="session", autouse=True)
def _prewarm_aiohttp_session():
    """Create and close an aiohttp connector once, so its shutdown thread exists before
    any test records its thread baseline (Python 3.12)."""
    import asyncio
    import aiohttp

    async def _prewarm():
        connector = aiohttp.TCPConnector()
        await connector.close()

    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(_prewarm())
    finally:
        loop.close()


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def entry(hass):
    e = MockConfigEntry(
        domain=DOMAIN,
        unique_id=CUSTOMER,
        title=f"Boss Gloss {CUSTOMER}",
        data={"email": EMAIL, "password": PASSWORD, "customer": CUSTOMER},
    )
    e.add_to_hass(hass)
    return e


def boss_gloss(mock, *, sign_in_status=200, customer=None, customers=None, patch_status=200,
               program=1, patch_json=None):
    mock.clear_requests()
    mock.post(f"{API_URL}/auth/sign-in/email", status=sign_in_status, json={"user": {}},
              headers={"set-auth-token": TOKEN})
    mock.get(f"{API_URL}/public/customers", json={"customers": customers or [{"id": int(CUSTOMER)}]})
    mock.get(f"{API_URL}/public/customers/{CUSTOMER}",
             json=customer if customer is not None else {"id": int(CUSTOMER), "store": 3})
    mock.patch(f"{API_URL}/public/customers/{CUSTOMER}/2/wash-program", status=patch_status,
               json=patch_json if patch_json is not None else {"success": True})
    subs = copy.deepcopy(SUBSCRIPTIONS)
    subs[1]["wash_program_id"] = program
    mock.get(f"{API_URL}/public/customers/{CUSTOMER}/subscriptions", json={"subscriptions": subs})
    mock.get(f"{API_URL}/public/wash-programs", json=copy.deepcopy(PROGRAMS))
    mock.get(f"{API_URL}/public/customers/{CUSTOMER}/washes", json={"washes": WASHES, "has_more": False})
    mock.get(f"{API_URL}/public/stores", json=copy.deepcopy(STORES))


@pytest.fixture
def api(aioclient_mock):
    boss_gloss(aioclient_mock)
    return aioclient_mock


def calls(mock, method):
    return [c for c in mock.mock_calls if c[0].lower() == method]
