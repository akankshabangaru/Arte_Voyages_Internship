
"""
flight_schedule_service.py
ARTE VOYAGES - Historical Flight Timing Service

Reads observed historical flight movements from the 2026 Q3
aircraft flight dataset and converts UTC timestamps into
local airport times.
"""

from __future__ import annotations

import ast
import csv
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import pyarrow.parquet as pq


PROJECT_ROOT = Path(__file__).resolve().parents[3]

DATASET_PATH = (
    PROJECT_ROOT / "datasets" / "2026_Q3_detailed_github.parquet"
)

AIRPORT_DATA_PATH = PROJECT_ROOT / "datasets" / "airports.dat"


COLUMNS = [
    "Airline",
    "Callsign",
    "Track_Origin_DateTime_UTC",
    "Track_Origin_ApplicableAirports",
    "Track_Destination_DateTime_UTC",
    "Track_Destination_ApplicableAirports",
]


@lru_cache(maxsize=1)
def load_airport_timezones() -> dict:
    """Load ICAO airport codes and their IANA timezones."""

    timezones = {}

    if not AIRPORT_DATA_PATH.exists():
        return timezones

    with open(
        AIRPORT_DATA_PATH,
        "r",
        encoding="utf-8",
        errors="replace",
        newline=""
    ) as file:

        reader = csv.reader(file)

        for row in reader:
            if len(row) <= 11:
                continue

            icao = row[5].strip().strip('"')
            timezone_name = row[11].strip().strip('"')

            if icao and icao != "\\N" and timezone_name:
                timezones[icao] = timezone_name

    return timezones


def parse_airport_codes(value: str) -> set:
    """Convert the dataset's airport-list string into a set."""

    if not value or value == "-":
        return set()

    try:
        result = ast.literal_eval(value)

        if isinstance(result, list):
            return {
                str(code).strip().upper()
                for code in result
                if code and code != "-"
            }

    except (ValueError, SyntaxError):
        return set()

    return set()


def parse_utc_timestamp(value: str):
    """Parse a dataset timestamp as UTC."""

    if not value or value == "-":
        return None

    try:
        parsed = datetime.fromisoformat(value.strip())

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed.astimezone(timezone.utc)

    except ValueError:
        return None


def convert_to_local_time(timestamp, airport_code, timezones):
    """Convert a UTC timestamp to the airport's local time."""

    timezone_name = timezones.get(airport_code)

    if not timestamp or not timezone_name:
        return None

    try:
        local_zone = ZoneInfo(timezone_name)
        local_time = timestamp.astimezone(local_zone)

        return {
            "timezone": timezone_name,
            "datetime": local_time.strftime("%d %b %Y, %I:%M:%S %p"),
            "utc_offset": local_time.strftime("%z"),
        }

    except Exception:
        return None


def find_historical_flights_for_routes(
    route_airports: dict,
    limit: int = 5,
    dataset_path: str | Path = DATASET_PATH
) -> dict:
    """
    Find historical flight records for multiple itinerary transitions.

    Expected route_airports format:

    {
        "Paris -> Rome": (["LFPB"], ["LIRA"]),
        "Rome -> Dubai": (["LIRF"], ["OMDB"])
    }
    """

    dataset_path = Path(dataset_path)

    if not dataset_path.exists():
        raise FileNotFoundError(
            f"Flight dataset not found: {dataset_path}"
        )

    if limit < 1:
        raise ValueError("Limit must be at least 1.")

    normalized_routes = {}

    for route_name, airports in route_airports.items():
        origin_codes, destination_codes = airports

        normalized_routes[route_name] = (
            {code.upper() for code in origin_codes},
            {code.upper() for code in destination_codes},
        )

    results = {
        route_name: []
        for route_name in normalized_routes
    }

    timezones = load_airport_timezones()

    parquet = pq.ParquetFile(dataset_path)

    for batch in parquet.iter_batches(
        batch_size=100000,
        columns=COLUMNS
    ):

        data = batch.to_pydict()

        records = zip(
            data["Airline"],
            data["Callsign"],
            data["Track_Origin_DateTime_UTC"],
            data["Track_Origin_ApplicableAirports"],
            data["Track_Destination_DateTime_UTC"],
            data["Track_Destination_ApplicableAirports"],
        )

        for airline, callsign, dep_value, origins_value, arr_value, destinations_value in records:

            if not dep_value or dep_value == "-":
                continue

            if not arr_value or arr_value == "-":
                continue

            departure_utc = parse_utc_timestamp(dep_value)
            arrival_utc = parse_utc_timestamp(arr_value)

            if not departure_utc or not arrival_utc:
                continue

            duration_seconds = (
                arrival_utc - departure_utc
            ).total_seconds()

            if duration_seconds <= 0 or duration_seconds > 30 * 3600:
                continue

            origins = parse_airport_codes(origins_value)
            destinations = parse_airport_codes(destinations_value)

            if not origins or not destinations:
                continue

            for route_name, airport_pair in normalized_routes.items():

                if len(results[route_name]) >= limit:
                    continue

                origin_codes, destination_codes = airport_pair

                matched_origins = origins.intersection(origin_codes)
                matched_destinations = destinations.intersection(
                    destination_codes
                )

                if not matched_origins or not matched_destinations:
                    continue

                origin_code = sorted(matched_origins)[0]
                destination_code = sorted(matched_destinations)[0]

                departure_local = convert_to_local_time(
                    departure_utc,
                    origin_code,
                    timezones
                )

                arrival_local = convert_to_local_time(
                    arrival_utc,
                    destination_code,
                    timezones
                )

                results[route_name].append({
                    "airline": airline if airline and airline != "-" else "Unknown",
                    "callsign": callsign if callsign and callsign != "-" else "Unknown",
                    "origin_airport": origin_code,
                    "destination_airport": destination_code,
                    "departure_utc": departure_utc.strftime(
                        "%d %b %Y, %H:%M:%S UTC"
                    ),
                    "arrival_utc": arrival_utc.strftime(
                        "%d %b %Y, %H:%M:%S UTC"
                    ),
                    "departure_local": departure_local,
                    "arrival_local": arrival_local,
                    "duration_minutes": round(duration_seconds / 60),
                    "duration_hours": round(
                        duration_seconds / 3600, 2
                    ),
                    "data_type": "Historical observed flight movement",
                })

        if all(
            len(records) >= limit
            for records in results.values()
        ):
            break

    return results
