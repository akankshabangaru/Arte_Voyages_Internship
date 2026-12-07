"""Special Occasion Journey Planner (Common Use Case, C2): from an enquiry to draft suggestions.

Steps:
1. the UC 2.2 extractor reads the enquiry (rules only, its best mode so far)
2. occasion details: milestone, who it is for, its date and whether it falls during the trip
3. every catalogue experience for that occasion is checked against the destinations,
   children in the party, interests and accommodation, and given points
4. the best ones are returned with the reasons for each, pointing at the enquiry text
5. a suggestion linked to a hotel stay gets a rough nightly rate and range from UC 2.1 Hotel
   Rate Prediction (see price.py): a guide in EUR from two Portuguese hotels, not a quote

The points below were fixed before any testing and are not tuned. The result is always a
draft: a travel manager reviews it before anything reaches the client.

Run from the project root:
    python -m src.common_occasion.planner --text "My husband turns 50 on 14 March; Udaipur 10-20 March 2027."
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from src.uc2_extractor import lexicon as lx
from src.uc2_extractor.extract import extract_profile
from src.uc2_extractor.schema import ClientProfile

from .catalogue import ANY, Catalogue, Experience, default_catalogue
from .details import HOLIDAY, WHOLE_TRIP, OccasionDetail, Span, occasion_details, say_date
from .places import PLACE_POINTS, relation
from .price import PriceEstimate, estimate, say_price

OCCASION_POINTS = {"made for this occasion": 3, "suits any celebration": 1}
INTEREST_POINTS = 1        # per interest shared with the enquiry
ACCOMMODATION_POINTS = 1   # per accommodation type shared with the enquiry
MAX_SUGGESTIONS = 5
ADULT_AGE = 18
DRAFT = "draft - needs travel manager review"

_I = re.IGNORECASE
_FOOD = re.compile(r"\b(?:dinner|lunch|breakfast|picnic|cake|tasting|food|cook\w*)\b", _I)


class Reason(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["occasion", "place", "interest", "accommodation"]
    text: str
    points: int
    evidence: Optional[Span] = None


class Suggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    experience_id: str
    title: str
    summary: str
    occasion: str
    points: int
    reasons: list[Reason]
    notes: list[str] = Field(default_factory=list)
    price: Optional[PriceEstimate] = None       # only for suggestions linked to a hotel stay


class Excluded(BaseModel):
    model_config = ConfigDict(extra="forbid")
    experience_id: str
    title: str
    reason: str


class PlanFlag(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["missing", "ambiguous", "check"]
    message: str


class OccasionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["draft - needs travel manager review"] = DRAFT
    occasion_source: Literal["enquiry", "set by travel manager"]
    occasions: list[OccasionDetail]
    destinations: list[str]
    suggestions: list[Suggestion]
    excluded: list[Excluded]
    flags: list[PlanFlag]
    profile: ClientProfile


# --- evidence for a label found by the extractor ----------------------------------------

def _evidence_for(text: str, profile: ClientProfile, field: str, label: str, lexicon: dict) -> Optional[Span]:
    patterns = [re.compile(p, _I) for p in lexicon.get(label, [])]
    for ev in profile.evidence:
        if ev.field == field and any(p.fullmatch(ev.text) for p in patterns):
            return Span(text=ev.text, start=ev.start, end=ev.end)
    return None


def _has_children(profile: ClientProfile) -> tuple[bool, str]:
    t = profile.travellers
    if t.children:
        return True, f"{t.children} child{'ren' if t.children > 1 else ''} in the party"
    young = [a for a in t.ages if a < ADULT_AGE]
    if young:
        return True, f"a traveller aged {young[0]}"
    return False, ""


# --- scoring one experience -----------------------------------------------------------------

def _score(exp: Experience, detail: OccasionDetail, destinations: list[str], text: str,
           profile: ClientProfile, dest_evidence: dict[str, Optional[Span]]) -> Optional[tuple[int, list[Reason]]]:
    if ANY in exp.occasions:
        kind = "suits any celebration"
    elif detail.occasion in exp.occasions:
        kind = "made for this occasion"
    else:
        return None
    reasons = [Reason(kind="occasion", text=f"{detail.occasion}: {kind}", points=OCCASION_POINTS[kind],
                      evidence=detail.evidence)]

    if destinations:
        best = None
        for place in exp.places:
            for wanted in destinations:
                rel = relation(place, wanted)
                if rel and (best is None or PLACE_POINTS[rel] > best[0]):
                    best = (PLACE_POINTS[rel], place, wanted, rel)
        if best is None:
            return None
        pts, place, wanted, rel = best
        label = f"{place}: {rel}" + ("" if rel == "same place" else f" (enquiry: {wanted})")
        reasons.append(Reason(kind="place", text=label, points=pts, evidence=dest_evidence.get(wanted)))

    for interest in exp.interests:
        if interest in profile.interests:
            reasons.append(Reason(kind="interest", text=interest, points=INTEREST_POINTS,
                                  evidence=_evidence_for(text, profile, "interests", interest, lx.INTERESTS)))
    for acc in exp.accommodation:
        if acc in profile.accommodation:
            reasons.append(Reason(kind="accommodation", text=acc, points=ACCOMMODATION_POINTS,
                                  evidence=_evidence_for(text, profile, "accommodation", acc, lx.ACCOMMODATION)))
    return sum(r.points for r in reasons), reasons


def _notes(exp: Experience, detail: OccasionDetail, profile: ClientProfile) -> list[str]:
    notes = []
    if exp.on_the_day:
        if detail.occasion in WHOLE_TRIP:
            notes.append(f"any day of the trip suits ({detail.occasion})")
        elif detail.timing == "during the trip" and detail.trip_day is not None and detail.date is not None:
            notes.append(f"book for {say_date(detail.date)}, day {detail.trip_day} of the trip")
        elif detail.timing == "during the trip" and detail.trip_day is not None:
            notes.append(f"book for day {detail.trip_day} of the trip ({detail.timing_note})")
        elif detail.timing == "during the trip" and detail.timing_evidence is not None:
            notes.append(f"the {detail.occasion} is celebrated on the trip: ask the client which day")
        elif detail.timing == "outside the trip":
            notes.append(f"the {detail.occasion} seems to fall outside the trip: check with the client")
        else:
            notes.append(f"ask the client which day of the trip to plan this for ({detail.occasion})")
    if profile.dietary and _FOOD.search(f"{exp.title} {exp.summary}"):
        notes.append("tell the venue about: " + ", ".join(profile.dietary))
    if "accessibility needs" in profile.special_requests:
        notes.append("check access for the traveller with reduced mobility")
    return notes


# --- the plan ---------------------------------------------------------------------------------

def plan(text: str, occasions: Optional[list[str]] = None, destinations: Optional[list[str]] = None,
         catalogue: Optional[Catalogue] = None, max_suggestions: int = MAX_SUGGESTIONS,
         prices: bool = True, rate_model_dir: Optional[Path] = None) -> OccasionPlan:
    """Draft occasion suggestions for one enquiry.

    `occasions` and `destinations` let the travel manager set them by hand (the extractor
    misses some occasions); otherwise they come from the enquiry. With `prices`, suggestions
    linked to a hotel stay get a rough rate from UC 2.1 (`rate_model_dir` defaults to its models).
    """
    catalogue = catalogue or default_catalogue()
    profile = extract_profile(text)
    found = occasion_details(text, profile)
    flags: list[PlanFlag] = []

    if occasions is not None:
        for o in occasions:
            if o not in lx.OCCASIONS:
                raise ValueError(f"unknown occasion {o!r}")
        by_label = {d.occasion: d for d in found}
        details = [by_label.get(o) or OccasionDetail(occasion=o, timing_note="set by the travel manager")
                   for o in dict.fromkeys(occasions)]
        source = "set by travel manager"
    else:
        details, source = found, "enquiry"

    if destinations is not None:
        for d in destinations:
            if d not in lx.DESTINATIONS:
                raise ValueError(f"unknown destination {d!r}")
        wanted = list(dict.fromkeys(destinations))
    else:
        wanted = list(profile.destination)
    dest_evidence = {d: _evidence_for(text, profile, "destination", d, lx.DESTINATIONS) for d in wanted}

    if not details:
        flags.append(PlanFlag(kind="missing", message="no occasion found in the enquiry; "
                                                       "the travel manager can set one by hand"))
    if not wanted:
        flags.append(PlanFlag(kind="missing", message="no destination found; suggestions are not filtered by place"))
    for d in details:
        if d.date_readings:
            readings = " or ".join(say_date(r) for r in d.date_readings)
            flags.append(PlanFlag(kind="ambiguous", message=f"date of the {d.occasion} could be {readings}: ask the client"))
        elif d.timing == "outside the trip":
            when = f" ({say_date(d.date)})" if d.date else ""
            flags.append(PlanFlag(kind="check", message=f"the {d.occasion}{when} seems to fall outside the trip dates"))
        elif d.date is None and source == "enquiry" and d.occasion not in WHOLE_TRIP and d.occasion != HOLIDAY:
            flags.append(PlanFlag(kind="missing", message=f"the date of the {d.occasion} is not in the enquiry"))

    children, children_text = _has_children(profile)
    best: dict[str, tuple[int, Suggestion]] = {}
    excluded: dict[str, Excluded] = {}
    for detail in details:
        for exp in catalogue.experience:
            scored = _score(exp, detail, wanted, text, profile, dest_evidence)
            if scored is None:
                continue
            if exp.adults_only and children:
                excluded[exp.id] = Excluded(experience_id=exp.id, title=exp.title,
                                            reason=f"adults only, and the enquiry mentions {children_text}")
                continue
            points, reasons = scored
            # on a tie, prefer the occasion whose day is known, so the note can say when to book
            rank = (points, detail.trip_day is not None)
            if exp.id not in best or rank > best[exp.id][0]:
                best[exp.id] = (rank, Suggestion(experience_id=exp.id, title=exp.title, summary=exp.summary,
                                                   occasion=detail.occasion, points=points, reasons=reasons,
                                                   notes=_notes(exp, detail, profile)))
    ranked = [s for _, s in sorted(best.values(), key=lambda x: (-x[1].points, x[1].experience_id))]
    chosen = ranked[:max_suggestions]
    if prices:
        stays = {e.id: e.accommodation for e in catalogue.experience}
        cache: dict[tuple, PriceEstimate] = {}
        for s in chosen:
            if stays.get(s.experience_id):
                key = tuple(stays[s.experience_id])
                if key not in cache:
                    cache[key] = estimate(profile, stays[s.experience_id], rate_model_dir)
                s.price = cache[key].model_copy(deep=True)
    return OccasionPlan(
        occasion_source=source, occasions=details,
        destinations=wanted, suggestions=chosen,
        excluded=sorted(excluded.values(), key=lambda e: e.experience_id), flags=flags, profile=profile)


def _print(p: OccasionPlan) -> None:
    print(f"Status: {p.status}")
    for d in p.occasions:
        bits = [d.occasion]
        if d.milestone:
            bits.append(f"milestone {d.milestone}")
        if d.who:
            bits.append(f"for: {d.who}")
        if d.date:
            bits.append(f"date {say_date(d.date)}")
        bits.append(d.timing + (f", day {d.trip_day}" if d.trip_day else ""))
        print("Occasion: " + " | ".join(bits))
    print("Destinations: " + (", ".join(p.destinations) or "-"))
    for i, s in enumerate(p.suggestions, 1):
        print(f"\n{i}. {s.title}  ({s.points} points)")
        for r in s.reasons:
            quote = f'  <- "{r.evidence.text}"' if r.evidence else ""
            print(f"   + {r.points} {r.kind}: {r.text}{quote}")
        for n in s.notes:
            print(f"   note: {n}")
        if s.price is not None:
            print(f"   price guide: {say_price(s.price)}")
            for d in s.price.defaults_used:
                print(f"     default: {d}")
    if any(s.price is not None and s.price.available for s in p.suggestions):
        print("\n" + next(s.price.note for s in p.suggestions if s.price is not None and s.price.available))
    for e in p.excluded:
        print(f"\nLeft out: {e.title} ({e.reason})")
    for f in p.flags:
        print(f"[{f.kind}] {f.message}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Draft special-occasion suggestions for one enquiry.")
    ap.add_argument("--text", required=True, help="the enquiry text")
    ap.add_argument("--occasion", action="append", help="set the occasion by hand (repeatable)")
    ap.add_argument("--json", action="store_true", help="print the full result as JSON")
    args = ap.parse_args(argv)
    result = plan(args.text, occasions=args.occasion)
    if args.json:
        print(json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        _print(result)


if __name__ == "__main__":
    main()
