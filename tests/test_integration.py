"""Test the integration inside Home Assistant."""

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.ha_cricket.const import DOMAIN
from custom_components.ha_cricket.providers.espn import EspnProvider


async def _setup(hass, **options):
    entry = MockConfigEntry(domain=DOMAIN, title="Cricket", options=options)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_setup_screen(hass, feed):
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert flow["step_id"] == "user"
    flow = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"source": "espn"}
    )
    assert flow["step_id"] == "follow"

    nothing = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"all_matches": False}
    )
    assert nothing["errors"] == {"base": "nothing_selected"}

    done = await hass.config_entries.flow.async_configure(
        flow["flow_id"],
        {
            "all_matches": False,
            "competitions": ["Other Cup"],
            "teams": ["India", " india ", "Typed Team"],
            "matches": ["201"],
        },
    )
    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert done["options"] == {
        "all_matches": False,
        "competitions": ["Other Cup"],
        "teams": ["India", "Typed Team"],
        "matches": ["201"],
    }
    await hass.async_block_till_done()
    assert hass.states.get("sensor.cricket_live_matches").state == "2"


async def test_setup_screen_without_feed(hass, aioclient_mock):
    aioclient_mock.get(
        "https://site.api.espn.com/apis/personalized/v2/scoreboard/header", status=500
    )
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    flow = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"source": "espn"}
    )
    assert flow["type"] is FlowResultType.FORM
    assert flow["errors"] == {"base": "cannot_connect"}


async def test_all_matches(hass, feed):
    await _setup(hass, all_matches=True)
    live = hass.states.get("sensor.cricket_live_matches")
    assert live.state == "2"
    assert {m["match_id"] for m in live.attributes["matches"]} == {"100", "102"}
    assert hass.states.get("sensor.cricket_upcoming_matches").state == "2"
    assert hass.states.get("sensor.cricket_recent_results").state == "1"
    following = hass.states.get("sensor.cricket_next_match")
    assert following.state == "2026-12-30T14:00:00+00:00"
    assert following.attributes["match"] == "Ireland v Australia"


async def test_team_sensors(hass, feed):
    await _setup(hass, teams=["India", "England"])
    states = {
        key: hass.states.get(f"sensor.india_{key}").state
        for key in ("score", "status", "runs", "wickets", "overs", "run_rate")
    }
    assert states == {
        "score": "India 77/5 (7.5/20 ov)",
        "status": "live",
        "runs": "77",
        "wickets": "5",
        "overs": "7.5",
        "run_rate": "9.83",
    }
    score = hass.states.get("sensor.india_score")
    assert score.attributes["competition"] == "Test League"
    following = hass.states.get("sensor.india_next_match")
    assert following.state == "2026-12-31T14:00:00+00:00"
    assert hass.states.get("sensor.england_status").state == "finished"
    assert hass.states.get("sensor.england_runs").state == "unknown"
    # Only followed matches are counted.
    assert hass.states.get("sensor.cricket_live_matches").state == "1"


async def test_feed_failure_and_recovery(hass, feed, freezer):
    entry = await _setup(hass, teams=["India"])
    assert entry.runtime_data.update_interval == EspnProvider.live_interval
    saved = list(feed._mocks)
    feed.clear_requests()
    feed.get(
        "https://site.api.espn.com/apis/personalized/v2/scoreboard/header", status=503
    )

    async def tick():
        freezer.tick(EspnProvider.live_interval * 2)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()

    await tick()
    assert hass.states.get("sensor.india_score").state == "unavailable"
    feed.clear_requests()
    feed._mocks.extend(saved)
    await tick()
    assert hass.states.get("sensor.india_score").state.startswith("India 77/5")


async def test_changing_options_removes_old_devices(hass, feed):
    entry = await _setup(hass, teams=["India"], competitions=["Other Cup"])
    registry = dr.async_get(hass)

    def names():
        return {
            d.name for d in dr.async_entries_for_config_entry(registry, entry.entry_id)
        }

    assert names() == {"Cricket", "India", "Other Cup"}
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        flow["flow_id"],
        {"all_matches": True, "competitions": [], "teams": ["England"], "matches": []},
    )
    await hass.async_block_till_done()
    assert names() == {"Cricket", "England"}
    assert hass.states.get("sensor.india_score") is None
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
