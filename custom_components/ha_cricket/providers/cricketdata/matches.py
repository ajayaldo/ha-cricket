"""Turn CricketData's match list into our own models."""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from typing import Any

from ...models import Innings, Match, MatchFormat, MatchStatus, Side
from ..base import ProviderError

_LOGGER = logging.getLogger(__name__)

_TEAM = re.compile(r"^(?P<name>.*?)\s*(?:\[(?P<short>[^\]]*)\])?$")
_INNINGS = re.compile(r"(\d+)(?:/(\d+))?\s*(d)?(?:\s*\((\d+(?:\.\d)?)(?:\s*ov)?\))?")

# Format, days and estimated hours of play a day, by match type.
_FORMATS = {
    "test": (MatchFormat.TEST, 5, 8),
    "odi": (MatchFormat.FIFTY_OVER, 1, 8),
    "t20": (MatchFormat.T20, 1, 3.5),
    "t10": (MatchFormat.T10, 1, 2),
}
_BREAKS = ("break", "lunch", "tea", "drinks", "rain", "delay", "bad light", "dinner")

# This source doesn't mark internationals, so recognise the teams.
_NATIONS = frozenset(
    """
    afghanistan|argentina|australia|austria|bahrain|bangladesh|belgium|bermuda|botswana
    |bhutan|brazil|cambodia|cameroon|canada|cayman islands|china|cyprus|czech republic
    |denmark|england|estonia|fiji|finland|france|germany|ghana|gibraltar|greece|guernsey
    |hong kong|hungary|india|indonesia|ireland|isle of man|italy|japan|jersey|kenya
    |kuwait|lesotho|luxembourg|malawi|malaysia|maldives|mali|malta|mexico|mongolia
    |mozambique|myanmar|namibia|nepal|netherlands|new zealand|nigeria|norway|oman
    |pakistan|panama|papua new guinea|philippines|portugal|qatar|romania|rwanda|samoa
    |saudi arabia|scotland|serbia|sierra leone|singapore|south africa|south korea|spain
    |sri lanka|swaziland|eswatini|sweden|switzerland|tanzania|thailand|turkey|uganda
    |united arab emirates|united states of america|usa|vanuatu|west indies|zambia
    |zimbabwe
    """.replace("\n", "")
    .replace("  ", "")
    .split("|")
)


def parse_matches(data: Any) -> list[Match]:
    """Convert the match list, skipping matches that make no sense."""
    if not isinstance(data, list):
        raise ProviderError("CricketData has an unexpected format")
    matches = {}
    for item in data:
        try:
            match = _parse_match(item)
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            _LOGGER.debug("Skipping a match: %r", err)
            continue
        matches[match.id] = match
    if data and not matches:
        raise ProviderError("CricketData has an unexpected format")
    return list(matches.values())


def _parse_match(item: dict[str, Any]) -> Match:
    status = _parse_status(item["ms"], item.get("status") or "")
    summary = item.get("status") or None
    sides = tuple(_parse_side(item, key) for key in ("t1", "t2"))
    batting = _batting(sides, summary or "")
    sides = tuple(
        Side(
            id=s.id,
            name=s.name,
            abbreviation=s.abbreviation,
            score=s.score,
            innings=s.innings,
            batting=status is not MatchStatus.FINISHED and s.id == batting,
            winner=status is MatchStatus.FINISHED
            and (summary or "").casefold().startswith(f"{s.name.casefold()} won"),
            logo=s.logo,
        )
        for s in sides
    )
    match_format, days, hours = _FORMATS.get(
        str(item.get("matchType") or "").lower(), (MatchFormat.OTHER, 1, 8)
    )
    international = all(_is_nation(s.name) for s in sides)
    if match_format is MatchFormat.TEST and not international:
        days = 4
    return Match(
        id=str(item["id"]),
        name=f"{sides[0].name} v {sides[1].name}",
        competition=item.get("series") or "Other matches",
        start=_parse_time(item["dateTimeGMT"]),
        status=status,
        sides=sides,
        summary=summary,
        match_type=(item.get("matchType") or "").upper() or None,
        international=international,
        format=match_format,
        days=days,
        hours=hours,
    )


def _parse_time(value: str) -> datetime:
    start = datetime.fromisoformat(value)
    return start if start.tzinfo else start.replace(tzinfo=UTC)


def _parse_status(state: str, text: str) -> MatchStatus:
    if state == "fixture":
        return MatchStatus.SCHEDULED
    if state == "result":
        return MatchStatus.FINISHED
    if state != "live":
        raise ValueError(f"unknown state {state}")
    text = text.casefold()
    if "stumps" in text:
        return MatchStatus.STUMPS
    if any(re.search(rf"\b{word}\b", text) for word in _BREAKS):
        return MatchStatus.BREAK
    return MatchStatus.LIVE


def _parse_side(item: dict[str, Any], key: str) -> Side:
    team = _TEAM.match(item[key].strip())
    if not team or not team["name"]:
        raise ValueError("a team has no name")
    innings = parse_score(item.get(f"{key}s") or "")
    logo = item.get(f"{key}img") or None
    return Side(
        id=team["name"].casefold(),
        name=team["name"],
        abbreviation=team["short"] or team["name"],
        score=_format_score(innings) or item.get(f"{key}s") or "",
        innings=innings,
        logo=logo if logo and logo.startswith("https://") else None,
    )


def parse_score(score: str) -> tuple[Innings, ...]:
    """Parse text such as '228/10 & 233/4 (78)'."""
    return tuple(
        Innings(
            runs=int(found[1]),
            wickets=int(found[2]) if found[2] else 10,
            declared=bool(found[3]),
            overs=found[4],
        )
        for part in re.split(r"[&,]", score)
        if (found := _INNINGS.match(part.strip()))
    )


def _format_score(innings: tuple[Innings, ...]) -> str:
    """Write a score the way the rest of the integration shows it."""
    if not innings:
        return ""
    totals = " & ".join(
        f"{i.runs}" + (f"/{i.wickets}" if i.wickets < 10 else "") + "d" * i.declared
        for i in innings
    )
    overs = innings[-1].overs
    return f"{totals} ({overs} ov)" if overs else totals


def _batting(sides: tuple[Side, ...], summary: str) -> str | None:
    """Work out who is batting, which this source doesn't say."""
    started = [s for s in sides if s.innings]
    if len(started) == 1:
        return started[0].id
    text = summary.casefold()
    for side in started:
        if re.match(rf"{re.escape(side.name.casefold())} (need|require)", text):
            return side.id
    return None


def _is_nation(name: str) -> bool:
    name = name.casefold()
    return name.removesuffix(" women") in _NATIONS
