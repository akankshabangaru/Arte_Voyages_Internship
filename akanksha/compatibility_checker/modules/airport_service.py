
"""
airport_service.py
ARTE VOYAGES - Multi-Country Itinerary Compatibility Checker

Airport lookup service using the OpenFlights airports.dat dataset.
"""

from __future__ import annotations

import csv
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

# Support imports when running from the project root or compatibility_checker.
try:
    from config import AIRPORTS_FILE
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from config import AIRPORTS_FILE


# --------------------------------------------------
# CONSTANTS
# --------------------------------------------------

NULL_MARKER = r"\N"
IATA_PATTERN = re.compile(r"^[A-Z]{3}$")

# Modern and historical city names used by airport datasets.
CITY_ALIASES = {
    "chennai": ("chennai", "madras"),
    "madras": ("madras", "chennai"),
    "mumbai": ("mumbai", "bombay"),
    "bombay": ("bombay", "mumbai"),
    "kolkata": ("kolkata", "calcutta"),
    "calcutta": ("calcutta", "kolkata"),
    "bengaluru": ("bengaluru", "bangalore"),
    "bangalore": ("bangalore", "bengaluru"),
    "paro": ("paro", "thimphu"),
}


# --------------------------------------------------
# EXCEPTIONS
# --------------------------------------------------

class AirportDataError(Exception):
    """Raised when airport data cannot be read or is invalid."""


class AirportDataFileNotFoundError(AirportDataError):
    """Raised when the airport dataset does not exist."""


# --------------------------------------------------
# AIRPORT DATA MODEL
# --------------------------------------------------

@dataclass(frozen=True)
class Airport:
    """Represents an airport from the OpenFlights dataset."""

    airport_id: Optional[int]
    name: str
    city: str
    country: str
    iata: str
    icao: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    altitude_ft: Optional[int]
    utc_offset_hours: Optional[float]
    dst_code: Optional[str]
    timezone: Optional[str]
    airport_type: Optional[str]

    def to_dict(self) -> dict:
        """Convert airport details into a dictionary."""
        return asdict(self)

    def label(self) -> str:
        """Return a readable airport label."""
        return f"{self.city}, {self.country} - {self.name} ({self.iata})"


@dataclass(frozen=True)
class LoadStats:
    """Statistics about the dataset loading process."""

    total_rows: int
    loaded: int
    skipped_invalid_iata: int
    skipped_malformed: int
    skipped_non_airport: int


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def clean(value: Optional[str]) -> Optional[str]:
    """Remove whitespace and convert missing values to None."""
    if value is None:
        return None

    value = value.strip()

    if not value or value == NULL_MARKER:
        return None

    return value


def to_float(value: Optional[str]) -> Optional[float]:
    """Safely convert a value to float."""
    value = clean(value)

    if value is None:
        return None

    try:
        return float(value)
    except ValueError:
        return None


def to_int(value: Optional[str]) -> Optional[int]:
    """Safely convert a value to integer."""
    number = to_float(value)

    return int(number) if number is not None else None


def normalize_iata(code: Optional[str]) -> Optional[str]:
    """Validate and normalize an IATA airport code."""
    if not code:
        return None

    code = code.strip().upper()

    return code if IATA_PATTERN.fullmatch(code) else None


def normalize_text(value: Optional[str]) -> str:
    """Normalize text for case-insensitive and accent-insensitive matching."""
    if not value:
        return ""

    normalized = unicodedata.normalize("NFKD", value)

    normalized = "".join(
        char for char in normalized
        if not unicodedata.combining(char)
    )

    return " ".join(normalized.casefold().split())


def valid_coordinates(latitude, longitude):
    """Check whether airport coordinates are geographically valid."""
    if latitude is None or longitude is None:
        return None, None

    if -90 <= latitude <= 90 and -180 <= longitude <= 180:
        return latitude, longitude

    return None, None


# --------------------------------------------------
# DATASET ROW PARSING
# --------------------------------------------------

def parse_airport_row(row: list[str]) -> Optional[Airport]:
    """Convert an OpenFlights CSV row into an Airport object."""

    if len(row) < 8:
        return None

    name = clean(row[1])
    city = clean(row[2])
    country = clean(row[3])
    iata = normalize_iata(clean(row[4]))

    if not all([name, city, country, iata]):
        return None

    def field(index):
        return row[index] if index < len(row) else None

    latitude, longitude = valid_coordinates(
        to_float(field(6)),
        to_float(field(7))
    )

    airport_type = clean(field(12))

    if airport_type and airport_type.lower() != "airport":
        return None

    icao = clean(field(5))

    return Airport(
        airport_id=to_int(field(0)),
        name=name,
        city=city,
        country=country,
        iata=iata,
        icao=icao.upper() if icao else None,
        latitude=latitude,
        longitude=longitude,
        altitude_ft=to_int(field(8)),
        utc_offset_hours=to_float(field(9)),
        dst_code=clean(field(10)),
        timezone=clean(field(11)),
        airport_type=airport_type
    )


# --------------------------------------------------
# LOAD AIRPORT DATA
# --------------------------------------------------

def read_airports_file(path: Path):
    """Read airport records from the OpenFlights dataset."""

    if not path.exists():
        raise AirportDataFileNotFoundError(
            f"Airport dataset not found: {path}"
        )

    airports = []
    seen_iata = set()

    total_rows = 0
    invalid_iata = 0
    malformed = 0
    non_airport = 0

    try:
        with path.open(
            "r",
            encoding="utf-8",
            newline=""
        ) as file:

            reader = csv.reader(file)

            for row in reader:
                if not row:
                    continue

                total_rows += 1

                if len(row) < 8:
                    malformed += 1
                    continue

                airport = parse_airport_row(row)

                if airport is None:
                    code = normalize_iata(
                        clean(row[4]) if len(row) > 4 else None
                    )

                    if code is None:
                        invalid_iata += 1
                    elif len(row) > 12 and clean(row[12]):
                        if clean(row[12]).lower() != "airport":
                            non_airport += 1
                        else:
                            malformed += 1
                    else:
                        malformed += 1

                    continue

                if airport.iata in seen_iata:
                    continue

                seen_iata.add(airport.iata)
                airports.append(airport)

    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise AirportDataError(
            f"Could not read airport dataset: {error}"
        ) from error

    if not airports:
        raise AirportDataError(
            "No valid airport records found in the dataset."
        )

    stats = LoadStats(
        total_rows=total_rows,
        loaded=len(airports),
        skipped_invalid_iata=invalid_iata,
        skipped_malformed=malformed,
        skipped_non_airport=non_airport
    )

    return airports, stats


# --------------------------------------------------
# CACHED AIRPORT INDEX
# --------------------------------------------------

class AirportIndex:
    """Provides fast airport lookups."""

    def __init__(self, airports, stats):
        self.airports = airports
        self.stats = stats

        self.by_iata = {
            airport.iata: airport
            for airport in airports
        }

        self.by_city_country = {}

        for airport in airports:
            key = (
                normalize_text(airport.city),
                normalize_text(airport.country)
            )

            self.by_city_country.setdefault(key, []).append(airport)


@lru_cache(maxsize=4)
def build_index(path_string: str):
    """Load and cache airport lookup indexes."""

    airports, stats = read_airports_file(Path(path_string))

    return AirportIndex(airports, stats)


def get_index(file_path=None):
    """Get the airport index using the configured dataset path."""

    path = Path(file_path) if file_path else Path(AIRPORTS_FILE)

    return build_index(str(path.resolve()))


def clear_airport_cache():
    """Clear cached airport data."""
    build_index.cache_clear()


# --------------------------------------------------
# PUBLIC AIRPORT LOOKUP FUNCTIONS
# --------------------------------------------------

def load_airports(file_path=None) -> list[Airport]:
    """Load all valid airports."""
    return list(get_index(file_path).airports)


def get_load_stats(file_path=None) -> LoadStats:
    """Return airport dataset loading statistics."""
    return get_index(file_path).stats


def get_airport_by_iata(
    iata_code: str,
    file_path=None
) -> Optional[Airport]:
    """Find an airport using its IATA code."""

    code = normalize_iata(iata_code)

    if code is None:
        return None

    return get_index(file_path).by_iata.get(code)


def find_airports_by_city_country(
    city: str,
    country: str,
    file_path=None
) -> list[Airport]:
    """Find airports using modern or historical city names."""

    normalized_city = normalize_text(city)
    normalized_country = normalize_text(country)

    if not normalized_city or not normalized_country:
        return []

    city_names = CITY_ALIASES.get(
        normalized_city,
        (normalized_city,)
    )

    index = get_index(file_path)
    matches = []
    seen_iata = set()

    for city_name in city_names:
        key = (normalize_text(city_name), normalized_country)

        for airport in index.by_city_country.get(key, []):
            if airport.iata not in seen_iata:
                matches.append(airport)
                seen_iata.add(airport.iata)

    return sorted(
        matches,
        key=lambda airport: (
            "international" not in airport.name.casefold(),
            airport.airport_id or 10**9
        )
    )


def find_airport_by_city_country(
    city: str,
    country: str,
    file_path=None
) -> Optional[Airport]:
    """Find the preferred airport for a city and country."""

    matches = find_airports_by_city_country(
        city,
        country,
        file_path
    )

    return matches[0] if matches else None


CITY_GATEWAYS = {
    ("kandy", "sri lanka"): "CMB",
}


def find_gateway_airports_by_city_country(
    city: str,
    country: str,
    file_path=None
) -> list[Airport]:
    """Return an explicitly configured gateway airport for a destination."""

    key = (normalize_text(city), normalize_text(country))
    gateway_iata = CITY_GATEWAYS.get(key)

    if not gateway_iata:
        return []

    airport = get_airport_by_iata(gateway_iata, file_path)

    if airport is None:
        return []

    return [airport]


def is_gateway_airport(city: str, country: str, airport) -> bool:
    """Check whether an airport is a configured gateway for a destination."""

    if airport is None:
        return False

    key = (normalize_text(city), normalize_text(country))
    return CITY_GATEWAYS.get(key) == normalize_iata(airport.iata)


def get_airport_details(
    iata_code: str,
    file_path=None
) -> Optional[dict]:
    """Return airport details as a dictionary."""

    airport = get_airport_by_iata(iata_code, file_path)

    return airport.to_dict() if airport else None


def list_countries(file_path=None) -> list[str]:
    """Return all countries represented in the dataset."""

    countries = {
        airport.country
        for airport in get_index(file_path).airports
    }

    return sorted(countries, key=normalize_text)


def list_cities(country: str, file_path=None) -> list[str]:
    """Return cities with airports in a selected country."""

    country_key = normalize_text(country)

    cities = {
        airport.city
        for airport in get_index(file_path).airports
        if normalize_text(airport.country) == country_key
    }

    return sorted(cities, key=normalize_text)


def search_airports(
    query: str,
    limit: int = 10,
    file_path=None
) -> list[Airport]:
    """Search airports by IATA code, city, airport name or country."""

    query_key = normalize_text(query)

    if not query_key or limit <= 0:
        return []

    results = []

    for airport in get_index(file_path).airports:

        city = normalize_text(airport.city)
        name = normalize_text(airport.name)
        country = normalize_text(airport.country)

        if airport.iata.casefold() == query_key:
            score = 0
        elif city.startswith(query_key):
            score = 1
        elif query_key in city or query_key in name:
            score = 2
        elif query_key in country:
            score = 3
        else:
            continue

        results.append((score, airport))

    results.sort(
        key=lambda item: (
            item[0],
            item[1].name.casefold()
        )
    )

    return [
        airport
        for _, airport in results[:limit]
    ]


def airports_to_records(airports: list[Airport]) -> list[dict]:
    """Convert airport objects into dictionaries."""

    return [
        airport.to_dict()
        for airport in airports
    ]
