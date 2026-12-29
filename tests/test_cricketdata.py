"""Test the CricketData source. The responses are invented, not recorded."""

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from aiohttp import ClientError
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ha_cricket.const import DOMAIN
from custom_components.ha_cricket.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.ha_cricket.models import MatchFormat, MatchStatus
from custom_components.ha_cricket.providers import PROVIDERS
from custom_components.ha_cricket.providers.base import ProviderAuthError, ProviderError
from custom_components.ha_cricket.providers.cricketdata import CricketDataProvider
from custom_components.ha_cricket.providers.cricketdata.details import parse_details
from custom_components.ha_cricket.providers.cricketdata.matches import (
    parse_matches,
    parse_score,
)

from .conftest import NOW

KEY = "secret-key-123"
MATCHES_URL = "https://api.cricapi.com/v1/cricScore"
DETAILS_URL = "https://api.cricapi.com/v1/match_scorecard"


def item(match_id, home, away, *, state="live", status="", kind="t20", scores=("", "")):
    return {
        "id": match_id,
        "dateTimeGMT": "2026-12-29T13:00:00",
        "matchType": kind,
        "status": status,
        "ms": state,
        "t1": home,
        "t2": away,
        "t1s": scores[0],
        "t2s": scores[1],
        "series": "Test Series 2026",
    }


def answer(data, hits=10, limit=100):
    return {
        "status": "success",
        "data": data,
        "info": {"hitsToday": hits, "hitsLimit": limit},
    }


LIVE = item(
    "a-1",
    "India [IND]",
    "Australia [AUS]",
    status="India need 45 runs in 30 balls",
    scores=("120/4 (15)", "164/10 (20)"),
)


def test_match():
    [match] = parse_matches([LIVE])
    assert match.name == "India v Australia"
    assert match.competition == "Test Series 2026"
    assert match.start == datetime(2026, 12, 29, 13, tzinfo=UTC)
    assert match.status is MatchStatus.LIVE
    assert match.international
    assert match.format is MatchFormat.T20
    assert match.score == "India 120/4 (15 ov), Australia 164 (20 ov)"
    # Both sides show overs, so only the text says who is batting.
    assert match.current_innings.runs == 120


@pytest.mark.parametrize(
    ("state", "text", "expected"),
    [
        ("fixture", "Match not started", MatchStatus.SCHEDULED),
        ("live", "Day 2: Stumps - A trail by 20 runs", MatchStatus.STUMPS),
        ("live", "Innings Break", MatchStatus.BREAK),
        ("live", "Steady going", MatchStatus.LIVE),
        ("result", "A won by 5 wkts", MatchStatus.FINISHED),
    ],
)
def test_status(state, text, expected):
    [match] = parse_matches([item("1", "A", "B", state=state, status=text)])
    assert match.status is expected
    assert match.sides[0].winner is ("won" in text)


def test_multiple_innings():
    first, second = parse_score("228/10 & 233/4 (78)")
    assert (first.runs, first.wickets) == (228, 10)
    assert (second.runs, second.wickets, second.overs) == (233, 4, "78")


def test_domestic_and_women():
    club, women = parse_matches(
        [
            item("1", "Surrey", "Kent", kind="test"),
            item("2", "India Women [INDW]", "Hong Kong Women [HKW]"),
        ]
    )
    assert not club.international
    assert club.days == 4
    assert women.international


def test_changed_format_is_an_error():
    with pytest.raises(ProviderError):
        parse_matches([{"new": "format"}])
    with pytest.raises(ProviderError):
        parse_matches(None)


@pytest.mark.parametrize("change", [{"ms": "postponed"}, {"t1": " [IND]"}])
def test_match_that_makes_no_sense_is_skipped(change):
    good = item("1", "A", "B")
    bad = item("2", "C", "D") | change
    assert [m.id for m in parse_matches([bad, good])] == ["1"]


def test_who_is_batting():
    def batting(text, scores, state="live"):
        [match] = parse_matches(
            [item("1", "A", "B", state=state, status=text, scores=scores)]
        )
        return [s.name for s in match.sides if s.batting]

    assert batting("", ("", "10/1 (2)")) == ["B"]
    assert batting("B require 20 runs", ("80/10 (20)", "61/1 (9)")) == ["B"]
    assert batting("Steady going", ("80/10 (20)", "61/1 (9)")) == []
    assert batting("", ("10/1 (2)", ""), state="result") == []


def test_logo_must_use_https():
    raw = item("1", "A", "B")
    raw |= {"t1img": "https://example.com/a.png", "t2img": "http://example.com/b.png"}
    [match] = parse_matches([raw])
    assert [s.logo for s in match.sides] == ["https://example.com/a.png", None]


def test_scorecard_without_scores():
    line = {"batsman": {"name": "Opener"}, "dismissal-text": "batting"}
    details = parse_details(
        {
            "tossWinner": "Kent",
            "venue": "Test Ground",
            "score": [
                {"inning": "Kent Inning 1"},
                {"inning": "surrey  inning 1", "r": 50, "w": 2},
            ],
            "scorecard": [
                {"inning": "Kent Inning 1", "batting": [line]},
                {"inning": "Surrey Inning 1"},
            ],
        }
    )
    assert details["facts"] == [
        {"label": "Toss", "value": "Kent"},
        {"label": "Venue", "value": "Test Ground"},
    ]
    kent, surrey = details["innings"]
    assert (kent["team"], kent["score"], kent["current"]) == ("Kent", "", False)
    assert (surrey["team"], surrey["score"], surrey["current"]) == (
        "Surrey",
        "50/2",
        True,
    )
    [batter] = kent["batting"]
    assert (batter["how_out"], batter["out"], batter["runs"]) == (
        "not out",
        False,
        None,
    )


def test_pace_follows_the_daily_limit():
    provider = CricketDataProvider(None, KEY)
    matches = parse_matches([LIVE])
    # 10 hours left. 90 requests may be used, so one every 6 minutes 40 or so.
    pace = provider.poll_interval(matches, NOW)
    assert timedelta(minutes=6) < pace < timedelta(minutes=7)
    provider._used = 90
    assert provider.poll_interval(matches, NOW) > timedelta(hours=9)
    provider._used, provider._limit = 10, 100_000
    assert provider.poll_interval(matches, NOW) == timedelta(seconds=60)


@pytest.fixture
def paid(aioclient_mock, freezer):
    freezer.move_to(NOW)
    aioclient_mock.get(MATCHES_URL, json=answer([LIVE]))
    return aioclient_mock


async def _fetch(hass, mock, **reply):
    mock.get(MATCHES_URL, **reply)
    provider = CricketDataProvider(async_get_clientsession(hass), KEY)
    await provider.async_get_current()
    return provider


async def test_requests_are_counted(hass, aioclient_mock):
    provider = await _fetch(hass, aioclient_mock, json=answer([LIVE], 42, 500))
    assert (provider._used, provider._limit) == (42, 500)
    # Without a count from the source, keep our own.
    aioclient_mock.clear_requests()
    aioclient_mock.get(MATCHES_URL, json={"status": "success", "data": [LIVE]})
    await provider.async_get_current()
    assert (provider._used, provider._limit) == (43, 500)


@pytest.mark.parametrize(
    ("now", "wait"),
    [
        (NOW, timedelta(hours=1)),
        # The count resets at midnight UTC, so there's no need to wait an hour.
        (NOW.replace(hour=23, minute=41), timedelta(minutes=20)),
    ],
)
async def test_used_up_limit_says_when_to_retry(
    hass, aioclient_mock, freezer, now, wait
):
    freezer.move_to(now)
    reply = {"status": "failure", "reason": "hits today exceeded hits limit"}
    with pytest.raises(ProviderError) as caught:
        await _fetch(hass, aioclient_mock, json=reply)
    assert not isinstance(caught.value, ProviderAuthError)
    assert caught.value.retry_after == wait


@pytest.mark.parametrize(
    "reply",
    [
        {"json": []},
        {"json": {"status": "failure", "reason": f"Down for {KEY}"}},
        {"text": "not JSON"},
        {"exc": TimeoutError(f"{MATCHES_URL}?apikey={KEY}")},
        {"exc": ClientError(f"{MATCHES_URL}?apikey={KEY}")},
    ],
)
async def test_errors_never_show_the_key(hass, aioclient_mock, reply):
    with pytest.raises(ProviderError) as caught:
        await _fetch(hass, aioclient_mock, **reply)
    assert not isinstance(caught.value, ProviderAuthError)
    assert KEY not in str(caught.value)


async def test_scorecard_with_a_new_format(hass, aioclient_mock):
    [match] = parse_matches([LIVE])
    provider = CricketDataProvider(async_get_clientsession(hass), KEY)
    aioclient_mock.get(DETAILS_URL, json=answer({"scorecard": [{"batting": [{}]}]}))
    with pytest.raises(ProviderError, match="new format"):
        await provider.async_get_details(match)


async def _start(hass):
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    return await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"source": "cricketdata"}
    )


async def test_setup(hass, paid, hass_ws_client, caplog):
    flow = await _start(hass)
    assert flow["step_id"] == "api_key"
    flow = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"api_key": f" {KEY} "}
    )
    assert flow["step_id"] == "follow"
    done = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"all_matches": True, "teams": ["India"]}
    )
    assert done["data"] == {"source": "cricketdata", "api_key": KEY}
    await hass.async_block_till_done()
    score = hass.states.get("sensor.india_score")
    assert score.state == "India 120/4 (15 ov), Australia 164 (20 ov)"
    assert score.attributes["attribution"] == "Data from CricketData"

    paid.get(
        DETAILS_URL,
        json=answer(
            {
                "tossWinner": "india",
                "tossChoice": "bowl",
                "score": [{"r": 164, "w": 10, "o": 20, "inning": "Australia Inning 1"}],
                "scorecard": [
                    {
                        "inning": "Australia Inning 1",
                        "batting": [
                            {
                                "batsman": {"name": "Opener"},
                                "dismissal-text": "b Quick",
                                "r": 10,
                                "b": 8,
                                "4s": 1,
                                "6s": 0,
                                "sr": 125,
                            }
                        ],
                        "bowling": [{"bowler": {"name": "Quick"}, "o": 4, "w": 1}],
                        "extras": {"r": 5},
                    }
                ],
            }
        ),
    )
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {"type": "ha_cricket/match_details", "match_id": "a-1"}
    )
    details = (await client.receive_json())["result"]
    [innings] = details["innings"]
    assert (innings["team"], innings["score"]) == ("Australia", "164 (20 ov)")
    assert innings["batting"][0]["how_out"] == "b Quick"
    assert details["facts"] == [
        {"label": "Toss", "value": "India, elected to field first"}
    ]
    diagnostics = await async_get_config_entry_diagnostics(hass, done["result"])
    assert KEY not in str(diagnostics)
    assert KEY not in caplog.text


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        ({"json": {"status": "failure", "reason": "Invalid API Key"}}, "invalid_auth"),
        ({"status": 401}, "invalid_auth"),
        ({"status": 500}, "cannot_connect"),
        (
            {"json": {"status": "failure", "reason": "hits today exceeded hits limit"}},
            "cannot_connect",
        ),
    ],
)
async def test_setup_errors(hass, aioclient_mock, caplog, reply, error):
    caplog.set_level(logging.DEBUG, "custom_components.ha_cricket")
    aioclient_mock.get(MATCHES_URL, **reply)
    flow = await _start(hass)
    flow = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"api_key": KEY}
    )
    assert flow["errors"] == {"base": error}
    ours = [r.getMessage() for r in caplog.records if "ha_cricket" in r.name]
    assert not any(KEY in message for message in ours)


async def test_rejected_key_asks_for_a_new_one(hass, aioclient_mock):
    aioclient_mock.get(MATCHES_URL, status=401)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"source": "cricketdata", "api_key": "old"},
        options={"all_matches": True},
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    [flow] = hass.config_entries.flow.async_progress()
    assert flow["step_id"] == "api_key"
    aioclient_mock.clear_requests()
    aioclient_mock.get(MATCHES_URL, json=answer([LIVE]))
    done = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"api_key": KEY}
    )
    assert done["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert entry.data["api_key"] == KEY
    assert entry.state is ConfigEntryState.LOADED


async def test_switch_an_old_installation_from_espn(hass, feed):
    # Version 0.3.0 stored no source.
    entry = MockConfigEntry(
        domain=DOMAIN, data={}, options={"teams": ["India"], "matches": ["100"]}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.runtime_data.provider.key == "espn"
    feed.get(MATCHES_URL, json=answer([LIVE]))

    flow = await entry.start_reconfigure_flow(hass)
    flow = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"source": "cricketdata"}
    )
    done = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"api_key": KEY}
    )
    assert done["type"] is FlowResultType.ABORT
    assert done["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.options == {"teams": ["India"], "matches": []}
    assert entry.runtime_data.provider.key == "cricketdata"
    assert hass.states.get("sensor.india_runs").state == "120"


def test_every_source_is_described():
    path = Path(__file__).parents[1] / f"custom_components/{DOMAIN}/translations"
    text = json.loads((path / "en.json").read_text(encoding="utf-8"))
    assert set(text["selector"]["source"]["options"]) == set(PROVIDERS)
    for key, provider in PROVIDERS.items():
        assert provider.key == key
        assert provider.name
