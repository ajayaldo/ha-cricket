"""HA Cricket: cricket scores and fixtures for Home Assistant."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url, async_remove_panel
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.panel_custom import async_register_panel
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import DOMAIN
from .coordinator import CricketConfigEntry, CricketCoordinator
from .entity import subjects
from .websocket import async_register

PLATFORMS = [Platform.CALENDAR, Platform.EVENT, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PANEL_PATH = "ha-cricket"
CARD_FILE = "ha-cricket-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILE}"


async def _async_card_url(hass: HomeAssistant) -> str:
    """Return the address of the card and page.

    The version makes browsers fetch the file again after an update.
    """
    integration = await async_get_integration(hass, DOMAIN)
    return f"{CARD_URL}?v={integration.version}"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Make the dashboard card available."""
    path = Path(__file__).parent / "www" / CARD_FILE
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(path), True)]
    )
    add_extra_js_url(hass, await _async_card_url(hass))
    async_register(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: CricketConfigEntry) -> bool:
    """Set up HA Cricket."""
    coordinator = CricketCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    # Drop devices for teams, competitions and matches no longer followed.
    registry = dr.async_get(hass)
    wanted = {(DOMAIN, subject.key) for subject in subjects(coordinator.follow)}
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if not device.identifiers & wanted:
            registry.async_update_device(
                device.id, remove_config_entry_id=entry.entry_id
            )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await async_register_panel(
        hass,
        frontend_url_path=PANEL_PATH,
        webcomponent_name="ha-cricket-panel",
        sidebar_title="Cricket",
        sidebar_icon="mdi:cricket",
        module_url=await _async_card_url(hass),
    )
    entry.async_on_unload(lambda: async_remove_panel(hass, PANEL_PATH))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CricketConfigEntry) -> bool:
    """Unload HA Cricket."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
