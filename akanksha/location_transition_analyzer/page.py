"""
Arte Voyages - Location Transition Quality Analyzer
Reusable Streamlit Page
"""

import json
import streamlit as st
import csv
import pandas as pd
import re
from io import BytesIO, StringIO
from pypdf import PdfReader
from docx import Document


from akanksha.location_transition_analyzer.modules.traveller_profile import (
    TravellerProfile,
    TravelPartyProfile,
)

from akanksha.location_transition_analyzer.modules.transition_data import (
    TransitionData,
)

from akanksha.location_transition_analyzer.modules.transition_analyzer import (
    analyze_itinerary,
)

from akanksha.location_transition_analyzer.modules.transition_rules import (
    evaluate_itinerary,
)

from akanksha.location_transition_analyzer.modules.transition_scorer import (
    score_itinerary,
)

from akanksha.location_transition_analyzer.modules.recommendation_engine import (
    generate_consolidated_itinerary_recommendations,
)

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


def extract_itinerary_text(uploaded_file):
    file_name = uploaded_file.name.lower()

    try:
        if file_name.endswith(".pdf"):
            pdf = PdfReader(BytesIO(uploaded_file.getvalue()))

            text = "\n".join(
                page.extract_text() or ""
                for page in pdf.pages
            )

        elif file_name.endswith(".docx"):
            document = Document(
                BytesIO(uploaded_file.getvalue())
            )

            text = "\n".join(
                paragraph.text
                for paragraph in document.paragraphs
            )

            # Also extract text from tables
            for table in document.tables:
                for row in table.rows:
                    text += "\n" + " | ".join(
                        cell.text for cell in row.cells
                    )

        elif file_name.endswith(".txt"):
            text = uploaded_file.getvalue().decode(
                "utf-8",
                errors="replace",
            )

        else:
            raise ValueError(
                "Unsupported file format. Upload PDF, DOCX or TXT."
            )

        if not text.strip():
            raise ValueError(
                "No readable text was found in this document. "
                "Scanned PDFs may require OCR."
            )

        return text

    except ValueError:
        raise

    except Exception as error:
        raise ValueError(
            f"Could not read the uploaded document: {error}"
        )




def parse_itinerary_csv(uploaded_file):
    """Extract itinerary information from a structured CSV file."""

    text = uploaded_file.getvalue().decode("utf-8-sig")
    reader = csv.DictReader(StringIO(text))

    if not reader.fieldnames or "record_type" not in reader.fieldnames:
        raise ValueError(
            "CSV must contain a record_type column."
        )

    data = {
        "party_type": None,
        "traveller_count": None,
        "destinations": [],
        "travellers": [],
        "transitions": [],
    }
    itinerary_record_found = False

    for row in reader:
        record_type = (row.get("record_type") or "").strip().lower()

        if not record_type:
            continue

        if record_type == "itinerary":
            if itinerary_record_found:
                raise ValueError(
                    "CSV must contain only one itinerary record."
                )
            itinerary_record_found = True

            party = (row.get("party_type") or "").strip().lower()
            if party:
                if party not in ["solo", "couple", "family", "group"]:
                    raise ValueError("Invalid party_type in CSV.")
                data["party_type"] = party

            count = (row.get("traveller_count") or "").strip()
            if count:
                try:
                    count = int(count)
                except ValueError:
                    raise ValueError(
                        "traveller_count must be a whole number."
                    )
                if not 1 <= count <= 100:
                    raise ValueError(
                        "traveller_count must be between 1 and 100."
                    )
                data["traveller_count"] = count

            destinations = (row.get("destinations") or "").strip()
            if destinations:
                data["destinations"] = [
                    item.strip()
                    for item in destinations.split("|")
                    if item.strip()
                ]

        elif record_type == "traveller":
            number = (row.get("traveller_number") or "").strip()
            if not number:
                raise ValueError(
                    "Every traveller row needs a traveller_number."
                )

            try:
                traveller_number = int(number)
            except ValueError:
                raise ValueError(
                    "traveller_number must be a whole number."
                )

            if traveller_number < 1 or traveller_number > 100:
                raise ValueError(
                    "traveller_number must be between 1 and 100."
                )

            if (
                data["traveller_count"] is not None
                and traveller_number > data["traveller_count"]
            ):
                raise ValueError(
                    "Traveller number cannot exceed traveller_count."
                )

            if any(
                item["traveller_number"] == traveller_number
                for item in data["travellers"]
            ):
                raise ValueError(
                    f"Duplicate traveller number {traveller_number} in CSV."
                )

            profile = {"traveller_number": traveller_number}

            for field in [
                "age", "mobility", "fitness", "rest", "altitude"
            ]:
                value = (row.get(field) or "").strip()
                if value:
                    profile[field] = (
                        int(value) if field == "age" else value.lower()
                    )

            data["travellers"].append(profile)

        elif record_type == "transition":
            origin = (row.get("origin") or "").strip()
            destination = (row.get("destination") or "").strip()

            if not origin or not destination:
                raise ValueError(
                    "Every transition row needs an origin and destination."
                )

            transition = {
                "origin": origin,
                "destination": destination,
            }

            numeric_fields = [
                "duration", "rest_time",
                "origin_elevation", "destination_elevation"
            ]

            text_fields = [
                "transport", "difficulty",
                "origin_style", "destination_style"
            ]

            for field in numeric_fields:
                value = (row.get(field) or "").strip()
                if value:
                    number = float(value)
                    if number < 0:
                        raise ValueError(
                            f"{field} cannot be negative in the CSV."
                        )
                    transition[field] = number

            for field in text_fields:
                value = (row.get(field) or "").strip()
                if value:
                    transition[field] = value.lower()

            data["transitions"].append(transition)

        else:
            raise ValueError(
                f"Unknown record_type '{record_type}'. Use itinerary, "
                "traveller or transition."
            )

    if not data["destinations"] and data["transitions"]:
        data["destinations"] = [
            data["transitions"][0]["origin"]
        ] + [
            transition["destination"]
            for transition in data["transitions"]
        ]

    if len(data["destinations"]) < 2:
        raise ValueError(
            "CSV must provide at least two destinations."
        )

    if data["transitions"]:
        expected_pairs = [
            (data["destinations"][i], data["destinations"][i + 1])
            for i in range(len(data["destinations"]) - 1)
        ]

        actual_pairs = [
            (item["origin"], item["destination"])
            for item in data["transitions"]
        ]

        if actual_pairs != expected_pairs:
            raise ValueError(
                "CSV transitions must connect every consecutive "
                "destination in the same order. Please check the "
                "origin and destination columns."
            )

    return data


def parse_itinerary_text(text):
    """Extract explicitly labelled itinerary information."""

    data = {
        "party_type": None,
        "traveller_count": None,
        "destinations": [],
        "travellers": [],
        "transitions": [],
    }

    def find_value(pattern):
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        return match.group(1).strip() if match else None

    party = find_value(
        r"^\s*Party\s*type\s*:\s*(solo|couple|family|group)\s*$"
    )
    if party:
        data["party_type"] = party.lower()

    count = find_value(r"^\s*Number\s*of\s*travellers\s*:\s*(\d+)")
    if count:
        data["traveller_count"] = int(count)

    destination_block = re.search(
        r"Destinations\s*:\s*(.*?)(?=\n\s*(?:Traveller\s*\d+\s*:|"
        r"Transition\s*:|$))",
        text,
        re.IGNORECASE | re.DOTALL,
    )

    if destination_block:
        data["destinations"] = [
            line.strip(" \t-*0123456789.")
            for line in destination_block.group(1).splitlines()
            if line.strip(" \t-*0123456789.")
        ]

    traveller_blocks = re.findall(
        r"Traveller\s*(\d+)\s*:\s*(.*?)(?=\n\s*Traveller\s*\d+\s*:|"
        r"\n\s*Transition\s*:|$)",
        text,
        re.IGNORECASE | re.DOTALL,
    )

    for traveller_number, block in traveller_blocks:
        profile = {"traveller_number": int(traveller_number)}

        fields = {
            "age": r"Age\s*:\s*(\d+)",
            "mobility": r"Mobility\s*:\s*([^\n]+)",
            "fitness": r"Fitness\s*:\s*([^\n]+)",
            "rest": r"Rest\s*preference\s*:\s*([^\n]+)",
            "altitude": r"Altitude\s*experience\s*:\s*([^\n]+)",
        }

        for field, pattern in fields.items():
            match = re.search(pattern, block, re.IGNORECASE)
            if match:
                profile[field] = (
                    int(match.group(1))
                    if field == "age"
                    else match.group(1).strip().lower()
                )

        data["travellers"].append(profile)

    transition_blocks = re.findall(
        r"Transition\s*:\s*(.*?)\s*->\s*(.*?)\s*\n(.*?)(?="
        r"\n\s*Transition\s*:|$)",
        text,
        re.IGNORECASE | re.DOTALL,
    )

    for origin, destination, block in transition_blocks:
        transition = {
            "origin": origin.strip(),
            "destination": destination.strip(),
        }

        fields = {
            "duration": r"Transfer\s*duration\s*:\s*([\d.]+)",
            "transport": r"Transport\s*mode\s*:\s*([^\n]+)",
            "rest_time": r"Rest\s*time\s*:\s*([\d.]+)",
            "difficulty": r"Transfer\s*difficulty\s*:\s*([^\n]+)",
            "origin_elevation": r"Origin\s*elevation\s*:\s*([\d.]+)",
            "destination_elevation": (
                r"Destination\s*elevation\s*:\s*([\d.]+)"
            ),
            "origin_style": r"Origin\s*travel\s*style\s*:\s*([^\n]+)",
            "destination_style": (
                r"Destination\s*travel\s*style\s*:\s*([^\n]+)"
            ),
        }

        for field, pattern in fields.items():
            match = re.search(pattern, block, re.IGNORECASE)
            if match:
                value = match.group(1).strip()
                transition[field] = (
                    float(value)
                    if field in {
                        "duration", "rest_time",
                        "origin_elevation", "destination_elevation"
                    }
                    else value.lower()
                )

        data["transitions"].append(transition)

    return data


def render_location_transition_page():
    st.title("Location Transition Quality Analyzer")
    st.caption("Arte Voyages | Personalized Travel Assessment")

    st.info(
        "Evaluate travel transitions using individual traveller profiles, "
        "transfer details, rest preferences, and travel-style compatibility."
    )

    # ---------------------------------------------------------
    # ITINERARY DOCUMENT UPLOAD
    # ---------------------------------------------------------

    st.subheader("Upload Your Itinerary")
    st.caption(
        "Upload a PDF, DOCX, TXT or CSV itinerary to extract available "
        "traveller information, destinations and transition details. "
        "You can review and edit all extracted information below."
    )

    uploaded_file = st.file_uploader(
        "Choose an itinerary document",
        type=["pdf", "docx", "txt", "csv"],
        key="location_itinerary_upload",
    )

    if st.button(
        "Extract Itinerary Information",
        disabled=uploaded_file is None,
        key="extract_location_itinerary",
    ):
        try:
            if uploaded_file.name.lower().endswith(".csv"):
                extracted = parse_itinerary_csv(uploaded_file)
            else:
                document_text = extract_itinerary_text(uploaded_file)
                extracted = parse_itinerary_text(document_text)

            st.session_state["uploaded_itinerary_data"] = extracted
            st.session_state["uploaded_itinerary_name"] = uploaded_file.name

            party = extracted.get("party_type")
            if party in ["solo", "couple", "family", "group"]:
                st.session_state["party_type"] = party

            count = extracted.get("traveller_count")
            if isinstance(count, int) and 2 <= count <= 100:
                st.session_state["traveller_count"] = count

            if extracted.get("destinations"):
                st.session_state["destination_input"] = "\n".join(
                    extracted["destinations"]
                )

            for profile in extracted.get("travellers", []):
                index = profile["traveller_number"] - 1
                if not 0 <= index < 100:
                    continue

                mapping = {
                    "age": f"age_{index}",
                    "mobility": f"mobility_{index}",
                    "fitness": f"fitness_{index}",
                    "rest": f"rest_{index}",
                    "altitude": f"altitude_{index}",
                }

                allowed = {
                    "mobility": ["unknown", "good", "moderate", "limited"],
                    "fitness": ["unknown", "high", "moderate", "low"],
                    "rest": ["frequent", "normal", "minimal"],
                    "altitude": [
                        "unknown", "experienced",
                        "some_experience", "no_experience"
                    ],
                }

                for field, key in mapping.items():
                    value = profile.get(field)
                    if value is None:
                        continue
                    if field == "age" and 1 <= value <= 119:
                        st.session_state[key] = str(value)
                    elif field in allowed and value in allowed[field]:
                        st.session_state[key] = value

            destinations = extracted.get("destinations", [])

            for index, transition in enumerate(extracted.get("transitions", [])):
                if index >= max(0, len(destinations) - 1):
                    break

                if (
                    transition["origin"].casefold() != destinations[index].casefold()
                    or transition["destination"].casefold()
                    != destinations[index + 1].casefold()
                ):
                    continue

                field_mapping = {
                    "duration": f"duration_{index}",
                    "transport": f"transport_{index}",
                    "rest_time": f"rest_time_{index}",
                    "difficulty": f"difficulty_{index}",
                    "origin_elevation": f"origin_elevation_{index}",
                    "destination_elevation": f"destination_elevation_{index}",
                    "origin_style": f"origin_style_{index}",
                    "destination_style": f"destination_style_{index}",
                }

                allowed_transition_values = {
                    "transport": [
                        "unknown", "flight", "road", "train",
                        "bus", "boat", "mixed"
                    ],
                    "difficulty": [
                        "unknown", "easy", "moderate", "difficult"
                    ],
                    "origin_style": [
                        "unknown", "busy_city", "relaxed_city",
                        "mountain", "remote_retreat", "adventure",
                        "beach", "countryside"
                    ],
                    "destination_style": [
                        "unknown", "busy_city", "relaxed_city",
                        "mountain", "remote_retreat", "adventure",
                        "beach", "countryside"
                    ],
                }

                for field, key in field_mapping.items():
                    value = transition.get(field)
                    if value is None:
                        continue

                    if field in allowed_transition_values:
                        if value in allowed_transition_values[field]:
                            st.session_state[key] = value
                    else:
                        st.session_state[key] = str(value)

            st.success("Itinerary information extracted. Review the fields below.")
        except Exception as error:
            st.error(f"Could not extract itinerary information: {error}")

    if st.session_state.get("uploaded_itinerary_data"):
        st.caption(
            f"Extracted from: {st.session_state.get('uploaded_itinerary_name', 'Uploaded file')}"
        )
        with st.expander("Preview extracted information", expanded=True):
            st.json(st.session_state["uploaded_itinerary_data"])

    st.info(
        "Manual entry remains available below. Information not found "
        "in the uploaded document must be entered or confirmed manually."
    )

    # ---------------------------------------------------------
    # SECTION 1: TRAVELLER INFORMATION
    # ---------------------------------------------------------

    st.header("1. Traveller Information")

    party_type = st.selectbox(
        "Select travel party type",
        ["solo", "couple", "family", "group"],
        format_func=lambda value: value.title(),
        key="party_type",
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
            key="traveller_count",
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
                        "Not needed",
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
        key="destination_input",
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
                        data_source="not_available",
                        confidence="unknown",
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

        # Individual traveller scores
        st.subheader("Individual Traveller Assessment")

        transition_scores = scoring.get(
            "transition_scores", []
        )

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
                        format_score(traveller_score),
                        help=(
                            "A score from 0 to 100 calculated using the "
                            "available transfer comfort, rest compatibility "
                            "and travel-style compatibility factors. "
                            "Only factors with sufficient data are included."
                        ),
                    )

                    category_col.metric(
                        "Category",
                        traveller.get("category", "Not available"),
                        help=(
                            "Describes the assessed transition quality: "
                            "Smooth (80–100), Moderate (70–79), "
                            "Difficult (60–69), or Needs Improvement (below 60)."
                        ),
                    )

                    status_col.metric(
                        "Status",
                        status_labels.get(
                            traveller.get("acceptance_status"),
                            traveller.get("acceptance_status")
                        ),
                        help=(
                            "Indicates whether the transition meets the "
                            "prototype acceptance threshold. Scores of 60 "
                            "or above meet the threshold; scores below 60 "
                            "need improvement. Insufficient data is reported "
                            "when a score cannot be calculated."
                        ),
                    )

                    factor_scores = traveller.get(
                        "factor_scores", {}
                    )

                    st.markdown("**Individual Factor Assessment**")

                    factor_col1, factor_col2, factor_col3 = st.columns(3)

                    factor_col1.metric(
                        "Transfer Comfort",
                        format_score(
                            factor_scores.get("transfer_comfort")
                        ),
                        help=(
                            "Assesses the comfort of moving between "
                            "destinations, based on the available transfer "
                            "duration and difficulty information."
                        ),
                    )

                    factor_col2.metric(
                        "Rest Compatibility",
                        format_score(
                            factor_scores.get("rest_compatibility")
                        ),
                        help=(
                            "Compares the available rest time after arrival "
                            "with the traveller's stated rest preference."
                        ),
                    )

                    factor_col3.metric(
                        "Travel Style Compatibility",
                        format_score(
                            factor_scores.get(
                                "travel_style_compatibility"
                            )
                        ),
                        help=(
                            "Assesses how well the travel style of the "
                            "origin and destination fit together, using "
                            "the available destination information."
                        ),
                    )

                    completeness = traveller.get(
                        "data_completeness_percent", 0
                    )

                    st.metric(
                        "Data Completeness",
                        f"{completeness}%",
                        help=(
                            "Shows the percentage of supported assessment "
                            "factors for which sufficient information was "
                            "available. Missing information can limit the "
                            "reliability of the assessment."
                        ),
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
