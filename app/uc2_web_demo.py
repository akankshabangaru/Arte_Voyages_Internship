"""Small browser demo for the travel enquiry extractor (standard library only).

Run from the project root:
    python app/uc2_web_demo.py            (then open http://localhost:8000)
    python app/uc2_web_demo.py --port 8080

Features: one enquiry or several (one per line), two modes (rules only, or rules
plus the trained tagger), a tag on every value showing where it came from, a
review form to correct values, CSV/JSON export and the test score. The other
modes (first tagger, field-selective, model layer) stay available to the server
and the API but are not shown on the page.

The server only listens on this computer (127.0.0.1). The page inserts all
results with textContent, never as HTML, so pasted text cannot run as code.
The gold-set sample is read from data/uc2_inquiries/gold/ at start-up and is
not stored in this file; if that file is missing the button is disabled. If
the model or tagger files are missing, the demo says so and that mode is off.
"""

from __future__ import annotations

import argparse
import calendar
import csv
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "app"))

from theme import THEME_CSS, masthead  # noqa: E402
from uc2_info import INFO_CSS, info_script  # noqa: E402

from src.uc2_extractor import lexicon as lx  # noqa: E402
from src.uc2_extractor.corrections import (  # noqa: E402
    CORRECTIONS_FILE,
    CorrectionError,
    count_corrections,
    save_correction,
)
from src.uc2_extractor.extract import extract_profile  # noqa: E402
from src.uc2_extractor.metrics import ALL_FIELDS, profile_to_values  # noqa: E402
from src.uc2_extractor.schema import ClientProfile, PartialDate, load_band_config  # noqa: E402
from src.uc2_extractor.tagger import check_tagger  # noqa: E402

GOLD_FILE = ROOT / "data" / "uc2_inquiries" / "gold" / "enquiries.csv"
GOLD_SAMPLE_ID = "P02-en"  # honeymoon enquiry with a GBP budget and an ambiguous date
MAX_CHARS = 20_000
MAX_BATCH = 50

SAMPLES = [
    {"label": "English: anniversary",
     "text": "Anniversary trip for two, late February, we love gardens, no early mornings"},
    {"label": "French: Rajasthan",
     "text": "Nous sommes deux adultes et deux enfants, nous voulons visiter le Rajasthan pendant dix nuits"},
    {"label": "German: unclear dates (3/4)",
     "text": "Wir reisen vom 3/4 bis 10/4, zwei Erwachsene, vegetarisch"},
    {"label": "English: flight to Zanzibar", "mode": "tagger2",
     "text": "We would like to fly to Zanzibar on May 9th in coach, for two people."},
]

# Copied from docs/uc2_results.md (F1, all fields pooled, exact match). Held-out set 1: enquiries
# written and frozen before scoring, scored once.
SCORES = {
    "real": {
        "title": "How well it works",
        "note": "Tested on 45 new enquiries that were written and locked before the test, and scored once. "
                "F1 combines how many values it found and how many of them were right: 1.00 would be perfect.",
        "rows": [["Rules only", "0.81", "0.88", "0.86"]],
    },
}

# Field list and allowed values for the review-and-correct form.
CORRECTION_FIELDS = [
    {"name": "language", "label": "Language", "kind": "select", "options": ["", "en", "fr", "de"]},
    {"name": "destination", "label": "Destination", "kind": "list",
     "options": sorted(lx.DESTINATIONS), "free": True},
    {"name": "start_date", "label": "Start date", "kind": "text", "hint": "2027-03-04, --03-04 or --03"},
    {"name": "end_date", "label": "End date", "kind": "text", "hint": "2027-03-18, --03-18 or --03"},
    {"name": "duration", "label": "Trip length", "kind": "text", "hint": "10 nights, 12 days or 2 weeks"},
    {"name": "dates_ambiguous", "label": "Unclear dates", "kind": "list", "options": [], "remove_only": True},
    {"name": "party_size", "label": "Party size", "kind": "text", "hint": "number"},
    {"name": "adults", "label": "Adults", "kind": "text", "hint": "number"},
    {"name": "children", "label": "Children", "kind": "text", "hint": "number"},
    {"name": "ages", "label": "Ages", "kind": "list", "options": [], "free": True, "hint": "one age per value"},
    {"name": "budget_min", "label": "Budget from", "kind": "text", "hint": "number"},
    {"name": "budget_max", "label": "Budget up to", "kind": "text", "hint": "number"},
    {"name": "currency", "label": "Currency", "kind": "text", "hint": "USD, EUR, GBP, INR, CHF"},
    {"name": "budget_basis", "label": "Budget basis", "kind": "select", "options": ["", "per_trip", "per_person"]},
    {"name": "budget_band", "label": "Budget band", "kind": "select",
     "options": [""] + [b.label for b in load_band_config().band]},
    {"name": "accommodation", "label": "Accommodation", "kind": "list", "options": sorted(lx.ACCOMMODATION)},
    {"name": "flights", "label": "Flights", "kind": "list", "free": True,
     "options": sorted(lx.FLIGHT_CLASSES) + [f"departure from {c}" for c in sorted(lx.FLIGHT_ORIGINS)]},
    {"name": "interests", "label": "Interests", "kind": "list", "options": sorted(lx.INTERESTS)},
    {"name": "dietary", "label": "Dietary", "kind": "list", "options": sorted(lx.DIETARY)},
    {"name": "occasion", "label": "Occasion", "kind": "list", "options": sorted(lx.OCCASIONS)},
    {"name": "special_requests", "label": "Special requests", "kind": "list", "options": sorted(lx.SPECIAL_REQUESTS)},
]
assert [f["name"] for f in CORRECTION_FIELDS] == list(ALL_FIELDS)

LANGUAGE_NAMES = {"en": "English", "fr": "French", "de": "German"}
ROWS = [
    ("language", "Language"),
    ("destination", "Destination"),
    ("dates", "Dates"),
    ("travellers", "Travellers"),
    ("budget", "Budget"),
    ("accommodation", "Accommodation"),
    ("flights", "Flights"),
    ("interests", "Interests"),
    ("dietary", "Dietary"),
    ("occasion", "Occasion"),
    ("special_requests", "Special requests"),
]
LIST_KEYS = ("destination", "accommodation", "flights", "interests", "dietary", "occasion", "special_requests")


def load_gold_sample() -> dict:
    sample = {"label": "English: honeymoon, GBP budget", "text": None}
    try:
        with open(GOLD_FILE, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if row["id"] == GOLD_SAMPLE_ID:
                    sample["text"] = row["text"]
                    break
    except OSError:
        pass
    return sample


def check_model() -> tuple[bool, str]:
    """Load the model once at start-up; report whether it is usable."""
    try:
        from src.uc2_extractor.semantic import DEFAULT_THRESHOLD, default_embedder

        default_embedder()(["warm-up"])
        return True, f"Model available (threshold {DEFAULT_THRESHOLD})."
    except Exception as exc:  # missing files or packages
        return False, f"Model not available, so the demo runs rules only ({type(exc).__name__}: {exc})"


# ---------------------------------------------------------------------------
# Turning a profile into readable rows
# ---------------------------------------------------------------------------


def _date(d: PartialDate) -> str:
    parts = []
    if d.day is not None:
        parts.append(str(d.day))
    parts.append(calendar.month_name[d.month])
    if d.year is not None:
        parts.append(str(d.year))
    return " ".join(parts)


def _amount(x: float) -> str:
    return f"{x:,.0f}" if float(x).is_integer() else f"{x:,.2f}"


def describe_sections(p: ClientProfile) -> dict[str, str]:
    """Readable text for the language, dates, travellers and budget sections."""
    out = {"language": "", "dates": "", "travellers": "", "budget": ""}
    if p.language:
        out["language"] = f"{LANGUAGE_NAMES[p.language]} ({p.language})"

    d = p.dates
    bits = []
    if d.start and d.end:
        bits.append(f"{_date(d.start)} to {_date(d.end)}")
    elif d.start:
        bits.append(f"from {_date(d.start)}")
    elif d.end:
        bits.append(f"until {_date(d.end)}")
    if d.duration:
        bits.append(f"{d.duration.value} {d.duration.unit if d.duration.value != 1 else d.duration.unit[:-1]}")
    for a in d.ambiguous:
        readings = " or ".join(_date(r) for r in a.readings)
        bits.append(f"'{a.text}' is unclear ({readings})")
    out["dates"] = "; ".join(bits)

    t = p.travellers
    bits = []
    if t.party_size is not None:
        bits.append(f"{t.party_size} {'person' if t.party_size == 1 else 'people'}")
    split = []
    if t.adults is not None:
        split.append(f"{t.adults} adult{'s' if t.adults != 1 else ''}")
    if t.children is not None:
        split.append(f"{t.children} child{'ren' if t.children != 1 else ''}")
    if split:
        bits.append(", ".join(split) if not bits else f"({', '.join(split)})")
    if t.ages:
        bits.append("ages " + ", ".join(str(a) for a in t.ages))
    out["travellers"] = " ".join(bits)

    b = p.budget
    if b.amount_min is not None or b.amount_max is not None:
        cur = f" {b.currency}" if b.currency else " (currency not stated)"
        if b.amount_min is not None and b.amount_max is not None and b.amount_min != b.amount_max:
            text = f"{_amount(b.amount_min)} to {_amount(b.amount_max)}{cur}"
        elif b.amount_min is None:
            text = f"up to {_amount(b.amount_max)}{cur}"
        elif b.amount_max is None:
            text = f"at least {_amount(b.amount_min)}{cur}"
        else:
            text = f"{_amount(b.amount_min)}{cur}"
        if b.basis:
            text += ", " + b.basis.replace("_", " ")
        if b.band:
            text += f"; band {b.band} (placeholder)"
        out["budget"] = text
    return out


def section_source(p: ClientProfile, key: str) -> tuple[str, Optional[float]]:
    """Where a section's text came from. A section can mix rule values and tagger values."""
    crf = [x.confidence for x in p.provenance if x.field == key and x.source == "crf"]
    if not crf:
        return "rule", None
    has_rule = any(x.field == key and x.source == "rule" for x in p.provenance)
    return ("rule+crf" if has_rule else "crf"), min(crf)


def build_rows(p: ClientProfile) -> list[dict]:
    """One row per field: items with their source and confidence, and the evidence."""
    sections = describe_sections(p)
    source = {(x.field, x.value): x for x in p.provenance}
    evidence: dict[str, list[dict]] = {}
    for ev in p.evidence:
        evidence.setdefault(ev.field, []).append({"text": ev.text, "source": ev.source})

    rows = []
    for key, label in ROWS:
        if key in LIST_KEYS:
            items = []
            for value in getattr(p, key):
                prov = source.get((key, value))
                items.append({
                    "text": value,
                    "source": prov.source if prov else "rule",
                    "confidence": prov.confidence if prov else None,
                })
        else:
            origin, confidence = section_source(p, key)
            items = [{"text": sections[key], "source": origin, "confidence": confidence}] if sections[key] else []
        rows.append({"label": label, "items": items, "evidence": evidence.get(key, [])})
    return rows


# field -> (name in the legend, colour); soft tints of the page inks
COLOURS = {
    "destination": ("Destination", "#bfe1dc"),
    "dates": ("Dates", "#f9dc9a"),
    "travellers": ("Travellers", "#d3e8c6"),
    "budget": ("Budget", "#f5c7b4"),
    "accommodation": ("Accommodation", "#d8d5f0"),
    "flights": ("Flights", "#c6e0f0"),
    "interests": ("Interests", "#f3cfa0"),
    "dietary": ("Diet", "#e2ebb4"),
    "occasion": ("Occasion", "#f0c4d1"),
    "special_requests": ("Special requests", "#e3d9c9"),
}
ORDER = {field: i for i, field in enumerate(COLOURS)}


def highlight_segments(text: str, evidence) -> list[dict]:
    """Cut the text at every evidence edge. Joined together, the pieces are exactly the text.

    Each piece lists the fields whose evidence covers it, so overlapping evidence is kept.
    Evidence that does not match the text at its position is skipped.
    """
    spans = [(e.start, e.end, e.field) for e in evidence
             if e.field in COLOURS and 0 <= e.start < e.end <= len(text) and text[e.start:e.end] == e.text]
    cuts = sorted({0, len(text)} | {s[0] for s in spans} | {s[1] for s in spans})
    pieces: list[dict] = []
    for a, b in zip(cuts, cuts[1:]):
        fields = sorted({f for start, end, f in spans if start <= a and b <= end}, key=ORDER.get)
        if pieces and pieces[-1]["fields"] == fields:
            pieces[-1]["text"] += text[a:b]
        else:
            pieces.append({"text": text[a:b], "fields": fields})
    return pieces


def build_response(text: str, use_model: bool, use_tagger: bool = False) -> dict:
    profile = extract_profile(text, model=use_model, tagger=use_tagger)
    flags = [{"field": f.field.replace("_", " "), "kind": f.kind, "message": f.message} for f in profile.flags]
    return {"rows": build_rows(profile), "flags": flags, "profile": profile.model_dump(mode="json"),
            "values": profile_to_values(profile), "segments": highlight_segments(text, profile.evidence)}


def handle_save(data: Optional[dict], model_available: bool, path: Path = CORRECTIONS_FILE,
                tagger_available: bool = False, tagger2_available: bool = False,
                tagger2s_available: bool = False, xlmr_available: bool = False) -> tuple[int, dict]:
    """Save one correction. The extracted profile is recomputed from the text on
    the server, so the saved 'extracted' part cannot be altered in the browser."""
    if not isinstance(data, dict):
        return 400, {"error": "request must be JSON with 'text', 'mode' and 'corrected'"}
    text = str(data.get("text", "")).strip()
    corrected = data.get("corrected")
    if not text or len(text) > MAX_CHARS:
        return 400, {"error": "enquiry is empty or too long"}
    if not isinstance(corrected, dict) or not all(isinstance(v, str) for v in corrected.values()):
        return 400, {"error": "'corrected' must map field names to text values"}
    use_model = data.get("mode") == "model" and model_available
    use_tagger = ("xlmr" if data.get("mode") == "xlmr" and xlmr_available
                  else "v2_selective" if data.get("mode") == "tagger2s" and tagger2s_available
                  else "v2" if data.get("mode") == "tagger2" and tagger2_available
                  else data.get("mode") == "tagger" and tagger_available)
    extracted = extract_profile(text, model=use_model, tagger=use_tagger)
    try:
        count = save_correction(text, extracted, corrected, path)
    except CorrectionError as exc:
        return 400, {"error": f"Not saved: {exc}"}
    return 200, {"count": count}


def build_batch(texts: list[str], use_model: bool, use_tagger: bool = False) -> list[dict]:
    """A short summary row per enquiry for the several-enquiries table."""
    out = []
    for i, text in enumerate(texts, 1):
        p = extract_profile(text, model=use_model, tagger=use_tagger)
        sections = describe_sections(p)
        source = {(x.field, x.value): x for x in p.provenance}

        def shown(key):  # batch cells are plain text, so a tagger value is marked in the text
            return f"{sections[key]} (crf)" if sections[key] and section_source(p, key)[0] != "rule" else sections[key]

        def items(key):
            return [{"text": v, "source": source[(key, v)].source if (key, v) in source else "rule",
                     "confidence": source[(key, v)].confidence if (key, v) in source else None}
                    for v in getattr(p, key)]

        details = []
        for key in ("accommodation", "flights", "interests", "dietary", "occasion", "special_requests"):
            for item in items(key):
                details.append({**item, "text": f"{key.replace('_', ' ')}: {item['text']}"})
        out.append({
            "n": i,
            "text": text,
            "language": p.language or "",
            "destination": items("destination"),
            "dates": shown("dates"),
            "travellers": shown("travellers"),
            "budget": shown("budget"),
            "details": details,
            "flags": len(p.flags),
            "values": profile_to_values(p),
        })
    return out


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------

# Look of the parts only this page has (the shared look is in theme.py).
PAGE_CSS = """
  .controls { border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); padding: 12px 0;
              gap: 10px 36px; margin: 0 0 18px; }
  .controls strong { font-family: var(--label); font-weight: 400; font-size: 15px; color: var(--muted); margin-right: 8px; }
  .controls label { font-family: var(--label); font-size: 16px; padding: 5px 12px; border: 1px solid var(--line-strong);
                    margin-left: -1px; background: var(--sheet); }
  .controls label:has(input:checked) { background: var(--accent); border-color: var(--accent); color: #fffaf0; }
  .controls label input[type=radio] { position: absolute; opacity: 0; width: 1px; height: 1px; }
  .controls label:focus-within { outline: 2px solid var(--marigold); outline-offset: 2px; }
  textarea { height: 170px; font-size: 18px; }
  .buttons { align-items: baseline; margin: 16px 0 10px; gap: 6px 4px; }
  .try { font-style: italic; color: var(--muted); margin: 0 6px 0 18px; }
  #samples button { border: none; background: none; padding: 2px 4px; font-family: var(--text); font-size: 16px;
                    color: var(--accent); text-decoration: underline; text-decoration-color: var(--marigold);
                    text-underline-offset: 4px; }
  #samples button:hover { color: var(--accent-deep); text-decoration-thickness: 2px; }
  #samples button + button::before { content: ""; }
  #status { color: var(--muted); font-size: 15px; font-style: italic; }
  .legend { display: flex; flex-wrap: wrap; gap: 6px 18px; list-style: none; padding: 0; margin: 4px 0 12px; }
  .legend li { background: none !important; font-family: var(--label); font-size: 14px; color: var(--muted);
               display: inline-flex; align-items: center; gap: 7px; padding: 0; }
  .legend li::before { content: ""; width: 12px; height: 12px; background: var(--swatch); border: 1px solid rgba(31,36,48,0.15); }
  #marked { background: #fffdf9; border: 1px solid var(--line); border-left: 3px solid var(--marigold); border-radius: 2px;
            padding: 20px 24px; font-size: 19px; line-height: 2.05; white-space: pre-wrap; }
  mark { color: var(--ink); padding: 2px 4px; border-radius: 2px; }
  td.field { font-family: var(--label); font-size: 17px; width: 16%; white-space: nowrap; }
  td.source { font-style: italic; color: #5d5446; }
  .empty { color: #b3a996; }
  .tag { font-family: var(--label); font-size: 12px; padding: 0 6px; border-radius: 2px; margin-left: 6px;
         font-style: normal; border: 1px solid var(--line-strong); color: var(--muted); background: transparent; }
  .tag.rule { border-color: var(--line-strong); color: var(--muted); }
  .tag.crf { border-color: #9cc3ae; color: var(--jade); }
  .tag.model { border-color: #b4bbe0; color: #2f3d8f; }
  .flags { margin-top: 28px; background: var(--marigold-soft); border: none; border-left: 3px solid var(--marigold);
           border-radius: 2px; padding: 18px 24px; }
  .flags h3 { font-size: 26px; color: #6b4208; margin: 0 0 8px; }
  .kind { color: var(--terracotta); font-family: var(--label); font-weight: 400; font-style: italic; }
  pre { background: #2a2f3b; color: #efe6d4; border: none; border-radius: 2px; padding: 16px 18px; font-size: 14px; }
  .review { margin-top: 34px; background: transparent; border: 1px solid var(--line-strong); border-radius: 2px;
            padding: 24px 28px; }
  .review h3 { font-size: 28px; margin: 0 0 4px; }
  .review table td { border-bottom: 1px solid var(--line); }
  .review input[type=text], .review select { font-size: 16px; padding: 6px 10px; min-width: 260px; }
  .chip { background: var(--paper); border: 1px solid var(--line-strong); border-radius: 2px; padding: 2px 3px 2px 10px; }
  .chip button { font-size: 13px; padding: 0 6px; margin-left: 4px; border: none; background: none; }
  .addbox button { font-size: 14px; padding: 5px 12px; }
  .hint { color: #8a8174; font-size: 14px; font-style: italic; }
  .saved { color: var(--jade); font-style: italic; }
  .score-caption { margin: 6px 0 4px; font-family: var(--label); font-size: 15px; color: var(--muted); }
  .score-tiles { display: grid; grid-template-columns: repeat(3, minmax(0, 220px)); max-width: 700px;
                 border-top: 1px solid var(--ink); }
  .score-tile { padding: 14px 20px 10px 0; display: flex; flex-direction: column; }
  .score-tile + .score-tile { padding-left: 22px; border-left: 1px solid var(--line); }
  .score-lang { font-style: italic; color: var(--muted); font-size: 16px; }
  .score-num { font-family: var(--display); font-size: 56px; line-height: 1.05; color: var(--accent); }
"""


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Inquiry Extractor</title>
<style>
  body { font-family: Arial, Helvetica, sans-serif; font-size: 20px; line-height: 1.45;
         color: #1a1a1a; background: #ffffff; margin: 0; }
  main { max-width: 1200px; margin: 0 auto; padding: 24px 20px 40px; }
  h1 { font-size: 32px; margin: 0 0 12px; }
  h2 { font-size: 24px; margin: 28px 0 8px; }
  textarea { width: 100%; box-sizing: border-box; height: 170px; font-size: 20px; padding: 12px;
             border: 2px solid #888; border-radius: 6px; font-family: inherit; }
  .controls { margin: 12px 0 8px; display: flex; flex-wrap: wrap; gap: 18px; align-items: center; }
  .controls label { cursor: pointer; }
  .buttons { margin: 10px 0 16px; display: flex; flex-wrap: wrap; gap: 10px; }
  button { font-size: 18px; padding: 10px 16px; border-radius: 6px; border: 2px solid #555;
           background: #f2f2f2; cursor: pointer; }
  button.primary { background: #1f4e8c; color: #fff; border-color: #1f4e8c; font-weight: bold; }
  button:disabled { opacity: 0.45; cursor: not-allowed; }
  table { width: 100%; border-collapse: collapse; margin-top: 8px; }
  th, td { text-align: left; vertical-align: top; padding: 10px 12px; border-bottom: 1px solid #ccc; }
  th { background: #eef1f5; }
  td.field { font-weight: bold; width: 16%; white-space: nowrap; }
  td.source { color: #444; font-style: italic; }
  .empty { color: #9a9a9a; font-style: normal; }
  .item { display: inline-block; margin: 0 10px 4px 0; }
  .tag { font-size: 14px; padding: 1px 6px; border-radius: 4px; margin-left: 4px; font-style: normal;
         vertical-align: middle; white-space: nowrap; }
  .tag.rule { background: #e6e6e6; color: #333; }
  .tag.model { background: #dbe8ff; color: #123a7a; border: 1px solid #7a9fd6; }
  .tag.crf { background: #d7f0dc; color: #14532d; border: 1px solid #5fa873; }
  .notice { padding: 10px 14px; border-radius: 6px; background: #f2f2f2; border: 1px solid #ccc; }
  .notice.warn { background: #fff4d6; border-color: #e0a100; }
  .flags { margin-top: 22px; padding: 14px 18px; background: #fff4d6; border: 2px solid #e0a100;
           border-radius: 6px; }
  .flags h3 { font-size: 22px; margin: 0 0 8px; color: #7a5200; }
  .flags ul { margin: 0; padding-left: 24px; }
  .kind { font-weight: bold; color: #7a5200; }
  pre { background: #f6f6f6; border: 1px solid #ccc; padding: 12px; font-size: 15px;
        overflow-x: auto; white-space: pre-wrap; }
  .error { color: #a00000; font-weight: bold; }
  .scores table { max-width: 900px; }
  .scores .real th { background: #dff0d8; }
  .small { font-size: 17px; color: #555; }
  .review { margin-top: 26px; padding: 16px 18px; border: 2px solid #1f4e8c; border-radius: 6px; }
  .review h3 { margin: 0 0 6px; font-size: 22px; }
  .review table td { vertical-align: middle; }
  .review input[type=text], .review select { font-size: 18px; padding: 6px 8px; border: 1px solid #888;
             border-radius: 4px; min-width: 260px; }
  .chip { display: inline-block; margin: 2px 6px 2px 0; padding: 3px 4px 3px 10px; background: #eef1f5;
          border: 1px solid #9aa7b8; border-radius: 14px; }
  .chip button { font-size: 15px; padding: 0 7px; margin-left: 4px; border-radius: 10px; border-width: 1px; }
  .addbox { display: inline-flex; gap: 6px; margin-top: 4px; }
  .addbox button { font-size: 16px; padding: 4px 10px; }
  .hint { font-size: 15px; color: #666; }
  .saved { font-weight: bold; color: #1d6b2c; }
  .legend { display: flex; flex-wrap: wrap; gap: 8px; list-style: none; padding: 0; margin: 8px 0 10px; }
  .legend li { padding: 2px 10px; border-radius: 4px; font-size: 16px; }
  #marked { white-space: pre-wrap; line-height: 1.8; padding: 12px 16px; border: 1px solid #ccc; border-radius: 6px;
            background: #fcfcfc; }
  mark { color: #111; padding: 2px 3px; border-radius: 4px; }
  footer { margin-top: 32px; padding-top: 12px; border-top: 1px solid #ccc; color: #555; font-size: 17px; }
__INFO_CSS__
__THEME_CSS__
</style>
</head>
<body class="t-extractor">
__MASTHEAD__
<main>
  <p id="model-status" hidden></p>

  <div class="controls">
    <span><strong>Input:</strong>
      <label><input type="radio" name="input" value="one" checked> one enquiry</label>
      <label><input type="radio" name="input" value="many"> several enquiries, one per line</label><span data-info-slot="several"></span>
    </span>
    <span><strong>Mode:</strong><span data-info-slot="mode"></span>
      <label><input type="radio" name="mode" value="rules" checked> rules only</label>
      <label id="tagger2-choice"><input type="radio" name="mode" value="tagger2"> rules + trained tagger</label>
      <label id="xlmr-choice" hidden><input type="radio" name="mode" value="xlmr"> rules + transformer tagger</label>
      <label id="tagger-choice" hidden><input type="radio" name="mode" value="tagger"> rules + first tagger</label>
      <label id="tagger2s-choice" hidden><input type="radio" name="mode" value="tagger2s"> rules + new tagger (field-selective)</label>
      <label id="model-choice" hidden><input type="radio" name="mode" value="model"> rules + model</label>
    </span>
  </div>
  <textarea id="enquiry" maxlength="20000" aria-label="Enquiry text" placeholder="Paste a travel enquiry in English, French or German"></textarea>
  <div class="buttons">
    <button class="primary" id="extract">Extract</button>
    <span class="try">or try an example</span>
    <span id="samples"></span>
  </div>
  <p id="status"></p>

  <div id="single" hidden>
    <h2>Words used from the enquiry<span data-info-slot="highlight"></span></h2>
    <ul id="legend" class="legend"></ul>
    <div id="marked"></div>
    <h2>Client profile</h2>
    <p class="small">Tags: <span class="tag rule">rule</span><span data-info-slot="tag_rule"></span>
      <span class="tag crf">tagger 0.xx</span><span data-info-slot="tag_crf"></span></p>
    <table>
      <thead><tr><th>Field</th><th>Value</th><th>Taken from the text<span data-info-slot="source"></span></th></tr></thead>
      <tbody id="rows"></tbody>
    </table>
    <div class="flags">
      <h3>Check these<span data-info-slot="flags"></span></h3>
      <ul id="flags"></ul>
    </div>
    <p><button id="toggle-json">Show raw JSON</button>
      <button id="single-json">Download JSON</button> <button id="single-csv">Download CSV</button><span data-info-slot="export"></span></p>
    <pre id="json" hidden></pre>

    <div class="review">
      <h3>Review and correct</h3>
      <p class="small">Edit a value, remove a wrong one with &#x2715;, or add a missing one, then save.
        Lists can take several values.</p>
      <table><tbody id="review-rows"></tbody></table>
      <p>
        <button class="primary" id="save-corrections">Save corrections</button><span data-info-slot="save"></span>
        <button id="reset-corrections">Undo my changes</button>
        <span id="save-status"></span>
      </p>
    </div>
  </div>

  <div id="batch" hidden>
    <table>
      <thead><tr><th>#</th><th>Lang.</th><th>Destination</th><th>Dates</th><th>Travellers</th>
        <th>Budget</th><th>Other details</th><th>Flags</th></tr></thead>
      <tbody id="batch-rows"></tbody>
    </table>
    <p><button id="batch-json">Download JSON</button> <button id="batch-csv">Download CSV</button></p>
  </div>

  <section class="scores">
    <div id="scores"></div>
  </section>

  <footer>The rules read every enquiry; the trained tagger only fills what the rules left empty. Budget groups are
    example values. Corrections are saved on this computer only.</footer>
</main>
<script>
__INFO_JS__
const SAMPLES = __SAMPLES__;
const SCORES = __SCORES__;
const MODEL = __MODEL__;
const TAGGER = __TAGGER__;
const FIELDS = __FIELDS__;
const COLOURS = __COLOURS__;
const TAGGER2 = __TAGGER2__;
const TAGGER2S = __TAGGER2S__;
const XLMR = __XLMR__;
if (XLMR.available) document.getElementById("xlmr-choice").hidden = false;
const ALL_FIELDS = __ALL_FIELDS__;
let lastSingle = null;
let lastBatch = null;
let lastRequest = null;      // {text, mode} of the enquiry shown in the review form
let originalValues = null;   // values as extracted
let reviewValues = null;     // values being edited
const box = document.getElementById("enquiry");
const statusLine = document.getElementById("status");

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function choice(name) { return document.querySelector('input[name="' + name + '"]:checked').value; }
function tag(item) {
  if (item.source === "model") return el("span", "model " + item.confidence.toFixed(2), "tag model");
  if (item.source === "crf") return el("span", "tagger " + item.confidence.toFixed(2), "tag crf");
  if (item.source === "rule+crf") return el("span", "rule + tagger " + item.confidence.toFixed(2), "tag crf");
  return el("span", "rule", "tag rule");
}
function itemList(items) {
  const td = el("td");
  if (!items.length) { td.appendChild(el("span", "\\u2014", "empty")); return td; }
  for (const it of items) {
    const span = el("span", null, "item");
    span.appendChild(document.createTextNode(it.text));
    span.appendChild(tag(it));
    td.appendChild(span);
  }
  return td;
}

// model status and toggle
const status = document.getElementById("model-status");
status.textContent = MODEL.message + " " + TAGGER.message + " " + TAGGER2.message;
if (!TAGGER2S.available) {
  document.querySelector('#tagger2s-choice input').disabled = true;
  document.getElementById("tagger2s-choice").title = "Field list not found";
}
if (!TAGGER2.available) {
  status.className = "notice warn";
  document.querySelector('#tagger2-choice input').disabled = true;
  document.getElementById("tagger2-choice").title = "New tagger file not found";
}

// export
function download(name, type, text) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], {type}));
  link.download = name;
  document.body.appendChild(link);
  link.click();
  setTimeout(() => { URL.revokeObjectURL(link.href); link.remove(); }, 1000);
}
function csvCell(v) {
  let s = String(v === undefined || v === null ? "" : v);
  if (/^[=+@-]/.test(s)) s = "'" + s;  // a spreadsheet must not read a value as a formula
  return '"' + s.replace(/"/g, '""') + '"';
}
function csv(rows) { return rows.map(r => r.map(csvCell).join(",")).join("\\r\\n") + "\\r\\n"; }
document.getElementById("single-json").addEventListener("click", () => {
  if (lastSingle) download("enquiry_profile.json", "application/json", JSON.stringify(lastSingle.profile, null, 2));
});
document.getElementById("single-csv").addEventListener("click", () => {
  if (lastSingle) download("enquiry_profile.csv", "text/csv", csv([["field", "value"]].concat(ALL_FIELDS.map(f => [f, lastSingle.values[f]]))));
});
document.getElementById("batch-json").addEventListener("click", () => {
  if (lastBatch) download("enquiries.json", "application/json",
    JSON.stringify(lastBatch.map(r => Object.assign({n: r.n, text: r.text}, r.values)), null, 2));
});
document.getElementById("batch-csv").addEventListener("click", () => {
  if (lastBatch) download("enquiries.csv", "text/csv",
    csv([["n", "text"].concat(ALL_FIELDS)].concat(lastBatch.map(r => [r.n, r.text].concat(ALL_FIELDS.map(f => r.values[f]))))));
});
if (!MODEL.available) {
  status.className = "notice warn";
  const radio = document.querySelector('#model-choice input');
  radio.disabled = true;
  document.getElementById("model-choice").title = "Model files not found: rules only";
}
if (!TAGGER.available) {
  status.className = "notice warn";
  document.querySelector('#tagger-choice input').disabled = true;
  document.getElementById("tagger-choice").title = "Tagger file not found: rules only";
}

// sample buttons
const sampleSpan = document.getElementById("samples");
for (const s of SAMPLES) {
  const b = el("button", s.label);
  if (s.text === null) {
    b.disabled = true;
    b.title = "Example file not found";
  } else {
    b.addEventListener("click", () => {
      document.querySelector('input[name="input"][value="one"]').checked = true;
      const wanted = s.mode ? document.querySelector('input[name="mode"][value="' + s.mode + '"]') : null;
      if (wanted && !wanted.disabled) wanted.checked = true;
      box.value = s.text; extract();
    });
  }
  sampleSpan.appendChild(b);
  sampleSpan.appendChild(document.createTextNode(" "));
}
// ?sample=N opens the page with example N already extracted (handy for a demo link)
const sampleNo = new URLSearchParams(location.search).get("sample");
if (sampleNo !== null && /^[0-9]+$/.test(sampleNo)) {
  const sampleButton = sampleSpan.querySelectorAll("button")[Number(sampleNo)];
  if (sampleButton && !sampleButton.disabled) sampleButton.click();
}

// scores
const scoreBox = document.getElementById("scores");
for (const [key, cls] of [["real", "real"]]) {
  const part = SCORES[key];
  scoreBox.appendChild(el("h2", part.title));
  scoreBox.appendChild(el("p", part.note, "small"));
  for (const row of part.rows) {
    scoreBox.appendChild(el("p", row[0], "score-caption"));
    const tiles = el("div", null, "score-tiles " + cls);
    ["English", "French", "German"].forEach((language, i) => {
      const tile = el("div", null, "score-tile");
      tile.appendChild(el("span", language, "score-lang"));
      tile.appendChild(el("span", row[i + 1], "score-num"));
      tiles.appendChild(tile);
    });
    scoreBox.appendChild(tiles);
  }
}

function showMarked(segments) {
  const marked = document.getElementById("marked");
  marked.replaceChildren();
  for (const piece of segments) {
    if (!piece.fields.length) { marked.appendChild(document.createTextNode(piece.text)); continue; }
    const mark = el("mark", piece.text);
    mark.style.background = COLOURS[piece.fields[0]][1];
    if (piece.fields.length > 1) mark.style.borderBottom = "4px solid " + COLOURS[piece.fields[1]][1];
    mark.title = piece.fields.map(f => COLOURS[f][0]).join(", ");
    marked.appendChild(mark);
  }
}

const legendList = document.getElementById("legend");
for (const [name, colour] of Object.values(COLOURS)) {
  const li = el("li", name);
  li.style.setProperty("--swatch", colour);
  legendList.appendChild(li);
}

function showSingle(data) {
  showMarked(data.segments || []);
  const tbody = document.getElementById("rows");
  tbody.replaceChildren();
  for (const r of data.rows) {
    const tr = el("tr");
    const name = el("td", r.label, "field");
    for (const key of infoKeys(r.label, r.items.map(i => i.text).join(" "))) name.appendChild(infoButton(key));
    tr.appendChild(name);
    tr.appendChild(itemList(r.items));
    const src = el("td", null, r.evidence.length ? "source" : "source empty");
    if (!r.evidence.length) src.textContent = "\\u2014";
    r.evidence.forEach((ev, i) => {
      if (i) src.appendChild(document.createTextNode("  \\u00b7  "));
      src.appendChild(document.createTextNode("\\u201c" + ev.text + "\\u201d"));
      if (ev.source === "model") src.appendChild(el("span", "model", "tag model"));
      if (ev.source === "crf") src.appendChild(el("span", "tagger", "tag crf"));
    });
    tr.appendChild(src);
    tbody.appendChild(tr);
  }
  const list = document.getElementById("flags");
  list.replaceChildren();
  if (data.flags.length === 0) list.appendChild(el("li", "Nothing flagged."));
  for (const f of data.flags) {
    const li = el("li");
    li.appendChild(el("span", f.kind + ": ", "kind"));
    li.appendChild(document.createTextNode(f.field + " \\u2013 " + f.message));
    list.appendChild(li);
  }
  document.getElementById("json").textContent = JSON.stringify(data.profile, null, 2);
  lastSingle = data;
  originalValues = data.values;
  reviewValues = Object.assign({}, data.values);
  document.getElementById("save-status").textContent = "";
  renderReview();
  document.getElementById("batch").hidden = true;
  document.getElementById("single").hidden = false;
}

// ----- review and correct -----
function splitList(v) { return (v || "").split("|").map(x => x.trim()).filter(x => x); }

function renderReview() {
  const tbody = document.getElementById("review-rows");
  tbody.replaceChildren();
  for (const f of FIELDS) {
    const tr = el("tr");
    const name = el("td", f.label, "field");
    const infoKey = {language: "language", dates_ambiguous: "unclear_dates", budget_band: "budget_band"}[f.name];
    if (infoKey) name.appendChild(infoButton(infoKey));
    tr.appendChild(name);
    const td = el("td");
    if (f.kind === "select") {
      const sel = el("select");
      const current = reviewValues[f.name] || "";
      const options = f.options.includes(current) ? f.options : f.options.concat([current]);
      for (const o of options) {
        const opt = el("option", o === "" ? "\\u2014 (empty)" : o);
        opt.value = o;
        if (o === current) opt.selected = true;
        sel.appendChild(opt);
      }
      sel.addEventListener("change", () => { reviewValues[f.name] = sel.value; });
      sel.setAttribute("aria-label", f.label);
      td.appendChild(sel);
    } else if (f.kind === "text") {
      const input = el("input");
      input.type = "text";
      input.value = reviewValues[f.name] || "";
      input.placeholder = f.hint || "";
      input.setAttribute("aria-label", f.label);
      input.addEventListener("input", () => { reviewValues[f.name] = input.value.trim(); });
      td.appendChild(input);
    } else {
      const items = splitList(reviewValues[f.name]);
      if (!items.length) td.appendChild(el("span", "\\u2014 ", "empty"));
      items.forEach((item, i) => {
        const chip = el("span", null, "chip");
        chip.appendChild(document.createTextNode(item));
        const x = el("button", "\\u2715");
        x.title = "Remove " + item;
        x.setAttribute("aria-label", "Remove " + item);
        x.addEventListener("click", () => {
          items.splice(i, 1);
          reviewValues[f.name] = items.join(" | ");
          renderReview();
        });
        chip.appendChild(x);
        td.appendChild(chip);
      });
      if (!f.remove_only) {
        const wrap = el("span", null, "addbox");
        const input = el("input");
        input.type = "text";
        input.placeholder = f.hint || (f.free ? "type or pick a value" : "pick a value");
        input.setAttribute("aria-label", "Add " + f.label);
        if (f.options.length) {
          const list = el("datalist");
          list.id = "opts-" + f.name;
          for (const o of f.options) { const opt = el("option"); opt.value = o; list.appendChild(opt); }
          wrap.appendChild(list);
          input.setAttribute("list", list.id);
        }
        const add = el("button", "Add");
        const doAdd = () => {
          const v = input.value.trim().replace(/\\|/g, " ");
          if (!v) return;
          if (!f.free && f.options.length && !f.options.includes(v)) {
            document.getElementById("save-status").textContent = "'" + v + "' is not one of the " + f.label.toLowerCase() + " labels.";
            return;
          }
          if (!items.includes(v)) items.push(v);
          reviewValues[f.name] = items.join(" | ");
          renderReview();
        };
        add.addEventListener("click", doAdd);
        input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); doAdd(); } });
        wrap.appendChild(input);
        wrap.appendChild(add);
        td.appendChild(wrap);
      }
      if (f.remove_only) td.appendChild(el("span", " (can only be removed)", "hint"));
    }
    tr.appendChild(td);
    tbody.appendChild(tr);
  }
}

async function saveCorrections() {
  const out = document.getElementById("save-status");
  if (!lastRequest || !reviewValues) { out.textContent = "Extract an enquiry first."; return; }
  out.className = "";
  out.textContent = "Saving\\u2026";
  try {
    await post("/save_correction", {text: lastRequest.text, mode: lastRequest.mode, corrected: reviewValues});
    out.textContent = "Saved on this computer.";
    out.className = "saved";
  } catch (err) {
    out.textContent = err.message;
    out.className = "error";
  }
}

document.getElementById("save-corrections").addEventListener("click", saveCorrections);
document.getElementById("reset-corrections").addEventListener("click", () => {
  if (!originalValues) return;
  reviewValues = Object.assign({}, originalValues);
  document.getElementById("save-status").textContent = "";
  renderReview();
});

function cell(text) { return text ? el("td", text) : el("td", "\\u2014", "empty"); }

function showBatch(rows) {
  lastBatch = rows;
  const tbody = document.getElementById("batch-rows");
  tbody.replaceChildren();
  for (const r of rows) {
    const tr = el("tr");
    const n = el("td", String(r.n), "field");
    n.title = r.text;
    tr.appendChild(n);
    tr.appendChild(cell(r.language));
    tr.appendChild(itemList(r.destination));
    tr.appendChild(cell(r.dates));
    tr.appendChild(cell(r.travellers));
    tr.appendChild(cell(r.budget));
    tr.appendChild(itemList(r.details));
    tr.appendChild(el("td", String(r.flags)));
    tbody.appendChild(tr);
  }
  document.getElementById("single").hidden = true;
  document.getElementById("batch").hidden = false;
}

async function post(url, body) {
  const res = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"},
                                body: JSON.stringify(body)});
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

async function extract() {
  const text = box.value.trim();
  if (!text) { statusLine.textContent = "Please paste an enquiry first."; return; }
  const useModel = choice("mode") === "model" && MODEL.available;
  const useTagger = choice("mode") === "xlmr" && XLMR.available ? "xlmr"
                  : choice("mode") === "tagger" && TAGGER.available ? "v1"
                  : choice("mode") === "tagger2" && TAGGER2.available ? "v2"
                  : choice("mode") === "tagger2s" && TAGGER2S.available ? "v2_selective" : false;
  statusLine.textContent = "Extracting\\u2026";
  statusLine.className = "";
  try {
    if (choice("input") === "many") {
      const texts = text.split(/\\r?\\n/).map(t => t.trim()).filter(t => t);
      showBatch((await post("/extract_batch", {texts, model: useModel, tagger: useTagger})).rows);
    } else {
      const data = await post("/extract", {text, model: useModel, tagger: useTagger});
      lastRequest = {text, mode: useTagger === "xlmr" ? "xlmr" : useTagger === "v2_selective" ? "tagger2s"
                                 : useTagger === "v2" ? "tagger2"
                                 : useTagger ? "tagger" : useModel ? "model" : "rules"};
      showSingle(data);
    }
    statusLine.textContent = "Mode used: " + (useTagger === "xlmr" ? "rules + transformer tagger"
                                               : useTagger === "v2_selective" ? "rules + new tagger (field-selective)"
                                               : useTagger === "v2" ? "rules + trained tagger" : useTagger ? "rules + first tagger"
                                               : useModel ? "rules + model" : "rules only");
  } catch (err) {
    statusLine.textContent = "Error: " + err.message;
    statusLine.className = "error";
  }
}

document.getElementById("extract").addEventListener("click", extract);
document.getElementById("toggle-json").addEventListener("click", (e) => {
  const pre = document.getElementById("json");
  pre.hidden = !pre.hidden;
  e.target.textContent = pre.hidden ? "Show raw JSON" : "Hide raw JSON";
});
</script>
</body>
</html>
"""


def _script_json(data) -> str:
    # json.dumps output is safe inside a script block once "</" is escaped
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def render_page(samples: list[dict], model_available: bool, model_message: str,
                tagger_available: bool = False, tagger_message: str = "Trained tagger not loaded.",
                tagger2_available: bool = False, tagger2_message: str = "New tagger not loaded.",
                tagger2s_available: bool = False, xlmr_available: bool = False) -> bytes:
    page = PAGE.replace("__SAMPLES__", _script_json(samples))
    page = page.replace("__SCORES__", _script_json(SCORES))
    page = page.replace("__MODEL__", _script_json({"available": model_available, "message": model_message}))
    page = page.replace("__TAGGER__", _script_json({"available": tagger_available, "message": tagger_message}))
    page = page.replace("__FIELDS__", _script_json(CORRECTION_FIELDS))
    page = page.replace("__COLOURS__", _script_json(COLOURS))
    page = page.replace("__MASTHEAD__", masthead(
        "Inquiry Extractor", "English, Fran&ccedil;ais, Deutsch",
        "Inquiry Extractor",
        "Paste a client's travel email, or try one of the examples. The tool fills in a client profile and "
        "highlights the words each value came from. Anything missing or unclear is listed under "
        "&ldquo;Check these&rdquo;."))
    page = page.replace("__THEME_CSS__", THEME_CSS + PAGE_CSS)
    page = page.replace("__INFO_CSS__", INFO_CSS).replace("__INFO_JS__", info_script(_script_json))
    page = page.replace("__TAGGER2__", _script_json({"available": tagger2_available, "message": tagger2_message}))
    page = page.replace("__TAGGER2S__", _script_json({"available": tagger2s_available}))
    page = page.replace("__XLMR__", _script_json({"available": xlmr_available}))
    page = page.replace("__ALL_FIELDS__", _script_json(list(ALL_FIELDS)))
    return page.encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    page: bytes = b""
    model_available: bool = False
    tagger_available: bool = False
    tagger2_available: bool = False
    tagger2s_available: bool = False
    xlmr_available: bool = False
    corrections_path: Path = CORRECTIONS_FILE

    def tagger_choice(self, value):
        """The tagger a request asked for, if it is loaded: "v2", True for the first one, or False."""
        if value == "v2":
            return "v2" if self.tagger2_available else False
        if value == "v2_selective":
            return "v2_selective" if self.tagger2s_available else False
        if value == "xlmr":
            return "xlmr" if self.xlmr_available else False
        return bool(value) and self.tagger_available

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _read_json(self, limit: int):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > limit:
            return None
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except ValueError:
            return None
        return data if isinstance(data, dict) else None

    def do_GET(self) -> None:
        if self.path.split("?", 1)[0] in ("/", "/index.html"):   # "/?sample=0" opens an example
            self._send(200, self.page, "text/html; charset=utf-8")
        elif self.path == "/corrections_count":
            self._json(200, {"count": count_corrections(self.corrections_path)})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        if self.path == "/extract":
            data = self._read_json(MAX_CHARS * 4)
            text = str(data.get("text", "")).strip() if data else ""
            if not text or len(text) > MAX_CHARS:
                self._json(400, {"error": "enquiry is empty or too long"})
                return
            use_model = bool(data.get("model")) and self.model_available
            self._json(200, build_response(text, use_model, self.tagger_choice(data.get("tagger"))))
        elif self.path == "/extract_batch":
            data = self._read_json(MAX_CHARS * 4 * 2)
            texts = data.get("texts") if data else None
            if not isinstance(texts, list):
                self._json(400, {"error": "request must be JSON with a 'texts' list"})
                return
            texts = [str(t).strip() for t in texts if str(t).strip()]
            if not texts or len(texts) > MAX_BATCH or any(len(t) > MAX_CHARS for t in texts):
                self._json(400, {"error": f"give between 1 and {MAX_BATCH} enquiries, each not too long"})
                return
            use_model = bool(data.get("model")) and self.model_available
            self._json(200, {"rows": build_batch(texts, use_model, self.tagger_choice(data.get("tagger")))})
        elif self.path == "/save_correction":
            status, body = handle_save(self._read_json(MAX_CHARS * 8), self.model_available, self.corrections_path,
                                       self.tagger_available, self.tagger2_available, self.tagger2s_available,
                                       self.xlmr_available)
            self._json(status, body)
        else:
            self._json(404, {"error": "not found"})

    def log_message(self, fmt, *args) -> None:  # keep the console quiet during a demo
        pass


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Browser demo for the travel enquiry extractor.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-model", action="store_true", help="do not load the model (rules only)")
    parser.add_argument("--no-tagger", action="store_true", help="do not load the trained tagger")
    parser.add_argument("--corrections", type=Path, default=CORRECTIONS_FILE,
                        help="file where corrections are saved (default: data/uc2_inquiries/corrections/)")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.no_model:
        model_available, model_message = False, "Model switched off (--no-model), so the demo runs rules only."
    else:
        model_available, model_message = check_model()
    if args.no_tagger:
        tagger_available, tagger_message = False, "Trained tagger switched off (--no-tagger)."
        tagger2_available, tagger2_message = False, "New tagger switched off (--no-tagger)."
        tagger2s_available = xlmr_available = False
    else:
        tagger_available, tagger_message = check_tagger()
        tagger2_available, tagger2_message = check_tagger("v2")
        tagger2s_available = check_tagger("v2_selective")[0]
        xlmr_available = check_tagger("xlmr")[0]
    gold = load_gold_sample()
    Handler.model_available = model_available
    Handler.tagger_available = tagger_available
    Handler.tagger2_available = tagger2_available
    Handler.tagger2s_available = tagger2s_available
    Handler.xlmr_available = xlmr_available
    Handler.corrections_path = args.corrections
    Handler.page = render_page(SAMPLES + [gold], model_available, model_message, tagger_available, tagger_message,
                               tagger2_available, tagger2_message, tagger2s_available, xlmr_available)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Travel Enquiry Extractor demo running at http://localhost:{args.port}")
    print(model_message)
    print(tagger_message)
    print(tagger2_message)
    if gold["text"] is None:
        print(f"Note: {GOLD_FILE} not found, so the gold-set sample button is disabled.")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
