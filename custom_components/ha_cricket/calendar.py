"""Fixtures calendars."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import CricketConfigEntry
from .entity import CricketEntity, Kind, subjects
from .models import Match, MatchStatus

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CricketConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create a calendar for everything the user follows."""
    coordinator = entry.runtime_data
    async_add_entities(
        FixturesCalendar(coordinator, subject, "fixtures")
        for subject in subjects(coordinator.follow, coordinator.data.all)
        if subject.kind is not Kind.MATCH
    )


def match_events(match: Match, now: datetime) -> list[CalendarEvent]:
    """Return one event for each day of a match. End times are estimates."""
    events = []
    for day in range(match.days):
        start = match.start + timedelta(days=day)
        if match.status is MatchStatus.FINISHED and start > now:
            break  # It ended early.
        summary = match.name if match.days == 1 else f"{match.name} (day {day + 1})"
        about = [match.title, match.competition, match.summary, match.url]
        events.append(
            CalendarEvent(
                start=start,
                end=start + timedelta(hours=match.hours),
                summary=summary,
                description="\n".join(filter(None, about)),
                location=match.venue,
                uid=f"{match.id}-{day + 1}",
            )
        )
    return events


class FixturesCalendar(CricketEntity, CalendarEntity):
    """Followed matches as a calendar."""

    _attr_translation_key = "fixtures"

    def _events(self) -> list[CalendarEvent]:
        now = dt_util.utcnow()
        events = [e for m in self._matches for e in match_events(m, now)]
        return sorted(events, key=lambda e: (e.start, e.summary))

    @property
    def event(self) -> CalendarEvent | None:
        """Return the current or next event."""
        now = dt_util.utcnow()
        return next((e for e in self._events() if e.end > now), None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Return the events in a period."""
        return [e for e in self._events() if e.end > start_date and e.start < end_date]
