"""Constants for HA Cricket."""

DOMAIN = "ha_cricket"

CONF_SOURCE = "source"
CONF_API_KEY = "api_key"

CONF_ALL_MATCHES = "all_matches"
CONF_COMPETITIONS = "competitions"
CONF_TEAMS = "teams"
CONF_MATCHES = "matches"

FIXTURE_DAYS = 14

# Offered at setup even when the team has no match in the next few days.
_NATIONS = (
    "Afghanistan",
    "Australia",
    "Bangladesh",
    "England",
    "India",
    "Ireland",
    "New Zealand",
    "Pakistan",
    "South Africa",
    "Sri Lanka",
    "West Indies",
    "Zimbabwe",
)
DEFAULT_TEAMS = tuple(
    name for nation in _NATIONS for name in (nation, f"{nation} Women")
)
