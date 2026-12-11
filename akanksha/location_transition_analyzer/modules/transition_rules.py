"""
Transition Rules Engine

Evaluates travel transitions against itinerary information
and individual or group traveller preferences.

Thresholds are prototype planning settings, not medical guidelines.
"""

from .transition_data import TransitionData
from .traveller_profile import TravelPartyProfile
from ..config import DEFAULT_RULES



def evaluate_transition(
    transition: TransitionData,
    party: TravelPartyProfile,
    rules: dict = None
) -> dict:

    settings = rules or DEFAULT_RULES
    findings = []

    # Rule 1: Transfer duration
    if transition.transfer_duration_hours is None:
        findings.append({
            "rule": "transfer_duration",
            "severity": "unknown",
            "message": "Transfer duration is unavailable."
        })

    elif transition.transfer_duration_hours > settings["long_transfer_hours"]:
        findings.append({
            "rule": "long_transfer",
            "severity": "warning",
            "message": (
                f"Long transfer detected: "
                f"{transition.transfer_duration_hours} hours."
            )
        })

    # Rule 2: Elevation change
    elevation_change = transition.get_elevation_change()

    if elevation_change is None:
        findings.append({
            "rule": "altitude",
            "severity": "unknown",
            "message": "Elevation information is incomplete."
        })

    elif elevation_change >= settings["large_elevation_gain_m"]:
        findings.append({
            "rule": "elevation_gain",
            "severity": "review",
            "message": (
                f"Elevation gain of {elevation_change} metres. "
                "Review altitude-related travel guidance and planning."
            )
        })

    # Rule 3: Individual rest requirements
    if transition.rest_time_available_hours is None:
        findings.append({
            "rule": "rest_availability",
            "severity": "unknown",
            "message": "Available rest time is unknown."
        })

    else:
        for traveller in party.travellers:
            required_hours = settings["rest_hours"][
                traveller.rest_preference
            ]

            if transition.rest_time_available_hours < required_hours:
                findings.append({
                    "rule": "insufficient_preferred_rest",
                    "severity": "warning",
                    "traveller_id": traveller.traveller_id,
                    "message": (
                        f"Available rest time is below the "
                        f"configured preference for "
                        f"{traveller.traveller_id}."
                    )
                })

    # Rule 4: Travel-style changes
    origin_style = transition.origin_travel_style
    destination_style = transition.destination_travel_style

    abrupt_changes = {
        ("busy_city", "remote_retreat"),
        ("remote_retreat", "busy_city"),
        ("busy_city", "mountain"),
        ("mountain", "busy_city"),
        ("adventure", "relaxed_city"),
        ("relaxed_city", "adventure")
    }

    if origin_style == "unknown" or destination_style == "unknown":
        findings.append({
            "rule": "travel_style",
            "severity": "unknown",
            "message": "Travel-style information is incomplete."
        })

    elif (origin_style, destination_style) in abrupt_changes:
        findings.append({
            "rule": "travel_style_change",
            "severity": "review",
            "message": (
                f"Significant travel-style change: "
                f"{origin_style} to {destination_style}."
            )
        })

    # Rule 5: Individual mobility considerations
    for traveller in party.travellers:
        if traveller.mobility_level == "limited":
            findings.append({
                "rule": "mobility_review",
                "severity": "review",
                "traveller_id": traveller.traveller_id,
                "message": (
                    "Review transport, walking requirements "
                    "and accessibility arrangements."
                )
            })

    # Group-level summary
    individual_findings = [
        item for item in findings
        if "traveller_id" in item
    ]

    affected_travellers = {
        item["traveller_id"]
        for item in individual_findings
    }

    rest_concerns = [
        item for item in individual_findings
        if item["rule"] == "insufficient_preferred_rest"
    ]

    mobility_concerns = [
        item for item in individual_findings
        if item["rule"] == "mobility_review"
    ]

    group_summary = {
        "total_travellers": party.get_traveller_count(),
        "travellers_with_individual_concerns": len(
            affected_travellers
        ),
        "travellers_needing_additional_preferred_rest": len({
            item["traveller_id"] for item in rest_concerns
        }),
        "travellers_requiring_mobility_review": len({
            item["traveller_id"] for item in mobility_concerns
        })
    }

    # Missing data remains visible
    missing_fields = transition.get_missing_fields()

    return {
        "route": f"{transition.origin} -> {transition.destination}",
        "traveller_count": party.get_traveller_count(),
        "findings": findings,
        "finding_count": len(findings),
        "group_summary": group_summary,
        "missing_data": missing_fields,
        "requires_review": any(
            item["severity"] in {"warning", "review", "unknown"}
            for item in findings
        )
    }


def evaluate_itinerary(transitions, party, rules=None):

    results = []

    for transition in transitions:
        result = evaluate_transition(
            transition=transition,
            party=party,
            rules=rules
        )
        results.append(result)

    return {
        "party_type": party.party_type,
        "traveller_count": party.get_traveller_count(),
        "total_transitions": len(results),
        "transitions_requiring_review": sum(
            1 for result in results
            if result["requires_review"]
        ),
        "transition_results": results
    }
