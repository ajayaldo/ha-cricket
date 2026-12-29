"""Provider-independent cricket data."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any, TypedDict


class MatchStatus(StrEnum):
    """Where a match is in its life."""

    SCHEDULED = "scheduled"
    LIVE = "live"
    BREAK = "break"
    STUMPS = "stumps"
    FINISHED = "finished"


IN_PROGRESS = (MatchStatus.LIVE, MatchStatus.BREAK, MatchStatus.STUMPS)


class MatchFormat(StrEnum):
    """How long a match lasts."""

    TEST = "test"  # Every multi-day match, including domestic ones
    FIFTY_OVER = "50_over"
    T20 = "t20"
    T10 = "t10"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class Innings:
    """One innings. Overs are only known for a side's latest innings."""

    runs: int
    wickets: int
    declared: bool = False
    overs: str | None = None
    max_overs: int | None = None
    target: int | None = None

    @property
    def run_rate(self) -> float | None:
        """Return runs per over; 7.5 overs means 7 overs and 5 balls."""
        if self.overs is None:
            return None
        whole, _, balls = self.overs.partition(".")
        total_balls = int(whole) * 6 + int(balls or 0)
        return round(self.runs * 6 / total_balls, 2) if total_balls else None


@dataclass(frozen=True, slots=True)
class Side:
    """A team in a match."""

    id: str
    name: str
    abbreviation: str
    score: str
    innings: tuple[Innings, ...] = ()
    batting: bool = False
    winner: bool = False
    logo: str | None = None


@dataclass(frozen=True, slots=True)
class Match:
    """A cricket match."""

    id: str
    name: str
    competition: str
    start: datetime
    status: MatchStatus
    sides: tuple[Side, ...]
    summary: str | None = None
    title: str | None = None
    match_type: str | None = None
    venue: str | None = None
    url: str | None = None
    competition_id: str = ""
    international: bool = False
    format: MatchFormat = MatchFormat.OTHER
    days: int = 1
    hours: float = 8  # Estimated length of each day's play

    @property
    def in_progress(self) -> bool:
        """Return whether the match has started and not finished."""
        return self.status in IN_PROGRESS

    @property
    def score(self) -> str | None:
        """Return both scores on one line, or None before any score."""
        return ", ".join(f"{s.name} {s.score}" for s in self.sides if s.score) or None

    @property
    def current_innings(self) -> Innings | None:
        """Return the innings in progress."""
        if not self.in_progress:
            return None
        for side in self.sides:
            if side.batting:
                return side.innings[-1] if side.innings else None
        # Some matches never say who is batting. Overs are normally only shown
        # for the innings in progress, so use them if they point to one side.
        latest = [s.innings[-1] for s in self.sides if s.innings]
        with_overs = [i for i in latest if i.overs is not None]
        return with_overs[0] if len(with_overs) == 1 else None

    def has_team(self, name: str) -> bool:
        """Return whether a team plays in this match."""
        return any(s.name.casefold() == name.casefold() for s in self.sides)

    def as_dict(self) -> dict[str, Any]:
        """Return the match as state attributes."""
        return {
            "match_id": self.id,
            "match": self.name,
            "title": self.title,
            "competition": self.competition,
            "match_type": self.match_type,
            "format": self.format.value,
            "international": self.international,
            "status": self.status.value,
            "summary": self.summary,
            "start": self.start.isoformat(),
            "venue": self.venue,
            "url": self.url,
            "days": self.days,
            "teams": [
                {
                    "name": s.name,
                    "abbreviation": s.abbreviation,
                    "score": s.score or None,
                    "batting": s.batting,
                    "winner": s.winner,
                    "logo": s.logo,
                }
                for s in self.sides
            ],
        }


class BatterLine(TypedDict):
    """One row of a batting card."""

    name: str
    captain: bool
    how_out: str
    out: bool
    on_strike: bool
    runs: str | None
    balls: str | None
    fours: str | None
    sixes: str | None
    strike_rate: str | None


class BowlerLine(TypedDict):
    """One row of a bowling card."""

    name: str
    overs: str | None
    maidens: str | None
    runs: str | None
    wickets: str | None
    economy: str | None


class FallOfWicket(TypedDict):
    """When a wicket fell."""

    wicket: int | None
    runs: int | None
    overs: float | None
    name: str | None


class InningsCard(TypedDict):
    """The scorecard of one innings."""

    number: int
    team: str
    score: str
    current: bool
    run_rate: str | None
    extras: str | None
    batting: list[BatterLine]
    yet_to_bat: list[str]
    bowling: list[BowlerLine]
    wickets: list[FallOfWicket]


class Fact(TypedDict):
    """Something worth knowing about a match, such as the toss."""

    label: str
    value: str


class Squad(TypedDict):
    """The players a team can choose from."""

    team: str
    players: list[str]


class MatchDetails(TypedDict):
    """Everything shown when a match is opened. Sent to the browser as it is."""

    innings: list[InningsCard]
    facts: list[Fact]
    squads: list[Squad]


@dataclass(frozen=True, slots=True)
class Follow:
    """What the user chose to follow."""

    all_matches: bool = False
    competitions: tuple[str, ...] = ()
    teams: tuple[str, ...] = ()
    matches: tuple[str, ...] = ()
    _competitions: frozenset[str] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        """Prepare for case-insensitive lookups."""
        object.__setattr__(
            self, "_competitions", frozenset(c.casefold() for c in self.competitions)
        )

    def includes(self, match: Match) -> bool:
        """Return whether a match is followed."""
        return (
            self.all_matches
            or match.id in self.matches
            or match.competition.casefold() in self._competitions
            or any(match.has_team(team) for team in self.teams)
        )


def next_match(matches: Iterable[Match]) -> Match | None:
    """Return the next match that has not started."""
    return min(
        (m for m in matches if m.status is MatchStatus.SCHEDULED),
        key=lambda m: m.start,
        default=None,
    )


def most_relevant(matches: Iterable[Match], now: datetime) -> Match | None:
    """Pick the match worth showing.

    Order: in play, at stumps, starting within 12 hours, latest result, next.
    """
    matches = list(matches)
    if playing := [m for m in matches if m.in_progress]:
        return min(playing, key=lambda m: (m.status is MatchStatus.STUMPS, m.start))
    upcoming = next_match(matches)
    if upcoming and upcoming.start - now <= timedelta(hours=12):
        return upcoming
    finished = [m for m in matches if m.status is MatchStatus.FINISHED]
    return max(finished, key=lambda m: m.start, default=upcoming)
