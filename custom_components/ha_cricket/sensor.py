"""Cricket sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import CricketConfigEntry, CricketCoordinator
from .entity import CricketEntity, Kind, Subject, subjects
from .models import Match, MatchStatus, most_relevant, next_match

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class ListDescription(SensorEntityDescription):
    """A count of matches, with the matches as an attribute."""

    include: Callable[[Match], bool]
    order: Callable[[Match], Any] = lambda m: m.start


@dataclass(frozen=True, kw_only=True)
class MatchDescription(SensorEntityDescription):
    """One value from the most relevant match."""

    value: Callable[[Match], str | int | float | None]
    details: bool = False


LIVE = ListDescription(
    key="live_matches",
    translation_key="live_matches",
    state_class=SensorStateClass.MEASUREMENT,
    include=lambda m: m.in_progress,
    # Internationals first, then matches in play before those at stumps.
    order=lambda m: (not m.international, m.status is MatchStatus.STUMPS, m.start),
)
LISTS = (
    LIVE,
    ListDescription(
        key="upcoming_matches",
        translation_key="upcoming_matches",
        include=lambda m: m.status is MatchStatus.SCHEDULED,
    ),
    ListDescription(
        key="recent_results",
        translation_key="recent_results",
        include=lambda m: m.status is MatchStatus.FINISHED,
        order=lambda m: (not m.international, -m.start.timestamp()),
    ),
)

NEXT_MATCH = SensorEntityDescription(
    key="next_match",
    translation_key="next_match",
    device_class=SensorDeviceClass.TIMESTAMP,
)

MATCH_SENSORS = (
    MatchDescription(
        key="score",
        translation_key="score",
        value=lambda m: m.score,
        details=True,
    ),
    MatchDescription(
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=[s.value for s in MatchStatus],
        value=lambda m: m.status.value,
    ),
    MatchDescription(
        key="runs",
        translation_key="runs",
        value=lambda m: i.runs if (i := m.current_innings) else None,
    ),
    MatchDescription(
        key="wickets",
        translation_key="wickets",
        value=lambda m: i.wickets if (i := m.current_innings) else None,
    ),
    MatchDescription(
        key="overs",
        translation_key="overs",
        value=lambda m: i.overs if (i := m.current_innings) else None,
    ),
    MatchDescription(
        key="run_rate",
        translation_key="run_rate",
        suggested_display_precision=2,
        value=lambda m: i.run_rate if (i := m.current_innings) else None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CricketConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create sensors for everything the user follows."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = []
    for subject in subjects(coordinator.follow, coordinator.data.all):
        if subject.kind is Kind.OVERVIEW:
            entities.extend(MatchListSensor(coordinator, subject, d) for d in LISTS)
        elif subject.kind is Kind.COMPETITION:
            entities.append(MatchListSensor(coordinator, subject, LIVE))
        else:
            entities.extend(MatchSensor(coordinator, subject, d) for d in MATCH_SENSORS)
        if subject.kind is not Kind.MATCH:
            entities.append(NextMatchSensor(coordinator, subject, NEXT_MATCH))
    async_add_entities(entities)


class _CricketSensor(CricketEntity, SensorEntity):
    """A sensor about some of the followed matches."""

    # Match lists change every minute and are too big to keep in history.
    _unrecorded_attributes = frozenset({"matches", "teams"})

    def __init__(
        self,
        coordinator: CricketCoordinator,
        subject: Subject,
        description: SensorEntityDescription,
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator, subject, description.key)
        self.entity_description = description


class MatchListSensor(_CricketSensor):
    """How many matches are live, upcoming or finished."""

    entity_description: ListDescription

    @property
    def _listed(self) -> list[Match]:
        description = self.entity_description
        return sorted(filter(description.include, self._matches), key=description.order)

    @property
    def native_value(self) -> int:
        """Return the number of matches."""
        return len(self._listed)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the matches."""
        return {"matches": [m.as_dict() for m in self._listed]}


class NextMatchSensor(_CricketSensor):
    """When the next match starts."""

    @property
    def native_value(self) -> datetime | None:
        """Return the start time."""
        return match.start if (match := next_match(self._matches)) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the match."""
        return match.as_dict() if (match := next_match(self._matches)) else None


class MatchSensor(_CricketSensor):
    """A value from a team's current match, or from one chosen match."""

    entity_description: MatchDescription

    @property
    def _match(self) -> Match | None:
        return most_relevant(self._matches, dt_util.utcnow())

    @property
    def native_value(self) -> str | int | float | None:
        """Return the value."""
        return self.entity_description.value(match) if (match := self._match) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the whole match on the score sensor only."""
        if self.entity_description.details and (match := self._match):
            return match.as_dict()
        return None
