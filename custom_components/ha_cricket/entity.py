"""Shared entity code."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum, auto
from functools import partial

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .const import DOMAIN
from .coordinator import CricketCoordinator
from .models import Follow, Match


class Kind(Enum):
    """What a device stands for."""

    OVERVIEW = auto()
    COMPETITION = auto()
    TEAM = auto()
    MATCH = auto()


@dataclass(frozen=True, slots=True)
class Subject:
    """Something the user follows, which becomes a device."""

    kind: Kind
    key: str
    name: str
    includes: Callable[[Match], bool]


def subjects(follow: Follow, matches: Iterable[Match] = ()) -> list[Subject]:
    """Return every device that should exist."""
    names = {m.id: m.name for m in matches}
    return [
        Subject(Kind.OVERVIEW, "overview", "Cricket", lambda match: True),
        *(
            Subject(
                Kind.COMPETITION,
                f"competition_{slugify(name)}",
                name,
                partial(_in_competition, name.casefold()),
            )
            for name in follow.competitions
        ),
        *(
            Subject(Kind.TEAM, f"team_{slugify(name)}", name, partial(_has_team, name))
            for name in follow.teams
        ),
        *(
            Subject(
                Kind.MATCH,
                f"match_{match_id}",
                names.get(match_id, f"Match {match_id}"),
                partial(_is_match, match_id),
            )
            for match_id in follow.matches
        ),
    ]


def _in_competition(name: str, match: Match) -> bool:
    return match.competition.casefold() == name


def _has_team(name: str, match: Match) -> bool:
    return match.has_team(name)


def _is_match(match_id: str, match: Match) -> bool:
    return match.id == match_id


class CricketEntity(CoordinatorEntity[CricketCoordinator]):
    """An entity that belongs to one followed thing."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: CricketCoordinator, subject: Subject, key: str
    ) -> None:
        """Initialise the entity."""
        super().__init__(coordinator)
        self._subject = subject
        self._attr_attribution = f"Data from {coordinator.provider.name}"
        self._attr_unique_id = f"{subject.key}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, subject.key)},
            name=subject.name,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def _matches(self) -> list[Match]:
        """Return the followed matches this entity is about."""
        return [m for m in self.coordinator.data.followed if self._subject.includes(m)]
