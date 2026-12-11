"""
flight_api.py
ARTE VOYAGES - Multi-Country Itinerary Compatibility Checker

Amadeus Flight Offers Search client using OAuth2 client-credentials.

IMPORTANT:
- Amadeus test-environment results may be limited.
- An offer does not guarantee final booking, price, or seat availability.
- Historical OpenFlights routes are not live flight availability.
- Departure and arrival timestamps are airport-local as returned by Amadeus.
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple, Union

import requests

try:
    import config as _config
except ImportError:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import config as _config


logger = logging.getLogger(__name__)
logger.addHandler(logging.NullHandler())

DEFAULT_BASE_URL = "https://test.api.amadeus.com"
TOKEN_PATH = "/v1/security/oauth2/token"
FLIGHT_OFFERS_PATH = "/v2/shopping/flight-offers"
DEFAULT_TIMEOUT_SECONDS = 30
DEFAULT_TOKEN_BUFFER_SECONDS = 60
DEFAULT_MAX_OFFERS = 10
API_MAX_OFFERS = 250
MAX_TRAVELLERS = 9
VALID_TRAVEL_CLASSES = ("ECONOMY", "PREMIUM_ECONOMY", "BUSINESS", "FIRST")

LIVE_DISCLAIMER = (
    "Offers are returned by the Amadeus Flight Offers Search API. Test "
    "environment results may be limited and may not reflect real schedules "
    "or fares. An offer does not guarantee final booking, price, or seat "
    "availability. Historical OpenFlights routes are not flight availability."
)
EMPTY_RESULT_MESSAGE = (
    "Amadeus returned no flight offers. This may reflect limited test data "
    "or no offers for these dates; it does not prove that no flights exist."
)

_IATA_RE = re.compile(r"^[A-Z]{3}$")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?)?$"
)


class AmadeusError(Exception):
    """Base exception for this module."""


class AmadeusAuthError(AmadeusError):
    """Authentication or authorisation failed."""


class AmadeusCredentialsError(AmadeusAuthError):
    """Credentials are missing or are still placeholders."""


class AmadeusValidationError(AmadeusError):
    """Invalid local search input or API-rejected search parameters."""

    def __init__(self, message: str, problems: Optional[List[str]] = None):
        super().__init__(message)
        self.problems = problems or []


class AmadeusNetworkError(AmadeusError):
    """A network or transport failure occurred."""


class AmadeusTimeoutError(AmadeusError):
    """The request timed out."""


class AmadeusAPIError(AmadeusError):
    """Amadeus returned an unexpected or unsuccessful response."""

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        api_code: Optional[str] = None,
        errors: Optional[List[str]] = None,
        retry_after: Optional[int] = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.api_code = api_code
        self.errors = errors or []
        self.retry_after = retry_after


@dataclass(frozen=True)
class SearchRequest:
    origin: str
    destination: str
    departure_date: date
    return_date: Optional[date]
    adults: int
    children: int
    infants: int
    travel_class: str
    currency: Optional[str]
    non_stop: bool
    max_results: int

    def to_api_params(self) -> Dict[str, Union[str, int]]:
        params: Dict[str, Union[str, int]] = {
            "originLocationCode": self.origin,
            "destinationLocationCode": self.destination,
            "departureDate": self.departure_date.isoformat(),
            "adults": self.adults,
            "travelClass": self.travel_class,
            "max": self.max_results,
        }
        if self.return_date:
            params["returnDate"] = self.return_date.isoformat()
        if self.children:
            params["children"] = self.children
        if self.infants:
            params["infants"] = self.infants
        if self.currency:
            params["currencyCode"] = self.currency
        if self.non_stop:
            params["nonStop"] = "true"
        return params

    def to_dict(self) -> Dict[str, Any]:
        result = asdict(self)
        result["departure_date"] = self.departure_date.isoformat()
        result["return_date"] = self.return_date.isoformat() if self.return_date else None
        return result


@dataclass(frozen=True)
class FlightSegment:
    carrier_code: Optional[str]
    carrier_name: Optional[str]
    flight_number: Optional[str]
    origin: str
    destination: str
    departure_at: Optional[str]
    arrival_at: Optional[str]
    duration: Optional[str]
    duration_minutes: Optional[int]
    technical_stops: int


@dataclass(frozen=True)
class FlightItinerary:
    direction: str
    origin: str
    destination: str
    departure_at: Optional[str]
    arrival_at: Optional[str]
    duration: Optional[str]
    duration_minutes: Optional[int]
    stops: int
    segments: Tuple[FlightSegment, ...]

    @property
    def airlines(self) -> List[str]:
        return list(dict.fromkeys(
            s.carrier_name or s.carrier_code
            for s in self.segments
            if s.carrier_name or s.carrier_code
        ))

    @property
    def flight_numbers(self) -> List[str]:
        return [s.flight_number for s in self.segments if s.flight_number]

    @property
    def via_airports(self) -> List[str]:
        return [s.destination for s in self.segments[:-1]]


@dataclass(frozen=True)
class FlightOffer:
    offer_id: Optional[str]
    itineraries: Tuple[FlightItinerary, ...]
    price_total: Optional[float]
    price_base: Optional[float]
    currency: Optional[str]
    validating_airline_codes: Tuple[str, ...]
    bookable_seats: Optional[int]
    last_ticketing_date: Optional[str]
    cabins: Tuple[str, ...]
    included_checked_bags: Tuple[str, ...]

    @property
    def outbound(self) -> Optional[FlightItinerary]:
        return self.itineraries[0] if self.itineraries else None

    @property
    def inbound(self) -> Optional[FlightItinerary]:
        return self.itineraries[1] if len(self.itineraries) > 1 else None


@dataclass(frozen=True)
class FlightSearchResult:
    request: SearchRequest
    offers: Tuple[FlightOffer, ...]
    skipped_offers: int
    environment: str
    retrieved_at_utc: str
    message: Optional[str]
    disclaimer: str = LIVE_DISCLAIMER

    @property
    def has_offers(self) -> bool:
        return bool(self.offers)

    @property
    def count(self) -> int:
        return len(self.offers)

    def cheapest(self) -> Optional[FlightOffer]:
        priced = [offer for offer in self.offers if offer.price_total is not None]
        return min(priced, key=lambda offer: offer.price_total) if priced else None


def _config_value(*names: str, default: Any = None) -> Any:
    for name in names:
        value = getattr(_config, name, None)
        if value not in (None, ""):
            return value
    for name in names:
        value = os.getenv(name)
        if value not in (None, ""):
            return value
    return default


def _is_configured(value: Optional[str]) -> bool:
    if not value or not value.strip():
        return False
    return not value.strip().lower().startswith(
        ("your_", "your-", "changeme", "xxx")
    )


def _as_int(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_date(value: Union[date, datetime, str], label: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            pass
    raise AmadeusValidationError(
        f"{label} must be a valid date in YYYY-MM-DD format."
    )


def normalize_travel_class(value: str) -> Optional[str]:
    if not isinstance(value, str):
        return None
    normalized = re.sub(r"[\s-]+", "_", value.strip().upper())
    return normalized if normalized in VALID_TRAVEL_CLASSES else None


def validate_search_request(
    origin: str,
    destination: str,
    departure_date: Union[date, datetime, str],
    adults: int = 1,
    travel_class: str = "ECONOMY",
    return_date: Optional[Union[date, datetime, str]] = None,
    currency: Optional[str] = None,
    children: int = 0,
    infants: int = 0,
    non_stop: bool = False,
    max_results: int = DEFAULT_MAX_OFFERS,
) -> SearchRequest:
    problems: List[str] = []
    origin_code = origin.strip().upper() if isinstance(origin, str) else ""
    destination_code = destination.strip().upper() if isinstance(destination, str) else ""

    if not _IATA_RE.fullmatch(origin_code):
        problems.append("Origin must be a 3-letter IATA code.")
    if not _IATA_RE.fullmatch(destination_code):
        problems.append("Destination must be a 3-letter IATA code.")
    if origin_code and origin_code == destination_code:
        problems.append("Origin and destination must be different.")

    try:
        departure = _parse_date(departure_date, "Departure date")
    except AmadeusValidationError as exc:
        problems.append(str(exc))
        departure = None

    return_on = None
    if return_date not in (None, ""):
        try:
            return_on = _parse_date(return_date, "Return date")
        except AmadeusValidationError as exc:
            problems.append(str(exc))

    if departure and departure < date.today():
        problems.append("Departure date cannot be in the past.")
    if departure and return_on and return_on < departure:
        problems.append("Return date cannot be before departure date.")

    counts: Dict[str, Optional[int]] = {}
    for label, value in (
        ("Adults", adults), ("Children", children), ("Infants", infants)
    ):
        if isinstance(value, bool):
            counts[label] = None
            problems.append(f"{label} must be a whole number.")
        else:
            try:
                counts[label] = int(value)
            except (TypeError, ValueError):
                counts[label] = None
                problems.append(f"{label} must be a whole number.")

    adult_count = counts["Adults"]
    child_count = counts["Children"]
    infant_count = counts["Infants"]

    if adult_count is not None and adult_count < 1:
        problems.append("At least one adult is required.")
    if child_count is not None and child_count < 0:
        problems.append("Children cannot be negative.")
    if infant_count is not None and infant_count < 0:
        problems.append("Infants cannot be negative.")

    # Corrected: infants are included in the total passenger limit.
    if None not in (adult_count, child_count, infant_count):
        if adult_count + child_count + infant_count > MAX_TRAVELLERS:
            problems.append(
                f"Total passengers cannot exceed {MAX_TRAVELLERS}."
            )
        if infant_count > adult_count:
            problems.append("There cannot be more infants than adults.")

    cabin = normalize_travel_class(travel_class)
    if cabin is None:
        problems.append(
            "Travel class must be ECONOMY, PREMIUM_ECONOMY, BUSINESS, or FIRST."
        )

    currency_code = None
    if currency:
        currency_code = currency.strip().upper() if isinstance(currency, str) else ""
        if not _CURRENCY_RE.fullmatch(currency_code or ""):
            problems.append("Currency must be a 3-letter ISO currency code.")

    if isinstance(max_results, bool) or not isinstance(max_results, int):
        problems.append(f"max_results must be an integer from 1 to {API_MAX_OFFERS}.")
    elif not 1 <= max_results <= API_MAX_OFFERS:
        problems.append(f"max_results must be from 1 to {API_MAX_OFFERS}.")

    # Corrected: reject strings/numbers instead of silently coercing to bool.
    if not isinstance(non_stop, bool):
        problems.append("non_stop must be True or False.")

    if problems:
        raise AmadeusValidationError(
            "Invalid flight search: " + " ".join(problems), problems
        )

    return SearchRequest(
        origin=origin_code,
        destination=destination_code,
        departure_date=departure,  # type: ignore[arg-type]
        return_date=return_on,
        adults=adult_count,  # type: ignore[arg-type]
        children=child_count,  # type: ignore[arg-type]
        infants=infant_count,  # type: ignore[arg-type]
        travel_class=cabin,  # type: ignore[arg-type]
        currency=currency_code,
        non_stop=non_stop,
        max_results=max_results,
    )


def _duration(value: Any) -> Tuple[Optional[str], Optional[int]]:
    if not isinstance(value, str):
        return None, None
    match = _DURATION_RE.fullmatch(value)
    if not match:
        return value, None
    parts = match.groupdict()
    if not any(parts.values()):
        return value, None
    minutes = (
        int(parts["days"] or 0) * 1440
        + int(parts["hours"] or 0) * 60
        + int(parts["minutes"] or 0)
    )
    return value, minutes


def _parse_segment(raw: Dict[str, Any], carriers: Dict[str, str]) -> FlightSegment:
    departure = raw.get("departure") or {}
    arrival = raw.get("arrival") or {}
    origin = departure.get("iataCode")
    destination = arrival.get("iataCode")
    if not origin or not destination:
        raise ValueError("Flight segment is missing an airport code.")

    carrier = raw.get("carrierCode")
    number = raw.get("number")
    duration_text, duration_minutes = _duration(raw.get("duration"))

    return FlightSegment(
        carrier_code=carrier,
        carrier_name=carriers.get(carrier) if carrier else None,
        flight_number=f"{carrier}{number}" if carrier and number else number,
        origin=str(origin).upper(),
        destination=str(destination).upper(),
        departure_at=departure.get("at"),
        arrival_at=arrival.get("at"),
        duration=duration_text,
        duration_minutes=duration_minutes,
        technical_stops=_as_int(raw.get("numberOfStops")) or 0,
    )


def _parse_offer(raw: Dict[str, Any], carriers: Dict[str, str]) -> FlightOffer:
    raw_itineraries = raw.get("itineraries")
    if not isinstance(raw_itineraries, list) or not raw_itineraries:
        raise ValueError("Offer has no itineraries.")

    itineraries: List[FlightItinerary] = []
    for index, item in enumerate(raw_itineraries):
        segments_raw = item.get("segments") if isinstance(item, dict) else None
        if not isinstance(segments_raw, list) or not segments_raw:
            raise ValueError("Itinerary has no segments.")
        segments = tuple(_parse_segment(segment, carriers) for segment in segments_raw)
        duration_text, duration_minutes = _duration(item.get("duration"))
        itineraries.append(
            FlightItinerary(
                direction="outbound" if index == 0 else "return",
                origin=segments[0].origin,
                destination=segments[-1].destination,
                departure_at=segments[0].departure_at,
                arrival_at=segments[-1].arrival_at,
                duration=duration_text,
                duration_minutes=duration_minutes,
                stops=max(0, len(segments) - 1),
                segments=segments,
            )
        )

    price = raw.get("price") or {}
    validating = raw.get("validatingAirlineCodes") or []
    traveler_pricings = raw.get("travelerPricings") or []
    cabins: List[str] = []
    bags: List[str] = []

    if traveler_pricings and isinstance(traveler_pricings[0], dict):
        for detail in traveler_pricings[0].get("fareDetailsBySegment", []):
            if not isinstance(detail, dict):
                continue
            if detail.get("cabin"):
                cabins.append(str(detail["cabin"]))
            included = detail.get("includedCheckedBags") or {}
            if included.get("quantity") is not None:
                quantity = included["quantity"]
                bags.append(f"{quantity} checked bag(s)")
            elif included.get("weight") is not None:
                bags.append(
                    f"{included['weight']} {included.get('weightUnit', '')}".strip()
                )

    return FlightOffer(
        offer_id=raw.get("id"),
        itineraries=tuple(itineraries),
        price_total=_as_float(price.get("grandTotal") or price.get("total")),
        price_base=_as_float(price.get("base")),
        currency=price.get("currency"),
        validating_airline_codes=tuple(dict.fromkeys(validating)),
        bookable_seats=_as_int(raw.get("numberOfBookableSeats")),
        last_ticketing_date=raw.get("lastTicketingDate"),
        cabins=tuple(dict.fromkeys(cabins)),
        included_checked_bags=tuple(dict.fromkeys(bags)),
    )


def parse_flight_offers_response(payload: Dict[str, Any]) -> Tuple[List[FlightOffer], int]:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise AmadeusAPIError("Amadeus returned an unexpected response format.")

    carriers = (payload.get("dictionaries") or {}).get("carriers") or {}
    offers: List[FlightOffer] = []
    skipped = 0

    for item in payload["data"]:
        try:
            if not isinstance(item, dict):
                raise ValueError("Offer is not an object.")
            offers.append(_parse_offer(item, carriers))
        except (ValueError, TypeError, KeyError) as exc:
            skipped += 1
            logger.warning("Skipping an unparseable flight offer: %s", exc)

    return offers, skipped


def _api_error_details(response: requests.Response) -> Tuple[List[str], Optional[str]]:
    try:
        body = response.json()
    except ValueError:
        return [], None

    messages: List[str] = []
    code = None
    for error in body.get("errors", []) if isinstance(body, dict) else []:
        if not isinstance(error, dict):
            continue
        message = error.get("detail") or error.get("title")
        if message:
            messages.append(str(message))
        if code is None and error.get("code") is not None:
            code = str(error["code"])
    if not messages and isinstance(body, dict):
        message = body.get("error_description") or body.get("error")
        if message:
            messages.append(str(message))
        if body.get("code") is not None:
            code = str(body["code"])
    return messages, code


class AmadeusClient:
    """Thread-safe Amadeus API client with cached OAuth2 access token."""

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: Optional[float] = None,
        session: Optional[requests.Session] = None,
    ):
        self.client_id = client_id or _config_value(
            "AMADEUS_CLIENT_ID", "AMADEUS_API_KEY", default=""
        )
        self.client_secret = client_secret or _config_value(
            "AMADEUS_CLIENT_SECRET", "AMADEUS_API_SECRET", default=""
        )
        self.base_url = (
            base_url or _config_value("AMADEUS_BASE_URL", default=DEFAULT_BASE_URL)
        ).rstrip("/")
        self.timeout = float(timeout or _config_value(
            "AMADEUS_REQUEST_TIMEOUT", default=DEFAULT_TIMEOUT_SECONDS
        ))
        self.token_buffer = int(_config_value(
            "AMADEUS_TOKEN_EXPIRY_BUFFER", default=DEFAULT_TOKEN_BUFFER_SECONDS
        ))
        self.max_offers = int(_config_value(
            "AMADEUS_MAX_OFFERS", default=DEFAULT_MAX_OFFERS
        ))
        self.session = session or requests.Session()
        self._token: Optional[str] = None
        self._token_expiry = 0.0
        self._lock = threading.Lock()

    @property
    def credentials_configured(self) -> bool:
        return _is_configured(self.client_id) and _is_configured(self.client_secret)

    @property
    def environment_label(self) -> str:
        return "Test" if "test." in self.base_url.lower() else "Production"

    def close(self) -> None:
        self.session.close()

    def _request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        try:
            return self.session.request(
                method, url, timeout=self.timeout, **kwargs
            )
        except requests.exceptions.Timeout as exc:
            raise AmadeusTimeoutError(
                f"Amadeus request timed out after {self.timeout:g} seconds."
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise AmadeusNetworkError(
                f"Could not complete the Amadeus request ({type(exc).__name__})."
            ) from exc

    def clear_token(self) -> None:
        with self._lock:
            self._token = None
            self._token_expiry = 0.0

    def get_access_token(self, force_refresh: bool = False) -> str:
        with self._lock:
            if (
                not force_refresh
                and self._token
                and time.monotonic() < self._token_expiry
            ):
                return self._token

            if not self.credentials_configured:
                raise AmadeusCredentialsError(
                    "Amadeus credentials are not configured. Add your API key "
                    "and secret to the .env file."
                )

            response = self._request(
                "POST",
                f"{self.base_url}{TOKEN_PATH}",
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )

            if response.status_code != 200:
                messages, _ = _api_error_details(response)
                if response.status_code in (400, 401, 403):
                    raise AmadeusAuthError(
                        "Amadeus rejected the credentials. Check the API key, "
                        "secret, and matching test/production base URL."
                    )
                raise AmadeusAPIError(
                    f"Amadeus token request failed (HTTP {response.status_code}).",
                    status_code=response.status_code,
                    errors=messages,
                )

            try:
                body = response.json()
            except ValueError as exc:
                raise AmadeusAPIError(
                    "Amadeus returned invalid JSON during authentication."
                ) from exc

            token = body.get("access_token") if isinstance(body, dict) else None
            if not token:
                raise AmadeusAuthError("Amadeus did not return an access token.")

            lifetime = _as_int(body.get("expires_in")) or 300
            usable_lifetime = max(1, lifetime - self.token_buffer)
            self._token = str(token)
            self._token_expiry = time.monotonic() + usable_lifetime
            return self._token

    def search_flight_offers(
        self,
        origin: str,
        destination: str,
        departure_date: Union[date, datetime, str],
        adults: int = 1,
        travel_class: str = "ECONOMY",
        return_date: Optional[Union[date, datetime, str]] = None,
        currency: Optional[str] = None,
        children: int = 0,
        infants: int = 0,
        non_stop: bool = False,
        max_results: Optional[int] = None,
    ) -> FlightSearchResult:
        request = validate_search_request(
            origin=origin,
            destination=destination,
            departure_date=departure_date,
            adults=adults,
            travel_class=travel_class,
            return_date=return_date,
            currency=currency,
            children=children,
            infants=infants,
            non_stop=non_stop,
            max_results=self.max_offers if max_results is None else max_results,
        )

        response = None
        for attempt in range(2):
            token = self.get_access_token(force_refresh=(attempt == 1))
            response = self._request(
                "GET",
                f"{self.base_url}{FLIGHT_OFFERS_PATH}",
                params=request.to_api_params(),
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            )
            if response.status_code == 401 and attempt == 0:
                self.clear_token()
                continue
            break

        assert response is not None
        status = response.status_code
        if status in (401, 403):
            raise AmadeusAuthError("Amadeus did not authorise the flight search.")
        if status in (400, 422):
            messages, _ = _api_error_details(response)
            raise AmadeusValidationError(
                "Amadeus rejected the search parameters: " + "; ".join(messages),
                messages,
            )
        if status == 429:
            retry = response.headers.get("Retry-After")
            retry_seconds = int(retry) if retry and retry.isdigit() else None
            raise AmadeusAPIError(
                "Amadeus rate limit reached. Try again later.",
                status_code=status,
                retry_after=retry_seconds,
            )
        if status >= 500:
            raise AmadeusAPIError(
                f"Amadeus is temporarily unavailable (HTTP {status}).",
                status_code=status,
            )
        if status != 200:
            raise AmadeusAPIError(
                f"Amadeus returned HTTP {status}.", status_code=status
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise AmadeusAPIError(
                "Amadeus returned a response that is not valid JSON.",
                status_code=status,
            ) from exc

        offers, skipped = parse_flight_offers_response(payload)
        message = EMPTY_RESULT_MESSAGE if not offers else None
        if offers and skipped:
            message = f"{skipped} offer(s) could not be parsed and were skipped."

        return FlightSearchResult(
            request=request,
            offers=tuple(offers),
            skipped_offers=skipped,
            environment=self.environment_label,
            retrieved_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            message=message,
        )


_default_client: Optional[AmadeusClient] = None
_default_lock = threading.Lock()


def get_default_client() -> AmadeusClient:
    global _default_client
    with _default_lock:
        if _default_client is None:
            _default_client = AmadeusClient()
        return _default_client


def reset_default_client() -> None:
    global _default_client
    with _default_lock:
        if _default_client is not None:
            _default_client.close()
        _default_client = None


def credentials_available() -> bool:
    return get_default_client().credentials_configured


def get_environment_label() -> str:
    return get_default_client().environment_label


def search_flights(
    origin: str,
    destination: str,
    departure_date: Union[date, datetime, str],
    adults: int = 1,
    travel_class: str = "ECONOMY",
    return_date: Optional[Union[date, datetime, str]] = None,
    currency: Optional[str] = None,
    children: int = 0,
    infants: int = 0,
    non_stop: bool = False,
    max_results: Optional[int] = None,
) -> FlightSearchResult:
    return get_default_client().search_flight_offers(
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        adults=adults,
        travel_class=travel_class,
        return_date=return_date,
        currency=currency,
        children=children,
        infants=infants,
        non_stop=non_stop,
        max_results=max_results,
    )


def format_duration(minutes: Optional[int]) -> str:
    if minutes is None or minutes < 0:
        return ""
    hours, remainder = divmod(minutes, 60)
    if hours and remainder:
        return f"{hours}h {remainder}m"
    if hours:
        return f"{hours}h"
    return f"{remainder}m"


def offers_to_records(
    offers: Union[FlightSearchResult, Tuple[FlightOffer, ...], List[FlightOffer]]
) -> List[Dict[str, Any]]:
    offer_list = offers.offers if isinstance(offers, FlightSearchResult) else offers
    records: List[Dict[str, Any]] = []

    for offer in offer_list:
        outbound = offer.outbound
        inbound = offer.inbound
        records.append({
            "offer_id": offer.offer_id,
            "airlines": ", ".join(outbound.airlines) if outbound else None,
            "flight_numbers": ", ".join(outbound.flight_numbers) if outbound else None,
            "origin": outbound.origin if outbound else None,
            "destination": outbound.destination if outbound else None,
            "departure_local": outbound.departure_at if outbound else None,
            "arrival_local": outbound.arrival_at if outbound else None,
            "duration": format_duration(outbound.duration_minutes) if outbound else None,
            "stops": outbound.stops if outbound else None,
            "via": ", ".join(outbound.via_airports) if outbound else None,
            "return_departure_local": inbound.departure_at if inbound else None,
            "return_arrival_local": inbound.arrival_at if inbound else None,
            "return_stops": inbound.stops if inbound else None,
            "price_total": offer.price_total,
            "currency": offer.currency,
            "cabins": ", ".join(offer.cabins) or None,
            "included_checked_bags": ", ".join(offer.included_checked_bags) or None,
            "bookable_seats": offer.bookable_seats,
            "last_ticketing_date": offer.last_ticketing_date,
        })
    return records
