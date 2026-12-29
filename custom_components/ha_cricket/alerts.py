"""Work out what happened between two updates."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from .models import Innings, Match, MatchStatus, Side


class AlertType(StrEnum):
    """Something worth telling the user."""

    MATCH_START = "match_start"
    WICKET = "wicket"
    RESULT = "result"


@dataclass(frozen=True, slots=True)
class Alert:
    """One thing that happened in a match."""

    type: AlertType
    match: Match
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        """Return the alert as event attributes."""
        return {
            "message": self.message,
            "match_id": self.match.id,
            "match": self.match.name,
            "competition": self.match.competition,
            "score": self.match.score,
            "summary": self.match.summary,
            "url": self.match.url,
            **self.details,
        }


@dataclass(slots=True)
class _Seen:
    status: MatchStatus
    # Most wickets seen per side and innings. Keeping the highest means a
    # corrected score does not announce the same wicket twice.
    wickets: dict[tuple[str, int], int]


class AlertTracker:
    """Compare each update with the previous ones."""

    def __init__(self) -> None:
        """Initialise the tracker."""
        self._seen: dict[str, _Seen] = {}

    def update(self, matches: Iterable[Match]) -> list[Alert]:
        """Return what is new. A match seen for the first time is never news."""
        alerts: list[Alert] = []
        present = set()
        for match in matches:
            present.add(match.id)
            seen = self._seen.get(match.id)
            if seen is None:
                self._seen[match.id] = seen = _Seen(match.status, {})
                self._wickets(match, seen)
                continue
            if seen.status is MatchStatus.SCHEDULED and match.in_progress:
                alerts.append(
                    Alert(AlertType.MATCH_START, match, f"Match started: {match.name}")
                )
            alerts.extend(self._wickets(match, seen))
            if (
                match.status is MatchStatus.FINISHED
                and seen.status is not MatchStatus.FINISHED
            ):
                message = f"{match.name}: {match.summary or 'match finished'}"
                alerts.append(Alert(AlertType.RESULT, match, message))
            seen.status = match.status
        # Matches can drop out of the feed for a moment, so only forget
        # finished ones.
        self._seen = {
            match_id: seen
            for match_id, seen in self._seen.items()
            if match_id in present or seen.status is not MatchStatus.FINISHED
        }
        return alerts

    @staticmethod
    def _wickets(match: Match, seen: _Seen) -> list[Alert]:
        alerts = []
        for side in match.sides:
            for index, innings in enumerate(side.innings):
                before = seen.wickets.get((side.id, index), 0)
                if innings.wickets > before:
                    seen.wickets[side.id, index] = innings.wickets
                    alerts.append(
                        _wicket(match, side, innings, innings.wickets - before)
                    )
        return alerts


def _wicket(match: Match, side: Side, innings: Innings, fallen: int) -> Alert:
    total = (
        f"{innings.runs} all out"
        if innings.wickets == 10
        else f"{innings.runs}/{innings.wickets}"
    )
    overs = f" ({innings.overs} ov)" if innings.overs else ""
    lead = "Wicket" if fallen == 1 else f"{fallen} wickets"
    return Alert(
        AlertType.WICKET,
        match,
        f"{lead}! {side.name} {total}{overs}",
        {
            "batting_team": side.name,
            "runs": innings.runs,
            "wickets": innings.wickets,
            "overs": innings.overs,
            "wickets_fallen": fallen,
        },
    )
