
"""
Transition Recommendation Engine

Generates practical planning suggestions from transition findings
and individual traveller scores.

Recommendations are advisory and depend on available itinerary data.
"""


RECOMMENDATION_RULES = {
    "long_transfer": {
        "priority": "medium",
        "title": "Long transfer requires attention",
        "recommendation": (
            "This journey involves a long transfer. Check whether "
            "a suitable break, a more comfortable transport option, "
            "or additional recovery time can be included."
        )
    },
    "elevation_gain": {
        "priority": "high",
        "title": "Review the elevation change",
        "recommendation": (
            "There is a significant elevation change between these "
            "destinations. Review reliable altitude-related travel "
            "guidance and consider whether the itinerary needs adjustment."
        )
    },
    "insufficient_preferred_rest": {
        "priority": "medium",
        "title": "Allow more time for rest",
        "recommendation": (
            "The available rest time is shorter than the traveller's "
            "preferred rest period. If possible, allow more time to rest "
            "before continuing to the next destination."
        )
    },
    "mobility_review": {
        "priority": "high",
        "title": "Check accessibility arrangements",
        "recommendation": (
            "Review walking distances, steps, transport access and "
            "transfer arrangements. Confirm that suitable accessibility "
            "support is available for this traveller."
        )
    },
    "travel_style_change": {
        "priority": "medium",
        "title": "Plan for the change in travel style",
        "recommendation": (
            "The travel style changes between these destinations. "
            "Consider a gradual transition or a lighter activity schedule "
            "after arriving."
        )
    },
    "transfer_duration": {
        "priority": "information",
        "title": "Transfer duration needs confirmation",
        "recommendation": (
            "The transfer duration is not available. Add a reliable "
            "estimated travel time before assessing this transition."
        )
    },
    "altitude": {
        "priority": "information",
        "title": "Elevation details are missing",
        "recommendation": (
            "Elevation details are incomplete. Add reliable elevation "
            "information for both destinations to review the change."
        )
    },
    "rest_availability": {
        "priority": "information",
        "title": "Rest time needs confirmation",
        "recommendation": (
            "The available rest time between destinations is unknown. "
            "Confirm how much time the traveller has to rest."
        )
    },
    "travel_style": {
        "priority": "information",
        "title": "Travel-style details are missing",
        "recommendation": (
            "Add the travel style of both destinations so the change "
            "in pace and activities can be assessed."
        )
    }
}


SCORE_IMPROVEMENT_RULES = {
    "transfer_comfort": {
        "priority": "medium",
        "title": "Make the transfer more comfortable",
        "recommendation": (
            "Consider a more comfortable transfer option, suitable "
            "breaks, or a less demanding travel arrangement."
        )
    },
    "rest_compatibility": {
        "priority": "medium",
        "title": "Allow more recovery time",
        "recommendation": (
            "Consider extending the rest period so it better matches "
            "this traveller's stated rest preference."
        )
    },
    "travel_style_compatibility": {
        "priority": "medium",
        "title": "Make the activity transition smoother",
        "recommendation": (
            "Consider a gradual change in activities or a lighter "
            "schedule after reaching the next destination."
        )
    }
}


def generate_recommendations(transition_result):

    recommendations = []
    seen_keys = set()

    for finding in transition_result.get("findings", []):

        rule = finding["rule"]

        if rule not in RECOMMENDATION_RULES:
            continue

        traveller_id = finding.get("traveller_id")
        recommendation_key = (rule, traveller_id)

        if recommendation_key in seen_keys:
            continue

        recommendation_rule = RECOMMENDATION_RULES[rule]

        recommendation = {
            "rule": rule,
            "priority": recommendation_rule["priority"],
            "title": recommendation_rule["title"],
            "recommendation": recommendation_rule["recommendation"]
        }

        if traveller_id is not None:
            recommendation["traveller_id"] = traveller_id

        recommendations.append(recommendation)
        seen_keys.add(recommendation_key)

    return {
        "route": transition_result.get("route"),
        "acceptance_status": transition_result.get(
            "acceptance_status", "not_evaluated"
        ),
        "recommendation_count": len(recommendations),
        "recommendations": recommendations
    }


def generate_score_improvement_recommendations(score_result):

    recommendations = []
    seen_keys = set()

    for traveller in score_result.get("individual_scores", []):

        traveller_id = traveller.get("traveller_id")
        overall_score = traveller.get("overall_score")

        if overall_score is None or overall_score >= 60:
            continue

        for factor, factor_score in traveller.get(
            "factor_scores", {}
        ).items():

            if factor_score is None or factor_score >= 60:
                continue

            if factor not in SCORE_IMPROVEMENT_RULES:
                continue

            recommendation_key = (factor, traveller_id)

            if recommendation_key in seen_keys:
                continue

            rule = SCORE_IMPROVEMENT_RULES[factor]

            recommendations.append({
                "rule": factor,
                "priority": rule["priority"],
                "title": rule["title"],
                "recommendation": rule["recommendation"],
                "traveller_id": traveller_id,
                "factor_score": factor_score,
                "traveller_overall_score": overall_score
            })

            seen_keys.add(recommendation_key)

    return {
        "route": score_result.get("route"),
        "acceptance_status": score_result.get(
            "acceptance_status", "not_evaluated"
        ),
        "recommendation_count": len(recommendations),
        "recommendations": recommendations
    }


def generate_itinerary_recommendations(itinerary_result):

    transition_recommendations = []

    for transition in itinerary_result.get(
        "transition_results", []
    ):

        result = generate_recommendations(transition)
        transition_recommendations.append(result)

    total_recommendations = sum(
        item["recommendation_count"]
        for item in transition_recommendations
    )

    return {
        "party_type": itinerary_result.get("party_type"),
        "traveller_count": itinerary_result.get("traveller_count"),
        "total_transitions": itinerary_result.get("total_transitions"),
        "total_recommendations": total_recommendations,
        "transition_recommendations": transition_recommendations
    }

def generate_consolidated_itinerary_recommendations(
    evaluation_result,
    scoring_result
):
    """
    Combines transition findings and individual score-based
    improvement recommendations into one itinerary report.
    """

    evaluation_transitions = {
        item.get("route"): item
        for item in evaluation_result.get("transition_results", [])
    }

    scoring_transitions = scoring_result.get(
        "transition_scores", []
    )

    transition_reports = []

    for score_result in scoring_transitions:

        route = score_result.get("route")

        evaluation = evaluation_transitions.get(
            route, {"route": route, "findings": []}
        )

        finding_result = generate_recommendations(evaluation)

        score_recommendation_result = (
            generate_score_improvement_recommendations(
                score_result
            )
        )

        combined_recommendations = (
            finding_result["recommendations"]
            + score_recommendation_result["recommendations"]
        )

        transition_reports.append({
            "route": route,
            "acceptance_status": score_result.get(
                "acceptance_status", "insufficient_data"
            ),
            "group_average_score": score_result.get(
                "group_average_score"
            ),
            "finding_recommendations": (
                finding_result["recommendations"]
            ),
            "score_improvement_recommendations": (
                score_recommendation_result["recommendations"]
            ),
            "recommendations": combined_recommendations,
            "recommendation_count": len(combined_recommendations)
        })

    total_recommendations = sum(
        item["recommendation_count"]
        for item in transition_reports
    )

    return {
        "party_type": scoring_result.get("party_type"),
        "traveller_count": scoring_result.get("traveller_count"),
        "total_transitions": scoring_result.get("total_transitions"),
        "acceptance_status": scoring_result.get(
            "acceptance_status", "insufficient_data"
        ),
        "total_recommendations": total_recommendations,
        "transition_reports": transition_reports
    }
