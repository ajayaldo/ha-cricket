"""Turn CricketData's scorecard into our own format."""

from __future__ import annotations

import re
from typing import Any

from ...models import BatterLine, BowlerLine, Fact, InningsCard, MatchDetails

_INNING = re.compile(r"^(?P<team>.*?),?\s*inning(?:s)?\s*(?P<number>\d+)?$", re.I)


def parse_details(data: dict[str, Any]) -> MatchDetails:
    """Return the scorecard and the facts about a match."""
    cards = data.get("scorecard") or []
    scores = {_key(s.get("inning")): s for s in data.get("score") or []}
    innings = [
        _innings(number, card, scores, number == len(cards))
        for number, card in enumerate(cards, start=1)
    ]
    return {"innings": innings, "facts": _facts(data), "squads": []}


def _innings(
    number: int, card: dict[str, Any], scores: dict[str, Any], last: bool
) -> InningsCard:
    title = card.get("inning") or ""
    team = _INNING.match(title.strip())
    score = scores.get(_key(title)) or {}
    batting = [_batter(line) for line in card.get("batting") or []]
    return {
        "number": number,
        "team": _capitals(team["team"] if team else title),
        "score": _score(score),
        "current": last,
        "run_rate": None,
        "extras": _text((card.get("extras") or {}).get("r")),
        "batting": batting,
        "yet_to_bat": [],
        "bowling": [_bowler(line) for line in card.get("bowling") or []],
        "wickets": [],
    }


def _batter(line: dict[str, Any]) -> BatterLine:
    how = (line.get("dismissal-text") or "").strip()
    out = bool(how) and how.casefold() not in ("not out", "batting")
    return {
        "name": line["batsman"]["name"],
        "captain": False,
        "how_out": how if out else "not out",
        "out": out,
        "on_strike": False,
        "runs": _text(line.get("r")),
        "balls": _text(line.get("b")),
        "fours": _text(line.get("4s")),
        "sixes": _text(line.get("6s")),
        "strike_rate": _text(line.get("sr")),
    }


def _bowler(line: dict[str, Any]) -> BowlerLine:
    return {
        "name": line["bowler"]["name"],
        "overs": _text(line.get("o")),
        "maidens": _text(line.get("m")),
        "runs": _text(line.get("r")),
        "wickets": _text(line.get("w")),
        "economy": _text(line.get("eco")),
    }


def _facts(data: dict[str, Any]) -> list[Fact]:
    facts = []
    if winner := data.get("tossWinner"):
        choice = {"bat": "elected to bat first", "bowl": "elected to field first"}.get(
            str(data.get("tossChoice")).lower()
        )
        winner = _capitals(winner)
        facts.append(("Toss", f"{winner}, {choice}" if choice else winner))
    if venue := data.get("venue"):
        facts.append(("Venue", venue))
    return [{"label": label, "value": value} for label, value in facts]


def _score(score: dict[str, Any]) -> str:
    if score.get("r") is None:
        return ""
    wickets = score.get("w")
    total = f"{score['r']}" if wickets in (10, None) else f"{score['r']}/{wickets}"
    return f"{total} ({score['o']} ov)" if score.get("o") else total


def _key(title: str | None) -> str:
    return " ".join((title or "").casefold().split())


def _capitals(name: str) -> str:
    """Fix names that arrive in lower case."""
    return name.title() if name.islower() else name


def _text(value: Any) -> str | None:
    return None if value is None else str(value)
