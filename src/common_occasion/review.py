"""The travel manager's review of a plan: approve or reject each suggestion, with a short note.

Each review is one JSON line in data/common_occasion/reviews.jsonl (git-ignored, stays on this
computer). The plan is worked out again on the server from the enquiry, so a review can only
refer to suggestions the planner really made. Reviews are a record of decisions, not training
data, and are never used to score the planner.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from .planner import plan

ROOT = Path(__file__).resolve().parents[2]
REVIEWS_FILE = ROOT / "data" / "common_occasion" / "reviews.jsonl"
MAX_NOTE = 500


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    experience_id: str
    decision: Literal["approved", "rejected"]
    note: str = Field(default="", max_length=MAX_NOTE)


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=20_000)
    occasions: Optional[list[str]] = None
    destinations: Optional[list[str]] = None
    decisions: list[Decision] = Field(min_length=1)
    reviewer_note: str = Field(default="", max_length=MAX_NOTE)


def save_review(req: ReviewRequest, path: Path = REVIEWS_FILE) -> dict:
    """Check the decisions against a fresh plan and append the review. Returns the saved record."""
    p = plan(req.text, occasions=req.occasions, destinations=req.destinations)
    offered = {s.experience_id: s for s in p.suggestions}
    seen = set()
    for d in req.decisions:
        if d.experience_id not in offered:
            raise ValueError("a decision refers to an experience that was not suggested")
        if d.experience_id in seen:
            raise ValueError("an experience has more than one decision")
        seen.add(d.experience_id)
    record = {
        "saved_at": dt.datetime.now().isoformat(timespec="seconds"),
        "text": req.text,
        "occasions": [o.occasion for o in p.occasions],
        "occasion_source": p.occasion_source,
        "destinations": p.destinations,
        "catalogue_is_placeholder": p.catalogue_is_placeholder,
        "decisions": [{**d.model_dump(), "title": offered[d.experience_id].title,
                       "points": offered[d.experience_id].points} for d in req.decisions],
        "reviewer_note": req.reviewer_note,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def count_reviews(path: Path = REVIEWS_FILE) -> int:
    try:
        with open(path, encoding="utf-8") as f:
            return sum(1 for line in f if line.strip())
    except OSError:
        return 0
