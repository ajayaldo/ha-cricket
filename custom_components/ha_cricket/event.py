"""Cricket alerts."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .alerts import AlertType
from .coordinator import CricketConfigEntry
from .entity import CricketEntity, subjects

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CricketConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create an alert entity for everything the user follows."""
    coordinator = entry.runtime_data
    async_add_entities(
        AlertEvent(coordinator, subject, "alerts")
        for subject in subjects(coordinator.follow, coordinator.data.all)
    )


class AlertEvent(CricketEntity, EventEntity):
    """Fires when a match starts, a wicket falls or a match ends."""

    _attr_translation_key = "alerts"
    _attr_event_types = [t.value for t in AlertType]

    @callback
    def _handle_coordinator_update(self) -> None:
        # Write first, so that coming back from "unavailable" is a separate
        # change and automations can tell it from a new alert.
        self.async_write_ha_state()
        if not self.coordinator.last_update_success:
            return
        for alert in self.coordinator.data.alerts:
            if self._subject.includes(alert.match):
                self._trigger_event(alert.type.value, alert.as_dict())
                self.async_write_ha_state()
