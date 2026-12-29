"""Data sources.

To add one, subclass CricketProvider and list it in PROVIDERS. Nothing outside
this package may depend on where the data comes from.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from aiohttp import ClientSession

from ..const import CONF_API_KEY, CONF_SOURCE
from .base import CricketProvider
from .cricketdata import CricketDataProvider
from .espn import EspnProvider

PROVIDERS: dict[str, type[CricketProvider]] = {
    provider.key: provider for provider in (EspnProvider, CricketDataProvider)
}
DEFAULT_PROVIDER = EspnProvider.key


def create_provider(session: ClientSession, data: Mapping[str, Any]) -> CricketProvider:
    """Create the data source chosen at setup."""
    # Installations from before there was a choice have no source stored.
    source = data.get(CONF_SOURCE, DEFAULT_PROVIDER)
    return PROVIDERS[source](session, data.get(CONF_API_KEY))
