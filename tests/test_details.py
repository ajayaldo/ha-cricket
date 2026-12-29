"""Test match formats and scorecards."""

from datetime import timedelta

import pytest

from custom_components.ha_cricket.models import MatchFormat
from custom_components.ha_cricket.providers.espn.details import parse_details
from custom_components.ha_cricket.providers.espn.matches import parse_matches

from .conftest import event, payload, serve, summary
from .test_extras import _setup

DETAILS = "https://site.api.espn.com/apis/site/v2/sports/cricket/0/summary"


@pytest.mark.parametrize(
    ("length", "expected"),
    [
        ("5-day", MatchFormat.TEST),
        ("4-day", MatchFormat.TEST),
        ("50-over", MatchFormat.FIFTY_OVER),
        ("20-over", MatchFormat.T20),
        ("100-ball", MatchFormat.T20),
        ("10-over", MatchFormat.T10),
    ],
)
def test_format(length, expected):
    [match] = parse_matches(payload(X=[event("1", "A", "B", length=length)]))
    assert match.format is expected


def test_format_without_a_length():
    raw = event("1", "A", "B")
    raw["notes"] = []
    assert parse_matches(payload(X=[raw]))[0].format is MatchFormat.OTHER
    raw["eventType"] = "ODI"
    assert parse_matches(payload(X=[raw]))[0].format is MatchFormat.FIFTY_OVER


def test_format_ignores_other_notes():
    raw = event("1", "A", "B", length="50-over")
    raw["notes"].insert(0, {"type": "toss", "text": "(20-over match)"})
    assert parse_matches(payload(X=[raw]))[0].format is MatchFormat.FIFTY_OVER


def test_international():
    def international(change):
        raw = event("1", "A", "B")
        change(raw)
        return parse_matches(payload(X=[raw]))[0].international

    assert not international(lambda raw: raw["class"].update(internationalClassId="0"))
    # ESPN does not flag every women's side as a national team.
    assert international(lambda raw: raw["class"].update(internationalClassId="10"))


async def _ask(client, match_id):
    await client.send_json_auto_id(
        {"type": "ha_cricket/match_details", "match_id": match_id}
    )
    return await client.receive_json()


async def test_scorecard(hass, feed, hass_ws_client):
    await _setup(hass, all_matches=True)
    feed.get(DETAILS, json=summary())
    client = await hass_ws_client(hass)
    before = feed.call_count
    answer = await _ask(client, "100")
    assert answer["success"], answer
    [innings] = answer["result"]["innings"]
    assert innings["score"] == "10/1 (2/20 ov)"
    assert [(b["name"], b["how_out"], b["on_strike"]) for b in innings["batting"]] == [
        ("Opener", "c †Keeper b Quick", False),
        ("Second", "not out", True),
    ]
    assert innings["yet_to_bat"] == ["Third"]
    assert [b["name"] for b in innings["bowling"]] == ["Quick"]
    assert innings["wickets"][0]["name"] == "Opener"
    assert answer["result"]["facts"][0] == {
        "label": "Toss",
        "value": "India, elected to bat first",
    }
    # Asking again soon after reuses the answer.
    await _ask(client, "100")
    assert feed.call_count == before + 1


async def test_scorecard_errors(hass, feed, hass_ws_client):
    await _setup(hass, all_matches=True)
    client = await hass_ws_client(hass)
    assert (await _ask(client, "nope"))["error"]["code"] == "not_found"
    feed.get(DETAILS, json={"unexpected": True})
    assert (await _ask(client, "100"))["error"]["code"] == "unavailable"


async def test_scorecard_is_refreshed_during_play(hass, feed, freezer, hass_ws_client):
    entry = await _setup(hass, all_matches=True)
    feed.get(DETAILS, json=summary())
    client = await hass_ws_client(hass)
    before = feed.call_count
    await _ask(client, "100")
    await _ask(client, "101")
    assert feed.call_count == before + 2
    freezer.tick(entry.runtime_data.provider.live_details_age + timedelta(seconds=1))
    await _ask(client, "100")
    assert feed.call_count == before + 3
    # A finished match doesn't change, so its scorecard is kept for longer.
    await _ask(client, "101")
    assert feed.call_count == before + 3


async def test_match_without_a_competition_has_no_scorecard(hass, feed, hass_ws_client):
    raw = payload(X=[event("1", "A", "B", status="in")])
    del raw["sports"][0]["leagues"][0]["id"]
    serve(feed, raw)
    await _setup(hass, all_matches=True)
    client = await hass_ws_client(hass)
    before = feed.call_count
    assert (await _ask(client, "1"))["error"]["code"] == "unavailable"
    assert feed.call_count == before


def test_squads_are_shown_only_before_the_first_innings():
    raw = summary()
    raw["squads"] = [
        {
            "team": {"displayName": "India"},
            "athletes": [{"displayName": "One"}, {"athlete": {"displayName": "Two"}}],
        },
        {
            "team": {"displayName": "Australia"},
            "roster": [{"athlete": {"displayName": "Three"}}],
        },
        {"team": {"displayName": "Unnamed"}, "athletes": []},
    ]
    assert parse_details(raw)["squads"] == []
    for side in raw["header"]["competitions"][0]["competitors"]:
        side["linescores"] = []
    details = parse_details(raw)
    assert details["innings"] == []
    assert details["squads"] == [
        {"team": "India", "players": ["One", "Two"]},
        {"team": "Australia", "players": ["Three"]},
    ]


def test_facts():
    raw = summary()
    raw["header"]["competitions"][0]["status"] = {
        "featuredAthletes": [
            {
                "displayName": "PLAYER OF THE MATCH",
                "athlete": {"displayName": "Opener"},
            },
            {"displayName": "Player of the series"},
        ]
    }
    raw["notes"] += [
        {"type": "seriesnote", "text": "India  lead 1-0"},
        {"type": "toss", "text": "A repeated toss"},
        {"type": "points", "text": ""},
        {"type": "unknown", "text": "Not shown"},
    ]
    raw["gameInfo"]["officials"] = [
        {"displayName": "First", "position": {"name": "umpire"}},
        {"displayName": "Second", "position": {"name": "umpire"}},
        {"displayName": "Referee", "position": {"name": "referee"}},
    ]
    assert [(f["label"], f["value"]) for f in parse_details(raw)["facts"]] == [
        ("Player of the match", "Opener"),
        ("Toss", "India, elected to bat first"),
        ("Series", "India lead 1-0"),
        ("Venue", "Test Ground"),
        ("Umpires", "First, Second"),
    ]


def test_innings_are_in_playing_order():
    raw = summary()
    home, away = raw["header"]["competitions"][0]["competitors"]
    first = home["linescores"][0]
    home["linescores"] = [first | {"period": 2, "score": None, "runs": 3}]
    away["linescores"] = [
        first | {"isCurrent": 0, "score": "50"},
        first | {"period": 3, "isBatting": False},
    ]
    innings = parse_details(raw)["innings"]
    assert [(i["number"], i["team"], i["score"], i["current"]) for i in innings] == [
        (1, "Australia", "50", False),
        (2, "India", "3/0", True),
    ]
