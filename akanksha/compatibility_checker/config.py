
"""
config.py
ARTE VOYAGES - Multi-Country Itinerary Compatibility Checker

Central configuration for project paths, environment variables,
Amadeus API settings and application constants.
"""

import os
from pathlib import Path

from dotenv import load_dotenv


# --------------------------------------------------
# PROJECT PATHS
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parents[1]

DATASETS_DIR = PROJECT_ROOT / "datasets"

AIRPORTS_FILE = DATASETS_DIR / "airports.dat"
ROUTES_FILE = DATASETS_DIR / "routes.dat"

ENV_FILE = BASE_DIR / ".env"

# Load environment variables without overriding system variables.
load_dotenv(dotenv_path=ENV_FILE, override=False)


# --------------------------------------------------
# ENVIRONMENT VARIABLE HELPER
# --------------------------------------------------

def _get_env(name: str, default: str = "") -> str:
    """Read and return an environment variable."""
    value = os.getenv(name, "")
    value = value.strip() if value else ""
    return value if value else default


# --------------------------------------------------
# AMADEUS API CONFIGURATION
# --------------------------------------------------

AMADEUS_CLIENT_ID = _get_env("AMADEUS_CLIENT_ID")
AMADEUS_CLIENT_SECRET = _get_env("AMADEUS_CLIENT_SECRET")

AMADEUS_BASE_URL = _get_env(
    "AMADEUS_BASE_URL",
    "https://test.api.amadeus.com"
).rstrip("/")

AMADEUS_TOKEN_URL = (
    f"{AMADEUS_BASE_URL}/v1/security/oauth2/token"
)

AMADEUS_FLIGHT_OFFERS_URL = (
    f"{AMADEUS_BASE_URL}/v2/shopping/flight-offers"
)

AMADEUS_CURRENCY = _get_env("AMADEUS_CURRENCY", "USD").upper()

AMADEUS_REQUEST_TIMEOUT = 30
AMADEUS_MAX_OFFERS = 10
AMADEUS_TOKEN_EXPIRY_BUFFER = 60


# --------------------------------------------------
# API CREDENTIAL VALIDATION
# --------------------------------------------------

_PLACEHOLDER_PREFIXES = (
    "your_",
    "your-",
    "changeme",
    "xxx"
)


def _is_real_value(value: str) -> bool:
    """Check whether a credential is present and not a placeholder."""
    if not value:
        return False

    return not value.lower().startswith(_PLACEHOLDER_PREFIXES)


def amadeus_credentials_available() -> bool:
    """Check whether both Amadeus credentials are configured."""

    return (
        _is_real_value(AMADEUS_CLIENT_ID)
        and _is_real_value(AMADEUS_CLIENT_SECRET)
    )


def amadeus_environment_label() -> str:
    """Return the configured API environment."""

    return (
        "Test"
        if "test." in AMADEUS_BASE_URL
        else "Production"
    )


# --------------------------------------------------
# DATASET STATUS
# --------------------------------------------------

def dataset_status() -> dict:
    """Check whether the required datasets exist."""

    return {
        "airports": AIRPORTS_FILE.is_file(),
        "routes": ROUTES_FILE.is_file()
    }


# --------------------------------------------------
# APPLICATION SETTINGS
# --------------------------------------------------

APP_NAME = "ARTE VOYAGES"

APP_TAGLINE = (
    "Multi-Country Itinerary Compatibility Checker"
)

APP_ICON = "✈"

CABIN_CLASSES = {
    "Economy": "ECONOMY",
    "Premium Economy": "PREMIUM_ECONOMY",
    "Business": "BUSINESS",
    "First": "FIRST"
}

DEFAULT_CABIN_CLASS = "Business"

MAX_TRAVELLERS = 9

MAX_DESTINATIONS = 10

MIN_DESTINATIONS = 2


# --------------------------------------------------
# DATA SOURCE LABELS
# --------------------------------------------------

SOURCE_HISTORICAL = (
    "Historical route data (not a schedule)"
)

SOURCE_LIVE = (
    "Live Amadeus offer"
)


# --------------------------------------------------
# BRAND COLOURS
# --------------------------------------------------

COLOR_NAVY = "#0B1F3A"

COLOR_NAVY_LIGHT = "#16335C"

COLOR_IVORY = "#FAF6EB"

COLOR_GOLD = "#B8995A"

COLOR_GOLD_LIGHT = "#D4BC85"
