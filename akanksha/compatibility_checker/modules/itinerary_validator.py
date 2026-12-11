from __future__ import annotations

import logging
import math
import numbers
import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union

import config as _config
from modules.airport_service import (
    Airport,
    AirportDataError,
    find_airports_by_city_country,
    find_gateway_airports_by_city_country,
    is_gateway_airport,
    normalize_text,
)

logger = logging.getLogger(__name__)

MIN_DESTINATIONS = getattr(_config, "MIN_DESTINATIONS", 2)
MAX_DESTINATIONS = getattr(_config, "MAX_DESTINATIONS", 10)
MAX_DURATION_DAYS = 365
LONG_STAY_WARNING_DAYS = 60
MAX_TEXT_LENGTH = 100
INTEGER_PATTERN = re.compile(r"^[+-]?\d{1,9}$")


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"


class IssueCode:
    INVALID_ITINERARY = "INVALID_ITINERARY"
    TOO_FEW_DESTINATIONS = "TOO_FEW_DESTINATIONS"
    TOO_MANY_DESTINATIONS = "TOO_MANY_DESTINATIONS"
    INVALID_DESTINATION = "INVALID_DESTINATION"
    INVALID_CITY = "INVALID_CITY"
    INVALID_COUNTRY = "INVALID_COUNTRY"
    INVALID_DURATION = "INVALID_DURATION"
    LONG_STAY = "LONG_STAY"
    DUPLICATE_DESTINATION = "DUPLICATE_DESTINATION"
    NO_AIRPORT_FOUND = "NO_AIRPORT_FOUND"
    AIRPORT_DATA_UNAVAILABLE = "AIRPORT_DATA_UNAVAILABLE"


class ItineraryValidationError(Exception):
    def __init__(self, message: str, result=None):
        super().__init__(message)
        self.result = result


@dataclass(frozen=True)
class ValidationIssue:
    severity: Severity
    code: str
    message: str
    position: Optional[int] = None
    field_name: Optional[str] = None

    @property
    def is_error(self):
        return self.severity == Severity.ERROR

    def to_dict(self):
        return {
            "severity": self.severity.value,
            "code": self.code,
            "message": self.message,
            "position": self.position,
            "field": self.field_name,
        }


@dataclass(frozen=True)
class DestinationInput:
    city: str
    country: str
    duration_days: int


DestinationLike = Union[DestinationInput, Mapping[str, Any]]


@dataclass(frozen=True)
class DestinationValidation:
    position: int
    input_city: str
    input_country: str
    city: str
    country: str
    duration_days: Optional[int]
    airports: Tuple[Airport, ...] = ()
    airport_checked: bool = False
    duplicate_of: Optional[int] = None
    issues: Tuple[ValidationIssue, ...] = ()

    @property
    def key(self):
        return normalize_text(self.input_city), normalize_text(self.input_country)

    @property
    def errors(self):
        return tuple(i for i in self.issues if i.is_error)

    @property
    def warnings(self):
        return tuple(i for i in self.issues if not i.is_error)

    @property
    def is_valid(self):
        return not self.errors

    @property
    def has_airport(self):
        return bool(self.airports)

    @property
    def airport_codes(self):
        return tuple(a.iata for a in self.airports)

    @property
    def primary_airport_code(self):
        return self.airports[0].iata if self.airports else None

    @property
    def uses_gateway_airport(self):
        return bool(
            self.airports
            and is_gateway_airport(
                self.input_city,
                self.input_country,
                self.airports[0],
            )
        )

    @property
    def gateway_city(self):
        return self.airports[0].city if self.uses_gateway_airport else None

    @property
    def timezones(self):
        return tuple(dict.fromkeys(
            a.timezone for a in self.airports if a.timezone
        ))

    def to_dict(self):
        return {
            "position": self.position,
            "city": self.city,
            "country": self.country,
            "input_city": self.input_city,
            "input_country": self.input_country,
            "duration_days": self.duration_days,
            "is_valid": self.is_valid,
            "airport_checked": self.airport_checked,
            "airport_codes": list(self.airport_codes),
            "primary_airport_code": self.primary_airport_code,
            "uses_gateway_airport": self.uses_gateway_airport,
            "gateway_city": self.gateway_city,
            "airports": [a.to_dict() for a in self.airports],
            "timezones": list(self.timezones),
            "duplicate_of": self.duplicate_of,
            "issues": [i.to_dict() for i in self.issues],
        }


@dataclass(frozen=True)
class ItineraryValidationResult:
    destinations: Tuple[DestinationValidation, ...]
    issues: Tuple[ValidationIssue, ...]
    submitted_count: int
    min_destinations: int
    max_destinations: int
    airport_check_performed: bool

    @property
    def all_issues(self):
        result = list(self.issues)
        for destination in self.destinations:
            result.extend(destination.issues)
        return tuple(result)

    @property
    def errors(self):
        return tuple(i for i in self.all_issues if i.is_error)

    @property
    def warnings(self):
        return tuple(i for i in self.all_issues if not i.is_error)

    @property
    def error_count(self):
        return len(self.errors)

    @property
    def warning_count(self):
        return len(self.warnings)

    @property
    def is_valid(self):
        return self.error_count == 0

    @property
    def destination_count(self):
        return len(self.destinations)

    @property
    def countries(self):
        result = []
        seen = set()

        for destination in self.destinations:
            country = destination.country or destination.input_country
            key = normalize_text(country)

            if key and key not in seen:
                seen.add(key)
                result.append(country)

        return tuple(result)

    @property
    def total_duration_days(self):
        if not self.destinations or self.submitted_count > len(self.destinations):
            return None

        durations = [d.duration_days for d in self.destinations]

        if any(d is None for d in durations):
            return None

        return sum(durations)

    def issues_for(self, position):
        return tuple(
            issue
            for destination in self.destinations
            if destination.position == position
            for issue in destination.issues
        )

    def summary(self):
        if self.is_valid:
            parts = [f"{self.destination_count} destinations"]

            if self.countries:
                parts.append(f"{len(self.countries)} countries")

            if self.total_duration_days is not None:
                parts.append(f"{self.total_duration_days} days")

            message = "Itinerary is valid: " + ", ".join(parts)

            if self.warning_count:
                message += f" ({self.warning_count} warning(s))"

            return message + "."

        return (
            f"Itinerary is not valid: {self.error_count} error(s), "
            f"{self.warning_count} warning(s)."
        )

    def to_dict(self):
        return {
            "is_valid": self.is_valid,
            "summary": self.summary(),
            "submitted_count": self.submitted_count,
            "destination_count": self.destination_count,
            "min_destinations": self.min_destinations,
            "max_destinations": self.max_destinations,
            "airport_check_performed": self.airport_check_performed,
            "countries": list(self.countries),
            "total_duration_days": self.total_duration_days,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "issues": [i.to_dict() for i in self.issues],
            "destinations": [d.to_dict() for d in self.destinations],
        }


def _error(code, message, position=None, field_name=None):
    return ValidationIssue(
        Severity.ERROR, code, message, position, field_name
    )


def _warning(code, message, position=None, field_name=None):
    return ValidationIssue(
        Severity.WARNING, code, message, position, field_name
    )


def _clean_text(value, label):
    if value is None:
        return "", f"{label} is required."

    if not isinstance(value, str):
        return "", f"{label} must be text."

    cleaned = " ".join(value.split())

    if not cleaned:
        return "", f"{label} is required."

    if len(cleaned) > MAX_TEXT_LENGTH:
        return "", f"{label} is too long."

    if not cleaned.isprintable():
        return "", f"{label} contains unsupported characters."

    return cleaned, None


def _parse_duration(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, "Duration is required."

    if isinstance(value, bool):
        return None, "Duration must be a whole number of days."

    if isinstance(value, numbers.Integral):
        days = int(value)

    elif isinstance(value, numbers.Real):
        number = float(value)

        if not math.isfinite(number) or not number.is_integer():
            return None, "Duration must be a whole number of days."

        days = int(number)

    elif isinstance(value, str):
        value = value.strip()

        if not INTEGER_PATTERN.match(value):
            return None, "Duration must be a whole number of days."

        days = int(value)

    else:
        return None, "Duration must be a whole number of days."

    if days < 1:
        return None, "Duration must be at least 1 day."

    if days > MAX_DURATION_DAYS:
        return None, f"Duration cannot exceed {MAX_DURATION_DAYS} days."

    return days, None


def _extract_fields(item):
    if isinstance(item, Mapping):
        return (
            item.get("city"),
            item.get("country"),
            item.get("duration_days"),
        )

    if all(hasattr(item, name) for name in ("city", "country", "duration_days")):
        return item.city, item.country, item.duration_days

    return None



class _AirportChecker:

    COUNTRY_ALIASES = {
        "uae": "United Arab Emirates",
        "u.a.e.": "United Arab Emirates",
    }

    def __init__(self, enabled=True):
        self.enabled = enabled
        self.unavailable_reason = None
        self.cache = {}

    def lookup(self, city, country):
        if not self.enabled or self.unavailable_reason:
            return None

        normalized_country = normalize_text(country)
        canonical_country = self.COUNTRY_ALIASES.get(
            normalized_country,
            country
        )

        key = (
            normalize_text(city),
            normalize_text(canonical_country)
        )

        if key in self.cache:
            return self.cache[key]

        try:
            airports = find_airports_by_city_country(
                city,
                canonical_country
            )

            if not airports:
                airports = find_gateway_airports_by_city_country(
                    city,
                    canonical_country
                )

            self.cache[key] = airports
            return airports

        except AirportDataError as exc:
            self.unavailable_reason = str(exc)
            logger.error("Airport dataset unavailable: %s", exc)
            return None



def _validate_destination(item, position, checker):
    fields = _extract_fields(item)

    if fields is None:
        return DestinationValidation(
            position=position,
            input_city="",
            input_country="",
            city="",
            country="",
            duration_days=None,
            issues=(
                _error(
                    IssueCode.INVALID_DESTINATION,
                    "Destination must contain city, country and duration_days.",
                    position,
                ),
            ),
        )

    raw_city, raw_country, raw_duration = fields
    issues = []

    city, problem = _clean_text(raw_city, "City")

    if problem:
        issues.append(
            _error(IssueCode.INVALID_CITY, problem, position, "city")
        )

    country, problem = _clean_text(raw_country, "Country")

    if problem:
        issues.append(
            _error(IssueCode.INVALID_COUNTRY, problem, position, "country")
        )

    days, problem = _parse_duration(raw_duration)

    if problem:
        issues.append(
            _error(IssueCode.INVALID_DURATION, problem, position, "duration_days")
        )
    elif days > LONG_STAY_WARNING_DAYS:
        issues.append(
            _warning(
                IssueCode.LONG_STAY,
                f"A stay of {days} days is unusually long. Please confirm it.",
                position,
                "duration_days",
            )
        )

    airports = ()
    airport_checked = False
    display_city = city
    display_country = country

    if checker.enabled and city and country:
        found = checker.lookup(city, country)

        if found is not None:
            airport_checked = True

            if found:
                airports = tuple(found)

                if not is_gateway_airport(city, country, airports[0]):
                    display_city = airports[0].city
                    display_country = airports[0].country
            else:
                issues.append(
                    _error(
                        IssueCode.NO_AIRPORT_FOUND,
                        f"No airport was found for {city}, {country}.",
                        position,
                        "city",
                    )
                )

    return DestinationValidation(
        position=position,
        input_city=city,
        input_country=country,
        city=display_city,
        country=display_country,
        duration_days=days,
        airports=airports,
        airport_checked=airport_checked,
        issues=tuple(issues),
    )


def _flag_duplicates(destinations, duplicates_are_errors=True):
    first_seen = {}
    result = []

    for destination in destinations:
        if destination.input_city and destination.input_country:
            first_position = first_seen.get(destination.key)

            if first_position is None:
                first_seen[destination.key] = destination.position

            else:
                issue_function = _error if duplicates_are_errors else _warning

                issue = issue_function(
                    IssueCode.DUPLICATE_DESTINATION,
                    f"{destination.city}, {destination.country} is already "
                    f"present at position {first_position}.",
                    destination.position,
                    "city",
                )

                destination = DestinationValidation(
                    position=destination.position,
                    input_city=destination.input_city,
                    input_country=destination.input_country,
                    city=destination.city,
                    country=destination.country,
                    duration_days=destination.duration_days,
                    airports=destination.airports,
                    airport_checked=destination.airport_checked,
                    duplicate_of=first_position,
                    issues=destination.issues + (issue,),
                )

        result.append(destination)

    return result


def validate_destination(destination, position=1, check_airports=True):
    if (
        not isinstance(position, int)
        or isinstance(position, bool)
        or position < 1
    ):
        raise ValueError("position must be a positive whole number.")

    checker = _AirportChecker(check_airports)
    result = _validate_destination(destination, position, checker)

    if checker.unavailable_reason:
        result = DestinationValidation(
            position=result.position,
            input_city=result.input_city,
            input_country=result.input_country,
            city=result.city,
            country=result.country,
            duration_days=result.duration_days,
            airports=result.airports,
            airport_checked=result.airport_checked,
            duplicate_of=result.duplicate_of,
            issues=result.issues + (
                _error(
                    IssueCode.AIRPORT_DATA_UNAVAILABLE,
                    f"Airport dataset is unavailable: {checker.unavailable_reason}",
                    position,
                ),
            ),
        )

    return result


def validate_itinerary(
    destinations,
    check_airports=True,
    duplicates_are_errors=True,
    min_destinations=None,
    max_destinations=None,
):
    low = MIN_DESTINATIONS if min_destinations is None else min_destinations
    high = MAX_DESTINATIONS if max_destinations is None else max_destinations

    if (
        not isinstance(low, int)
        or isinstance(low, bool)
        or not isinstance(high, int)
        or isinstance(high, bool)
        or low < 1
        or high < 1
        or low > high
    ):
        raise ValueError("Invalid destination limits.")

    if destinations is None or isinstance(destinations, (str, bytes, Mapping)):
        return ItineraryValidationResult(
            destinations=(),
            issues=(
                _error(
                    IssueCode.INVALID_ITINERARY,
                    "The itinerary must be a collection of destinations.",
                ),
            ),
            submitted_count=0,
            min_destinations=low,
            max_destinations=high,
            airport_check_performed=False,
        )

    try:
        items = list(destinations)
    except TypeError:
        items = None

    if items is None:
        return ItineraryValidationResult(
            destinations=(),
            issues=(
                _error(
                    IssueCode.INVALID_ITINERARY,
                    "The itinerary must be a collection of destinations.",
                ),
            ),
            submitted_count=0,
            min_destinations=low,
            max_destinations=high,
            airport_check_performed=False,
        )

    itinerary_issues = []
    count = len(items)

    if count < low:
        itinerary_issues.append(
            _error(
                IssueCode.TOO_FEW_DESTINATIONS,
                f"At least {low} destinations are required. {count} provided.",
            )
        )

    if count > high:
        itinerary_issues.append(
            _error(
                IssueCode.TOO_MANY_DESTINATIONS,
                f"Maximum {high} destinations allowed. {count} provided.",
            )
        )

    checker = _AirportChecker(check_airports)

    validations = [
        _validate_destination(item, position, checker)
        for position, item in enumerate(items[:high], start=1)
    ]

    validations = _flag_duplicates(validations, duplicates_are_errors)

    if checker.unavailable_reason:
        itinerary_issues.append(
            _error(
                IssueCode.AIRPORT_DATA_UNAVAILABLE,
                f"Airport dataset is unavailable: {checker.unavailable_reason}",
            )
        )

    return ItineraryValidationResult(
        destinations=tuple(validations),
        issues=tuple(itinerary_issues),
        submitted_count=count,
        min_destinations=low,
        max_destinations=high,
        airport_check_performed=any(d.airport_checked for d in validations),
    )


def ensure_valid(result):
    if result.is_valid:
        return result

    messages = [issue.message for issue in result.errors[:5]]

    raise ItineraryValidationError(
        "Itinerary is not valid: " + " ".join(messages),
        result,
    )


def result_to_records(result):
    records = []

    for destination in result.destinations:
        if destination.errors:
            status = "Error"
        elif destination.warnings:
            status = "Warning"
        else:
            status = "OK"

        records.append({
            "position": destination.position,
            "city": destination.city or destination.input_city,
            "country": destination.country or destination.input_country,
            "duration_days": destination.duration_days,
            "airports": ", ".join(destination.airport_codes),
            "gateway_city": destination.gateway_city or "",
            "uses_gateway_airport": destination.uses_gateway_airport,
            "status": status,
            "issues": "; ".join(i.message for i in destination.issues),
        })

    return records


if __name__ == "__main__":
    sample = [
        {"city": "Paris", "country": "France", "duration_days": 3},
        {"city": "Rome", "country": "Italy", "duration_days": 4},
        {"city": "Dubai", "country": "United Arab Emirates", "duration_days": 5},
    ]

    result = validate_itinerary(sample)

    print(result.summary())

    for destination in result.destinations:
        print(
            destination.position,
            destination.city,
            destination.country,
            destination.duration_days,
            destination.airport_codes,
        )

    for issue in result.all_issues:
        print(issue.severity.value, issue.code, issue.message)