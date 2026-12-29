"""Diagnostics to attach to a bug report."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_API_KEY
from .coordinator import CricketConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: CricketConfigEntry
) -> dict[str, Any]:
    """Return the settings and the matches as we understood them."""
    coordinator = entry.runtime_data
    data = coordinator.data
    return {
        "data": async_redact_data(dict(entry.data), {CONF_API_KEY}),
        "options": dict(entry.options),
        "source": coordinator.provider.key,
        "last_update_success": coordinator.last_update_success,
        "update_interval": str(coordinator.update_interval),
        "matches": len(data.all),
        "followed": len(data.followed),
        "sample": [m.as_dict() for m in data.all[:20]],
    }
