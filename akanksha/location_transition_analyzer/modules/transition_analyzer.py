"""
Transition Analyzer

Identifies consecutive destination pairs in an itinerary
and connects them with available transition data.
"""

from typing import Optional
from .transition_data import TransitionData


def analyze_itinerary(
    destinations: list[str],
    transition_data: Optional[list[TransitionData]] = None
) -> list[TransitionData]:

    if not destinations or len(destinations) < 2:
        raise ValueError(
            "An itinerary must contain at least two destinations."
        )

    cleaned_destinations = []

    for destination in destinations:
        if not isinstance(destination, str) or not destination.strip():
            raise ValueError("Every destination must have a valid name.")

        cleaned_destinations.append(destination.strip())

    transition_data = transition_data or []

    # Create a lookup using the exact origin-destination direction.
    transition_lookup = {}

    for record in transition_data:
        key = (
            record.origin.strip().lower(),
            record.destination.strip().lower()
        )

        if key in transition_lookup:
            raise ValueError(f"Duplicate transition data found: {key}")

        transition_lookup[key] = record

    analyzed_transitions = []

    # Identify every consecutive destination pair.
    for index in range(len(cleaned_destinations) - 1):

        origin = cleaned_destinations[index]
        destination = cleaned_destinations[index + 1]

        key = (origin.lower(), destination.lower())

        if key in transition_lookup:
            transition = transition_lookup[key]
        else:
            # Do not invent information when route data is unavailable.
            transition = TransitionData(
                origin=origin,
                destination=destination
            )

        analyzed_transitions.append(transition)

    return analyzed_transitions


def get_transition_summary(
    transitions: list[TransitionData]
) -> dict:

    return {
        "total_transitions": len(transitions),
        "transitions_with_complete_data": sum(
            1 for transition in transitions
            if not transition.get_missing_fields()
        ),
        "transitions_with_missing_data": sum(
            1 for transition in transitions
            if transition.get_missing_fields()
        ),
        "routes": [
            f"{transition.origin} → {transition.destination}"
            for transition in transitions
        ]
    }
