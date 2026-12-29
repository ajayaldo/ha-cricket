"""CricketData (cricketdata.org, also known as CricAPI)."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from typing import Any

from ...models import Match, MatchDetails
from ..base import CricketProvider, ProviderAuthError, ProviderError
from .details import parse_details
from .matches import parse_matches

BASE_URL = "https://api.cricapi.com/v1"
FREE_DAILY_REQUESTS = 100


class CricketDataProvider(CricketProvider):
    """Reads CricketData with the user's own key.

    Every request counts towards a daily limit, so one request fetches every
    match and the pace depends on how many requests are left today.
    """

    key = "cricketdata"
    name = "CricketData"
    requires_api_key = True

    stumps_interval = timedelta(minutes=30)
    idle_interval = timedelta(minutes=30)
    live_details_age = timedelta(minutes=5)
    idle_details_age = timedelta(hours=1)

    _used = 0
    _limit = FREE_DAILY_REQUESTS

    async def async_get_current(self) -> list[Match]:
        """Return live matches, recent results and fixtures."""
        return parse_matches(await self._async_call("cricScore"))

    async def async_get_details(self, match: Match) -> MatchDetails:
        """Return the scorecard and facts for a match."""
        payload = await self._async_call("match_scorecard", id=match.id)
        try:
            return parse_details(payload)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as err:
            raise ProviderError("The match details have a new format") from err

    def poll_interval(self, matches: list[Match], now: datetime) -> timedelta:
        """Spread the requests left today over the rest of the day."""
        left = _until_reset(now)
        # Keep a tenth back for scorecards.
        requests = self._limit - self._limit // 10 - self._used
        pace = left / requests if requests > 0 else left
        return max(pace, super().poll_interval(matches, now))

    async def _async_call(self, endpoint: str, **params: str) -> Any:
        payload = await self._async_get_json(
            f"{BASE_URL}/{endpoint}", {"apikey": self._api_key or "", **params}
        )
        if not isinstance(payload, dict):
            raise ProviderError("CricketData has an unexpected format")
        info = payload.get("info") or {}
        self._used = _number(info.get("hitsToday"), self._used + 1)
        self._limit = _number(info.get("hitsLimit"), self._limit)
        if payload.get("status") == "success":
            return payload.get("data")
        reason = str(payload.get("reason") or "no reason given")
        lowered = reason.lower()
        if self._api_key:
            # Judge the reason without the key, which may contain any word.
            lowered = reason.replace(self._api_key, "").lower()
            reason = reason.replace(self._api_key, "your key")
        if "limit" in lowered or "exceed" in lowered or "block" in lowered:
            raise ProviderError(
                f"CricketData's daily limit is used up: {reason}",
                retry_after=min(_until_reset(datetime.now(UTC)), timedelta(hours=1)),
            )
        if "key" in lowered:
            raise ProviderAuthError(f"CricketData rejected the API key: {reason}")
        raise ProviderError(f"CricketData refused the request: {reason}")


def _until_reset(now: datetime) -> timedelta:
    """Return the time to midnight UTC, when the daily count is taken to reset."""
    tomorrow = now.astimezone(UTC).date() + timedelta(days=1)
    return datetime.combine(tomorrow, time(0, 1), UTC) - now


def _number(value: Any, default: int) -> int:
    try:
        return int(value)
    except TypeError, ValueError:
        return default
