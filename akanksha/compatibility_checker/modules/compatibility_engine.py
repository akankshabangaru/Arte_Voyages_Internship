
from dataclasses import dataclass
from typing import List, Optional

from modules.itinerary_validator import (
    validate_itinerary,
    ensure_valid,
)

from modules.route_service import check_city_connectivity

from modules.timezone_service import analyze_timezone_transition


@dataclass
class TransitionResult:
    origin_city: str
    origin_country: str
    destination_city: str
    destination_country: str
    connection_type: str
    airport_results: list
    status: str
    timezone_details: Optional[dict] = None


@dataclass
class CompatibilityResult:
    validation: object
    transitions: List[TransitionResult]

    @property
    def is_feasible(self):
        return all(
            transition.status != "No historical route found"
            for transition in self.transitions
        )

    def to_dict(self):
        return {
            "itinerary_valid": self.validation.is_valid,
            "itinerary_summary": self.validation.summary(),
            "is_feasible": self.is_feasible,
            "transitions": [
                {
                    "origin": t.origin_city,
                    "destination": t.destination_city,
                    "connection_type": t.connection_type,
                    "status": t.status,
                    "airport_results": t.airport_results,
                    "timezone_details": t.timezone_details,
                }
                for t in self.transitions
            ],
        }


def analyze_itinerary(destinations):

    validation = validate_itinerary(
        destinations,
        check_airports=True,
    )

    ensure_valid(validation)

    transitions = []

    for index in range(len(validation.destinations) - 1):

        origin = validation.destinations[index]
        destination = validation.destinations[index + 1]

        connectivity_results = check_city_connectivity(
            origin.city,
            origin.country,
            destination.city,
            destination.country,
        )

        direct_found = any(
            result.has_direct_connection
            for result in connectivity_results
        )

        one_stop_found = any(
            result.has_one_stop_connection
            for result in connectivity_results
        )

        if direct_found:
            connection_type = "Direct"
            status = "Direct historical route found"

        elif one_stop_found:
            connection_type = "One-stop"
            status = "One-stop historical route found"

        else:
            connection_type = "None"
            status = "No historical route found"

        airport_records = []

        for result in connectivity_results:
            airport_records.append({
                "origin_airport": result.origin,
                "destination_airport": result.destination,
                "connection_type": result.connection_type,
            })

        timezone_details = analyze_timezone_transition(
            origin.city,
            origin.country,
            destination.city,
            destination.country,
        )

        transitions.append(
            TransitionResult(
                origin_city=origin.city,
                origin_country=origin.country,
                destination_city=destination.city,
                destination_country=destination.country,
                connection_type=connection_type,
                airport_results=airport_records,
                status=status,
                timezone_details=timezone_details,
            )
        )

    return CompatibilityResult(
        validation=validation,
        transitions=transitions,
    )


def print_compatibility_report(result):

    print("\nARTE VOYAGES")
    print("MULTI-COUNTRY ITINERARY COMPATIBILITY REPORT")
    print("=" * 55)

    print(result.validation.summary())

    print("\nFLIGHT CONNECTIVITY ANALYSIS")
    print("-" * 55)

    for transition in result.transitions:

        print(
            f"\n{transition.origin_city} -> "
            f"{transition.destination_city}"
        )

        print("Connection:", transition.connection_type)
        print("Status:", transition.status)

        for airport in transition.airport_results:
            print(
                f"  {airport['origin_airport']} -> "
                f"{airport['destination_airport']}: "
                f"{airport['connection_type']}"
            )

        print("\nTIMEZONE ANALYSIS")
        details = transition.timezone_details or {}

        print("Origin timezone:", details.get("origin_timezone"))
        print("Destination timezone:", details.get("destination_timezone"))
        print("Time difference:", details.get("direction"))
        print("Origin local time:", details.get("origin_local_time"))
        print("Destination local time:", details.get("destination_local_time"))
        print("Timezone status:", details.get("status"))

    print("\nOVERALL RESULT")
    print("-" * 55)

    if result.is_feasible:
        print("Historical connectivity found for all transitions.")
    else:
        print("One or more transitions have no historical route found.")

    print(
        "\nNote: Historical routes do not confirm current flight "
        "availability, schedules, visa eligibility or travel feasibility."
    )


if __name__ == "__main__":

    sample_itinerary = [
        {
            "city": "Paris",
            "country": "France",
            "duration_days": 3,
        },
        {
            "city": "Rome",
            "country": "Italy",
            "duration_days": 4,
        },
        {
            "city": "Dubai",
            "country": "United Arab Emirates",
            "duration_days": 5,
        },
    ]

    result = analyze_itinerary(sample_itinerary)

    print_compatibility_report(result)
