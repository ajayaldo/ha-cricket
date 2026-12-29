"""Let the dashboard ask for a match's scorecard."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN
from .providers.base import ProviderError


@callback
def async_register(hass: HomeAssistant) -> None:
    """Register the command."""
    websocket_api.async_register_command(hass, match_details)


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/match_details", vol.Required("match_id"): str}
)
@websocket_api.async_response
async def match_details(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send the scorecard for one match."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    match = entries and next(
        (m for m in entries[0].runtime_data.data.all if m.id == msg["match_id"]), None
    )
    if not match:
        connection.send_error(
            msg["id"], websocket_api.ERR_NOT_FOUND, "This match is no longer listed"
        )
        return
    try:
        details = await entries[0].runtime_data.async_get_details(match)
    except ProviderError as err:
        connection.send_error(msg["id"], "unavailable", str(err))
        return
    connection.send_result(msg["id"], details)
