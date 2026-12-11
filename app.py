
import sys
import logging
import traceback
import csv
import io
import re
from pathlib import Path
from datetime import date, datetime, timedelta

import streamlit as st

st.set_page_config(
    page_title="Arte Voyages | Travel Intelligence",
    page_icon="A",
    layout="wide",
    initial_sidebar_state="expanded",
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent / "akanksha" / "compatibility_checker"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

try:
    from modules.compatibility_engine import analyze_itinerary
    from modules.sabre_flight_api import (
        search_upcoming_flights,
        credentials_available as sabre_credentials_available,
    )

except Exception as exc:
    st.error(f"Backend import failed: {exc}")
    st.stop()

from akanksha.redundancy_detector.page import render_redundancy_page
from akanksha.location_transition_analyzer.page import render_location_transition_page


# ---------------------------------------------------------
# BRAND STYLING
# ---------------------------------------------------------

GREEN = "#073D32"
DARK_GREEN = "#052D26"
GOLD = "#C9A65B"
CREAM = "#F3E8CC"
PAPER = "#FBF8F0"
TEXT = "#25342D"
MUTED = "#68766C"

st.markdown(
    f"""
    <style>
    .stApp {{
        background-color: {PAPER};
        color: {TEXT};
    }}

    section[data-testid="stSidebar"] {{
        background-color: {GREEN};
    }}

    section[data-testid="stSidebar"] * {{
        color: {CREAM};
    }}

    .main-title {{
        color: {GREEN};
        font-family: Georgia, serif;
        font-size: 38px;
        font-weight: 600;
        letter-spacing: 3px;
    }}

    .subtitle {{
        color: {GOLD};
        font-size: 12px;
        letter-spacing: 3px;
        margin-top: 3px;
    }}

    .section-title {{
        color: {GREEN};
        font-family: Georgia, serif;
        font-size: 25px;
        font-weight: 600;
    }}

    .info-card {{
        background: #FFFFFF;
        border: 1px solid #E6D9B9;
        border-radius: 10px;
        padding: 18px;
        margin-bottom: 12px;
    }}

    .metric-card {{
        background: #FFFFFF;
        border: 1px solid #E6D9B9;
        border-radius: 10px;
        padding: 16px;
        text-align: center;
    }}

    .metric-value {{
        color: {GREEN};
        font-family: Georgia, serif;
        font-size: 28px;
        font-weight: 600;
    }}

    .metric-label {{
        color: {MUTED};
        font-size: 12px;
    }}

    .stButton > button {{
        background-color: {GREEN};
        color: {CREAM};
        border: 1px solid {GOLD};
        border-radius: 6px;
        min-height: 42px;
    }}

    .stButton > button:hover {{
        background-color: {DARK_GREEN};
        color: #FFFFFF;
        border-color: {GOLD};
    }}

    div[data-testid="stDownloadButton"] button {{
        background-color: {GREEN};
        color: {CREAM};
        border: 1px solid {GOLD};
    }}

    h1, h2, h3, h4 {{
        color: {GREEN};
    }}

    hr {{
        border-color: #E6D9B9;
    }}

    div[data-testid="stMetric"] {{
        background-color: #FFFFFF;
        border: 1px solid #E6D9B9;
        padding: 12px;
        border-radius: 8px;
    }}
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------
# GENERAL HELPERS
# ---------------------------------------------------------

def get_value(obj, key, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def get_connection_type(result):
    value = get_value(result, "connection_type", "Not available")
    return str(value).replace("_", " ").title()


def collect_destinations():
    destinations = []

    for item in st.session_state.destinations:
        city = item["city"].strip()
        country = item["country"].strip()
        days = item["days"]

        if city and country and days:
            destinations.append({
                "city": city,
                "country": country,
                "duration_days": int(days),
            })

    return destinations



# ---------------------------------------------------------
# ITINERARY DOCUMENT EXTRACTION
# ---------------------------------------------------------

CITY_COUNTRIES = {
    "new delhi": "India", "delhi": "India",
    "mumbai": "India", "jaipur": "India", "agra": "India",
    "varanasi": "India", "udaipur": "India", "jodhpur": "India",
    "kochi": "India", "chennai": "India", "bengaluru": "India",
    "bangalore": "India", "hyderabad": "India", "kolkata": "India",
    "goa": "India",
    "thimphu": "Bhutan", "paro": "Bhutan", "punakha": "Bhutan",
    "kathmandu": "Nepal", "pokhara": "Nepal", "chitwan": "Nepal",
    "colombo": "Sri Lanka", "kandy": "Sri Lanka",
    "galle": "Sri Lanka", "sigiriya": "Sri Lanka",
    "male": "Maldives", "malé": "Maldives",
    "maafushi": "Maldives",
    "paris": "France", "rome": "Italy", "dubai": "UAE",
    "london": "United Kingdom", "singapore": "Singapore",
    "bangkok": "Thailand", "tokyo": "Japan",
}

KNOWN_COUNTRIES = [
    "United Kingdom", "Sri Lanka", "United States",
    "United Arab Emirates", "Maldives", "Bhutan", "Nepal",
    "India", "France", "Italy", "UAE", "Singapore",
    "Thailand", "Japan",
]


def extract_itinerary_destinations(uploaded_file):
    """Extract ordered city/country records from CSV, PDF, DOCX or TXT."""
    filename = uploaded_file.name.lower()
    content = uploaded_file.getvalue()
    records = []

    if filename.endswith(".csv"):
        reader = csv.DictReader(
            io.StringIO(content.decode("utf-8-sig"))
        )
        if not reader.fieldnames:
            raise ValueError("The CSV file has no column headings.")

        def normalise_header(value):
            return re.sub(r"[^a-z]", "", value.lower())

        headers = {
            normalise_header(name): name
            for name in reader.fieldnames if name
        }
        city_key = next(
            (headers[k] for k in ("city", "destinationcity", "destination",
                                  "place") if k in headers),
            None,
        )
        country_key = next(
            (headers[k] for k in ("country", "destinationcountry")
             if k in headers),
            None,
        )
        days_key = next(
            (headers[k] for k in ("days", "staydays", "durationdays")
             if k in headers),
            None,
        )

        if not city_key:
            raise ValueError(
                "CSV needs a city or destination column."
            )

        for row in reader:
            city = (row.get(city_key) or "").strip()
            country = (row.get(country_key) or "").strip() if country_key else ""
            days = 3

            if not country:
                pair = re.match(r"^\s*(.+?)\s*,\s*(.+?)\s*$", city)
                if pair:
                    city, country = pair.group(1).strip(), pair.group(2).strip()

            if days_key and row.get(days_key):
                try:
                    days = int(float(row[days_key]))
                    if days < 1:
                        days = 3
                except (ValueError, TypeError):
                    days = 3

            if city and country:
                records.append({
                    "city": city, "country": country, "days": days
                })

        return records

    if filename.endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(content))
        text_content = "\n".join(
            page.extract_text() or "" for page in reader.pages
        )
    elif filename.endswith(".docx"):
        from docx import Document
        document = Document(io.BytesIO(content))

        # Read structured itinerary tables first.
        for table in document.tables:
            if not table.rows:
                continue

            def normalise_header(value):
                return re.sub(r"[^a-z]", "", value.lower())

            headers = {
                normalise_header(cell.text): index
                for index, cell in enumerate(table.rows[0].cells)
            }

            city_col = next(
                (headers[k] for k in
                 ("city", "destinationcity", "destination", "place")
                 if k in headers),
                None,
            )
            country_col = next(
                (headers[k] for k in ("country", "destinationcountry")
                 if k in headers),
                None,
            )
            days_col = next(
                (headers[k] for k in
                 ("days", "staydays", "durationdays")
                 if k in headers),
                None,
            )

            if city_col is None or country_col is None:
                continue

            table_records = []

            for row in table.rows[1:]:
                cells = [cell.text.strip() for cell in row.cells]

                if max(city_col, country_col) >= len(cells):
                    continue

                city = cells[city_col]
                country = cells[country_col]

                if not city or not country:
                    continue

                days = 3
                if days_col is not None and days_col < len(cells):
                    duration = re.search(r"\d+", cells[days_col])
                    if duration:
                        days = max(1, int(duration.group()))

                table_records.append({
                    "city": city,
                    "country": country,
                    "days": days,
                })

            if table_records:
                return table_records

        # Fallback for documents without a structured itinerary table.
        parts = [p.text for p in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                parts.append(" ".join(cell.text for cell in row.cells))
        text_content = "\n".join(parts)
    elif filename.endswith(".txt"):
        text_content = content.decode("utf-8-sig")
    else:
        raise ValueError("Unsupported file format.")

    # First find explicit pairs such as "Kathmandu, Nepal".
    pair_pattern = re.compile(
        r"\b([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ.' -]{1,35}?)\s*[,–-]\s*("
        + "|".join(re.escape(c) for c in sorted(
            KNOWN_COUNTRIES, key=len, reverse=True
        ))
        + r")\b",
        re.IGNORECASE,
    )

    occupied_spans = []
    candidates = []

    for match in pair_pattern.finditer(text_content):
        city = match.group(1).strip(" ,.-")
        country = match.group(2).strip()
        candidates.append((match.start(), match.end(), city, country))
        occupied_spans.append((match.start(), match.end()))

    # Also recognise known cities when the country is not written beside them.
    for city_name, country in sorted(
        CITY_COUNTRIES.items(), key=lambda item: len(item[0]), reverse=True
    ):
        pattern = re.compile(
            r"(?<![A-Za-z])" + re.escape(city_name) + r"(?![A-Za-z])",
            re.IGNORECASE,
        )
        for match in pattern.finditer(text_content):
            if any(
                match.start() < end and match.end() > start
                for start, end in occupied_spans
            ):
                continue
            candidates.append((
                match.start(), match.end(), city_name.title(), country
            ))

    candidates.sort(key=lambda item: item[0])

    for _, _, city, country in candidates:
        records.append({
            "city": city,
            "country": country,
            "days": 3,
        })

    return records


def choose_airport_pair(transition):
    """
    Prefer a historically direct airport pair.
    If none exists, prefer one-stop, then the first available pair.
    Historical connectivity is only a reference for selecting airports.
    """

    results = get_value(transition, "airport_results", []) or []

    # Ignore historical results that use the same airport at both ends.
    results = [
        result for result in results
        if str(get_value(result, "origin_airport", "") or "").strip().upper()
        and str(get_value(result, "destination_airport", "") or "").strip().upper()
        and str(get_value(result, "origin_airport", "") or "").strip().upper()
        != str(get_value(result, "destination_airport", "") or "").strip().upper()
    ]

    if not results:
        return None

    for result in results:
        connection = str(
            get_value(result, "connection_type", "")
        ).lower()

        if connection == "direct":
            return result

    for result in results:
        connection = str(
            get_value(result, "connection_type", "")
        ).lower()

        if "one" in connection or "stop" in connection:
            return result

    return results[0]


def build_sabre_journeys(
    destinations,
    transitions,
    trip_start_date,
    validated_destinations=None,
):
    """
    Preserve the user's destination sequence.

    Historical airport pairs are preferred. If a historical pair is
    unavailable, use the validated primary airports for Sabre search.
    Explicit gateway airports remain identified as gateways.
    """

    journeys = []
    route_details = []
    validated_destinations = validated_destinations or []

    for index, transition in enumerate(transitions):

        if index + 1 >= len(destinations):
            break

        origin_city = destinations[index]["city"]
        destination_city = destinations[index + 1]["city"]

        origin_validation = (
            validated_destinations[index]
            if index < len(validated_destinations) else None
        )
        destination_validation = (
            validated_destinations[index + 1]
            if index + 1 < len(validated_destinations) else None
        )

        airport_pair = choose_airport_pair(transition)

        origin = str(
            get_value(airport_pair, "origin_airport", "") or ""
        ).strip().upper() if airport_pair else ""

        destination = str(
            get_value(airport_pair, "destination_airport", "") or ""
        ).strip().upper() if airport_pair else ""

        # Fall back to validated airports if historical connectivity
        # does not provide a usable airport pair.
        if not origin and origin_validation:
            origin = str(
                get_value(origin_validation, "primary_airport_code", "") or ""
            ).strip().upper()

        if not destination and destination_validation:
            destination = str(
                get_value(
                    destination_validation,
                    "primary_airport_code",
                    "",
                ) or ""
            ).strip().upper()

        origin_uses_gateway = bool(
            get_value(origin_validation, "uses_gateway_airport", False)
        )
        destination_uses_gateway = bool(
            get_value(destination_validation, "uses_gateway_airport", False)
        )

        origin_gateway_city = (
            get_value(origin_validation, "gateway_city", None)
            if origin_uses_gateway else None
        )
        destination_gateway_city = (
            get_value(destination_validation, "gateway_city", None)
            if destination_uses_gateway else None
        )

        gateway_notes = []

        if origin_uses_gateway:
            gateway_notes.append(
                f"Departure from {origin_city} uses "
                f"{origin_gateway_city} airport ({origin}). "
                f"Ground transfer from {origin_city} to "
                f"{origin_gateway_city} is required."
            )

        if destination_uses_gateway:
            gateway_notes.append(
                f"Arrival for {destination_city} uses "
                f"{destination_gateway_city} airport ({destination}). "
                f"Ground transfer from {destination_gateway_city} "
                f"to {destination_city} is required."
            )

        days_before_departure = sum(
            item["duration_days"]
            for item in destinations[:index + 1]
        )

        departure_date = (
            trip_start_date + timedelta(days=days_before_departure)
        )

        if airport_pair:
            connection_type = get_connection_type(airport_pair)
        elif origin and destination:
            connection_type = (
                "No historical airport pair; validated airports used"
            )
        else:
            connection_type = "No usable airport pair or validated airports"

        route = {
            "index": index,
            "origin_city": origin_city,
            "destination_city": destination_city,
            "origin": origin or None,
            "destination": destination or None,
            "departure_date": departure_date,
            "connection_type": connection_type,
            "origin_uses_gateway": origin_uses_gateway,
            "destination_uses_gateway": destination_uses_gateway,
            "origin_gateway_city": origin_gateway_city,
            "destination_gateway_city": destination_gateway_city,
            "gateway_note": " ".join(gateway_notes),
        }

        route_details.append(route)

        if origin and destination and origin != destination:
            journeys.append({
                "origin": origin,
                "destination": destination,
                "departure_date": departure_date.strftime("%Y-%m-%d"),
            })
        elif origin and destination and origin == destination:
            route["connection_type"] = (
                "Skipped: origin and destination resolve to the same airport"
            )

    return journeys, route_details


def group_offers_by_requested_journey(payload):
    """
    Associate returned offers with the requested itinerary leg.
    Sabre's requested_journey_index identifies the original request.
    """

    grouped = {}

    offers = payload.get("offers", []) or []

    for offer in offers:
        for journey in offer.get("journeys", []) or []:
            index = journey.get("requested_journey_index")

            if index is None:
                continue

            grouped.setdefault(int(index), [])

            offer_id = offer.get("offer_id")

            already_added = any(
                item.get("offer_id") == offer_id
                for item in grouped[int(index)]
            )

            if not already_added:
                grouped[int(index)].append(offer)

    return grouped



def rank_flight_offers(payload, limit=10):
    """
    Rank unique Sabre offers across the complete itinerary.

    This is a practical travel-quality heuristic, not a verified
    airline, cabin-class or luxury-service rating.
    """

    full_service_airlines = {
        "QR", "EK", "SQ", "LH", "BA", "AF", "KL", "LX",
        "OS", "TK", "EY", "CX", "JL", "NH", "QF", "KE",
        "TG", "AI", "AC", "UA", "DL", "AA", "VS", "AZ",
        "IB", "AY", "SK", "BR", "NZ", "MH", "GA",
    }

    def number(value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    candidates = []

    for offer in payload.get("offers", []) or []:
        journeys = offer.get("journeys", []) or []
        segments = [
            segment
            for journey in journeys
            for segment in (journey.get("segments", []) or [])
        ]

        if not segments:
            continue

        stops = sum(
            int(journey.get(
                "stops",
                max(0, len(journey.get("segments", []) or []) - 1)
            ) or 0)
            for journey in journeys
        )

        durations = [
            number(segment.get("duration_minutes"))
            for segment in segments
        ]
        durations = [value for value in durations if value is not None]
        total_duration = sum(durations) if durations else None

        airlines = {
            str(
                segment.get("marketing_airline")
                or segment.get("operating_airline")
                or ""
            ).upper()
            for segment in segments
        }
        airlines.discard("")

        departure_hours = []
        arrival_hours = []

        for segment in segments:
            try:
                departure_hours.append(
                    int(str(segment.get("departure_time", ""))[:2])
                )
            except (TypeError, ValueError):
                pass

            try:
                arrival_hours.append(
                    int(str(segment.get("arrival_time", ""))[:2])
                )
            except (TypeError, ValueError):
                pass

        convenient_times = sum(
            6 <= hour <= 21 for hour in departure_hours
        ) + sum(
            6 <= hour <= 23 for hour in arrival_hours
        )
        known_times = len(departure_hours) + len(arrival_hours)

        candidates.append({
            "offer": offer,
            "stops": stops,
            "duration": total_duration,
            "airlines": airlines,
            "price": number(offer.get("total_price")),
            "currency": str(offer.get("currency") or ""),
            "convenient_times": convenient_times,
            "known_times": known_times,
        })

    if not candidates:
        return []

    minimum_prices = {}
    for item in candidates:
        price = item["price"]
        currency = item["currency"]
        if price is not None and currency:
            minimum_prices[currency] = min(
                minimum_prices.get(currency, price),
                price,
            )

    minimum_duration = min(
        (item["duration"] for item in candidates
         if item["duration"] is not None),
        default=None,
    )

    for item in candidates:
        # Direct flights receive the strongest stop-count preference.
        stop_score = max(0, 35 - item["stops"] * 12)

        # Compare journey duration against the shortest returned offer.
        if item["duration"] is not None and minimum_duration:
            duration_score = 30 * min(
                1.0, minimum_duration / item["duration"]
            )
        else:
            duration_score = 15

        known_airlines = item["airlines"]
        if known_airlines and known_airlines.issubset(full_service_airlines):
            airline_score = 15
        elif known_airlines & full_service_airlines:
            airline_score = 11
        else:
            airline_score = 7

        # Compare prices only within the same currency.
        price = item["price"]
        currency = item["currency"]
        if (
            price is not None
            and price > 0
            and currency in minimum_prices
        ):
            price_score = 10 * min(
                1.0, minimum_prices[currency] / price
            )
        else:
            price_score = 5

        if item["known_times"]:
            timing_score = (
                10 * item["convenient_times"] / item["known_times"]
            )
        else:
            timing_score = 5

        item["score"] = round(
            stop_score + duration_score + airline_score
            + price_score + timing_score,
            1,
        )

        reasons = []
        if item["stops"] == 0:
            reasons.append("Direct journey")
        elif item["stops"] == 1:
            reasons.append("One-stop journey")
        else:
            reasons.append(f"{item['stops']} stops across the itinerary")

        if known_airlines and known_airlines.issubset(full_service_airlines):
            reasons.append("Recognised full-service airline codes")
        elif known_airlines & full_service_airlines:
            reasons.append("Includes a recognised full-service airline")

        if item["duration"] is not None:
            reasons.append(
                f"{int(item['duration'])} minutes of scheduled segment time"
            )

        if price is not None:
            reasons.append(f"Price: {price:g} {currency}".strip())

        item["reasons"] = reasons

    candidates.sort(
        key=lambda item: (
            -item["score"],
            item["stops"],
            item["duration"] if item["duration"] is not None else float("inf"),
            item["price"] if item["price"] is not None else float("inf"),
        )
    )

    return candidates[:limit]


def format_segment(segment):
    airline = segment.get("marketing_airline") or ""
    flight_number = segment.get("marketing_flight_number") or ""
    flight = f"{airline}{flight_number}".strip()

    return (
        flight or "Airline not provided",
        segment.get("departure_date", ""),
        segment.get("departure_time", "Not available"),
        segment.get("arrival_date", ""),
        segment.get("arrival_time", "Not available"),
        segment.get("duration_minutes"),
    )


def make_report(destinations, trip_start_date, analysis, route_details, flight_data):
    """Create a formatted PDF itinerary and flight recommendation report."""

    from io import BytesIO
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
        KeepTogether,
    )

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title="Arte Voyages - Itinerary and Flight Report",
        author="Arte Voyages",
    )

    green = colors.HexColor("#073D32")
    gold = colors.HexColor("#C9A65B")
    cream = colors.HexColor("#F3E8CC")
    light = colors.HexColor("#F8F6EF")
    dark = colors.HexColor("#25342D")
    muted = colors.HexColor("#68766C")

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="BrandTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=22,
        leading=27,
        textColor=green,
        alignment=TA_CENTER,
        spaceAfter=3,
    ))
    styles.add(ParagraphStyle(
        name="BrandSubtitle",
        parent=styles["Normal"],
        fontSize=9,
        leading=13,
        textColor=gold,
        alignment=TA_CENTER,
        spaceAfter=18,
    ))
    styles.add(ParagraphStyle(
        name="SectionGreen",
        parent=styles["Heading2"],
        fontSize=13,
        leading=17,
        textColor=green,
        spaceBefore=13,
        spaceAfter=7,
    ))
    styles.add(ParagraphStyle(
        name="BodySmall",
        parent=styles["BodyText"],
        fontSize=8.5,
        leading=12,
        textColor=dark,
        spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="MutedSmall",
        parent=styles["BodyText"],
        fontSize=7.5,
        leading=10,
        textColor=muted,
    ))
    styles.add(ParagraphStyle(
        name="FlightTitle",
        parent=styles["Heading3"],
        fontSize=10,
        leading=13,
        textColor=green,
        spaceBefore=5,
        spaceAfter=4,
    ))

    def para(value, style="BodySmall"):
        return Paragraph(escape(str(value)), styles[style])

    story = [
        Paragraph("ARTE VOYAGES", styles["BrandTitle"]),
        Paragraph(
            "INTELLIGENT LUXURY TRAVEL PLANNING",
            styles["BrandSubtitle"],
        ),
        Paragraph(
            "MULTI-COUNTRY ITINERARY & FLIGHT RECOMMENDATION REPORT",
            styles["Heading2"],
        ),
        para(f"Generated: {datetime.now().strftime('%d %B %Y, %I:%M %p')}"),
        para(f"Trip start date: {trip_start_date.strftime('%d %B %Y')}"),
        Spacer(1, 8),
    ]

    story.append(Paragraph("1. Destination Sequence", styles["SectionGreen"]))

    destination_rows = [[
        para("Stop"), para("Destination"), para("Stay"),
    ]]
    for index, destination in enumerate(destinations, start=1):
        destination_rows.append([
            para(index),
            para(
                f"{destination.get('city', '')}, "
                f"{destination.get('country', '')}"
            ),
            para(f"{destination.get('duration_days', destination.get('days', ''))} days"),
        ])

    destination_table = Table(
        destination_rows,
        colWidths=[18 * mm, 105 * mm, 35 * mm],
        repeatRows=1,
    )
    destination_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), green),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 1), (-1, -1), light),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#DDD6C5")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(destination_table)

    story.append(Paragraph("2. Route Compatibility", styles["SectionGreen"]))
    story.append(para(
        "Historical route connectivity is used as a reference. "
        "It does not confirm future schedules, seats or flight availability."
    ))

    for route in route_details or []:
        departure = route.get("departure_date")
        departure_text = (
            departure.strftime("%d %B %Y")
            if hasattr(departure, "strftime")
            else str(departure or "Not available")
        )
        story.append(KeepTogether([
            para(
                f"{route.get('origin_city', '')} to "
                f"{route.get('destination_city', '')}",
                "FlightTitle",
            ),
            para(
                f"Airport route: {route.get('origin') or 'Unavailable'} "
                f"to {route.get('destination') or 'Unavailable'}"
            ),
            para(
                f"Historical connection: "
                f"{route.get('connection_type', 'Not available')}"
            ),
            para(f"Planned departure: {departure_text}"),
            *(
                [para(route["gateway_note"])]
                if route.get("gateway_note") else []
            ),
        ]))

    story.append(Paragraph("3. Upcoming Flight Search", styles["SectionGreen"]))

    ranked = rank_flight_offers(flight_data or {}, limit=10)
    if not flight_data:
        story.append(para("No Sabre flight-search response is available."))
    else:
        story.append(para(
            f"Sabre offers returned: {flight_data.get('offer_count', 0)}. "
            f"Unique ranked offers displayed: {len(ranked)}."
        ))
        story.append(para(
            "Ranking considers stops, available segment duration, airline "
            "codes, price within the same currency and available timing data. "
            "It is a decision-support score, not a cabin-class or luxury-service "
            "certification."
        ))

    if ranked:
        best = ranked[0]
        story.append(Paragraph(
            "Best Overall Recommendation",
            styles["SectionGreen"],
        ))
        best_box = Table([[
            para(
                f"Rank 1 · Score {best['score']}/100<br/>"
                f"Offer ID: {best['offer'].get('offer_id') or 'Not supplied'}"
            ),
        ]], colWidths=[158 * mm])
        best_box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), cream),
            ("BOX", (0, 0), (-1, -1), 0.8, gold),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 9),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ]))
        story.append(best_box)
        story.append(Spacer(1, 5))
        story.append(para("Reasons: " + "; ".join(best["reasons"])))

        for rank, item in enumerate(ranked, start=1):
            offer = item["offer"]
            story.append(Paragraph(
                f"{rank}. Flight offer · Score {item['score']}/100",
                styles["FlightTitle"],
            ))
            story.append(para(
                f"Offer ID: {offer.get('offer_id') or 'Not supplied'}"
            ))
            story.append(para(
                f"Price: {offer.get('total_price', 'Not available')} "
                f"{offer.get('currency', '')} · "
                f"Provider: {offer.get('provider') or 'Not supplied'}"
            ))
            story.append(para(
                f"Stops across offer: {item['stops']} · "
                f"Segment duration total: "
                f"{int(item['duration']) if item['duration'] is not None else 'Not supplied'} minutes"
            ))
            story.append(para("Why it ranked: " + "; ".join(item["reasons"])))

            for journey_number, journey in enumerate(
                offer.get("journeys", []) or [], start=1
            ):
                segments = journey.get("segments", []) or []
                if not segments:
                    continue
                story.append(para(f"Journey {journey_number}:"))
                for segment in segments:
                    airline = (
                        segment.get("marketing_airline") or
                        segment.get("operating_airline") or
                        "Airline not supplied"
                    )
                    flight_number = segment.get("marketing_flight_number") or ""
                    story.append(para(
                        f"{airline}{flight_number}: "
                        f"{segment.get('origin', '?')} "
                        f"{segment.get('departure_date', '')} "
                        f"{segment.get('departure_time', '')} to "
                        f"{segment.get('destination', '?')} "
                        f"{segment.get('arrival_date', '')} "
                        f"{segment.get('arrival_time', '')}"
                    ))

    else:
        story.append(para("No usable flight offers were returned."))

    story.append(Paragraph("4. Important Information", styles["SectionGreen"]))
    story.append(para(
        "Flight prices and availability can change. A returned offer is not "
        "a confirmed booking. The Sabre response used for this report may "
        "not provide cabin class, seat quality, baggage allowance, lounge "
        "access or onboard service details. These must be verified before "
        "presenting a flight as a luxury-cabin recommendation."
    ))

    warnings = (flight_data or {}).get("warnings", []) or []
    if warnings:
        story.append(para("Sabre response warnings:"))
        for warning in warnings:
            story.append(para(f"- {warning}"))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(gold)
        canvas.line(18 * mm, 14 * mm, A4[0] - 18 * mm, 14 * mm)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(muted)
        canvas.drawString(18 * mm, 9 * mm, "ARTE VOYAGES · CONFIDENTIAL")
        canvas.drawRightString(
            A4[0] - 18 * mm, 9 * mm, f"Page {doc.page}"
        )
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    buffer.seek(0)
    return buffer.getvalue()



def show_header():
    st.markdown(
        '<div class="main-title">ARTE VOYAGES</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="subtitle">INTELLIGENT LUXURY TRAVEL PLANNING</div>',
        unsafe_allow_html=True,
    )
    st.markdown("---")


def show_section_heading(title, help_text):
    col1, col2 = st.columns([0.94, 0.06])

    with col1:
        st.markdown(
            f'<div class="section-title">{title}</div>',
            unsafe_allow_html=True,
        )

    with col2:
        with st.popover("i"):
            st.write(help_text)


def display_offer(offer, requested_index=None, route_details=None):
    st.markdown(
        f"**Offer price:** {offer.get('total_price', 'Not available')} "
        f"{offer.get('currency', '')}"
    )

    st.caption(
        f"Provider: {offer.get('provider', 'Not available')} | "
        f"Distribution: {offer.get('distribution_model', 'Not available')}"
    )

    st.caption(
        f"Offer validity: {offer.get('valid_until', 'Not available')}"
    )

    journeys = offer.get("journeys", []) or []

    for journey_number, journey in enumerate(journeys, start=1):
        journey_index = journey.get("requested_journey_index")

        if (
            requested_index is not None
            and journey_index != requested_index
        ):
            continue

        if (
            route_details
            and journey_index is not None
            and 0 <= int(journey_index) < len(route_details)
        ):
            route = route_details[int(journey_index)]
            journey_title = (
                f"{route['origin_city']} → {route['destination_city']}"
            )
        else:
            journey_title = f"Journey {journey_number}"

        st.markdown(f"**{journey_title}**")

        for segment in journey.get("segments", []) or []:
            flight, dep_date, dep_time, arr_date, arr_time, duration = (
                format_segment(segment)
            )

            col1, col2 = st.columns(2)

            with col1:
                st.markdown("**Departure**")
                st.write(f"{dep_date} · {dep_time}")
                st.caption(segment.get("origin", ""))

            with col2:
                st.markdown("**Arrival**")
                st.write(f"{arr_date} · {arr_time}")
                st.caption(segment.get("destination", ""))

            st.write(f"Flight: {flight}")

            if duration is not None:
                st.write(f"Segment duration: {duration} minutes")

            st.divider()




# ---------------------------------------------------------
# SESSION STATE
# ---------------------------------------------------------

if "destination_form_version" not in st.session_state:
    st.session_state.destination_form_version = 0

if "destinations" not in st.session_state:
    st.session_state.destinations = [
        {"city": "", "country": "", "days": 3}
    ]

if "analysis" not in st.session_state:
    st.session_state.analysis = None

if "flight_data" not in st.session_state:
    st.session_state.flight_data = None

if "route_details" not in st.session_state:
    st.session_state.route_details = []

if "trip_start_date" not in st.session_state:
    st.session_state.trip_start_date = date.today()


def clear_destination_widget_state():
    """Remove cached values from all destination input widgets."""
    for index in range(10):
        for field in ("city", "country", "days"):
            key = f"{field}_{index}"
            if key in st.session_state:
                del st.session_state[key]


def open_compatibility_checker():
    clear_destination_widget_state()
    st.session_state.destination_form_version += 1
    st.session_state["page_navigation"] = "Itinerary Compatibility Checker"
    st.session_state.destinations = [
        {"city": "", "country": "", "days": 3}
    ]
    st.session_state.analysis = None
    st.session_state.flight_data = None
    st.session_state.route_details = []


# ---------------------------------------------------------
# SIDEBAR
# ---------------------------------------------------------

with st.sidebar:
    st.markdown(
        f"""
        <div style="font-family:Georgia,serif;font-size:25px;
                    letter-spacing:2px;color:{CREAM};">
            ARTE VOYAGES
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.caption("TRAVEL INTELLIGENCE PLATFORM")
    st.markdown("---")

    page = st.radio(
        "Navigation",
        [
            "Dashboard",
            "Itinerary Compatibility Checker",
            "Itinerary Redundancy Detector",
            "Location Transition Quality Analyzer",
            "About",
        ],
        key="page_navigation",
    )

    st.markdown("---")
    st.caption("PRIVATE JOURNEYS. INTELLIGENTLY PLANNED.")


# ---------------------------------------------------------
# DASHBOARD
# ---------------------------------------------------------

if page == "Dashboard":
    show_header()

    show_section_heading(
        "Travel Intelligence Dashboard",
        "Access all three Arte Voyages travel intelligence modules from one platform.",
    )

    st.write(
        "A travel intelligence module designed to evaluate multi-country "
        "journeys and retrieve upcoming flight offers for consecutive destinations."
    )

    st.markdown("---")

    col1, col2, col3 = st.columns(3)

    for col, number, label in [
        (col1, "01", "Itinerary Validation"),
        (col2, "02", "Airport Connectivity"),
        (col3, "03", "Upcoming Flight Search"),
    ]:
        with col:
            st.markdown(
                f"""
                <div class="metric-card">
                    <div class="metric-value">{number}</div>
                    <div class="metric-label">{label}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("---")
    st.markdown("### Available Modules")

    st.info(
        "Multi-Country Itinerary Compatibility Checker: validates destination "
        "sequences, examines historical airport connectivity, and searches "
        "upcoming flight offers through Sabre."
    )

    st.button(
        "Open Itinerary Compatibility Checker",
        on_click=open_compatibility_checker,
    )

    st.markdown("---")
    st.markdown("### Additional Module")

    st.info(
        "Itinerary Redundancy Detector: compares planned experiences "
        "with traveller history and identifies similar experiences "
        "repeated within the proposed itinerary."
    )

    st.button(
        "Open Itinerary Redundancy Detector",
        on_click=lambda: st.session_state.update({
            "page_navigation": "Itinerary Redundancy Detector"
        }),
    )

    st.markdown("---")
    st.info(
        "Location Transition Quality Analyzer: evaluates travel transitions "
        "using transfer duration, available rest time, travel-style compatibility "
        "and individual traveller requirements."
    )

    st.button(
        "Open Location Transition Quality Analyzer",
        on_click=lambda: st.session_state.update({
            "page_navigation": "Location Transition Quality Analyzer"
        }),
        use_container_width=False,
    )


# ---------------------------------------------------------

# ITINERARY COMPATIBILITY CHECKER
# ---------------------------------------------------------

elif page == "Itinerary Compatibility Checker":
    show_header()

    show_section_heading(
        "Multi-Country Itinerary Compatibility Checker",
        "Enter destinations in the exact order planned by the traveller. "
        "The departure date for each next leg is calculated from the stay "
        "durations entered here.",
    )

    st.write(
        "Plan the traveller's destination sequence, stay durations and trip start date. "
        "The system will evaluate the itinerary and search upcoming flight offers."
    )

    st.markdown("---")

    col1, col2 = st.columns(2)

    with col1:
        if st.button("Load Sample Itinerary", use_container_width=True):
            clear_destination_widget_state()
            st.session_state.destination_form_version += 1
            st.session_state.destinations = [
                {"city": "Delhi", "country": "India", "days": 3},
                {"city": "Kathmandu", "country": "Nepal", "days": 4},
                {"city": "Paro", "country": "Bhutan", "days": 2},
                {"city": "Colombo", "country": "Sri Lanka", "days": 3},
                {"city": "Male", "country": "Maldives", "days": 4},
            ]
            st.session_state.analysis = None
            st.session_state.flight_data = None
            st.session_state.route_details = []
            st.rerun()

    with col2:
        if st.button("Clear All", use_container_width=True):
            clear_destination_widget_state()
            st.session_state.destination_form_version += 1
            st.session_state.destinations = [
                {"city": "", "country": "", "days": 3}
            ]
            st.session_state.analysis = None
            st.session_state.flight_data = None
            st.session_state.route_details = []
            st.rerun()


    # -----------------------------------------------------
    # ITINERARY DOCUMENT UPLOAD
    # -----------------------------------------------------

    st.markdown("### Upload an Existing Itinerary")
    st.caption(
        "Upload a PDF, Word document, TXT or CSV itinerary. "
        "Extracted destinations will be shown for review before use."
    )

    uploaded_itinerary = st.file_uploader(
        "Choose itinerary document",
        type=["pdf", "docx", "txt", "csv"],
        accept_multiple_files=False,
        key="compatibility_itinerary_upload",
    )

    if uploaded_itinerary is not None:
        if st.button(
            "Extract Destinations from Itinerary",
            key="extract_compatibility_destinations",
            use_container_width=True,
        ):
            try:
                extracted = extract_itinerary_destinations(
                    uploaded_itinerary
                )

                if not extracted:
                    st.session_state.pop(
                        "pending_extracted_destinations", None
                    )
                    st.error(
                        "No destinations could be recognised. "
                        "For best results, include city and country names "
                        "or use a CSV with City and Country columns."
                    )
                elif len(extracted) > 10:
                    st.error(
                        "More than 10 destinations were detected. "
                        "Please split the itinerary into smaller sections."
                    )
                else:
                    st.session_state[
                        "pending_extracted_destinations"
                    ] = extracted
                    st.session_state[
                        "pending_extraction_filename"
                    ] = uploaded_itinerary.name

            except Exception as exc:
                st.error(f"Could not read this itinerary: {exc}")

    pending = st.session_state.get(
        "pending_extracted_destinations"
    )
    pending_filename = st.session_state.get(
        "pending_extraction_filename"
    )

    if (
        uploaded_itinerary is not None
        and pending
        and pending_filename == uploaded_itinerary.name
    ):
        st.success(
            f"Detected {len(pending)} destinations. "
            "Review the extracted sequence below."
        )

        st.dataframe(
            pending,
            use_container_width=True,
            hide_index=True,
        )

        st.caption(
            "The original destination order is preserved. "
            "A 3-day editable stay is assigned when the document "
            "does not contain a recognised duration."
        )

        if st.button(
            "Use These Destinations",
            type="primary",
            key="apply_extracted_destinations",
            use_container_width=True,
        ):
            clear_destination_widget_state()
            st.session_state.destination_form_version += 1
            st.session_state.destinations = pending
            st.session_state.analysis = None
            st.session_state.flight_data = None
            st.session_state.route_details = []
            st.session_state.pop(
                "pending_extracted_destinations", None
            )
            st.session_state.pop(
                "pending_extraction_filename", None
            )
            st.session_state["document_import_notice"] = (
                f"Imported {len(pending)} destinations from "
                f"{uploaded_itinerary.name}."
            )
            st.rerun()

    if st.session_state.get("document_import_notice"):
        st.success(st.session_state.pop("document_import_notice"))

    st.markdown("---")

    st.markdown("### Journey Details")

    st.session_state.trip_start_date = st.date_input(
        "Trip start date",
        value=st.session_state.trip_start_date,
        min_value=date.today(),
        help="The date the traveller begins the first destination stay.",
    )

    st.markdown("### Plan Your Destinations")

    for index, destination in enumerate(st.session_state.destinations):
        st.markdown(f"**Destination {index + 1}**")

        city_col, country_col, days_col, remove_col = st.columns(
            [2, 2, 1, 1]
        )

        with city_col:
            destination["city"] = st.text_input(
                "City",
                value=destination["city"],
                key=f"city_{st.session_state.destination_form_version}_{index}",
                placeholder="Enter city",
            )

        with country_col:
            destination["country"] = st.text_input(
                "Country",
                value=destination["country"],
                key=f"country_{st.session_state.destination_form_version}_{index}",
                placeholder="Enter country",
            )

        with days_col:
            destination["days"] = st.number_input(
                "Stay (days)",
                min_value=1,
                max_value=365,
                value=int(destination["days"]),
                step=1,
                key=f"days_{st.session_state.destination_form_version}_{index}",
            )

        with remove_col:
            st.write("")
            st.write("")

            if len(st.session_state.destinations) > 1:
                if st.button("Remove", key=f"remove_{index}"):
                    st.session_state.destination_form_version += 1
                    st.session_state.destinations.pop(index)
                    st.session_state.analysis = None
                    st.session_state.flight_data = None
                    st.session_state.route_details = []
                    st.rerun()

        st.markdown("---")

    if st.button("Add Destination"):
        st.session_state.destination_form_version += 1
        st.session_state.destinations.append(
            {"city": "", "country": "", "days": 3}
        )
        st.session_state.analysis = None
        st.session_state.flight_data = None
        st.session_state.route_details = []
        st.rerun()

    st.markdown("---")

    if st.button(
        "Analyze Itinerary & Search Upcoming Flights",
        type="primary",
        use_container_width=True,
    ):
        destinations = collect_destinations()

        if len(destinations) < 2:
            st.error("Please enter at least two destinations.")

        elif len(destinations) != len(st.session_state.destinations):
            st.error("Please complete all destination fields.")

        elif st.session_state.trip_start_date < date.today():
            st.error("Please select today or a future trip start date.")

        else:
            st.session_state.analysis = None
            st.session_state.flight_data = None
            st.session_state.route_details = []

            try:
                with st.spinner("Analyzing itinerary compatibility..."):
                    analysis = analyze_itinerary(destinations)

                st.session_state.analysis = analysis

                transitions = get_value(
                    analysis, "transitions", []
                ) or []

                validation = get_value(analysis, "validation", None)
                validated_destinations = get_value(
                    validation, "destinations", []
                ) or []

                journeys, route_details = build_sabre_journeys(
                    destinations,
                    transitions,
                    st.session_state.trip_start_date,
                    validated_destinations,
                )

                st.session_state.route_details = route_details

                if not journeys:
                    st.warning(
                        "The itinerary was analyzed, but no airport pairs "
                        "were available for the upcoming flight search."
                    )

                elif not sabre_credentials_available():
                    st.info(
                        "Itinerary analysis completed successfully. "
                        "Live flight offers are unavailable because Sabre "
                        "API credentials have not been configured."
                    )

                else:
                    with st.spinner(
                        "Searching upcoming flights through Sabre..."
                    ):
                        flight_data = search_upcoming_flights(
                            journeys=journeys,
                            adults=1,
                            max_offers=100,
                        )

                    st.session_state.flight_data = flight_data

            except Exception as exc:
                logger.exception("Itinerary or Sabre search failed")
                st.error(f"An error occurred: {exc}")

                if st.session_state.analysis is not None:
                    st.warning(
                        "The itinerary analysis completed, but the upcoming "
                        "flight search could not be completed. Check the "
                        "Sabre configuration or API response."
                    )

    # -----------------------------------------------------
    # RESULTS
    # -----------------------------------------------------

    analysis = st.session_state.analysis

    if analysis is not None:
        st.markdown("---")
        st.markdown("## Itinerary Analysis Results")

        is_feasible = get_value(analysis, "is_feasible", False)

        if is_feasible:
            st.success(
                "The itinerary passed the historical connectivity reference analysis."
            )
        else:
            st.warning(
                "The itinerary requires further review. Check the route details below."
            )

        st.caption(
            "Historical connectivity is a reference only. Upcoming flight offers "
            "are checked separately through Sabre."
        )

        transitions = get_value(analysis, "transitions", []) or []

        direct_count = 0
        one_stop_count = 0
        unavailable_count = 0

        for transition in transitions:
            results = get_value(
                transition, "airport_results", []
            ) or []

            types = [
                str(get_value(item, "connection_type", "")).lower()
                for item in results
            ]

            if any(value == "direct" for value in types):
                direct_count += 1
            elif any("one" in value or "stop" in value for value in types):
                one_stop_count += 1
            else:
                unavailable_count += 1

        metric1, metric2, metric3 = st.columns(3)
        metric1.metric("Historical Direct Routes", direct_count)
        metric2.metric("Historical One-Stop Routes", one_stop_count)
        metric3.metric("Routes Requiring Review", unavailable_count)

        st.markdown("---")
        st.markdown("### Destination Sequence")

        for index, destination in enumerate(
            st.session_state.destinations, start=1
        ):
            st.markdown(
                f"**{index}. {destination['city']}, {destination['country']}** "
                f"— {destination['days']} days"
            )

        st.markdown("---")
        show_section_heading(
            "Planned Route & Departure Dates",
            "Each departure date is calculated by adding the stay durations "
            "of all destinations before that departure. The destination order "
            "is never changed.",
        )

        route_details = st.session_state.route_details

        for route in route_details:
            st.markdown(
                f"**{route['origin_city']} → {route['destination_city']}**"
            )

            same_airport = bool(
                route.get("origin")
                and route.get("destination")
                and route["origin"] == route["destination"]
            )

            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Airport Route",
                "No separate flight route" if same_airport else
                f"{route['origin'] or 'N/A'} → {route['destination'] or 'N/A'}",
            )

            col2.metric(
                "Planned Departure",
                route["departure_date"].strftime("%d %b %Y")
                if route["departure_date"] else "Not available",
            )

            col3.metric(
                "Historical Reference",
                "Same gateway airport" if same_airport else
                route["connection_type"],
            )

            if same_airport:
                st.info(
                    f"Both {route['origin_city']} and "
                    f"{route['destination_city']} resolve to the same "
                    f"airport ({route['origin']}). This leg was excluded "
                    "from flight search. Check the ground-transfer "
                    "arrangements between the two destinations."
                )

            if route.get("gateway_note"):
                st.info(route["gateway_note"])

            st.markdown("---")

        # -------------------------------------------------
        # SABRE UPCOMING FLIGHT OFFERS
        # -------------------------------------------------

        show_section_heading(
            "Upcoming Flight Offers",
            "Flight information is retrieved from Sabre Flight Shop for "
            "the calculated departure dates. Returned offers may come from "
            "different distribution sources, including cached content. "
            "Prices and availability can change and are not a booking confirmation.",
        )

        flight_data = st.session_state.flight_data

        if flight_data is None:
            st.info(
                "No Sabre flight-search response is available. "
                "Check the API configuration or run the analysis again."
            )

        else:
            flight_count = flight_data.get("flight_count", 0)
            journey_count = flight_data.get("journey_count", 0)
            offer_count = flight_data.get("offer_count", 0)

            col1, col2, col3 = st.columns(3)
            col1.metric("Flights Returned", flight_count)
            col2.metric("Journeys Returned", journey_count)
            col3.metric("Offers Returned", offer_count)

            ranked_offers = rank_flight_offers(
                flight_data,
                limit=10,
            )

            st.markdown("### Top Flight Recommendations")
            st.caption(
                f"Showing {len(ranked_offers)} highest-ranked unique offers "
                f"across the complete itinerary, rather than repeating offers "
                f"under individual routes."
            )

            if offer_count == 0 or not ranked_offers:
                st.info(
                    "Sabre returned no usable flight offers for the requested "
                    "itinerary and dates."
                )

            else:
                best = ranked_offers[0]

                st.success(
                    f"Best Overall Recommendation · "
                    f"Score {best['score']}/100 · "
                    f"{best['offer'].get('total_price', 'Price unavailable')} "
                    f"{best['offer'].get('currency', '')}"
                )
                st.write(
                    "**Why this is the best match:** "
                    + "; ".join(best["reasons"])
                )

                for rank, item in enumerate(ranked_offers, start=1):
                    offer = item["offer"]

                    with st.container(border=True):
                        title = (
                            "BEST OVERALL RECOMMENDATION"
                            if rank == 1
                            else f"RANKED FLIGHT OPTION {rank}"
                        )
                        st.markdown(f"**{title}**")
                        st.markdown(
                            f"**Score: {item['score']}/100** · "
                            f"**Price:** "
                            f"{offer.get('total_price', 'Not available')} "
                            f"{offer.get('currency', '')}"
                        )
                        st.caption(
                            f"Stops across itinerary: {item['stops']} · "
                            f"Segment duration total: "
                            f"{int(item['duration']) if item['duration'] is not None else 'Not supplied'} minutes"
                        )
                        st.write("**Ranking factors:** " + "; ".join(item["reasons"]))
                        display_offer(
                            offer,
                            requested_index=None,
                            route_details=route_details,
                        )

            warnings = flight_data.get("warnings", []) or []

            if warnings:
                with st.expander("Sabre response warnings"):
                    for warning in warnings:
                        st.write(warning)

        # -------------------------------------------------
        # REPORT
        # -------------------------------------------------

        report = make_report(
            destinations=collect_destinations(),
            trip_start_date=st.session_state.trip_start_date,
            analysis=analysis,
            route_details=route_details,
            flight_data=flight_data,
        )

        st.download_button(
            label="Download PDF Itinerary & Flight Report",
            data=report,
            file_name="Arte_Voyages_Itinerary_Report.pdf",
            mime="application/pdf",
            use_container_width=True,
        )


# ---------------------------------------------------------
# ABOUT
# ---------------------------------------------------------

elif page == "Itinerary Redundancy Detector":
    render_redundancy_page()

elif page == "Location Transition Quality Analyzer":
    render_location_transition_page()


elif page == "About":
    show_header()

    show_section_heading(
        "About Arte Voyages",
        "An integrated travel intelligence platform for personalized luxury journeys.",
    )

    st.write(
        "Arte Voyages is a travel intelligence platform designed "
        "to support the planning and evaluation of personalized "
        "multi-country journeys. It brings together itinerary "
        "compatibility, experience redundancy detection and "
        "location transition quality analysis in one application."
    )

    st.markdown("---")

    st.markdown("### 1. Multi-Country Itinerary Compatibility Checker")

    st.write(
        "Evaluates multi-country itinerary sequences by validating "
        "destinations, examining historical airport connectivity "
        "and searching for upcoming flight offers through Sabre."
    )

    st.markdown("**Core Capabilities**")
    st.write("- Destination and stay-duration validation")
    st.write("- Multi-country itinerary sequence analysis")
    st.write("- Historical airport connectivity reference")
    st.write("- Automatic departure-date calculation")
    st.write("- Upcoming flight offer search through Sabre")
    st.write("- Flight timings, journey details and offer prices")
    st.write("- Downloadable itinerary analysis report")

    st.markdown("---")

    st.markdown("### 2. Itinerary Redundancy Detector")

    st.write(
        "Analyzes proposed travel experiences against a traveller's "
        "previous experience history and identifies repeated or "
        "similar experiences within the planned itinerary."
    )

    st.markdown("**Core Capabilities**")
    st.write("- Traveller experience history through manual entry or CSV upload")
    st.write("- Proposed experience input through manual entry or file upload")
    st.write("- Detection of previously visited experiences")
    st.write("- Identification of similar experiences across destinations")
    st.write("- GREEN, YELLOW and RED redundancy classifications")
    st.write("- Explanation of detected similarities")
    st.write("- Downloadable analysis report")

    st.markdown("---")

    st.markdown("### 3. Location Transition Quality Analyzer")

    st.write(
        "Evaluates the quality of travel transitions between "
        "consecutive destinations by considering transfer duration, "
        "available rest time, travel-style compatibility and "
        "individual traveller requirements."
    )

    st.markdown("**Core Capabilities**")
    st.write("- Individual traveller profiles and travel preferences")
    st.write("- Transfer duration and transport-mode assessment")
    st.write("- Rest-time compatibility evaluation")
    st.write("- Travel-style transition assessment")
    st.write("- Mobility and accessibility consideration")
    st.write("- Individual traveller scores and transition quality classification")
    st.write("- Consolidated itinerary recommendations")
    st.write("- Downloadable analysis report")

    st.markdown("---")

    st.markdown("### Integrated Travel Intelligence")

    st.write(
        "Together, these three modules support different aspects "
        "of itinerary planning: destination and flight connectivity, "
        "experience variety, and the quality of travel between "
        "destinations."
    )

    st.info(
        "Analysis results and recommendations depend on the "
        "availability and accuracy of the information provided. "
        "Historical connectivity does not confirm current flight "
        "availability, and transition recommendations are advisory."
    )

    st.markdown("---")

    st.caption("ARTE VOYAGES | TRAVEL INTELLIGENCE")
