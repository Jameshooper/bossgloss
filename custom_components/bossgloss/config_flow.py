"""Config flow for Boss Gloss."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .api import (
    BossGlossApi,
    BossGlossAuthError,
    BossGlossCustomerError,
    BossGlossError,
    BossGlossRefusedError,
    async_find_customer,
    create_session,
    valid_number,
)
from .const import CONF_CUSTOMER, DOMAIN

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL)),
        vol.Required(CONF_PASSWORD): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
        vol.Optional(CONF_CUSTOMER): TextSelector(),
    }
)
REAUTH_SCHEMA = vol.Schema(
    {vol.Required(CONF_PASSWORD): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}
)


class BossGlossConfigFlow(ConfigFlow, domain=DOMAIN):
    """Sign in with your OmaBossGloss email and password."""

    VERSION = 1

    def __init__(self) -> None:
        self._session = None
        self._placeholders: dict[str, str] = {"detail": ""}

    async def _async_check(
        self, email: str, password: str, wanted: str | None, errors: dict[str, str]
    ) -> str | None:
        """The customer number if the sign-in works, else None with errors filled in."""
        if self._session is None:
            self._session = create_session(self.hass)
        api = BossGlossApi(self._session, email, password)
        try:
            return await async_find_customer(api, wanted)
        except BossGlossAuthError:
            errors["base"] = "invalid_auth"
        except BossGlossRefusedError as err:
            errors["base"] = "refused"
            self._placeholders["detail"] = str(err)
        except BossGlossCustomerError:
            errors[CONF_CUSTOMER] = "customer_not_found"
        except BossGlossError:
            errors["base"] = "cannot_connect"
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip().lower()
            raw = str(user_input.get(CONF_CUSTOMER) or "").strip()
            wanted = valid_number(raw)
            if raw and wanted is None:
                errors[CONF_CUSTOMER] = "customer_not_found"
            elif customer := await self._async_check(email, user_input[CONF_PASSWORD], wanted, errors):
                await self.async_set_unique_id(customer)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Boss Gloss {customer}",
                    data={CONF_EMAIL: email, CONF_PASSWORD: user_input[CONF_PASSWORD], CONF_CUSTOMER: customer},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
            description_placeholders=self._placeholders,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            password = user_input[CONF_PASSWORD]
            if await self._async_check(entry.data[CONF_EMAIL], password, entry.data[CONF_CUSTOMER], errors):
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: password}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            errors=errors,
            description_placeholders={**self._placeholders, "email": entry.data[CONF_EMAIL]},
        )
