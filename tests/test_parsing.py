"""Test reading the feed and choosing matches."""

from datetime import timedelta

import pytest

from custom_components.ha_cricket.coordinator import merge
from custom_components.ha_cricket.models import Follow, Innings, most_relevant
from custom_components.ha_cricket.providers.base import ProviderError
from custom_components.ha_cricket.providers.espn import EspnProvider
from custom_components.ha_cricket.providers.espn.matches import (
    parse_matches,
    parse_score,
)

from .conftest import CURRENT, FIXTURES, NOW, event, payload


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        ("", ()),
        ("Yet to bat", ()),
        ("426", (Innings(426, 10),)),
        ("609/5d", (Innings(609, 5, declared=True),)),
        ("173/8 (57 ov)", (Innings(173, 8, overs="57"),)),
        (
            "142 (18.2/20 ov, target 205)",
            (Innings(142, 10, overs="18.2", max_overs=20, target=205),),
        ),
        ("228 & 233/4 (78 ov)", (Innings(228, 10), Innings(233, 4, overs="78"))),
        ("142 & 369/7d", (Innings(142, 10), Innings(369, 7, declared=True))),
    ],
)
def test_parse_score(score, expected):
    assert parse_score(score) == expected


def test_run_rate_counts_balls_not_decimals():
    assert Innings(77, 5, overs="7.5").run_rate == 9.83
    assert Innings(0, 0, overs="0").run_rate is None


def test_bad_match_is_skipped_but_bad_feed_is_an_error():
    good = event("1", "A", "B")
    assert [m.id for m in parse_matches(payload(X=[{"id": "0"}, good]))] == ["1"]
    with pytest.raises(ProviderError):
        parse_matches({"code": 404})


def test_follow():
    matches = parse_matches(CURRENT)

    def ids(**kwargs):
        return {m.id for m in matches if Follow(**kwargs).includes(m)}

    assert ids() == set()
    assert ids(all_matches=True) == {"100", "101", "102"}
    assert ids(competitions=("other cup",)) == {"102"}
    assert ids(teams=("india",)) == {"100"}
    assert ids(teams=("Ind",)) == set()
    assert ids(matches=("101",), teams=("Titans",)) == {"101", "102"}


def test_cached_fixture_never_replaces_current_data():
    stale = parse_matches(payload(X=[event("1", "A", "B", hours=1)]))
    live = parse_matches(payload(X=[event("1", "A", "B", hours=1, status="in")]))
    assert merge(live, stale, NOW)[0].in_progress
    assert merge([], stale, NOW + timedelta(hours=2)) == []


def test_most_relevant():
    def pick(*events):
        return most_relevant(parse_matches(payload(X=list(events))), NOW)

    live = event("live", "A", "B", hours=-2, status="in")
    stumps = event("stumps", "A", "C", hours=-50, status="in", summary="Stumps")
    done = event("done", "A", "D", hours=-10, status="post")
    soon = event("soon", "A", "E", hours=3)
    later = event("later", "A", "F", hours=60)
    assert pick(stumps, live, done, soon).id == "live"
    assert pick(stumps, done, soon).id == "stumps"
    assert pick(done, soon, later).id == "soon"
    assert pick(done, later).id == "done"
    assert pick(later).id == "later"
    assert pick() is None


def test_poll_interval():
    def interval(*events):
        return EspnProvider(None).poll_interval(
            parse_matches(payload(X=list(events))), NOW
        )

    assert interval() == EspnProvider.idle_interval
    assert interval(event("1", "A", "B", status="in")) == EspnProvider.live_interval
    drinks = event("1", "A", "B", status="in", summary="Innings break")
    assert interval(drinks) == EspnProvider.live_interval
    stumps = event("1", "A", "B", status="in", summary="Stumps")
    assert interval(stumps) == EspnProvider.stumps_interval
    assert interval(event("1", "A", "B", hours=0.1)) == timedelta(minutes=6)
    assert interval(event("1", "A", "B", hours=-1)) == EspnProvider.live_interval
    assert len(parse_matches(FIXTURES)) == 2


def test_current_innings_when_the_feed_does_not_say_who_is_batting():
    def current(*scores):
        match = event("1", "A", "B", status="in", scores=scores)
        return parse_matches(payload(X=[match]))[0].current_innings

    assert current("426", "173/8 (57 ov)").runs == 173
    assert current("204/4 (20/20 ov)", "10/0 (1/20 ov)") is None
    assert current("", "") is None


def test_run_rate_is_unknown_without_overs():
    assert Innings(426, 10).run_rate is None


@pytest.mark.parametrize(
    "change",
    [
        {"status": "abandoned"},  # A state we don't know
        {"date": "2026-12-29T14:00:00"},  # No time zone
    ],
)
def test_match_that_makes_no_sense_is_skipped(change):
    good = event("1", "A", "B")
    bad = event("2", "C", "D") | change
    assert [m.id for m in parse_matches(payload(X=[bad, good]))] == ["1"]
