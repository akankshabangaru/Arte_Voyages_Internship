"""
C1 Location Transition Quality Analyzer
Core module exports.
"""

from .traveller_profile import (
    TravellerProfile,
    TravelPartyProfile,
)

from .transition_data import TransitionData

from .transition_analyzer import (
    analyze_itinerary,
    get_transition_summary,
)

from .transition_rules import (
    evaluate_transition,
    evaluate_itinerary,
)

from .transition_scorer import (
    score_transition,
    score_itinerary,
)

from .recommendation_engine import (
    generate_recommendations,
    generate_score_improvement_recommendations,
    generate_itinerary_recommendations,
    generate_consolidated_itinerary_recommendations,
)


__all__ = [
    "TravellerProfile",
    "TravelPartyProfile",
    "TransitionData",
    "analyze_itinerary",
    "get_transition_summary",
    "evaluate_transition",
    "evaluate_itinerary",
    "score_transition",
    "score_itinerary",
    "generate_recommendations",
    "generate_itinerary_recommendations",
    "generate_score_improvement_recommendations",
    "generate_consolidated_itinerary_recommendations",
]
