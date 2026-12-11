"""Price indication for hotel-linked suggestions, from Hotel Rate Prediction (step 7).

For a suggestion tied to a type of stay (an experience with an accommodation type in the catalogue,
for example a dinner at a heritage hotel or a night at a tented camp), the planner asks the Hotel Rate Prediction
model for a reference nightly rate and its range. The inputs come from the enquiry:

- arrival date: the trip start date
- nights: from the trip start and end dates, or the trip length
- adults and children: from the travellers
- hotel: the stay type, matched to one of the two hotels the model knows (see HOTEL_FOR_STAY)

Anything not in the enquiry takes a stated default (typical values from the training data, in
models/uc21_rates/typical.json), and every default used is listed with the price. Room type, meal
plan, booking channel and lead time are never in an enquiry, so they always take the typical value.

The model learned from two Portuguese hotels (a city hotel and a resort hotel, 2015-2016 bookings),
so the number is a rough guide in EUR, not a quote. When the model files are missing, or the model
cannot be used, the price is "not available" and the planner works as before.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field

from src.uc2_extractor.schema import ClientProfile

from .details import say_date

DEFAULT_YEAR = 2027          # used when the enquiry gives a trip date without a year
NOT_AVAILABLE = "price not available"
PRICE_NOTE = ("Rough guide only, in EUR, not a quote. The rate model learned from two Portuguese hotels "
              "(a city hotel and a resort hotel, bookings from 2015-2016), not from South Asian luxury hotels, "
              "and it gives 2015-2016 price levels. The range is where most similar bookings fell, not a guarantee.")

# the model knows only "City Hotel" and "Resort Hotel"; each stay type is matched to the nearer one
HOTEL_FOR_STAY = {
    "overwater villa": "Resort Hotel", "private pool": "Resort Hotel", "villa": "Resort Hotel",
    "beachfront": "Resort Hotel", "tented camp": "Resort Hotel", "eco-lodge": "Resort Hotel",
    "houseboat": "Resort Hotel", "safari lodge": "Resort Hotel",
    "heritage or palace hotel": "City Hotel", "boutique hotel": "City Hotel", "5-star": "City Hotel",
    "suite": "City Hotel", "connecting rooms": "City Hotel", "family room": "City Hotel",
}
_MEALS = {"BB": "bed and breakfast", "HB": "half board", "FB": "full board", "SC": "no meals"}


class PriceEstimate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    available: bool
    message: str = ""                                  # "price not available: ..." when not available
    rate: Optional[float] = None                       # reference nightly rate
    low: Optional[float] = None
    high: Optional[float] = None
    currency: str = "EUR"
    range_method: Optional[str] = None                 # "calibrated" or "raw", from Hotel Rate Prediction
    stay_type: Optional[str] = None
    hotel_model: Optional[str] = None                  # "City Hotel" or "Resort Hotel"
    inputs: dict[str, Any] = Field(default_factory=dict)
    from_enquiry: list[str] = Field(default_factory=list)
    defaults_used: list[str] = Field(default_factory=list)
    note: str = PRICE_NOTE


def not_available(reason: str, stay_type: Optional[str] = None) -> PriceEstimate:
    return PriceEstimate(available=False, message=f"{NOT_AVAILABLE}: {reason}", stay_type=stay_type)


def stay_type_for(experience_stays: list[str], profile: ClientProfile) -> tuple[Optional[str], bool]:
    """The stay type to price: one the enquiry asks for and the experience is tied to, else the
    experience's own first one. Returns (stay type, taken from the enquiry)."""
    for acc in profile.accommodation:
        if acc in experience_stays and acc in HOTEL_FOR_STAY:
            return acc, True
    for acc in experience_stays:
        if acc in HOTEL_FOR_STAY:
            return acc, False
    return None, False


def _arrival(profile: ClientProfile, typical: dict, used: list[str], found: list[str]) -> dt.date:
    start = profile.dates.start
    if start is None:
        month = int(typical["arrival_month"])
        used.append(f"arrival date not in the enquiry: used 15 {say_date_month(month)} {DEFAULT_YEAR} "
                    "(typical arrival month in the training data)")
        return dt.date(DEFAULT_YEAR, month, 15)
    year, day = start.year, start.day
    if year is None:
        year = DEFAULT_YEAR
        used.append(f"year of the trip not in the enquiry: used {DEFAULT_YEAR}")
    if day is None:
        day = 15
        used.append("arrival day not in the enquiry: used the 15th of the month")
    try:
        arrival = dt.date(year, start.month, day)
    except ValueError:                                  # 29 February in a year without it
        arrival = dt.date(year, start.month, 28)
        used.append("arrival day does not exist in that year: used the 28th")
    if start.day is not None:
        found.append(f"arrival {say_date(start)} (trip start)")
    else:
        found.append(f"arrival month {say_date_month(start.month)} (trip start)")
    return arrival


def say_date_month(month: int) -> str:
    return dt.date(2000, month, 1).strftime("%B")


def _nights(profile: ClientProfile, arrival: dt.date, typical: dict, limits: list[int],
            used: list[str], found: list[str]) -> int:
    start, end, dur = profile.dates.start, profile.dates.end, profile.dates.duration
    nights = None
    if start is not None and end is not None and start.day and end.day:
        try:
            last = dt.date(end.year or arrival.year, end.month, end.day)
            if last < arrival and end.year is None:
                last = dt.date(arrival.year + 1, end.month, end.day)      # trip over New Year
            if last > arrival:
                nights = (last - arrival).days
                found.append(f"{nights} nights (trip start to end)")
        except ValueError:
            nights = None
    if nights is None and dur is not None:
        nights = {"nights": dur.value, "days": max(dur.value - 1, 1), "weeks": dur.value * 7}[dur.unit]
        found.append(f"{nights} nights (trip length: {dur.value} {dur.unit})")
    if nights is None:
        nights = int(typical["nights"])
        used.append(f"length of stay not in the enquiry: used {nights} nights (typical in the training data)")
    low, high = limits
    if nights > high:
        used.append(f"{nights} nights is more than the model has seen: used {high}")
        nights = high
    return max(nights, low)


def _party(profile: ClientProfile, typical: dict, limits: dict, used: list[str], found: list[str]) -> tuple[int, int]:
    t = profile.travellers
    children = t.children
    if children is None and t.ages:
        children = sum(1 for a in t.ages if a < 18) or None
    adults = t.adults
    if adults is None and t.party_size is not None:
        adults = t.party_size - (children or 0)
    if adults is None or adults < 0:
        adults = int(typical["adults"])
        used.append(f"number of adults not in the enquiry: used {adults} (typical in the training data)")
    else:
        found.append(f"{adults} adult{'s' if adults != 1 else ''}")
    if children is None:
        children = 0
        used.append("no children mentioned: used 0 children")
    else:
        found.append(f"{children} child{'ren' if children != 1 else ''}")
    for name, value in (("adults", adults), ("children", children)):
        high = limits[name][1]
        if value > high:
            used.append(f"{value} {name} is more than the model has seen in one room: used {high}")
    adults, children = min(adults, limits["adults"][1]), min(children, limits["children"][1])
    if adults + children < 1:
        adults = int(typical["adults"])
        used.append(f"no travellers counted: used {adults} adults")
    return adults, children


def estimate(profile: ClientProfile, experience_stays: list[str], model_dir: Optional[Path] = None) -> PriceEstimate:
    """A reference nightly rate and range for the stay linked to one suggestion."""
    stay, from_enquiry = stay_type_for(experience_stays, profile)
    if stay is None:
        return not_available("this suggestion is not linked to a hotel stay")
    try:
        from src.uc21_rates import predict as P               # loaded only when a price is wanted
        model_dir = Path(model_dir) if model_dir is not None else P.MODEL_DIR
        typical = json.loads((model_dir / "typical.json").read_text(encoding="utf-8"))
        meta_limits = P.numeric_limits(model_dir)
    except Exception as err:   # missing or unreadable model files: the planner must still work
        return not_available(f"the hotel rate model files are missing or cannot be read ({type(err).__name__})", stay)

    used: list[str] = []
    found: list[str] = []
    hotel = HOTEL_FOR_STAY[stay]
    if from_enquiry:
        found.append(f"stay type {stay} -> {hotel}")
    else:
        used.append(f"stay type not in the enquiry: used this suggestion's stay type ({stay} -> {hotel})")
    arrival = _arrival(profile, typical, used, found)
    nights = _nights(profile, arrival, typical, meta_limits["nights"], used, found)
    adults, children = _party(profile, typical, meta_limits, used, found)
    booking = {"hotel": hotel, "arrival_date": arrival.isoformat(), "nights": nights, "adults": adults,
               "children": children, "room_type": typical["room_type"], "meal": typical["meal"],
               "channel": typical["channel"], "lead_time": int(typical["lead_time"])}
    used.append(f"room type {typical['room_type']}, meal plan {typical['meal']} "
                f"({_MEALS.get(typical['meal'], typical['meal'])}), booking channel {typical['channel']}, "
                f"booked {int(typical['lead_time'])} days ahead: not in an enquiry, typical values in the training data")
    try:
        r = P.predict_rate(booking, model_dir)
    except Exception as err:   # e.g. model files missing or saved with another library version
        return not_available(f"the hotel rate model could not be used ({type(err).__name__})", stay)
    return PriceEstimate(available=True, rate=r["rate"], low=r["low"], high=r["high"], currency=r["currency"],
                         range_method=r["range_method"], stay_type=stay, hotel_model=hotel, inputs=booking,
                         from_enquiry=found, defaults_used=used)


def say_price(p: PriceEstimate) -> str:
    """One line for staff: 'about 123 EUR a night (range 90-160 EUR), tented camp' or the reason it is missing."""
    if not p.available:
        return p.message
    return (f"about {p.rate:.0f} {p.currency} a night (range {p.low:.0f}-{p.high:.0f} {p.currency}), "
            f"{p.stay_type}")
