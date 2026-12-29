"""Setup and options screens."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .const import (
    CONF_ALL_MATCHES,
    CONF_API_KEY,
    CONF_COMPETITIONS,
    CONF_MATCHES,
    CONF_SOURCE,
    CONF_TEAMS,
    DEFAULT_TEAMS,
    DOMAIN,
)
from .coordinator import CricketConfigEntry, async_fetch_all
from .models import Match, MatchStatus
from .providers import DEFAULT_PROVIDER, PROVIDERS, create_provider
from .providers.base import ProviderAuthError, ProviderError

_LOGGER = logging.getLogger(__name__)


async def _async_known_matches(
    hass: HomeAssistant, entry: CricketConfigEntry
) -> list[Match]:
    """Return known matches, reusing the running integration's data."""
    if (
        entry.state is ConfigEntryState.LOADED
        and entry.runtime_data.last_update_success
    ):
        return entry.runtime_data.data.all
    return await async_fetch_all(
        create_provider(async_get_clientsession(hass), entry.data)
    )


def _schema(matches: list[Match], chosen: dict[str, Any]) -> vol.Schema:
    """Build the form from the matches on offer."""
    competitions = {m.competition for m in matches} | set(
        chosen.get(CONF_COMPETITIONS, ())
    )
    teams = (
        {s.name for m in matches for s in m.sides}
        | set(DEFAULT_TEAMS)
        | set(chosen.get(CONF_TEAMS, ()))
    )
    choices = [
        SelectOptionDict(
            value=m.id,
            label=(
                f"{m.name} · {dt_util.as_local(m.start):%d %b %H:%M} · {m.competition}"
            ),
        )
        for m in matches
        if m.status is not MatchStatus.FINISHED
    ]
    offered = {c["value"] for c in choices}

    def names(options: set[str]) -> SelectSelector:
        return SelectSelector(
            SelectSelectorConfig(
                options=sorted(options, key=str.casefold),
                multiple=True,
                custom_value=True,
                mode=SelectSelectorMode.DROPDOWN,
            )
        )

    return vol.Schema(
        {
            vol.Required(
                CONF_ALL_MATCHES, default=chosen.get(CONF_ALL_MATCHES, False)
            ): BooleanSelector(),
            vol.Optional(
                CONF_COMPETITIONS, default=chosen.get(CONF_COMPETITIONS, [])
            ): names(competitions),
            vol.Optional(CONF_TEAMS, default=chosen.get(CONF_TEAMS, [])): names(teams),
            vol.Optional(
                CONF_MATCHES,
                default=[m for m in chosen.get(CONF_MATCHES, []) if m in offered],
            ): SelectSelector(
                SelectSelectorConfig(
                    options=choices,
                    multiple=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
        }
    )


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    """Tidy typed names and drop repeats that differ only in case or spacing."""
    cleaned = dict(user_input)
    for key in (CONF_COMPETITIONS, CONF_TEAMS):
        unique: dict[str, str] = {}
        for name in user_input.get(key, []):
            if slug := slugify(name.strip()):
                unique.setdefault(slug, name.strip())
        cleaned[key] = list(unique.values())
    cleaned.setdefault(CONF_MATCHES, [])
    return cleaned


class CricketConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask where scores come from, and what to follow."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialise the flow."""
        self._data: dict[str, Any] = {}
        self._matches: list[Match] = []

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> CricketOptionsFlow:
        """Return the options flow."""
        return CricketOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose a data source."""
        return await self._async_choose_source("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the data source."""
        return await self._async_choose_source("reconfigure", user_input)

    async def _async_choose_source(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            self._data = {CONF_SOURCE: user_input[CONF_SOURCE]}
            if PROVIDERS[user_input[CONF_SOURCE]].requires_api_key:
                return await self.async_step_api_key()
            if not (error := await self._async_try_source()):
                return await self._async_source_works()
            errors["base"] = error
        current = (
            self._get_reconfigure_entry().data
            if self.source == SOURCE_RECONFIGURE
            else {}
        )
        default = (user_input or current).get(CONF_SOURCE, DEFAULT_PROVIDER)
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SOURCE, default=default): SelectSelector(
                        SelectSelectorConfig(
                            options=list(PROVIDERS),
                            translation_key=CONF_SOURCE,
                            mode=SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Ask for a new key when the old one stops working."""
        self._data = {CONF_SOURCE: entry_data[CONF_SOURCE]}
        return await self.async_step_api_key()

    async def async_step_api_key(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the API key and check it."""
        errors = {}
        if user_input is not None:
            self._data[CONF_API_KEY] = user_input[CONF_API_KEY].strip()
            if not (error := await self._async_try_source()):
                return await self._async_source_works()
            errors["base"] = error
        return self.async_show_form(
            step_id="api_key",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_API_KEY): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            description_placeholders={"url": "https://cricketdata.org/"},
            errors=errors,
        )

    async def _async_try_source(self) -> str | None:
        """Read the source, and return an error if that fails."""
        provider = create_provider(async_get_clientsession(self.hass), self._data)
        try:
            self._matches = await async_fetch_all(provider)
        except ProviderAuthError:
            return "invalid_auth"
        except ProviderError as err:
            _LOGGER.warning("Could not use this cricket source: %s", err)
            return "cannot_connect"
        return None

    async def _async_source_works(self) -> ConfigFlowResult:
        if self.source == SOURCE_REAUTH:
            return self.async_update_reload_and_abort(
                self._get_reauth_entry(), data=self._data
            )
        if self.source == SOURCE_RECONFIGURE:
            entry = self._get_reconfigure_entry()
            options = dict(entry.options)
            if self._data[CONF_SOURCE] != entry.data.get(CONF_SOURCE, DEFAULT_PROVIDER):
                # Every source numbers its matches differently.
                options[CONF_MATCHES] = []
            return self.async_update_reload_and_abort(
                entry, data=self._data, options=options
            )
        return await self.async_step_follow()

    async def async_step_follow(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose what to follow."""
        errors = {}
        if user_input is not None:
            chosen = _clean(user_input)
            if any(chosen.values()):
                return self.async_create_entry(
                    title="Cricket", data=self._data, options=chosen
                )
            errors["base"] = "nothing_selected"
        return self.async_show_form(
            step_id="follow",
            data_schema=_schema(self._matches, user_input or {}),
            errors=errors,
        )


class CricketOptionsFlow(OptionsFlowWithReload):
    """Change what to follow."""

    def __init__(self) -> None:
        """Initialise the flow."""
        self._matches: list[Match] | None = None

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options screen."""
        errors = {}
        if user_input is not None:
            chosen = _clean(user_input)
            if any(chosen.values()):
                return self.async_create_entry(data=chosen)
            errors["base"] = "nothing_selected"
        if self._matches is None:
            try:
                self._matches = await _async_known_matches(self.hass, self.config_entry)
            except ProviderError:
                return self.async_abort(reason="cannot_connect")
        chosen = dict(self.config_entry.options) if user_input is None else user_input
        return self.async_show_form(
            step_id="init", data_schema=_schema(self._matches, chosen), errors=errors
        )
