"""
Route Service
-------------
Loads historical airline route data from OpenFlights routes.dat.

IMPORTANT:
This is historical route connectivity data, not live flight information.
It does not provide flight schedules, prices, availability, or confirmation
that an airline currently operates a route.
"""

from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

try:
    from config import ROUTES_FILE
    from modules.airport_service import (
        Airport,
        AirportDataError,
        find_airports_by_city_country,
        find_gateway_airports_by_city_country,
        get_airport_by_iata,
        normalize_iata,
    )
except ImportError:
    import sys

    CURRENT_DIR = Path(__file__).resolve().parent
    PROJECT_DIR = CURRENT_DIR.parent

    if str(PROJECT_DIR) not in sys.path:
        sys.path.insert(0, str(PROJECT_DIR))

    from config import ROUTES_FILE
    from modules.airport_service import (
        Airport,
        AirportDataError,
        find_airports_by_city_country,
        find_gateway_airports_by_city_country,
        get_airport_by_iata,
        normalize_iata,
    )


logger = logging.getLogger(__name__)

# OpenFlights routes.dat column positions
_COL_AIRLINE = 0
_COL_AIRLINE_ID = 1
_COL_ORIGIN = 2
_COL_ORIGIN_ID = 3
_COL_DESTINATION = 4
_COL_DESTINATION_ID = 5
_COL_CODESHARE = 6
_COL_STOPS = 7
_COL_EQUIPMENT = 8

_MIN_COLUMNS = 8


@dataclass(frozen=True)
class Route:
    airline_code: str
    airline_id: str
    origin_iata: str
    origin_airport_id: str
    destination_iata: str
    destination_airport_id: str
    codeshare: bool
    stops: int
    equipment: str


@dataclass
class RouteLoadStats:
    total_rows: int = 0
    loaded: int = 0
    skipped_invalid_airports: int = 0
    skipped_malformed: int = 0


@dataclass(frozen=True)
class DirectConnection:
    origin_iata: str
    destination_iata: str
    airlines: Tuple[str, ...]


@dataclass(frozen=True)
class OneStopConnection:
    origin_iata: str
    connecting_iata: str
    destination_iata: str
    first_leg_airlines: Tuple[str, ...]
    second_leg_airlines: Tuple[str, ...]


@dataclass
class CityConnectivityResult:
    origin: str
    destination: str
    direct_connections: List[DirectConnection]
    one_stop_connections: List[OneStopConnection]

    @property
    def has_direct_connection(self) -> bool:
        return bool(self.direct_connections)

    @property
    def has_one_stop_connection(self) -> bool:
        return bool(self.one_stop_connections)

    @property
    def connection_type(self) -> str:
        if self.has_direct_connection:
            return "direct"
        if self.has_one_stop_connection:
            return "one_stop"
        return "none_found"


def _to_int(value: str) -> Optional[int]:
    try:
        return int(value.strip())
    except (ValueError, AttributeError):
        return None


def _parse_row(row: List[str]) -> Tuple[Optional[Route], Optional[str]]:
    """Parse one OpenFlights routes.dat row."""

    if len(row) < _MIN_COLUMNS:
        return None, "malformed"

    origin = normalize_iata(row[_COL_ORIGIN])
    destination = normalize_iata(row[_COL_DESTINATION])

    if not origin or not destination:
        return None, "invalid_airports"

    if len(origin) != 3 or len(destination) != 3:
        return None, "invalid_airports"

    if not origin.isalpha() or not destination.isalpha():
        return None, "invalid_airports"

    stops = _to_int(row[_COL_STOPS])

    # Reject invalid stop values. Never silently treat them as direct routes.
    if stops is None or stops < 0:
        return None, "malformed"

    equipment = ""
    if len(row) > _COL_EQUIPMENT:
        equipment = row[_COL_EQUIPMENT].strip()

    codeshare_value = row[_COL_CODESHARE].strip().upper()

    route = Route(
        airline_code=row[_COL_AIRLINE].strip(),
        airline_id=row[_COL_AIRLINE_ID].strip(),
        origin_iata=origin,
        origin_airport_id=row[_COL_ORIGIN_ID].strip(),
        destination_iata=destination,
        destination_airport_id=row[_COL_DESTINATION_ID].strip(),
        codeshare=(codeshare_value == "Y"),
        stops=stops,
        equipment=equipment,
    )

    return route, None


class _RouteIndex:
    """Indexes historical route data for connectivity lookups."""

    def __init__(
        self,
        routes: List[Route],
        stats: RouteLoadStats,
    ) -> None:
        self.routes = routes
        self.stats = stats

        self.by_pair: Dict[Tuple[str, str], List[Route]] = {}
        self.outbound: Dict[str, Set[str]] = {}
        self.inbound: Dict[str, Set[str]] = {}

        # Only zero-stop routes are treated as direct flight legs.
        for route in routes:
            if route.stops != 0:
                continue

            self.by_pair.setdefault(
                (route.origin_iata, route.destination_iata), []
            ).append(route)

            self.outbound.setdefault(
                route.origin_iata, set()
            ).add(route.destination_iata)

            self.inbound.setdefault(
                route.destination_iata, set()
            ).add(route)


@lru_cache(maxsize=1)
def _load_route_index() -> _RouteIndex:
    """Load and index the route dataset once."""

    routes_file = Path(ROUTES_FILE)

    if not routes_file.exists():
        raise FileNotFoundError(
            f"Routes dataset not found: {routes_file}"
        )

    routes: List[Route] = []
    stats = RouteLoadStats()

    with routes_file.open(
        "r",
        encoding="utf-8",
        errors="replace",
        newline="",
    ) as file:
        reader = csv.reader(file)

        for row in reader:
            stats.total_rows += 1

            route, error = _parse_row(row)

            if error == "invalid_airports":
                stats.skipped_invalid_airports += 1
                continue

            if error == "malformed":
                stats.skipped_malformed += 1
                continue

            if route is not None:
                routes.append(route)
                stats.loaded += 1

    logger.info(
        "Loaded %s historical routes from %s",
        stats.loaded,
        routes_file,
    )

    return _RouteIndex(routes, stats)


def load_routes() -> List[Route]:
    """Return all valid historical route records."""

    return _load_route_index().routes


def get_route_load_stats() -> RouteLoadStats:
    """Return route dataset loading statistics."""

    return _load_route_index().stats


def clear_route_cache() -> None:
    """Clear the cached route data."""

    _load_route_index.cache_clear()


def get_direct_routes(
    origin_iata: str,
    destination_iata: str,
) -> List[Route]:
    """Find historical direct routes between two airport codes."""

    origin = normalize_iata(origin_iata)
    destination = normalize_iata(destination_iata)

    if not origin or not destination:
        return []

    index = _load_route_index()

    return index.by_pair.get((origin, destination), []).copy()


def has_direct_route(
    origin_iata: str,
    destination_iata: str,
) -> bool:
    """Check whether historical data contains a direct route."""

    return bool(get_direct_routes(origin_iata, destination_iata))


def find_one_stop_connections(
    origin_iata: str,
    destination_iata: str,
    max_results: int = 20,
) -> List[OneStopConnection]:
    """
    Find possible one-stop connections using two direct route legs.

    This checks historical connectivity only. It does not verify
    schedules, layover duration, ticket availability, or operating status.
    """

    origin = normalize_iata(origin_iata)
    destination = normalize_iata(destination_iata)

    if not origin or not destination or origin == destination:
        return []

    index = _load_route_index()

    possible_stops = (
        index.outbound.get(origin, set())
        & index.inbound.get(destination, set())
    )

    connections: List[OneStopConnection] = []

    for connecting_airport in sorted(possible_stops):
        if connecting_airport in (origin, destination):
            continue

        first_routes = index.by_pair.get(
            (origin, connecting_airport), []
        )
        second_routes = index.by_pair.get(
            (connecting_airport, destination), []
        )

        if not first_routes or not second_routes:
            continue

        first_airlines = tuple(
            sorted({route.airline_code for route in first_routes})
        )
        second_airlines = tuple(
            sorted({route.airline_code for route in second_routes})
        )

        connections.append(
            OneStopConnection(
                origin_iata=origin,
                connecting_iata=connecting_airport,
                destination_iata=destination,
                first_leg_airlines=first_airlines,
                second_leg_airlines=second_airlines,
            )
        )

        if len(connections) >= max_results:
            break

    return connections


def get_airport_details(iata: str) -> Optional[Airport]:
    """Retrieve airport information using the airport service."""

    try:
        return get_airport_by_iata(iata)
    except (AirportDataError, FileNotFoundError):
        logger.exception("Could not retrieve airport details for %s", iata)
        return None


def get_city_airport_codes(
    city: str,
    country: Optional[str] = None,
) -> List[str]:
    """Find airport IATA codes for a city and optional country."""

    airports = find_airports_by_city_country(city, country)

    if not airports and country:
        airports = find_gateway_airports_by_city_country(city, country)

    return sorted(
        {
            airport.iata
            for airport in airports
            if getattr(airport, "iata", None)
        }
    )


def check_airport_connectivity(
    origin_iata: str,
    destination_iata: str,
    max_one_stop_results: int = 20,
) -> CityConnectivityResult:
    """Check direct and one-stop historical connectivity."""

    origin = normalize_iata(origin_iata)
    destination = normalize_iata(destination_iata)

    direct_routes = get_direct_routes(origin, destination)

    direct_connections: List[DirectConnection] = []

    if direct_routes:
        airlines = tuple(
            sorted({route.airline_code for route in direct_routes})
        )

        direct_connections.append(
            DirectConnection(
                origin_iata=origin,
                destination_iata=destination,
                airlines=airlines,
            )
        )

    one_stop_connections: List[OneStopConnection] = []

    if not direct_connections:
        one_stop_connections = find_one_stop_connections(
            origin,
            destination,
            max_results=max_one_stop_results,
        )

    return CityConnectivityResult(
        origin=origin,
        destination=destination,
        direct_connections=direct_connections,
        one_stop_connections=one_stop_connections,
    )


def check_city_connectivity(
    origin_city: str,
    origin_country: Optional[str],
    destination_city: str,
    destination_country: Optional[str],
    max_one_stop_results: int = 20,
) -> List[CityConnectivityResult]:
    """
    Check connectivity between airports in two cities.

    Returns one result for each origin/destination airport pair.
    """

    origin_airports = get_city_airport_codes(
        origin_city,
        origin_country,
    )

    destination_airports = get_city_airport_codes(
        destination_city,
        destination_country,
    )

    results: List[CityConnectivityResult] = []

    for origin in origin_airports:
        for destination in destination_airports:
            # The same airport cannot be a valid journey between two cities.
            if origin == destination:
                continue

            result = check_airport_connectivity(
                origin,
                destination,
                max_one_stop_results=max_one_stop_results,
            )

            results.append(result)

    return results


def get_route_summary(
    origin_iata: str,
    destination_iata: str,
) -> Dict[str, object]:
    """Return a simple summary of historical route connectivity."""

    result = check_airport_connectivity(
        origin_iata,
        destination_iata,
    )

    return {
        "origin": result.origin,
        "destination": result.destination,
        "connection_type": result.connection_type,
        "direct_available_in_dataset": result.has_direct_connection,
        "one_stop_available_in_dataset": result.has_one_stop_connection,
        "direct_connections": result.direct_connections,
        "one_stop_connections": result.one_stop_connections,
        "data_type": "historical_route_connectivity",
        "warning": (
            "Historical route data does not confirm current airline "
            "operations, schedules, prices, or seat availability."
        ),
    }