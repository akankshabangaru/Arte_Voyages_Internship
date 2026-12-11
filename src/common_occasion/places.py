"""Which destination lies inside which, for the destination labels of the Inquiry Extractor.

A simple hand-written lookup (city -> region -> country). "Golden Triangle" and "Himalayas"
are travel regions, not states: the Himalayas cross several countries, so they have no
country above them. The travel team should check this list.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Optional

COUNTRIES = ("India", "Sri Lanka", "Nepal", "Bhutan", "Maldives", "Bangladesh")

PARENTS: dict[str, tuple[str, ...]] = {
    # countries
    "India": (), "Sri Lanka": (), "Nepal": ("Himalayas",), "Bhutan": ("Himalayas",),
    "Maldives": (), "Bangladesh": (),
    # regions of India
    "Rajasthan": ("India",), "Kerala": ("India",), "Goa": ("India",),
    "Ladakh": ("India", "Himalayas"), "Himachal Pradesh": ("India", "Himalayas"),
    "Sikkim": ("India", "Himalayas"), "Tamil Nadu": ("India",), "Andaman Islands": ("India",),
    "Golden Triangle": ("India",), "Himalayas": (),
    # places in India
    "Delhi": ("Golden Triangle",), "Agra": ("Golden Triangle",), "Jaipur": ("Rajasthan", "Golden Triangle"),
    "Udaipur": ("Rajasthan",), "Jodhpur": ("Rajasthan",), "Jaisalmer": ("Rajasthan",),
    "Ranthambore": ("Rajasthan",), "Varanasi": ("India",), "Mumbai": ("India",),
    "Kochi": ("Kerala",), "Alleppey": ("Kerala",), "Darjeeling": ("India",), "Rishikesh": ("India",),
    "Amritsar": ("India",), "Khajuraho": ("India",), "Hampi": ("India",), "Kolkata": ("India",),
    "Chennai": ("Tamil Nadu",), "Leh": ("Ladakh",),
    # Nepal
    "Kathmandu": ("Nepal",), "Pokhara": ("Nepal",), "Chitwan": ("Nepal",),
    # Bhutan
    "Paro": ("Bhutan",), "Thimphu": ("Bhutan",), "Punakha": ("Bhutan",),
    # Sri Lanka
    "Colombo": ("Sri Lanka",), "Kandy": ("Sri Lanka",), "Galle": ("Sri Lanka",),
    "Sigiriya": ("Sri Lanka",), "Ella": ("Sri Lanka",), "Yala": ("Sri Lanka",),
    "Trincomalee": ("Sri Lanka",),
}

# points for how well an experience's place fits a requested destination (fixed, not tuned).
# Being in the same country is not enough: a client going to Udaipur is not offered Goa.
PLACE_POINTS = {"same place": 3, "inside the requested area": 3, "in the wider area": 2}


@lru_cache(maxsize=None)
def ancestors(place: str) -> frozenset[str]:
    """Every area that contains this place (not the place itself)."""
    found: set[str] = set()
    todo = list(PARENTS.get(place, ()))
    while todo:
        p = todo.pop()
        if p not in found:
            found.add(p)
            todo.extend(PARENTS.get(p, ()))
    return frozenset(found)


def relation(experience_place: str, wanted: str) -> Optional[str]:
    """How an experience's place relates to a destination in the enquiry, or None."""
    if experience_place == wanted:
        return "same place"
    if wanted in ancestors(experience_place):
        return "inside the requested area"      # client asked for Rajasthan, experience in Udaipur
    if experience_place in ancestors(wanted):
        return "in the wider area"              # client asked for Udaipur, experience anywhere in Rajasthan
    return None
