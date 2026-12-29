"""ESPN's public but unofficial cricket feed."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta

from ...const import FIXTURE_DAYS
from ...models import Match, MatchDetails
from ..base import CricketProvider, ProviderError
from .details import parse_details
from .matches import parse_matches

MATCHES_URL = "https://site.api.espn.com/apis/personalized/v2/scoreboard/header"
DETAILS_URL = (
    "https://site.api.espn.com/apis/site/v2/sports/cricket/{league_id}/summary"
)
MAX_PARALLEL_REQUESTS = 4


class EspnProvider(CricketProvider):
    """Reads ESPN. It needs no key, and lists one day of fixtures per request."""

    key = "espn"
    name = "ESPN"

    async def async_get_current(self) -> list[Match]:
        """Return the matches ESPN lists now."""
        return await self._async_get_matches()

    async def async_get_fixtures(self, now: datetime) -> list[Match]:
        """Return the matches for the coming days, without duplicates."""
        limit = asyncio.Semaphore(MAX_PARALLEL_REQUESTS)

        async def fetch(day: date) -> list[Match]:
            async with limit:
                return await self._async_get_matches(day)

        days = [(now + timedelta(days=n)).date() for n in range(FIXTURE_DAYS + 1)]
        results = await asyncio.gather(*(fetch(day) for day in days))
        return list({m.id: m for matches in results for m in matches}.values())

    async def async_get_details(self, match: Match) -> MatchDetails:
        """Return the scorecard and facts for a match."""
        if not match.competition_id.isdigit():
            raise ProviderError("This match has no details")
        payload = await self._async_get_json(
            DETAILS_URL.format(league_id=match.competition_id), {"event": match.id}
        )
        try:
            return parse_details(payload)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as err:
            raise ProviderError("The match details have a new format") from err

    async def _async_get_matches(self, day: date | None = None) -> list[Match]:
        params = {"sport": "cricket", "region": "gb", "lang": "en"}
        if day:
            params["dates"] = day.strftime("%Y%m%d")
        return parse_matches(await self._async_get_json(MATCHES_URL, params))
