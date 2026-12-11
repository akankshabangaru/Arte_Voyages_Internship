
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from modules.airport_service import (
    find_airport_by_city_country,
    find_gateway_airports_by_city_country,
)


def get_timezone(airport):
    if airport is None:
        return None, "Airport not found"

    timezone_name = airport.timezone

    if timezone_name:
        try:
            return ZoneInfo(timezone_name), timezone_name
        except (ZoneInfoNotFoundError, ValueError):
            pass

    offset = airport.utc_offset_hours

    if offset is not None and -12 <= offset <= 14:
        hours = int(offset)
        minutes = round((offset - hours) * 60)

        fixed_offset = timezone(
            timedelta(hours=hours, minutes=minutes)
        )

        return fixed_offset, f"UTC{offset:+g} (dataset fallback)"

    return None, "Timezone unavailable"


def analyze_timezone_transition(
    origin_city,
    origin_country,
    destination_city,
    destination_country,
    reference_datetime=None
):
    origin_airport = find_airport_by_city_country(
        origin_city,
        origin_country
    )
    if origin_airport is None:
        origin_gateways = find_gateway_airports_by_city_country(
            origin_city,
            origin_country
        )
        origin_airport = origin_gateways[0] if origin_gateways else None

    destination_airport = find_airport_by_city_country(
        destination_city,
        destination_country
    )
    if destination_airport is None:
        destination_gateways = find_gateway_airports_by_city_country(
            destination_city,
            destination_country
        )
        destination_airport = (
            destination_gateways[0] if destination_gateways else None
        )

    origin_tz, origin_timezone_name = get_timezone(origin_airport)
    destination_tz, destination_timezone_name = get_timezone(
        destination_airport
    )

    if origin_tz is None or destination_tz is None:
        return {
            "status": "Timezone information unavailable",
            "origin_timezone": origin_timezone_name,
            "destination_timezone": destination_timezone_name,
            "difference_hours": None,
            "direction": "Unknown",
            "origin_local_time": None,
            "destination_local_time": None,
            "reference_utc": None,
        }

    if reference_datetime is None:
        reference_datetime = datetime.now(timezone.utc)

    elif reference_datetime.tzinfo is None:
        reference_datetime = reference_datetime.replace(
            tzinfo=timezone.utc
        )

    else:
        reference_datetime = reference_datetime.astimezone(
            timezone.utc
        )

    origin_local = reference_datetime.astimezone(origin_tz)
    destination_local = reference_datetime.astimezone(destination_tz)

    origin_offset = origin_local.utcoffset()
    destination_offset = destination_local.utcoffset()

    difference = (
        destination_offset - origin_offset
    ).total_seconds() / 3600

    if difference > 0:
        direction = f"Destination is {difference:g} hours ahead"
    elif difference < 0:
        direction = f"Destination is {abs(difference):g} hours behind"
    else:
        direction = "Both destinations have the same UTC offset"

    return {
        "status": "Timezone analysis completed",
        "origin_timezone": origin_timezone_name,
        "destination_timezone": destination_timezone_name,
        "origin_utc_offset": origin_offset.total_seconds() / 3600,
        "destination_utc_offset": destination_offset.total_seconds() / 3600,
        "difference_hours": difference,
        "direction": direction,
        "origin_local_time": origin_local.strftime(
            "%d %b %Y, %I:%M %p"
        ),
        "destination_local_time": destination_local.strftime(
            "%d %b %Y, %I:%M %p"
        ),
        "reference_utc": reference_datetime.strftime(
            "%d %b %Y, %I:%M %p UTC"
        ),
    }
