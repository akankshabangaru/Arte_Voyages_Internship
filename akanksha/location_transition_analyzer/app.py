"""
Arte Voyages - Location Transition Quality Analyzer
Standalone Streamlit Application
"""

import json
import streamlit as st
import pandas as pd

from location_transition_analyzer.modules.traveller_profile import (
    TravellerProfile,
    TravelPartyProfile,
)

from location_transition_analyzer.modules.transition_data import (
    TransitionData,
)

from location_transition_analyzer.modules.transition_analyzer import (
    analyze_itinerary,
)

from location_transition_analyzer.modules.transition_rules import (
    evaluate_itinerary,
)

from location_transition_analyzer.modules.transition_scorer import (
    score_itinerary,
)

from location_transition_analyzer.modules.recommendation_engine import (
    generate_consolidated_itinerary_recommendations,
)


st.set_page_config(
    page_title="Location Transition Quality Analyzer",
    layout="wide",
)


st.markdown(
    """
    <style>
    .stApp {
        background-color: #F7F5EF;
    }

    [data-testid="stSidebar"] {
        background-color: #173F35;
    }

    [data-testid="stSidebar"] * {
        color: #F7F5EF;
    }

    h1, h2, h3 {
        color: #173F35;
    }

    div[data-testid="stMetric"] {
        background-color: white;
        border: 1px solid #E4DFD2;
        padding: 15px;
        border-radius: 10px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


st.title("Location Transition Quality Analyzer")
st.caption("Arte Voyages | Personalized Travel Assessment")

st.info(
    "Evaluate travel transitions using individual traveller profiles, "
    "transfer details, rest preferences, and travel-style compatibility."
)


# ---------------------------------------------------------
# SIDEBAR
# ---------------------------------------------------------

with st.sidebar:
    st.markdown("## ARTE VOYAGES")
    st.caption("Travel Intelligence")
    st.divider()

    st.markdown("### Assessment Factors")
    st.write("- Transfer comfort")
    st.write("- Rest compatibility")
    st.write("- Travel-style compatibility")
    st.write("- Altitude-related review")
    st.write("- Individual mobility considerations")

    st.divider()
    st.caption("Location Transition Quality Analyzer | Version 1.0.0")


# ---------------------------------------------------------
# HELPER FUNCTIONS
# ---------------------------------------------------------

def parse_optional_number(value, field_name):
    value = value.strip()

    if not value:
        return None

    try:
        number = float(value)
    except ValueError:
        raise ValueError(f"{field_name} must be a valid number.")

    if number < 0:
        raise ValueError(f"{field_name} cannot be negative.")

    return number


def parse_destinations(value):
    destinations = [
        item.strip()
        for item in value.replace(",", "\n").splitlines()
        if item.strip()
    ]

    if len(destinations) < 2:
        raise ValueError("Enter at least two destinations.")

    if len({item.lower() for item in destinations}) != len(destinations):
        raise ValueError("Duplicate destinations are not allowed.")

    return destinations


def display_status(status):
    if status == "acceptable":
        st.success("Acceptable")
    elif status == "needs_improvement":
        st.error("Needs Improvement")
    else:
        st.warning("Insufficient Data")


def format_score(value):
    if value is None:
        return "Not available"
    return f"{value:.2f}/100"


# ---------------------------------------------------------
# SECTION 1: TRAVELLER INFORMATION
# ---------------------------------------------------------

st.header("1. Traveller Information")

party_type = st.selectbox(
    "Select travel party type",
    ["solo", "couple", "family", "group"],
    format_func=lambda value: value.title(),
)

if party_type == "solo":
    traveller_count = 1

elif party_type == "couple":
    traveller_count = 2

else:
    minimum_count = 2 if party_type == "family" else 3

    traveller_count = st.number_input(
        "Number of travellers",
        min_value=minimum_count,
        max_value=100,
        value=4,
        step=1,
    )

st.caption(
    "Every traveller has an independent profile. "
    "Individual concerns will be retained in group assessments."
)

travellers = []
profile_input_error = False

for index in range(int(traveller_count)):

    traveller_id = f"T{index + 1}"

    with st.expander(
        f"Traveller {index + 1} — {traveller_id}",
        expanded=(index == 0),
    ):

        col1, col2 = st.columns(2)

        with col1:

            age_text = st.text_input(
                "Age (optional)",
                key=f"age_{index}",
                placeholder="Leave blank if unknown",
            )

            mobility = st.selectbox(
                "Mobility level",
                ["unknown", "good", "moderate", "limited"],
                key=f"mobility_{index}",
            )

            fitness = st.selectbox(
                "Fitness level",
                ["unknown", "high", "moderate", "low"],
                key=f"fitness_{index}",
            )

            pace = st.selectbox(
                "Preferred travel pace",
                ["relaxed", "moderate", "active"],
                index=1,
                key=f"pace_{index}",
            )

        with col2:

            rest = st.selectbox(
                "Rest preference",
                ["frequent", "normal", "minimal"],
                index=1,
                key=f"rest_{index}",
            )

            altitude = st.selectbox(
                "Altitude experience",
                [
                    "unknown",
                    "experienced",
                    "some_experience",
                    "no_experience",
                ],
                key=f"altitude_{index}",
            )

            accessibility = st.multiselect(
                "Accessibility requirements",
                [
                    "Wheelchair access",
                    "Limited walking",
                    "Step-free access",
                    "Accessible transport",
                    "Other assistance",
                ],
                key=f"accessibility_{index}",
            )

            activities = st.multiselect(
                "Activity preferences",
                [
                    "Sightseeing",
                    "Adventure",
                    "Nature",
                    "Shopping",
                    "Relaxation",
                    "Cultural activities",
                    "Trekking",
                ],
                key=f"activities_{index}",
            )

        considerations = st.text_area(
            "Additional considerations (optional)",
            key=f"considerations_{index}",
            placeholder="Enter other relevant travel considerations.",
        )

        age = None

        if age_text.strip():
            try:
                age = int(age_text.strip())

                if not 1 <= age <= 119:
                    st.error("Age must be between 1 and 119.")
                    profile_input_error = True

            except ValueError:
                st.error("Please enter a valid whole-number age.")
                profile_input_error = True

        travellers.append(
            TravellerProfile(
                traveller_id=traveller_id,
                age=age,
                mobility_level=mobility,
                fitness_level=fitness,
                travel_pace=pace,
                rest_preference=rest,
                altitude_experience=altitude,
                accessibility_requirements=accessibility,
                activity_preferences=activities,
                additional_considerations=considerations,
            )
        )


# ---------------------------------------------------------
# SECTION 2: ITINERARY BUILDER
# ---------------------------------------------------------

st.divider()

st.header("2. Itinerary Builder")

destination_input = st.text_area(
    "Enter destinations in travel order",
    placeholder="Delhi\nManali\nLeh\nSrinagar",
    height=130,
    help="Enter one destination per line or separate destinations with commas.",
)

destinations = []

try:
    if destination_input.strip():
        destinations = parse_destinations(destination_input)

except ValueError as error:
    st.error(str(error))


if len(destinations) >= 2:

    st.markdown("#### Your Itinerary")

    route_columns = st.columns(
        min(len(destinations), 4)
    )

    for index, destination in enumerate(destinations):

        with route_columns[index % len(route_columns)]:
            st.markdown(f"**{index + 1}. {destination}**")

    st.markdown("#### Transition Details")

    for index in range(len(destinations) - 1):

        origin = destinations[index]
        destination = destinations[index + 1]

        with st.expander(
            f"{origin} → {destination}",
            expanded=(index == 0),
        ):

            st.caption(
                "Enter reliable information where available. "
                "Leave unknown values blank."
            )

            col1, col2 = st.columns(2)

            with col1:

                duration_text = st.text_input(
                    "Transfer duration (hours)",
                    key=f"duration_{index}",
                    placeholder="Example: 5.5",
                )

                transport = st.selectbox(
                    "Transport mode",
                    [
                        "unknown",
                        "flight",
                        "road",
                        "train",
                        "bus",
                        "boat",
                        "mixed",
                    ],
                    key=f"transport_{index}",
                )

                origin_elevation_text = st.text_input(
                    f"{origin} elevation (metres)",
                    key=f"origin_elevation_{index}",
                    placeholder="Optional",
                )

                origin_style = st.selectbox(
                    f"{origin} travel style",
                    [
                        "unknown",
                        "busy_city",
                        "relaxed_city",
                        "mountain",
                        "remote_retreat",
                        "adventure",
                        "beach",
                        "countryside",
                    ],
                    key=f"origin_style_{index}",
                )

            with col2:

                rest_text = st.text_input(
                    "Rest time available after arrival (hours)",
                    key=f"rest_time_{index}",
                    placeholder="Example: 12",
                )

                difficulty = st.selectbox(
                    "Transfer difficulty",
                    [
                        "unknown",
                        "easy",
                        "moderate",
                        "difficult",
                    ],
                    key=f"difficulty_{index}",
                )

                destination_elevation_text = st.text_input(
                    f"{destination} elevation (metres)",
                    key=f"destination_elevation_{index}",
                    placeholder="Optional",
                )

                destination_style = st.selectbox(
                    f"{destination} travel style",
                    [
                        "unknown",
                        "busy_city",
                        "relaxed_city",
                        "mountain",
                        "remote_retreat",
                        "adventure",
                        "beach",
                        "countryside",
                    ],
                    key=f"destination_style_{index}",
                )

            data_source = st.text_input(
                "Data source",
                key=f"data_source_{index}",
                placeholder="Example: Official transport schedule",
            )

            confidence = st.selectbox(
                "Data confidence",
                ["unknown", "high", "medium", "low"],
                key=f"confidence_{index}",
            )


# ---------------------------------------------------------
# SECTION 3: RUN ANALYSIS
# ---------------------------------------------------------

st.divider()

st.header("3. Analyze Itinerary")

st.caption(
    "The analyzer uses the existing traveller profile, "
    "transition evaluation, scoring, and recommendation modules."
)

analyze_button = st.button(
    "Analyze Travel Transitions",
    type="primary",
    use_container_width=True,
)


if analyze_button:

    try:

        if profile_input_error:
            raise ValueError(
                "Please correct the traveller profile errors."
            )

        if len(destinations) < 2:
            raise ValueError(
                "Please enter at least two destinations."
            )

        # Create travel party
        party = TravelPartyProfile(
            party_type=party_type,
            travellers=travellers,
        )

        # Build transition records
        transition_records = []

        for index in range(len(destinations) - 1):

            origin = destinations[index]
            destination = destinations[index + 1]

            duration = parse_optional_number(
                st.session_state.get(f"duration_{index}", ""),
                "Transfer duration",
            )

            origin_elevation = parse_optional_number(
                st.session_state.get(
                    f"origin_elevation_{index}", ""
                ),
                "Origin elevation",
            )

            destination_elevation = parse_optional_number(
                st.session_state.get(
                    f"destination_elevation_{index}", ""
                ),
                "Destination elevation",
            )

            rest_time = parse_optional_number(
                st.session_state.get(f"rest_time_{index}", ""),
                "Rest time",
            )

            transition_records.append(
                TransitionData(
                    origin=origin,
                    destination=destination,
                    transfer_duration_hours=duration,
                    transport_mode=st.session_state.get(
                        f"transport_{index}", "unknown"
                    ),
                    origin_elevation_m=origin_elevation,
                    destination_elevation_m=destination_elevation,
                    origin_travel_style=st.session_state.get(
                        f"origin_style_{index}", "unknown"
                    ),
                    destination_travel_style=st.session_state.get(
                        f"destination_style_{index}", "unknown"
                    ),
                    transfer_difficulty=st.session_state.get(
                        f"difficulty_{index}", "unknown"
                    ),
                    rest_time_available_hours=rest_time,
                    data_source=(
                        st.session_state.get(
                            f"data_source_{index}", ""
                        ).strip() or "not_available"
                    ),
                    confidence=st.session_state.get(
                        f"confidence_{index}", "unknown"
                    ),
                )
            )

        # Analyze consecutive destinations
        transitions = analyze_itinerary(
            destinations,
            transition_data=transition_records,
        )

        # Evaluate transition findings
        evaluation_result = evaluate_itinerary(
            transitions,
            party,
        )

        # Calculate scores
        scoring_result = score_itinerary(
            transitions,
            party,
        )

        # Generate recommendations
        recommendation_result = (
            generate_consolidated_itinerary_recommendations(
                evaluation_result,
                scoring_result,
            )
        )

        # Save results
        st.session_state["analysis_results"] = {
            "party": party.to_dict(),
            "transitions": [
                transition.to_dict()
                for transition in transitions
            ],
            "evaluation": evaluation_result,
            "scoring": scoring_result,
            "recommendations": recommendation_result,
        }

        st.success(
            "Travel transition analysis completed successfully."
        )

    except Exception as error:

        st.error(
            f"Unable to complete the analysis: {error}"
        )


# ---------------------------------------------------------
# SECTION 4: RESULTS DASHBOARD
# ---------------------------------------------------------

if "analysis_results" in st.session_state:

    results = st.session_state["analysis_results"]

    evaluation = results["evaluation"]
    scoring = results["scoring"]
    recommendations = results["recommendations"]

    st.divider()
    st.header("4. Analysis Results")

    # Overall assessment
    overall_status = scoring.get(
        "acceptance_status",
        "insufficient_data"
    )

    st.subheader("Overall Itinerary Assessment")

    status_labels = {
        "acceptable": "Acceptable",
        "needs_improvement": "Needs Improvement",
        "insufficient_data": "Insufficient Data",
    }

    status_label = status_labels.get(
        overall_status,
        overall_status.replace("_", " ").title()
    )

    if overall_status == "acceptable":
        st.success(f"Overall Status: {status_label}")

    elif overall_status == "needs_improvement":
        st.error(f"Overall Status: {status_label}")

    else:
        st.warning(f"Overall Status: {status_label}")

    # Summary metrics
    metric1, metric2, metric3 = st.columns(3)

    metric1.metric(
        "Travellers",
        scoring.get("traveller_count", 0)
    )

    metric2.metric(
        "Transitions",
        scoring.get("total_transitions", 0)
    )

    metric3.metric(
        "Total Recommendations",
        recommendations.get("total_recommendations", 0)
    )

    st.caption(
        "Scores represent planning assessments based on the "
        "information provided. They are not medical assessments "
        "or guarantees of travel comfort."
    )

    # Transition-wise scores
    st.subheader("Transition-wise Score Summary")

    transition_scores = scoring.get(
        "transition_scores", []
    )

    if transition_scores:

        score_rows = []

        for item in transition_scores:

            score_rows.append({
                "Route": item.get("route"),
                "Group Average": (
                    format_score(
                        item.get("group_average_score")
                    )
                ),
                "Lowest Individual": (
                    format_score(
                        item.get("lowest_individual_score")
                    )
                ),
                "Highest Individual": (
                    format_score(
                        item.get("highest_individual_score")
                    )
                ),
                "Scored Travellers": item.get(
                    "scored_travellers", 0
                ),
                "Unscored Travellers": item.get(
                    "unscored_travellers", 0
                ),
                "Status": status_labels.get(
                    item.get("acceptance_status"),
                    item.get("acceptance_status")
                ),
            })

        st.dataframe(
            pd.DataFrame(score_rows),
            use_container_width=True,
            hide_index=True,
        )

    # Individual traveller scores
    st.subheader("Individual Traveller Assessment")

    for index, item in enumerate(transition_scores):

        with st.expander(
            f"Transition {index + 1}: {item.get('route')}",
            expanded=True,
        ):

            for traveller in item.get(
                "individual_scores", []
            ):

                st.markdown(
                    f"**Traveller: {traveller.get('traveller_id', 'Unknown')}**"
                )

                traveller_score = traveller.get(
                    "overall_score"
                )

                score_col, category_col, status_col = st.columns(3)

                score_col.metric(
                    "Overall Score",
                    format_score(traveller_score)
                )

                category_col.metric(
                    "Category",
                    traveller.get("category", "Not available")
                )

                status_col.metric(
                    "Status",
                    status_labels.get(
                        traveller.get("acceptance_status"),
                        traveller.get("acceptance_status")
                    )
                )

                factor_scores = traveller.get(
                    "factor_scores", {}
                )

                st.markdown("**Factor-wise Scores**")

                factor_rows = [
                    {
                        "Factor": "Transfer Comfort",
                        "Score": format_score(
                            factor_scores.get("transfer_comfort")
                        ),
                    },
                    {
                        "Factor": "Rest Compatibility",
                        "Score": format_score(
                            factor_scores.get("rest_compatibility")
                        ),
                    },
                    {
                        "Factor": "Travel Style Compatibility",
                        "Score": format_score(
                            factor_scores.get(
                                "travel_style_compatibility"
                            )
                        ),
                    },
                ]

                st.dataframe(
                    pd.DataFrame(factor_rows),
                    use_container_width=True,
                    hide_index=True,
                )

                st.caption(
                    "Data completeness: "
                    f"{traveller.get('data_completeness_percent', 0)}%"
                )

                unscored_factors = traveller.get(
                    "unscored_factors", []
                )

                if unscored_factors:
                    st.warning(
                        "Factors without sufficient data: "
                        + ", ".join(unscored_factors)
                    )

                altitude_note = traveller.get("altitude_note")

                if altitude_note:
                    st.info(altitude_note)

                st.divider()

    # Evaluation findings
    st.subheader("Transition Findings")

    evaluation_results = evaluation.get(
        "transition_results", []
    )

    for index, item in enumerate(evaluation_results):

        with st.expander(
            f"Findings {index + 1}: {item.get('route')}",
            expanded=False,
        ):

            findings = item.get("findings", [])

            if findings:

                for finding in findings:

                    if isinstance(finding, dict):

                        severity = finding.get(
                            "severity", "information"
                        )

                        message = finding.get(
                            "message",
                            finding.get(
                                "description",
                                str(finding)
                            )
                        )

                        if severity in {"warning", "review"}:
                            st.warning(message)

                        elif severity == "unknown":
                            st.info(message)

                        else:
                            st.write(message)

                    else:
                        st.write(str(finding))

            else:
                st.success("No evaluation findings recorded.")

            missing_data = item.get("missing_data", [])

            if missing_data:
                st.warning(
                    "Missing transition information: "
                    + ", ".join(
                        str(field) for field in missing_data
                    )
                )

    # Recommendations
    st.subheader("Consolidated Recommendations")

    transition_reports = recommendations.get(
        "transition_reports", []
    )

    for index, report in enumerate(transition_reports):

        with st.expander(
            f"Recommendations {index + 1}: {report.get('route')}",
            expanded=True,
        ):

            report_recommendations = report.get(
                "recommendations", []
            )

            if report_recommendations:

                for recommendation in report_recommendations:

                    if isinstance(recommendation, dict):

                        message = recommendation.get(
                            "message",
                            recommendation.get(
                                "recommendation",
                                str(recommendation)
                            )
                        )

                        st.markdown(f"- {message}")

                    else:
                        st.markdown(
                            f"- {recommendation}"
                        )

            else:
                st.success(
                    "No additional recommendations recorded."
                )

    # JSON report download
    st.divider()
    st.subheader("Download Analysis Report")

    report_json = json.dumps(
        results,
        indent=4,
        default=str,
    )

    st.download_button(
        label="Download Full Analysis Report (JSON)",
        data=report_json,
        file_name="Location_Transition_Analysis_Report.json",
        mime="application/json",
        use_container_width=True,
    )
