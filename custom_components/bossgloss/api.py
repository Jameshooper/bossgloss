"""Client for the private OmaBossGloss API (customer-api.bossgloss.fi).

This is the API that oma.bossgloss.fi uses. It is not documented or supported and can
change without notice. The only change this client makes on the account is the wash
program of a subscription (the same as choosing it on oma.bossgloss.fi); everything
else is read-only.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

import aiohttp

from .const import API_URL, PORTAL_URL, RECENT_WASHES

_LOGGER = logging.getLogger(__name__)
TIMEOUT = aiohttp.ClientTimeout(total=30)
# A customer, subscription, program or car wash number only ever goes into a path or body as a plain number.
NUMBER_PATTERN = re.compile(r"[0-9]{1,12}")


class BossGlossError(Exception):
    """Base error for the Boss Gloss client."""


class BossGlossAuthError(BossGlossError):
    """The email or password was refused."""


class BossGlossRefusedError(BossGlossError):
    """Boss Gloss refused the sign-in for another reason than a wrong password."""

    def __init__(self, status: int, code: str | None) -> None:
        self.status = status
        self.code = code
        super().__init__(f"HTTP {status}" + (f": {code}" if code else ""))


class BossGlossConnectionError(BossGlossError):
    """Boss Gloss could not be reached or answered something unexpected."""


class BossGlossCustomerError(BossGlossError):
    """The customer number asked for is not on this account."""


def valid_number(value: Any) -> str | None:
    """The value as text if it is a plain number, else None."""
    if isinstance(value, bool):
        return None
    text = str(value).strip() if value is not None else ""
    return text if NUMBER_PATTERN.fullmatch(text) else None


# What the website sends: the sign-in service accepts requests from its own origin.
HEADERS = {
    "Accept": "application/json",
    "Accept-Language": "fi",
    "Origin": PORTAL_URL,
    "Referer": f"{PORTAL_URL}/",
}
# Error codes of the sign-in service that mean a wrong email or password.
WRONG_PASSWORD = {"INVALID_EMAIL_OR_PASSWORD", "INVALID_PASSWORD", "INVALID_EMAIL", "USER_NOT_FOUND"}
_CODE = re.compile(r"[A-Z0-9_]{1,64}")


async def _error_code(resp: aiohttp.ClientResponse) -> str | None:
    """The service's error code (like INVALID_EMAIL_OR_PASSWORD), never other text."""
    try:
        body = await resp.json(content_type=None)
    except (aiohttp.ClientError, ValueError):
        return None
    code = body.get("code") if isinstance(body, dict) else None
    return code if isinstance(code, str) and _CODE.fullmatch(code) else None


def _items(data: Any, key: str) -> list[dict[str, Any]]:
    """A list from an answer that is either the list itself or {key: [...]}."""
    if isinstance(data, dict):
        data = data.get(key)
    return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []


class BossGlossApi:
    """Signs in once, keeps the token and signs in again when it is refused."""

    def __init__(self, session: aiohttp.ClientSession, email: str, password: str) -> None:
        self._session = session
        self._email = email.strip().lower()
        self._password = password
        self._token: str | None = None
        self._lock = asyncio.Lock()

    async def async_login(self) -> None:
        """Sign in with email and password; the token comes back in a header."""
        try:
            async with self._session.post(
                f"{API_URL}/auth/sign-in/email",
                json={"email": self._email, "password": self._password},
                headers=HEADERS,
                timeout=TIMEOUT,
                allow_redirects=False,
            ) as resp:
                if resp.status != 200:
                    code = await _error_code(resp)
                    _LOGGER.warning("Boss Gloss refused the sign-in: HTTP %s %s", resp.status, code or "")
                    if resp.status == 401 or code in WRONG_PASSWORD:
                        raise BossGlossAuthError("Invalid email or password")
                    if 400 <= resp.status < 500:
                        raise BossGlossRefusedError(resp.status, code)
                    raise BossGlossConnectionError(f"Sign-in failed (HTTP {resp.status})")
                token = resp.headers.get("set-auth-token")
                if not token:
                    body = await resp.json(content_type=None)
                    token = body.get("token") if isinstance(body, dict) else None
        except BossGlossError:
            raise
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise BossGlossConnectionError(f"Sign-in failed: {type(err).__name__}") from err
        if not isinstance(token, str) or not token:
            raise BossGlossConnectionError("Sign-in gave no token")
        self._token = token

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
    ) -> Any:
        for attempt in (1, 2):
            async with self._lock:
                if self._token is None:
                    await self.async_login()
                token = self._token
            try:
                async with self._session.request(
                    method,
                    f"{API_URL}{path}",
                    params=params,
                    json=body,
                    headers={**HEADERS, "Authorization": f"Bearer {token}"},
                    timeout=TIMEOUT,
                    allow_redirects=False,
                ) as resp:
                    if resp.status == 401 and attempt == 1:
                        self._token = None  # expired: sign in again once
                        continue
                    if resp.status in (401, 403):
                        raise BossGlossAuthError(f"Refused (HTTP {resp.status})")
                    if resp.status not in (200, 201, 204):
                        raise BossGlossConnectionError(f"HTTP {resp.status}")
                    if resp.status == 204:
                        return None
                    return await resp.json(content_type=None)
            except BossGlossError:
                raise
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                raise BossGlossConnectionError(type(err).__name__) from err
        raise BossGlossAuthError("Refused")

    async def async_customers(self) -> list[dict[str, Any]]:
        return _items(await self._request("GET", "/public/customers"), "customers")

    async def async_customer(self, customer: str) -> dict[str, Any]:
        data = await self._request("GET", f"/public/customers/{customer}")
        if isinstance(data, dict) and isinstance(data.get("customer"), dict):
            data = data["customer"]
        return data if isinstance(data, dict) else {}

    async def async_subscriptions(self, customer: str) -> list[dict[str, Any]]:
        data = await self._request("GET", f"/public/customers/{customer}/subscriptions")
        return _items(data, "subscriptions")

    async def async_washes(self, customer: str, limit: int = RECENT_WASHES) -> list[dict[str, Any]]:
        data = await self._request(
            "GET", f"/public/customers/{customer}/washes", params={"page": 1, "limit": limit}
        )
        return _items(data, "washes")

    async def async_stores(self) -> list[dict[str, Any]]:
        return _items(await self._request("GET", "/public/stores"), "stores")

    async def async_wash_programs(self) -> list[dict[str, Any]]:
        return _items(await self._request("GET", "/public/wash-programs"), "wash_programs")

    async def async_set_wash_program(self, customer: str, subscription: str, program: str) -> None:
        """Change the wash program of one subscription, as oma.bossgloss.fi does."""
        sub, number = valid_number(subscription), valid_number(program)
        if sub is None or number is None:
            raise BossGlossError("Not a subscription or wash program number")
        data = await self._request(
            "PATCH",
            f"/public/customers/{customer}/{sub}/wash-program",
            body={"wash_program_id": int(number)},
        )
        if isinstance(data, dict) and data.get("success") is False:
            raise BossGlossConnectionError(str(data.get("error") or data.get("message") or "Refused"))


async def async_find_customer(api: BossGlossApi, wanted: str | None) -> str:
    """The customer number to use: the one asked for if the account has it, else the first."""
    numbers = [n for c in await api.async_customers() if (n := valid_number(c.get("id")))]
    if not numbers:
        raise BossGlossConnectionError("The account has no customer number")
    if wanted and wanted in numbers:
        return wanted
    if wanted:
        raise BossGlossCustomerError("That customer number is not on this account")
    return numbers[0]


def create_session(hass: Any) -> aiohttp.ClientSession:
    """A web session of its own that keeps no cookies, so Home Assistant's shared cookies
    never reach Boss Gloss (its sign-in service checks where a request with cookies
    comes from)."""
    from homeassistant.helpers.aiohttp_client import async_create_clientsession

    return async_create_clientsession(hass, cookie_jar=aiohttp.DummyCookieJar())
