"""What every data source must provide."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Any, ClassVar

from aiohttp import ClientError, ClientResponseError, ClientSession, ClientTimeout

from ..models import Match, MatchDetails, MatchStatus, next_match

TIMEOUT = ClientTimeout(total=20)


class ProviderError(Exception):
    """The source could not be read."""

    def __init__(self, message: str, retry_after: timedelta | None = None) -> None:
        """Initialise the error, optionally saying when to try again."""
        super().__init__(message)
        self.retry_after = retry_after


class ProviderAuthError(ProviderError):
    """The source rejected the API key."""


class CricketProvider(ABC):
    """Reads one source and turns its responses into our own models."""

    key: ClassVar[str]
    name: ClassVar[str]
    requires_api_key: ClassVar[bool] = False

    # How often to read the source. Override to suit its limits.
    live_interval: ClassVar[timedelta] = timedelta(seconds=60)
    stumps_interval: ClassVar[timedelta] = timedelta(minutes=10)
    idle_interval: ClassVar[timedelta] = timedelta(minutes=15)
    fixtures_interval: ClassVar[timedelta] = timedelta(hours=6)

    # How long an opened scorecard is reused.
    live_details_age: ClassVar[timedelta] = timedelta(seconds=45)
    idle_details_age: ClassVar[timedelta] = timedelta(minutes=10)

    def __init__(self, session: ClientSession, api_key: str | None = None) -> None:
        """Initialise the source."""
        self._session = session
        self._api_key = api_key

    @abstractmethod
    async def async_get_current(self) -> list[Match]:
        """Return live matches, recent results and any fixtures that come along."""

    async def async_get_fixtures(self, now: datetime) -> list[Match]:
        """Return coming matches, if they need separate requests."""
        return []

    @abstractmethod
    async def async_get_details(self, match: Match) -> MatchDetails:
        """Return the scorecard and facts for one match."""

    def poll_interval(self, matches: list[Match], now: datetime) -> timedelta:
        """Return how long to wait before reading the followed matches again."""
        statuses = {m.status for m in matches}
        if statuses & {MatchStatus.LIVE, MatchStatus.BREAK}:
            return self.live_interval
        interval = (
            self.stumps_interval
            if MatchStatus.STUMPS in statuses
            else self.idle_interval
        )
        if upcoming := next_match(matches):
            # A late start stays "scheduled" after its start time, so keep checking.
            interval = min(interval, max(self.live_interval, upcoming.start - now))
        return interval

    async def _async_get_json(self, url: str, params: dict[str, str]) -> Any:
        """Read JSON. Errors never include the address, which may hold a key."""
        try:
            async with self._session.get(
                url, params=params, timeout=TIMEOUT
            ) as response:
                if response.status in (401, 403) and self.requires_api_key:
                    raise ProviderAuthError(f"{self.name} rejected the API key")
                response.raise_for_status()
                return await response.json()
        except ClientResponseError as err:
            raise ProviderError(f"{self.name} answered with {err.status}") from None
        except (ClientError, TimeoutError, ValueError) as err:
            raise ProviderError(
                f"Could not read {self.name}: {type(err).__name__}"
            ) from None
