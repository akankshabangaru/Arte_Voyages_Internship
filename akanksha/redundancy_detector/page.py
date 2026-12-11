"""Streamlit interface for the Arte Voyages Redundancy Detector."""

import pandas as pd
import streamlit as st

from .engine import analyse_experiences


def read_planned_upload(uploaded_file):
    """Read proposed experiences from CSV, DOCX or a structured PDF."""
    suffix = uploaded_file.name.lower().rsplit(".", 1)[-1]

    if suffix == "csv":
        dataframe = pd.read_csv(uploaded_file)
        dataframe.columns = [
            str(column).strip().lower() for column in dataframe.columns
        ]
        return dataframe

    rows = []

    if suffix == "docx":
        from docx import Document

        document = Document(uploaded_file)

        for table in document.tables:
            table_rows = [
                [cell.text.strip() for cell in row.cells]
                for row in table.rows
            ]
            if not table_rows:
                continue

            headers = [value.strip().lower() for value in table_rows[0]]
            if "destination" in headers and "experience" in headers:
                rows = [
                    dict(zip(headers, values))
                    for values in table_rows[1:]
                ]
                break

    elif suffix == "pdf":
        from pypdf import PdfReader

        reader = PdfReader(uploaded_file)
        for page in reader.pages:
            text = page.extract_text() or ""
            for line in text.splitlines():
                parts = [part.strip() for part in line.split("|")]
                if len(parts) >= 2:
                    rows.append(parts)

        if rows:
            headers = [value.strip().lower() for value in rows.pop(0)]
            rows = [
                dict(zip(headers, values))
                for values in rows
                if len(values) >= 2
            ]

    if not rows:
        raise ValueError(
            "No structured experience table was found. "
            "For Word, use a table with destination and experience headings. "
            "For PDF, use a pipe-separated table with a header row."
        )

    return pd.DataFrame(rows)


HISTORY_COLUMNS = [
    "destination",
    "experience",
    "category",
    "notes",
    "revisit_preference",
]

PLANNED_COLUMNS = [
    "destination",
    "experience",
    "category",
    "notes",
]


def clean_records(dataframe, columns):
    """Convert edited table rows into validated dictionaries."""
    records = []

    for record in dataframe[columns].fillna("").to_dict("records"):
        record = {
            key: str(value).strip()
            for key, value in record.items()
        }

        if record.get("destination") and record.get("experience"):
            records.append(record)

    return records


def render_redundancy_page():
    st.markdown(
        """
        <div style="font-family:Georgia,serif;font-size:32px;
                    color:#073D32;font-weight:600;">
            Itinerary Redundancy Detector
        </div>
        <div style="color:#C9A65B;font-size:12px;
                    letter-spacing:2px;margin-bottom:15px;">
            PERSONALIZED EXPERIENCE ANALYSIS
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.write(
        "Compare a proposed itinerary with a traveller's previous experiences. "
        "The detector uses text similarity and the traveller's revisit preference "
        "to identify possible repetition."
    )

    st.info(
        "The analysis only uses the history you upload or enter below. "
        "An empty history does not prove that the traveller has never visited "
        "an experience."
    )

    st.markdown("---")
    st.markdown("### 1. Traveller's Previous Experience History")

    st.caption(
        "Upload a CSV or enter the traveller's previous experiences manually. "
        "Use one row per experience."
    )

    if st.button(
        "Load South Asia Sample Itinerary",
        key="load_south_asia_redundancy_sample",
        use_container_width=True,
    ):
        sample_history = pd.DataFrame([
            {
                "destination": "India",
                "experience": "Amber Fort guided heritage tour",
                "category": "Heritage",
                "notes": "Explored Rajput architecture and palace history",
                "revisit_preference": "no",
            },
            {
                "destination": "Nepal",
                "experience": "Kathmandu temple and heritage walk",
                "category": "Heritage",
                "notes": "Visited historic temples and old city streets",
                "revisit_preference": "yes",
            },
            {
                "destination": "Bhutan",
                "experience": "Thimphu monastery visit",
                "category": "Monastery",
                "notes": "Traditional Buddhist architecture and culture",
                "revisit_preference": "unknown",
            },
        ])

        sample_planned = pd.DataFrame([
            {
                "destination": "India",
                "experience": "Amber Fort guided heritage tour",
                "category": "Heritage",
                "notes": "Explore the fort and its royal history",
            },
            {
                "destination": "Nepal",
                "experience": "Patan Durbar Square heritage walk",
                "category": "Heritage",
                "notes": "Explore historic buildings, temples and old streets",
            },
            {
                "destination": "Bhutan",
                "experience": "Punakha Dzong cultural visit",
                "category": "Heritage",
                "notes": "Explore Bhutanese architecture and cultural history",
            },
            {
                "destination": "Sri Lanka",
                "experience": "Kandy Temple of the Tooth visit",
                "category": "Religious heritage",
                "notes": "Explore Buddhist heritage and temple traditions",
            },
            {
                "destination": "Maldives",
                "experience": "Malé local island cultural walk",
                "category": "Culture",
                "notes": "Explore local island life and Maldivian traditions",
            },
        ])

        st.session_state["redundancy_sample_history_data"] = sample_history.to_dict("records")
        st.session_state["redundancy_sample_planned_data"] = sample_planned.to_dict("records")
        st.session_state["redundancy_editor_version"] = (
            st.session_state.get("redundancy_editor_version", 0) + 1
        )
        st.session_state.pop("redundancy_results", None)
        st.session_state["redundancy_sample_loaded"] = True
        st.rerun()

    if st.session_state.get("redundancy_sample_loaded"):
        st.success(
            "South Asia sample loaded: India, Nepal, Bhutan, "
            "Sri Lanka and Maldives. You can edit these records."
        )

    template = pd.DataFrame([
        {
            "destination": "Paris",
            "experience": "Louvre Museum visit",
            "category": "Museum",
            "notes": "Explored art collections",
            "revisit_preference": "no",
        },
        {
            "destination": "Rome",
            "experience": "Colosseum guided tour",
            "category": "Historical monument",
            "notes": "Ancient Roman history",
            "revisit_preference": "yes",
        },
    ])

    st.download_button(
        "Download History CSV Template",
        data=template.to_csv(index=False).encode("utf-8"),
        file_name="traveller_history_template.csv",
        mime="text/csv",
    )

    uploaded_file = st.file_uploader(
        "Upload traveller history CSV",
        type=["csv"],
        key="redundancy_history_upload",
    )

    if uploaded_file is not None:
        try:
            uploaded_history = pd.read_csv(uploaded_file)
            missing = [
                column for column in HISTORY_COLUMNS
                if column not in uploaded_history.columns
            ]

            if missing:
                st.error(
                    "The CSV is missing these required columns: "
                    + ", ".join(missing)
                )
                history_df = pd.DataFrame(columns=HISTORY_COLUMNS)
            else:
                history_df = uploaded_history[HISTORY_COLUMNS].fillna("")
                st.success(
                    f"Loaded {len(history_df)} history records from the CSV."
                )

        except Exception as exc:
            st.error(f"Could not read the CSV: {exc}")
            history_df = pd.DataFrame(columns=HISTORY_COLUMNS)
    else:
        history_df = pd.DataFrame(
            st.session_state.get(
                "redundancy_sample_history_data",
                [{
                    "destination": "",
                    "experience": "",
                    "category": "",
                    "notes": "",
                    "revisit_preference": "unknown",
                }]
            )
        )

    st.markdown("**Review or edit traveller history**")

    edited_history = st.data_editor(
        history_df,
        num_rows="dynamic",
        use_container_width=True,
        key=f"redundancy_history_editor_{st.session_state.get('redundancy_editor_version', 0)}",
        column_config={
            "revisit_preference": st.column_config.SelectboxColumn(
                "Revisit preference",
                options=["no", "yes", "maybe", "unknown"],
                help="Choose no if the traveller does not want to repeat it.",
            )
        },
    )

    st.caption(
        "Revisit preference: no = avoid repeating; yes = open to revisiting; "
        "maybe = undecided; unknown = not recorded."
    )

    st.markdown("---")
    st.markdown("### 2. Proposed Itinerary Experiences")

    st.caption(
        "Upload a structured CSV, Word document or PDF, or enter experiences "
        "manually. You can edit imported rows before running the analysis."
    )

    planned_upload = st.file_uploader(
        "Upload proposed itinerary experiences",
        type=["csv", "docx", "pdf"],
        key="redundancy_planned_upload",
    )

    if planned_upload is not None:
        if st.button(
            "Import Proposed Experiences",
            key="import_redundancy_planned",
        ):
            try:
                uploaded_planned = read_planned_upload(planned_upload)
                uploaded_planned.columns = [
                    str(column).strip().lower()
                    for column in uploaded_planned.columns
                ]

                missing = [
                    column for column in ["destination", "experience"]
                    if column not in uploaded_planned.columns
                ]

                if missing:
                    st.error(
                        "The uploaded file is missing required columns: "
                        + ", ".join(missing)
                    )
                else:
                    for column in PLANNED_COLUMNS:
                        if column not in uploaded_planned.columns:
                            uploaded_planned[column] = ""

                    uploaded_planned = uploaded_planned[
                        PLANNED_COLUMNS
                    ].fillna("")

                    valid_rows = clean_records(
                        uploaded_planned,
                        PLANNED_COLUMNS,
                    )

                    if not valid_rows:
                        st.error(
                            "No valid rows found. Each row needs a "
                            "destination and experience."
                        )
                    else:
                        st.session_state[
                            "redundancy_uploaded_planned_data"
                        ] = valid_rows
                        st.session_state[
                            "redundancy_editor_version"
                        ] = (
                            st.session_state.get(
                                "redundancy_editor_version", 0
                            ) + 1
                        )
                        st.session_state.pop("redundancy_results", None)
                        st.success(
                            f"Imported {len(valid_rows)} proposed experiences."
                        )
                        st.rerun()

            except Exception as exc:
                st.error(f"Could not import the itinerary: {exc}")

    default_planned = st.session_state.get(
        "redundancy_uploaded_planned_data",
        st.session_state.get(
            "redundancy_sample_planned_data",
            [{
                "destination": "",
                "experience": "",
                "category": "",
                "notes": "",
            }]
        )
    )

    planned_df = pd.DataFrame(default_planned)

    for column in PLANNED_COLUMNS:
        if column not in planned_df.columns:
            planned_df[column] = ""

    planned_df = planned_df[PLANNED_COLUMNS]

    st.markdown("**Review or edit proposed experiences**")

    edited_planned = st.data_editor(
        planned_df,
        num_rows="dynamic",
        use_container_width=True,
        key=f"redundancy_planned_editor_{st.session_state.get('redundancy_editor_version', 0)}",
    )

    st.markdown("---")

    if st.button(
        "Analyze Itinerary Redundancy",
        type="primary",
        use_container_width=True,
    ):
        history_records = clean_records(
            edited_history,
            HISTORY_COLUMNS,
        )
        planned_records = clean_records(
            edited_planned,
            PLANNED_COLUMNS,
        )

        if not planned_records:
            st.error(
                "Enter at least one planned experience with both "
                "a destination and experience name."
            )
            return

        results = analyse_experiences(
            planned_records,
            history_records,
        )

        st.session_state["redundancy_results"] = results
        st.session_state["redundancy_history_count"] = len(history_records)

    results = st.session_state.get("redundancy_results")

    if results:
        history_count = st.session_state.get(
            "redundancy_history_count", 0
        )

        st.markdown("---")
        st.markdown("### 3. Redundancy Analysis Results")

        if history_count == 0:
            st.warning(
                "No previous history records were supplied. Green results "
                "mean no match was found because the history is empty."
            )
        else:
            st.caption(
                f"Compared against {history_count} supplied history records."
            )

        counts = {
            status: sum(
                1 for result in results
                if result["status"] == status
            )
            for status in ["GREEN", "YELLOW", "RED"]
        }

        col1, col2, col3 = st.columns(3)
        col1.metric("New experiences", counts["GREEN"])
        col2.metric("Review suggested", counts["YELLOW"])
        col3.metric("Avoid repetition", counts["RED"])

        for result in results:
            planned = result["planned_experience"]
            status = result["status"]

            with st.container(border=True):
                st.markdown(
                    f"**{planned['experience']}** — {planned['destination']}"
                )

                if status == "GREEN":
                    st.success("GREEN · No similar history found")
                elif status == "YELLOW":
                    st.warning("YELLOW · Similar experience found")
                else:
                    st.error("RED · Previously visited; avoid repetition")

                st.write(result["explanation"])
                st.caption(
                    f"Text similarity score: {result['similarity']:.3f}"
                )

                match = result["matched_history"]
                if match:
                    st.write(
                        "**Closest history match:** "
                        f"{match.get('experience', '')} "
                        f"({match.get('destination', '')})"
                    )
                    st.caption(
                        "Recorded revisit preference: "
                        f"{match.get('revisit_preference', 'unknown')}"
                    )

                itinerary_match = result.get("matched_itinerary")
                if itinerary_match:
                    st.write(
                        "**Similar planned experience:** "
                        f"{itinerary_match.get('experience', '')} "
                        f"({itinerary_match.get('destination', '')})"
                    )

        report_rows = []

        for result in results:
            planned = result["planned_experience"]
            match = result["matched_history"] or {}

            report_rows.append({
                "destination": planned["destination"],
                "planned_experience": planned["experience"],
                "category": planned.get("category", ""),
                "status": result["status"],
                "similarity": result["similarity"],
                "matched_experience": match.get("experience", ""),
                "matched_destination": match.get("destination", ""),
                "similar_planned_experience": (
                    result.get("matched_itinerary") or {}
                ).get("experience", ""),
                "similar_planned_destination": (
                    result.get("matched_itinerary") or {}
                ).get("destination", ""),
                "explanation": result["explanation"],
            })

        report = pd.DataFrame(report_rows)

        st.download_button(
            "Download Redundancy Analysis CSV",
            data=report.to_csv(index=False).encode("utf-8"),
            file_name="Arte_Voyages_Redundancy_Analysis.csv",
            mime="text/csv",
        )
