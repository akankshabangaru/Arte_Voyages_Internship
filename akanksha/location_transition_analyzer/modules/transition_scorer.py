"""
Transition Scoring Engine

Calculates individual traveller comfort scores and group summaries.

Scores are prototype planning indicators, not medical or safety assessments.
Only factors with sufficient information are included in the score.
"""

from .transition_data import TransitionData
from .traveller_profile import TravelPartyProfile
from ..config import (
    DEFAULT_RULES,
    SCORING_WEIGHTS,
    TRANSFER_SCORE_THRESHOLDS,
    SCORE_CATEGORIES,
    MINIMUM_ACCEPTABLE_SCORE,
)


# Weights for the factors currently supported by available data.

def calculate_transfer_score(transition):

    duration = transition.transfer_duration_hours

    if duration is None:
        return None

    if duration <= TRANSFER_SCORE_THRESHOLDS["short_hours"]:
        return 100

    if duration <= TRANSFER_SCORE_THRESHOLDS["moderate_hours"]:
        return 75

    return 45


def calculate_rest_score(transition, traveller, rules=None):

    available = transition.rest_time_available_hours

    if available is None:
        return None

    settings = rules or DEFAULT_RULES

    required = settings["rest_hours"][traveller.rest_preference]

    if available >= required:
        return 100

    return round((available / required) * 100, 2)


def calculate_style_score(transition):

    origin = transition.origin_travel_style
    destination = transition.destination_travel_style

    if origin == "unknown" or destination == "unknown":
        return None

    if origin == destination:
        return 100

    abrupt_changes = {
        ("busy_city", "remote_retreat"),
        ("remote_retreat", "busy_city"),
        ("busy_city", "mountain"),
        ("mountain", "busy_city"),
        ("adventure", "relaxed_city"),
        ("relaxed_city", "adventure")
    }

    if (origin, destination) in abrupt_changes:
        return 50

    return 75


def score_individual_traveller(
    transition,
    traveller,
    rules=None
):

    factor_scores = {
        "transfer_comfort": calculate_transfer_score(transition),
        "rest_compatibility": calculate_rest_score(
            transition, traveller, rules
        ),
        "travel_style_compatibility": calculate_style_score(transition)
    }

    available_factors = {
        name: score
        for name, score in factor_scores.items()
        if score is not None
    }

    available_weight = sum(
        SCORING_WEIGHTS[name]
        for name in available_factors
    )

    if available_weight == 0:
        overall_score = None
    else:
        weighted_total = sum(
            score * SCORING_WEIGHTS[name]
            for name, score in available_factors.items()
        )

        overall_score = round(
            weighted_total / available_weight, 2
        )

    data_completeness = round(
        (available_weight / sum(SCORING_WEIGHTS.values())) * 100,
        2
    )

    if overall_score is None:
        category = "insufficient_data"
        acceptance_status = "insufficient_data"
    elif overall_score >= SCORE_CATEGORIES["smooth"]:
        category = "smooth"
        acceptance_status = "acceptable"
    elif overall_score >= SCORE_CATEGORIES["moderate"]:
        category = "moderate"
        acceptance_status = "acceptable"
    elif overall_score >= SCORE_CATEGORIES["difficult"]:
        category = "difficult"
        acceptance_status = "acceptable"
    else:
        category = "needs_improvement"
        acceptance_status = "needs_improvement"

    return {
        "traveller_id": traveller.traveller_id,
        "overall_score": overall_score,
        "category": category,
        "acceptance_status": acceptance_status,
        "factor_scores": factor_scores,
        "data_completeness_percent": data_completeness,
        "unscored_factors": [
            name
            for name, score in factor_scores.items()
            if score is None
        ],
        "altitude_score": None,
        "altitude_note": (
            "Not scored: elevation information alone cannot "
            "determine individual acclimatisation requirements."
        )
    }


def score_transition(
    transition: TransitionData,
    party: TravelPartyProfile,
    rules=None
):

    individual_scores = [
        score_individual_traveller(
            transition,
            traveller,
            rules
        )
        for traveller in party.travellers
    ]

    valid_scores = [
        item["overall_score"]
        for item in individual_scores
        if item["overall_score"] is not None
    ]

    if valid_scores:
        average_score = round(
            sum(valid_scores) / len(valid_scores), 2
        )
        lowest_score = min(valid_scores)
        highest_score = max(valid_scores)
    else:
        average_score = None
        lowest_score = None
        highest_score = None

    individual_statuses = [
        item["acceptance_status"]
        for item in individual_scores
    ]

    if "needs_improvement" in individual_statuses:
        acceptance_status = "needs_improvement"
    elif "insufficient_data" in individual_statuses:
        acceptance_status = "insufficient_data"
    else:
        acceptance_status = "acceptable"

    return {
        "route": f"{transition.origin} -> {transition.destination}",
        "acceptance_status": acceptance_status,
        "party_type": party.party_type,
        "traveller_count": party.get_traveller_count(),
        "group_average_score": average_score,
        "lowest_individual_score": lowest_score,
        "highest_individual_score": highest_score,
        "individual_scores": individual_scores,
        "scored_travellers": len(valid_scores),
        "unscored_travellers": (
            len(individual_scores) - len(valid_scores)
        ),
        "missing_transition_data": transition.get_missing_fields()
    }


def score_itinerary(transitions, party, rules=None):

    results = [
        score_transition(transition, party, rules)
        for transition in transitions
    ]

    transition_statuses = [
        item["acceptance_status"]
        for item in results
    ]

    if not transition_statuses:
        acceptance_status = "insufficient_data"
    elif "needs_improvement" in transition_statuses:
        acceptance_status = "needs_improvement"
    elif "insufficient_data" in transition_statuses:
        acceptance_status = "insufficient_data"
    else:
        acceptance_status = "acceptable"

    return {
        "party_type": party.party_type,
        "traveller_count": party.get_traveller_count(),
        "total_transitions": len(results),
        "acceptance_status": acceptance_status,
        "transition_scores": results
    }
