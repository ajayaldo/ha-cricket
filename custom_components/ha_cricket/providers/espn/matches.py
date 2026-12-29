"""Turn ESPN's match list into our own models."""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any

from ...models import Innings, Match, MatchFormat, MatchStatus, Side
from ..base import ProviderError

_LOGGER = logging.getLogger(__name__)

_INNINGS = re.compile(r"(\d+)(?:/(\d+))?(d)?")
_OVERS = re.compile(r"\((\d+(?:\.\d)?)(?:/(\d+))? ov")
_TARGET = re.compile(r"target (\d+)")
_LENGTH = re.compile(r"\((\d+)-(day|over|ball) match\)")
_FORMATS = {
    "Test": MatchFormat.TEST,
    "ODI": MatchFormat.FIFTY_OVER,
    "T20": MatchFormat.T20,
}


def parse_matches(payload: Any) -> list[Match]:
    """Convert a feed response, skipping matches that make no sense."""
    try:
        leagues = [lg for sport in payload["sports"] for lg in sport.get("leagues", [])]
    except (AttributeError, KeyError, TypeError) as err:
        raise ProviderError("The cricket feed has an unexpected format") from err
    matches = {}
    for league in leagues:
        for event in league.get("events", []):
            try:
                match = _parse_match(league, event)
            except (AttributeError, KeyError, TypeError, ValueError) as err:
                _LOGGER.debug("Skipping match %s: %r", event.get("id"), err)
                continue
            matches[match.id] = match
    return list(matches.values())


def _parse_match(league: dict[str, Any], event: dict[str, Any]) -> Match:
    status = event.get("fullStatus") or {}
    batting = str(status.get("battingTeamId") or "")
    start = datetime.fromisoformat(event["date"])
    if start.tzinfo is None:
        raise ValueError("start time has no time zone")
    match_format, days, hours = _parse_length(event)
    return Match(
        id=str(event["id"]),
        name=event["name"],
        competition=league["name"],
        start=start,
        status=_parse_status(event["status"], event.get("summary")),
        sides=tuple(
            _parse_side(c, batting)
            for c in sorted(event["competitors"], key=lambda c: c.get("order", 0))
        ),
        summary=status.get("longSummary") or status.get("summary"),
        title=event.get("title") or None,
        match_type=(event.get("class") or {}).get("generalClassCard"),
        venue=event.get("location") or None,
        url=event.get("link"),
        competition_id=str(league.get("id") or ""),
        international=_is_international(event),
        format=match_format,
        days=days,
        hours=hours,
    )


def _is_international(event: dict[str, Any]) -> bool:
    # The team flag alone misses many women's internationals.
    class_id = str((event.get("class") or {}).get("internationalClassId") or "0")
    return class_id != "0" or all(c.get("isNational") for c in event["competitors"])


def _parse_length(event: dict[str, Any]) -> tuple[MatchFormat, int, float]:
    """Return the format, the scheduled days and the estimated hours each day."""
    for note in event.get("notes") or []:
        if note.get("type") != "matchdays":
            continue
        if found := _LENGTH.search(note.get("text") or ""):
            number = int(found[1])
            if found[2] == "day":
                return MatchFormat.TEST, max(number, 1), 8
            overs = number if found[2] == "over" else number / 6
            if overs <= 12:
                match_format = MatchFormat.T10
            elif overs <= 25:
                match_format = MatchFormat.T20
            else:
                match_format = MatchFormat.FIFTY_OVER
            # Two innings at 4.5 minutes an over, plus the interval.
            return match_format, 1, round(overs * 0.15 + 0.5, 1)
    match_format = _FORMATS.get(event.get("eventType"), MatchFormat.OTHER)
    return match_format, 1, 3.5 if match_format is MatchFormat.T20 else 8


def _parse_status(state: str, detail: str | None) -> MatchStatus:
    if state == "pre":
        return MatchStatus.SCHEDULED
    if state == "post":
        return MatchStatus.FINISHED
    if state != "in":
        raise ValueError(f"unknown state {state}")
    if detail == "Stumps":
        return MatchStatus.STUMPS
    return MatchStatus.LIVE if detail == "Live" else MatchStatus.BREAK


def _parse_side(competitor: dict[str, Any], batting: str) -> Side:
    score = competitor.get("score") or ""
    return Side(
        id=str(competitor["id"]),
        name=competitor["displayName"],
        abbreviation=competitor.get("abbreviation") or competitor["displayName"],
        score=score,
        innings=parse_score(score),
        batting=str(competitor["id"]) == batting,
        winner=bool(competitor.get("winner")),
        logo=competitor.get("logo") or None,
    )


def parse_score(score: str) -> tuple[Innings, ...]:
    """Parse text such as '228 & 233/4 (78 ov, target 300)'."""
    totals, _, _ = score.partition("(")
    found = [m for part in totals.split("&") if (m := _INNINGS.match(part.strip()))]
    overs = _OVERS.search(score)
    target = _TARGET.search(score)
    innings = []
    for index, total in enumerate(found):
        last = index == len(found) - 1
        innings.append(
            Innings(
                runs=int(total[1]),
                # The feed leaves wickets out when a side is all out.
                wickets=int(total[2]) if total[2] else 10,
                declared=bool(total[3]),
                overs=overs[1] if last and overs else None,
                max_overs=int(overs[2]) if last and overs and overs[2] else None,
                target=int(target[1]) if last and target else None,
            )
        )
    return tuple(innings)
