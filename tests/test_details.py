"""Test match formats and scorecards."""

import pytest

from custom_components.ha_cricket.models import MatchFormat
from custom_components.ha_cricket.providers.espn.matches import parse_matches

from .conftest import event, payload, summary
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
