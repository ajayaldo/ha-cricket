"""Test helpers. The payloads are invented, in the shape of the real feed."""

from datetime import UTC, datetime, timedelta

import pytest

NOW = datetime(2026, 12, 29, 14, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load the integration."""


def event(
    event_id,
    home,
    away,
    *,
    hours=0,
    status="pre",
    summary=None,
    scores=("", ""),
    batting=0,
    length="20-over",
):
    """Build one match. Team ids are 1 for home and 2 for away."""
    default = {"pre": "Scheduled", "in": "Live", "post": "Result"}[status]
    return {
        "id": event_id,
        "date": (NOW + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "name": f"{home} v {away}",
        "status": status,
        "summary": summary or default,
        "title": "1st Match",
        "location": "Test Ground",
        "link": "https://example.com/match",
        "class": {"generalClassCard": "Twenty20"},
        "notes": [{"type": "matchdays", "text": f"29 December ({length} match)"}],
        "fullStatus": {"longSummary": "Some summary", "battingTeamId": batting},
        "competitors": [
            {
                "id": str(i),
                "order": i,
                "displayName": name,
                "abbreviation": name[:3],
                "score": score,
                "winner": False,
            }
            for i, (name, score) in enumerate(
                zip((home, away), scores, strict=True), start=1
            )
        ],
    }


def payload(**leagues):
    """Build a response from league_name=[events]."""
    return {
        "sports": [
            {
                "leagues": [
                    {"id": str(i), "name": name.replace("_", " "), "events": events}
                    for i, (name, events) in enumerate(leagues.items())
                ]
            }
        ]
    }


CURRENT = payload(
    Test_League=[
        event(
            "100",
            "India",
            "Australia",
            hours=-1,
            status="in",
            scores=("77/5 (7.5/20 ov)", ""),
            batting=1,
        ),
        event(
            "101",
            "England",
            "Ireland",
            hours=-9,
            status="post",
            scores=("204/4", "142 (18.2/20 ov, target 205)"),
        ),
    ],
    Other_Cup=[
        event(
            "102",
            "Boland",
            "Titans",
            hours=-30,
            status="in",
            summary="Stumps",
            scores=("349", "20 & 233/6 (57 ov)"),
            batting=2,
        ),
    ],
)
FIXTURES = payload(
    Test_League=[
        event("200", "England", "India", hours=48),
        event("201", "Ireland", "Australia", hours=24),
    ],
)


URL = "https://site.api.espn.com/apis/personalized/v2/scoreboard/header"


def summary():
    """Build a match summary: A made 10/1, with one batter still in."""

    def player(name, number=1, *, how=None, active=None, **figures):
        stats = [{"name": k, "displayValue": v} for k, v in figures.items()]
        line = {"statistics": {"categories": [{"stats": stats}]}}
        if how:
            line["statistics"]["batting"] = {"outDetails": {"shortText": how}}
        return {
            "athlete": {"displayName": name},
            "starter": True,
            "activeName": active,
            "linescores": [{"period": number, "linescores": [line]}],
        }

    innings = {
        "period": 1,
        "isBatting": True,
        "isCurrent": 1,
        "score": "10/1 (2/20 ov)",
        "statistics": {
            "categories": [{"stats": [{"name": "extras", "displayValue": "1"}]}]
        },
        "fow": [
            {
                "wicketNumber": 1,
                "wicketOver": 1.2,
                "runs": 5,
                "fowType": "out",
                "athlete": {"displayName": "Opener"},
            }
        ],
    }
    batting = [
        player(
            "Second",
            batted="1",
            battingPosition="2",
            outs="0",
            runs="7",
            active="striker",
        ),
        player(
            "Opener",
            batted="1",
            battingPosition="1",
            outs="1",
            runs="2",
            how="c &dagger;Keeper b Quick ",
        ),
        player("Third"),
    ]
    bowling = [
        player("Quick", inningsBowled="1", bowlingPosition="1", wickets="1"),
        player("Keeper", inningsBowled="0"),
    ]
    sides = [("1", "India", batting), ("2", "Australia", bowling)]
    return {
        "header": {
            "competitions": [
                {
                    "competitors": [
                        {
                            "id": i,
                            "team": {"displayName": name},
                            "linescores": [innings] if i == "1" else [],
                        }
                        for i, name, _ in sides
                    ]
                }
            ]
        },
        "rosters": [{"team": {"id": i}, "roster": r} for i, _, r in sides],
        "notes": [{"type": "toss", "text": "India , elected to bat first"}],
        "gameInfo": {"venue": {"fullName": "Test Ground"}},
    }


def serve(mock, current, fixtures=FIXTURES):
    """Serve a feed, replacing any earlier one."""
    mock.clear_requests()
    base = {"sport": "cricket", "region": "gb", "lang": "en"}
    for day in range(-1, 20):
        date = (NOW + timedelta(days=day)).strftime("%Y%m%d")
        mock.get(URL, params=base | {"dates": date}, json=fixtures)
    # The mock ignores extra parameters, so the undated request must come last.
    mock.get(URL, params=base, json=current)


@pytest.fixture
def feed(aioclient_mock, freezer):
    """Serve the invented feed."""
    freezer.move_to(NOW)
    serve(aioclient_mock, CURRENT)
    return aioclient_mock
