"""Fetch matches once and share them between every entity."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .alerts import Alert, AlertTracker
from .const import (
    CONF_ALL_MATCHES,
    CONF_COMPETITIONS,
    CONF_MATCHES,
    CONF_TEAMS,
    DOMAIN,
)
from .models import Follow, Match, MatchDetails
from .providers import create_provider
from .providers.base import CricketProvider, ProviderAuthError, ProviderError

_LOGGER = logging.getLogger(__name__)

type CricketConfigEntry = ConfigEntry[CricketCoordinator]


@dataclass(frozen=True, slots=True)
class CricketData:
    """Every known match, and the ones the user follows."""

    all: list[Match]
    followed: list[Match]
    alerts: list[Alert]


def merge(current: list[Match], fixtures: list[Match], now: datetime) -> list[Match]:
    """Combine live data with cached fixtures, which only count until they start."""
    matches = {m.id: m for m in fixtures if m.start > now}
    matches.update({m.id: m for m in current})
    return sorted(matches.values(), key=lambda m: (m.start, m.name))


async def async_fetch_all(provider: CricketProvider) -> list[Match]:
    """Return current matches and the coming fixtures."""
    now = dt_util.utcnow()
    current = await provider.async_get_current()
    return merge(current, await provider.async_get_fixtures(now), now)


class CricketCoordinator(DataUpdateCoordinator[CricketData]):
    """Poll the feed, quickly only while a followed match is on."""

    config_entry: CricketConfigEntry

    def __init__(self, hass: HomeAssistant, entry: CricketConfigEntry) -> None:
        """Initialise the coordinator."""
        self.provider = create_provider(async_get_clientsession(hass), entry.data)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=self.provider.idle_interval,
        )
        options = entry.options
        self.follow = Follow(
            all_matches=options.get(CONF_ALL_MATCHES, False),
            competitions=tuple(options.get(CONF_COMPETITIONS, ())),
            teams=tuple(options.get(CONF_TEAMS, ())),
            matches=tuple(options.get(CONF_MATCHES, ())),
        )
        self._alerts = AlertTracker()
        self._details: dict[str, tuple[datetime, MatchDetails]] = {}
        self._details_lock = asyncio.Lock()
        self._fixtures: list[Match] = []
        self._fixtures_due: datetime | None = None

    async def async_get_details(self, match: Match) -> MatchDetails:
        """Return a scorecard, shared between everyone looking at it."""
        async with self._details_lock:
            now = dt_util.utcnow()
            self._details = {k: v for k, v in self._details.items() if v[0] > now}
            if match.id not in self._details:
                details = await self.provider.async_get_details(match)
                keep = (
                    self.provider.live_details_age
                    if match.in_progress
                    else self.provider.idle_details_age
                )
                self._details[match.id] = (now + keep, details)
            return self._details[match.id][1]

    async def _async_update_data(self) -> CricketData:
        now = dt_util.utcnow()
        try:
            current = await self.provider.async_get_current()
        except ProviderAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except ProviderError as err:
            wait = err.retry_after.total_seconds() if err.retry_after else None
            raise UpdateFailed(str(err), retry_after=wait) from err

        if self._fixtures_due is None or now >= self._fixtures_due:
            try:
                self._fixtures = await self.provider.async_get_fixtures(now)
                self._fixtures_due = now + self.provider.fixtures_interval
            except ProviderError as err:
                # Live scores still work, so keep the old fixtures and retry.
                _LOGGER.warning("Could not refresh cricket fixtures: %s", err)
                self._fixtures_due = now + self.provider.idle_interval

        matches = merge(current, self._fixtures, now)
        followed = [m for m in matches if self.follow.includes(m)]
        self.update_interval = self.provider.poll_interval(followed, now)
        return CricketData(
            all=matches, followed=followed, alerts=self._alerts.update(followed)
        )
