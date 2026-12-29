"""Turn ESPN's very large match summary into a compact scorecard."""

from __future__ import annotations

from html import unescape
from typing import Any

from ...models import BatterLine, BowlerLine, Fact, InningsCard, MatchDetails, Squad

# Notes worth showing, in display order.
_NOTES = {
    "toss": "Toss",
    "seriesnote": "Series",
    "points": "Points",
    "hoursofplay": "Hours of play",
    "matchnumber": "Match number",
}


def parse_details(payload: dict[str, Any]) -> MatchDetails:
    """Return the scorecard and the facts about a match."""
    competition = payload["header"]["competitions"][0]
    rosters = {r["team"]["id"]: r.get("roster") or [] for r in payload["rosters"]}
    sides = competition["competitors"]
    innings = [
        _innings(line, side, _other(sides, side), rosters)
        for side in sides
        for line in side.get("linescores") or []
        if line.get("isBatting") and (line.get("score") or line.get("isCurrent"))
    ]
    return {
        "innings": sorted(innings, key=lambda i: i["number"]),
        "facts": _facts(payload, competition),
        "squads": [] if innings else _squads(payload),
    }


def _other(sides: list[dict[str, Any]], side: dict[str, Any]) -> dict[str, Any] | None:
    return next((s for s in sides if s["id"] != side["id"]), None)


def _innings(
    line: dict[str, Any],
    side: dict[str, Any],
    other: dict[str, Any] | None,
    rosters: dict[str, list[dict[str, Any]]],
) -> InningsCard:
    number = line["period"]
    batting, waiting = [], []
    for player in rosters.get(side["id"], []):
        stats, extra = _player_stats(player, number)
        if stats.get("batted") == "1":
            batting.append(
                (
                    _int(stats.get("battingPosition")),
                    _batter(player, stats, extra, line),
                )
            )
        elif player.get("starter"):
            waiting.append(_name(player))
    bowling = []
    for player in rosters.get(other["id"], []) if other else []:
        stats, _ = _player_stats(player, number)
        if stats.get("inningsBowled") == "1":
            bowling.append((_int(stats.get("bowlingPosition")), _bowler(player, stats)))
    totals = _stats(line.get("statistics"))
    return {
        "number": number,
        "team": side["team"]["displayName"],
        "score": line.get("score") or f"{line.get('runs', 0)}/{line.get('wickets', 0)}",
        "current": bool(line.get("isCurrent")),
        "run_rate": totals.get("runRate"),
        "extras": totals.get("extras"),
        "batting": [b for _, b in sorted(batting, key=lambda item: item[0])],
        "yet_to_bat": waiting,
        "bowling": [b for _, b in sorted(bowling, key=lambda item: item[0])],
        "wickets": [
            {
                "wicket": fall.get("wicketNumber"),
                "runs": fall.get("runs"),
                "overs": fall.get("wicketOver"),
                "name": (fall.get("athlete") or {}).get("displayName"),
            }
            for fall in line.get("fow") or []
            if fall.get("fowType") == "out"
        ],
    }


def _batter(
    player: dict[str, Any],
    stats: dict[str, str],
    extra: dict[str, Any],
    line: dict[str, Any],
) -> BatterLine:
    out = stats.get("outs") == "1" or stats.get("dismissal") == "1"
    how = ((extra.get("batting") or {}).get("outDetails") or {}).get("shortText")
    return {
        "name": _name(player),
        "captain": bool(player.get("captain")),
        "how_out": unescape(how or "out").strip() if out else "not out",
        "out": out,
        "on_strike": bool(line.get("isCurrent"))
        and player.get("activeName") == "striker",
        "runs": stats.get("runs"),
        "balls": stats.get("ballsFaced"),
        "fours": stats.get("fours"),
        "sixes": stats.get("sixes"),
        "strike_rate": stats.get("strikeRate"),
    }


def _bowler(player: dict[str, Any], stats: dict[str, str]) -> BowlerLine:
    return {
        "name": _name(player),
        "overs": stats.get("overs"),
        "maidens": stats.get("maidens"),
        "runs": stats.get("conceded"),
        "wickets": stats.get("wickets"),
        "economy": stats.get("economyRate"),
    }


def _player_stats(
    player: dict[str, Any], number: int
) -> tuple[dict[str, str], dict[str, Any]]:
    """Return a player's figures for one innings, and the text around them."""
    for period in player.get("linescores") or []:
        if period.get("period") == number:
            for line in period.get("linescores") or []:
                statistics = line.get("statistics") or {}
                if stats := _stats(statistics):
                    return stats, statistics
    return {}, {}


def _stats(statistics: dict[str, Any] | None) -> dict[str, str]:
    return {
        stat["name"]: stat.get("displayValue")
        for category in (statistics or {}).get("categories") or []
        for stat in category.get("stats") or []
    }


def _facts(payload: dict[str, Any], competition: dict[str, Any]) -> list[Fact]:
    notes: dict[str, str] = {}
    for note in payload.get("notes") or []:
        if note.get("text"):
            text = " ".join(note["text"].split()).replace(" ,", ",")
            notes.setdefault(note.get("type"), text)
    facts = [(label, notes[key]) for key, label in _NOTES.items() if key in notes]
    for award in (competition.get("status") or {}).get("featuredAthletes") or []:
        if name := (award.get("athlete") or {}).get("displayName"):
            facts.insert(0, (award.get("displayName", "Award").capitalize(), name))
    info = payload.get("gameInfo") or {}
    if venue := (info.get("venue") or {}).get("fullName"):
        facts.append(("Venue", venue))
    umpires = [
        o["displayName"]
        for o in info.get("officials") or []
        if (o.get("position") or {}).get("name") == "umpire" and o.get("displayName")
    ]
    if umpires:
        facts.append(("Umpires", ", ".join(umpires)))
    return [{"label": label, "value": value} for label, value in facts]


def _squads(payload: dict[str, Any]) -> list[Squad]:
    squads = []
    for squad in payload.get("squads") or []:
        names = [
            name
            for player in squad.get("athletes") or squad.get("roster") or []
            if (name := (player.get("athlete") or player).get("displayName"))
        ]
        if names:
            squads.append({"team": squad["team"]["displayName"], "players": names})
    return squads


def _name(player: dict[str, Any]) -> str:
    return player["athlete"]["displayName"]


def _int(value: str | None) -> int:
    return int(value) if value and value.isdigit() else 99
