"""Test alerts, the calendar, the blueprint and the dashboard card."""

import shutil
from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL, DATA_PANELS
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)

from custom_components.ha_cricket.alerts import AlertTracker
from custom_components.ha_cricket.calendar import match_events
from custom_components.ha_cricket.const import DOMAIN
from custom_components.ha_cricket.providers.espn.matches import parse_matches

from .conftest import NOW, URL, event, payload, serve


def _match(status="in", scores=("", ""), **kwargs):
    raw = event("1", "A", "B", status=status, scores=scores, **kwargs)
    return parse_matches(payload(X=[raw]))


def _alerts(*updates):
    tracker = AlertTracker()
    return [[(a.type.value, a.message) for a in tracker.update(u)] for u in updates]


def test_alerts_through_a_match():
    assert _alerts(
        _match("pre"),
        _match(scores=("0/0 (0.1/20 ov)", "")),
        _match(scores=("9/1 (2.3/20 ov)", "")),
        _match(scores=("9/1 (2.4/20 ov)", "")),
        _match(scores=("30/3 (5/20 ov)", "")),
        _match(scores=("80", "4/1 (1/20 ov, target 81)")),
        _match("post", scores=("80", "81/1 (9/20 ov, target 81)")),
        _match("post", scores=("80", "81/1 (9/20 ov, target 81)")),
        [],
    ) == [
        [],
        [("match_start", "Match started: A v B")],
        [("wicket", "Wicket! A 9/1 (2.3 ov)")],
        [],
        [("wicket", "2 wickets! A 30/3 (5 ov)")],
        [
            ("wicket", "7 wickets! A 80 all out"),
            ("wicket", "Wicket! B 4/1 (1 ov)"),
        ],
        [("result", "A v B: Some summary")],
        [],
        [],
    ]


def test_no_alerts_for_old_news():
    assert _alerts(_match(scores=("50/4 (9/20 ov)", ""))) == [[]]
    assert _alerts(_match("post", scores=("50", "51/2"))) == [[]]


def test_corrected_score_and_feed_gap_do_not_repeat_alerts():
    five = _match(scores=("50/5 (9/20 ov)", ""))
    four = _match(scores=("50/4 (9/20 ov)", ""))
    assert _alerts(five, four, five, [], five) == [[], [], [], [], []]


def test_second_innings_wickets_count_from_zero():
    first = _match(scores=("228", "374"))
    second = _match(scores=("228 & 5/1 (3 ov)", "374"))
    assert _alerts(first, second)[1] == [("wicket", "Wicket! A 5/1 (3 ov)")]


def test_match_length():
    [t20] = match_events(_match("pre")[0], NOW)
    assert t20.end - t20.start == timedelta(hours=3.5)
    test = match_events(_match("pre", length="5-day")[0], NOW)
    assert [e.summary for e in test] == [f"A v B (day {n})" for n in range(1, 6)]
    # A five-day match won on the third day has no fourth day.
    early = _match("post", length="5-day", hours=-52)[0]
    assert len(match_events(early, NOW)) == 3


async def _setup(hass, **options):
    entry = MockConfigEntry(domain=DOMAIN, title="Cricket", options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_calendar(hass, feed):
    await _setup(hass, teams=["India"], competitions=["Test League"])
    assert hass.states.get("calendar.india_fixtures").state == "on"
    answer = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": ["calendar.india_fixtures", "calendar.test_league_fixtures"],
            "start_date_time": NOW + timedelta(hours=12),
            "end_date_time": NOW + timedelta(days=7),
        },
        blocking=True,
        return_response=True,
    )
    assert {k: [e["summary"] for e in v["events"]] for k, v in answer.items()} == {
        "calendar.india_fixtures": ["England v India"],
        "calendar.test_league_fixtures": ["Ireland v Australia", "England v India"],
    }


@pytest.fixture
def blueprint(hass):
    """Install the blueprint the way a user would."""
    source = Path(__file__).parents[1] / "blueprints/automation/ha_cricket"
    target = Path(hass.config.path("blueprints/automation/ha_cricket"))
    shutil.copytree(source, target, dirs_exist_ok=True)
    yield "ha_cricket/cricket_alerts.yaml"
    shutil.rmtree(target)


async def test_blueprint_sends_each_alert_once(hass, feed, freezer, blueprint):
    def india(score):
        match = event("100", "India", "Australia", status="in", scores=(score, ""))
        return payload(Test_League=[match])

    await _setup(hass, teams=["India"])
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "use_blueprint": {
                    "path": blueprint,
                    "input": {
                        "alerts": ["event.india_alerts"],
                        "alert_types": ["wicket"],
                        "actions": [
                            {
                                "event": "told",
                                "event_data": {"text": "{{ match }}: {{ message }}"},
                            }
                        ],
                    },
                }
            }
        },
    )
    await hass.async_block_till_done()
    told = async_capture_events(hass, "told")

    async def tick():
        freezer.tick(130)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()

    serve(feed, india("80/6 (8/20 ov)"))
    await tick()
    feed.clear_requests()
    feed.get(URL, status=503)
    await tick()
    assert hass.states.get("event.india_alerts").state == "unavailable"
    # A wicket that fell during the outage is announced; the old one is not.
    serve(feed, india("85/7 (9/20 ov)"))
    await tick()
    serve(feed, india("85/7 (9.1/20 ov)"))
    await tick()
    assert [e.data["text"] for e in told] == [
        "India v Australia: Wicket! India 80/6 (8 ov)",
        "India v Australia: Wicket! India 85/7 (9 ov)",
    ]


async def test_card_is_served(hass, feed, hass_client_no_auth):
    entry = await _setup(hass, all_matches=True)
    client = await hass_client_no_auth()
    response = await client.get("/ha_cricket/ha-cricket-card.js")
    assert response.status == 200
    assert "ha-cricket-card" in await response.text()
    urls = hass.data[DATA_EXTRA_MODULE_URL].urls
    assert any(url.startswith("/ha_cricket/ha-cricket-card.js?v=") for url in urls)
    assert "ha-cricket" in hass.data[DATA_PANELS]
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert "ha-cricket" in hass.data[DATA_PANELS]
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert "ha-cricket" not in hass.data[DATA_PANELS]


async def test_internationals_are_listed_first(hass, feed):
    club = event("1", "Club A", "Club B", hours=-3, status="in")
    test = event("2", "India", "Australia", hours=-2, status="in")
    test["class"]["internationalClassId"] = "1"
    serve(feed, payload(X=[club, test]))
    await _setup(hass, all_matches=True)
    live = hass.states.get("sensor.cricket_live_matches").attributes["matches"]
    assert [m["match"] for m in live] == ["India v Australia", "Club A v Club B"]


async def test_alerts_reach_only_the_entities_they_are_about(hass, feed, freezer):
    def scores(india, titans):
        return payload(
            Test_League=[
                event("100", "India", "Australia", status="in", scores=(india, ""))
            ],
            Other_Cup=[
                event("102", "Boland", "Titans", status="in", scores=("", titans))
            ],
        )

    serve(feed, scores("77/5 (7.5/20 ov)", "20/6 (5 ov)"))
    await _setup(hass, teams=["India"], competitions=["Other Cup"], matches=["100"])
    alerts = {
        name: f"event.{name}_alerts"
        for name in ("cricket", "india", "other_cup", "india_v_australia")
    }
    assert {hass.states.get(e).state for e in alerts.values()} == {"unknown"}

    serve(feed, scores("80/6 (8/20 ov)", "20/6 (5 ov)"))
    freezer.tick(130)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(alerts["other_cup"]).state == "unknown"
    for name in ("cricket", "india", "india_v_australia"):
        attributes = hass.states.get(alerts[name]).attributes
        assert attributes["event_type"] == "wicket"
        assert attributes["match_id"] == "100"
        assert attributes["batting_team"] == "India"
        assert (attributes["runs"], attributes["wickets"]) == (80, 6)
        assert attributes["wickets_fallen"] == 1
