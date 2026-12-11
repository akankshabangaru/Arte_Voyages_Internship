
"""
sabre_flight_api.py
ARTE VOYAGES - Sabre Flight Shop API Client

Uses Sabre OAuth v2 and Flight Shop API v1.
Searches upcoming flight offers, not historical flight movements.
"""

import base64
import logging
import os
import threading
import time

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv


logger = logging.getLogger(__name__)

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

MODULE_DIR = Path(__file__).resolve().parent
BACKEND_DIR = MODULE_DIR.parent
ENV_FILE = BACKEND_DIR / ".env"

load_dotenv(ENV_FILE)

BASE_URL = os.getenv(
    "SABRE_BASE_URL",
    "https://api.cert.platform.sabre.com"
).rstrip("/")

TOKEN_URL = f"{BASE_URL}/v2/auth/token"
FLIGHT_SHOP_URL = f"{BASE_URL}/v1/offers/flightShop"

DEFAULT_TIMEOUT = 45
DEFAULT_MAX_OFFERS = 100
TOKEN_BUFFER_SECONDS = 60


# --------------------------------------------------
# EXCEPTIONS
# --------------------------------------------------

class SabreError(Exception):
    """Base exception for Sabre API errors."""


class SabreConfigurationError(SabreError):
    """Raised when Sabre credentials are missing."""


class SabreAuthenticationError(SabreError):
    """Raised when Sabre authentication fails."""


class SabreAPIError(SabreError):
    """Raised when Sabre returns an API error."""


class SabreNetworkError(SabreError):
    """Raised when a network request fails."""


# --------------------------------------------------
# CLIENT
# --------------------------------------------------

class SabreClient:
    """Authenticated Sabre Flight Shop API client."""

    def __init__(self):

        self.user_id = os.getenv("SABRE_USER_ID", "").strip()
        self.password = os.getenv("SABRE_PASSWORD", "").strip()
        self.pcc = os.getenv("SABRE_PCC", "").strip().upper()

        self.base_url = BASE_URL

        self.session = requests.Session()

        self._access_token = None
        self._token_expires_at = 0
        self._token_lock = threading.Lock()

        self._validate_configuration()

    def _validate_configuration(self):

        missing = []

        if not self.user_id:
            missing.append("SABRE_USER_ID")

        if not self.password:
            missing.append("SABRE_PASSWORD")

        if not self.pcc:
            missing.append("SABRE_PCC")

        if missing:
            raise SabreConfigurationError(
                "Missing Sabre configuration: "
                + ", ".join(missing)
            )

        if not self.user_id.startswith("V1:"):
            raise SabreConfigurationError(
                "SABRE_USER_ID must use the V1:user:group:domain format."
            )

        if not 3 <= len(self.pcc) <= 4:
            raise SabreConfigurationError(
                "SABRE_PCC must contain 3 or 4 characters."
            )

    # --------------------------------------------------
    # OAUTH AUTHENTICATION
    # --------------------------------------------------

    def _build_authorization_header(self) -> str:
        """
        Sabre OAuth v2 double-Base64 credential encoding.

        1. Base64 encode EPR.
        2. Base64 encode password.
        3. Join both encoded values with ':'.
        4. Base64 encode the combined string.
        """

        encoded_user = base64.b64encode(
            self.user_id.encode("utf-8")
        ).decode("ascii")

        encoded_password = base64.b64encode(
            self.password.encode("utf-8")
        ).decode("ascii")

        combined = f"{encoded_user}:{encoded_password}"

        final_encoded = base64.b64encode(
            combined.encode("ascii")
        ).decode("ascii")

        return f"Basic {final_encoded}"

    def get_access_token(self, force_refresh=False) -> str:
        """Generate or reuse a valid Sabre access token."""

        with self._token_lock:

            if (
                not force_refresh
                and self._access_token
                and time.time()
                < self._token_expires_at - TOKEN_BUFFER_SECONDS
            ):
                return self._access_token

            headers = {
                "Authorization": self._build_authorization_header(),
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
            }

            try:
                response = self.session.post(
                    TOKEN_URL,
                    headers=headers,
                    data={"grant_type": "client_credentials"},
                    timeout=DEFAULT_TIMEOUT,
                )

            except requests.Timeout as error:
                raise SabreNetworkError(
                    "Sabre authentication request timed out."
                ) from error

            except requests.RequestException as error:
                raise SabreNetworkError(
                    "Could not connect to Sabre authentication service."
                ) from error

            if not response.ok:
                logger.error(
                    "Sabre authentication failed: HTTP %s",
                    response.status_code
                )

                raise SabreAuthenticationError(
                    f"Sabre authentication failed "
                    f"(HTTP {response.status_code}). "
                    "Check your local credentials and Sabre access."
                )

            try:
                payload = response.json()
            except ValueError as error:
                raise SabreAuthenticationError(
                    "Sabre returned an invalid authentication response."
                ) from error

            token = payload.get("access_token")

            if not token:
                raise SabreAuthenticationError(
                    "Sabre authentication response did not contain a token."
                )

            expires_in = int(payload.get("expires_in", 604800))

            self._access_token = token
            self._token_expires_at = time.time() + expires_in

            logger.info("Sabre access token generated successfully.")

            return token

    # --------------------------------------------------
    # FLIGHT SHOP REQUEST
    # --------------------------------------------------

    def _validate_journeys(self, journeys):

        if not isinstance(journeys, list) or not journeys:
            raise ValueError(
                "At least one journey is required."
            )

        validated = []

        for index, journey in enumerate(journeys):

            origin = str(journey.get("origin", "")).strip().upper()
            destination = str(
                journey.get("destination", "")
            ).strip().upper()

            departure_date = str(
                journey.get("departure_date", "")
            ).strip()

            if (
                len(origin) != 3
                or not origin.isalpha()
                or len(destination) != 3
                or not destination.isalpha()
            ):
                raise ValueError(
                    f"Invalid IATA airport code in journey {index + 1}."
                )

            if origin == destination:
                raise ValueError(
                    f"Origin and destination cannot be identical "
                    f"in journey {index + 1}."
                )

            try:
                parsed_date = datetime.strptime(
                    departure_date, "%Y-%m-%d"
                ).date()
            except ValueError as error:
                raise ValueError(
                    f"Invalid departure date in journey {index + 1}. "
                    "Expected YYYY-MM-DD."
                ) from error

            if parsed_date < datetime.now().date():
                raise ValueError(
                    f"Journey {index + 1} has a departure date in the past."
                )

            validated.append({
                "departureLocation": {
                    "airportCode": origin
                },
                "arrivalLocation": {
                    "airportCode": destination
                },
                "departureDate": departure_date,
            })

        return validated

    def search_flight_shop(
        self,
        journeys,
        adults=1,
        max_offers=DEFAULT_MAX_OFFERS,
    ) -> dict:
        """
        Search upcoming flight offers.

        journeys format:
        [
            {
                "origin": "CDG",
                "destination": "LHR",
                "departure_date": "2026-11-20"
            }
        ]
        """

        if not isinstance(adults, int) or not 1 <= adults <= 9:
            raise ValueError("Adults must be between 1 and 9.")

        if (
            not isinstance(max_offers, int)
            or not 1 <= max_offers <= 1000
        ):
            raise ValueError("Invalid maximum offer count.")

        validated_journeys = self._validate_journeys(journeys)

        payload = {
            "journeys": validated_journeys,

            "travelers": [
                {"passengerTypeCode": "ADT"}
                for _ in range(adults)
            ],

            "processingOptions": {
                "pseudoCityCode": self.pcc,
                "limitNumberOfOffers": max_offers,
            },
        }

        token = self.get_access_token()

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        try:
            response = self.session.post(
                FLIGHT_SHOP_URL,
                headers=headers,
                json=payload,
                timeout=DEFAULT_TIMEOUT,
            )

            # Refresh the token once if Sabre rejects authentication.
            if response.status_code == 401:

                token = self.get_access_token(force_refresh=True)

                headers["Authorization"] = f"Bearer {token}"

                response = self.session.post(
                    FLIGHT_SHOP_URL,
                    headers=headers,
                    json=payload,
                    timeout=DEFAULT_TIMEOUT,
                )

        except requests.Timeout as error:
            raise SabreNetworkError(
                "Flight Shop request timed out."
            ) from error

        except requests.RequestException as error:
            raise SabreNetworkError(
                "Could not connect to Sabre Flight Shop."
            ) from error

        if not response.ok:

            logger.error(
                "Sabre Flight Shop returned HTTP %s",
                response.status_code
            )

            raise SabreAPIError(
                f"Sabre Flight Shop failed "
                f"(HTTP {response.status_code})."
            )

        try:
            result = response.json()
        except ValueError as error:
            raise SabreAPIError(
                "Sabre returned an invalid Flight Shop response."
            ) from error

        if result.get("errors"):
            raise SabreAPIError(
                f"Sabre reported search errors: {result['errors']}"
            )

        return result


# --------------------------------------------------
# RESPONSE PARSING
# --------------------------------------------------

def parse_flight_shop_response(payload: dict) -> dict:
    """
    Resolve Sabre's flights -> journeys -> offers references.

    Never assumes that the three arrays have matching indexes.
    """

    flights = {
        flight.get("id"): flight
        for flight in payload.get("flights", [])
        if flight.get("id")
    }

    journeys = {
        journey.get("id"): journey
        for journey in payload.get("journeys", [])
        if journey.get("id")
    }

    offers_by_journey = {}
    parsed_offers = []

    for offer in payload.get("offers", []):

        offer_journeys = []

        for journey_ref in offer.get("journeyRefs", []):

            journey = journeys.get(journey_ref)

            if not journey:
                continue

            segments = []

            for flight_ref in journey.get("flightRefs", []):

                flight = flights.get(flight_ref)

                if not flight:
                    continue

                segments.append({
                    "flight_id": flight_ref,
                    "origin": flight.get("departureAirportCode"),
                    "destination": flight.get("arrivalAirportCode"),
                    "departure_date": flight.get("departureDate"),
                    "departure_time": flight.get("departureTime"),
                    "arrival_date": flight.get("arrivalDate"),
                    "arrival_time": flight.get("arrivalTime"),
                    "operating_airline": flight.get(
                        "operatingAirlineCode"
                    ),
                    "operating_flight_number": flight.get(
                        "operatingFlightNumber"
                    ),
                    "marketing_airline": flight.get(
                        "marketingAirlineCode"
                    ),
                    "marketing_flight_number": flight.get(
                        "marketingFlightNumber"
                    ),
                    "aircraft": flight.get("aircraftTypeCode"),
                    "duration_minutes": flight.get(
                        "durationInMinutes"
                    ),
                })

            journey_info = {
                "journey_id": journey_ref,
                "requested_journey_index": journey.get(
                    "requestedJourneyIndex"
                ),
                "segments": segments,
                "stops": max(0, len(segments) - 1),
            }

            offer_journeys.append(journey_info)

        total_price = offer.get("totalPrice") or {}
        source = offer.get("source") or {}

        parsed_offer = {
            "offer_id": offer.get("id"),
            "type": offer.get("type"),
            "created_at": offer.get("createdAt"),
            "valid_until": offer.get("validUntil"),
            "total_price": total_price.get("amount"),
            "currency": total_price.get("currencyCode"),
            "provider": source.get("provider"),
            "distribution_model": source.get(
                "distributionModel"
            ),
            "commercial_model": source.get("commercialModel"),
            "payment_time_limit": offer.get("paymentTimeLimit"),
            "journeys": offer_journeys,
            "items": offer.get("items", []),
        }

        parsed_offers.append(parsed_offer)

        for journey_info in offer_journeys:

            index = journey_info.get("requested_journey_index")

            if index is None:
                continue

            offers_by_journey.setdefault(index, []).append(
                parsed_offer
            )

    return {
        "timestamp": payload.get("timestamp"),
        "flight_count": len(flights),
        "journey_count": len(journeys),
        "offer_count": len(parsed_offers),
        "offers": parsed_offers,
        "offers_by_journey": offers_by_journey,
        "warnings": payload.get("warnings", []),
    }


# --------------------------------------------------
# PUBLIC FUNCTIONS
# --------------------------------------------------

_default_client = None


def get_default_client() -> SabreClient:
    """Return a reusable default Sabre client."""

    global _default_client

    if _default_client is None:
        _default_client = SabreClient()

    return _default_client


def reset_default_client():
    """Reset the cached client."""

    global _default_client
    _default_client = None


def credentials_available() -> bool:
    """Check whether all required credentials are configured."""

    required = (
        "SABRE_USER_ID",
        "SABRE_PASSWORD",
        "SABRE_PCC",
    )

    return all(os.getenv(key, "").strip() for key in required)


def search_upcoming_flights(
    journeys,
    adults=1,
    max_offers=DEFAULT_MAX_OFFERS,
) -> dict:
    """Search and parse upcoming flight offers."""

    client = get_default_client()

    raw_response = client.search_flight_shop(
        journeys=journeys,
        adults=adults,
        max_offers=max_offers,
    )

    return parse_flight_shop_response(raw_response)
