"""Details of each occasion in an enquiry: milestone, who it is for, its date, and whether that
date falls during the trip.

Same principles as the Inquiry Extractor: only what is written is used, nothing is guessed.
A detail that is not in the text stays empty. Every detail keeps the slice of the enquiry it
came from (start and end are character offsets into the enquiry).
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.uc2_extractor.dates import find_date_mentions
from src.uc2_extractor.extract import occasion_hits
from src.uc2_extractor.schema import ClientProfile, PartialDate

_I = re.IGNORECASE
WINDOW = 45          # characters before the occasion words that are searched for "my husband's", "25th"
DATE_DISTANCE = 60   # a date at most this far from the occasion words, in the same sentence, is its date


class Span(BaseModel):
    """A slice of the enquiry text."""

    model_config = ConfigDict(extra="forbid")
    text: str
    start: int = Field(ge=0)
    end: int

    @model_validator(mode="after")
    def _length(self) -> "Span":
        if self.end - self.start != len(self.text) or self.end <= self.start:
            raise ValueError("span text does not match its offsets")
        return self


def _span(text: str, start: int, end: int) -> Span:
    return Span(text=text[start:end], start=start, end=end)


TripTiming = Literal["during the trip", "outside the trip", "unclear"]


class OccasionDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    occasion: str
    evidence: Optional[Span] = None
    milestone: Optional[int] = Field(default=None, ge=1, le=120)
    milestone_evidence: Optional[Span] = None
    who: Optional[Literal["client", "couple", "partner", "parent", "child", "grandparent", "friend", "group"]] = None
    who_evidence: Optional[Span] = None
    date: Optional[PartialDate] = None
    date_readings: list[PartialDate] = Field(default_factory=list)   # filled only when the date is ambiguous
    date_evidence: Optional[Span] = None
    timing: TripTiming = "unclear"
    trip_day: Optional[int] = Field(default=None, ge=1)               # day 1 = first day of the trip
    timing_note: str = ""
    timing_evidence: Optional[Span] = None                            # words saying it happens on the trip


# --- milestone ---------------------------------------------------------------------------

_ORDINAL_WORDS = {
    "tenth": 10, "twentieth": 20, "twenty-fifth": 25, "thirtieth": 30, "fortieth": 40,
    "fiftieth": 50, "sixtieth": 60, "seventieth": 70, "seventy-fifth": 75, "eightieth": 80,
    "ninetieth": 90, "hundredth": 100,
}
# traditional wedding anniversary names (25 silver, 30 pearl, 40 ruby, 50 golden, 60 diamond)
_NAMED = [
    (re.compile(r"\bsilver\b|\bd'argent\b|silberhochzeit|\bsilberne\b", _I), 25),
    (re.compile(r"\bpearl\b|\bde perle\b|\bd'perle\b|perlenhochzeit", _I), 30),
    (re.compile(r"\bruby\b|\bde rubis\b|\bd'rubis\b|rubinhochzeit", _I), 40),
    (re.compile(r"\bgold(?:en)?\b(?!\s+triangle)|\bd'or\b|\bgoldene[nr]?\b", _I), 50),
    (re.compile(r"\bdiamond\b|\bde diamant\b|\bd'diamant\b|\bdiamantene[nr]?\b", _I), 60),
]
_NUMBER_IN = re.compile(r"(?<![\d/.:])(\d{1,3})(?![\d/:])")
_NUMBER_BEFORE = re.compile(r"(?<![\d/.:])(\d{1,3})\s*(?:st|nd|rd|th|e|er|ème|eme|\.)?\s*(?:wedding\s+)?$", _I)
_ORDINAL_BEFORE = re.compile(r"\b(" + "|".join(_ORDINAL_WORDS) + r")\s+(?:wedding\s+)?$", _I)


def _sentence_start(text: str, pos: int) -> int:
    cut = max(text.rfind(c, 0, pos) for c in ".!?\n")
    # "25." in German is an ordinal, not the end of a sentence
    while cut > 0 and text[cut] == "." and text[cut - 1].isdigit():
        cut = max(text.rfind(c, 0, cut) for c in ".!?\n")
    return cut + 1


def _milestone(text: str, start: int, end: int, label: str) -> tuple[Optional[int], Optional[Span]]:
    words = text[start:end]
    m = None
    for m in _NUMBER_IN.finditer(words):      # the last number: "wird am 21. Januar 50" is a 50th
        pass
    if m:
        return int(m.group(1)), _span(text, start + m.start(1), start + m.end(1))
    lo = max(_sentence_start(text, start), start - WINDOW)
    before = text[lo:start]
    m = _NUMBER_BEFORE.search(before)
    if m:
        return int(m.group(1)), _span(text, lo + m.start(1), lo + m.end(1))
    m = _ORDINAL_BEFORE.search(before)
    if m:
        return _ORDINAL_WORDS[m.group(1).lower()], _span(text, lo + m.start(1), lo + m.end(1))
    if label == "anniversary":
        for scope_lo, scope in ((start, words), (lo, before)):
            for pattern, years in _NAMED:
                m = None
                for m in pattern.finditer(scope):
                    pass
                if m:
                    return years, _span(text, scope_lo + m.start(), scope_lo + m.end())
    return None, None


# --- who the occasion is for ----------------------------------------------------------------

# "Freundin" after "meine" is a girlfriend in German, so it is a partner word; "Freundinnen" are friends
_ROLES = {
    "partner": r"husband|wife|partner|spouse|girlfriend|boyfriend|fianc[ée]e?|mari|femme|[ée]pouse|compagne|compagnon"
               r"|petite amie|petit ami|copine|copain|mann|mannes|frau|partnerin|freundin|verlobte[nr]?",
    "parent": r"mother|mum|mom|father|dad|parents|m[èe]re|p[èe]re|mutter|vater|vaters|eltern",
    "child": r"son|daughter|fils|fille|sohn|sohnes|tochter",
    "grandparent": r"grandmother|grandfather|grandma|grandpa|grand-m[èe]re|grand-p[èe]re|oma|opa|gro[ßs]mutter|gro[ßs]vater",
    "friend": r"friend|ami|amie|freund|freundinnen|freundes",
}
_FEMALE = re.compile(r"wife|girlfriend|fianc[ée]e|femme|[ée]pouse|compagne|petite amie|copine|frau|partnerin|freundin"
                     r"|verlobte|mother|mum|mom|m[èe]re|mutter|daughter|fille|tochter|grand(?:mother|ma)|grand-m[èe]re"
                     r"|oma|gro[ßs]mutter|amie", _I)
_MALE = re.compile(r"husband|boyfriend|fianc[ée]|mari|compagnon|petit ami|copain|mann|mannes|verlobter|father|dad"
                   r"|p[èe]re|vaters?|son|fils|sohn|sohnes|grand(?:father|pa)|grand-p[èe]re|opa|gro[ßs]vater|ami"
                   r"|freund|freundes", _I)
_PLURAL = re.compile(r"parents|eltern", _I)
_MY = r"my|mon|ma|mes|mein|meine|meines|meiner|meinem|meinen"
_OUR = r"our|notre|nos|unser|unsere|unseren|unserem|unseres|unserer"
_ROLE_RE = re.compile(
    r"\b(?:" + _MY + r"|" + _OUR + r")\s+(?:\w+\s+)?(?P<role>" + "|".join(f"(?P<{k}>{v})" for k, v in _ROLES.items())
    + r")(?:'s|’s)?\b", _I)
# the person named right after the occasion: "birthday of my mother", "l'anniversaire de ma mère",
# "Geburtstag meiner Mutter"
_AFTER_RE = re.compile(
    r"\s*(?:of|de|d'|von)?\s*(?P<who>(?:" + _MY + r"|" + _OUR + r")\s+(?P<role>"
    + "|".join(f"(?P<{k}>{v})" for k, v in _ROLES.items()) + r"))\b", _I)
_OWNER_RE = re.compile(r"\b(?P<my>" + _MY + r")\b|\b(?P<our>" + _OUR + r")\b", _I)
_COUPLE_OCCASIONS = {"anniversary", "honeymoon", "babymoon"}
# "his 50th birthday", "sa retraite", "ihren 30. Geburtstag": the person is named earlier in the text
_THIRD = {
    "en": re.compile(r"\b(?:(?P<m>his)|(?P<f>her))\b", _I),
    "fr": re.compile(r"\b(?:son|sa|ses)\b", _I),
    "de": re.compile(r"\b(?:(?P<m>sein|seine|seinem|seinen|seiner|seines)|(?P<f>ihr|ihre|ihrem|ihren|ihrer|ihres))\b", _I),
}
_BARE_ROLE = re.compile(r"\b(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _ROLES.items()) + r")\b", _I)
LOOK_BACK = 200      # characters searched before "his" / "her" for the person it points to
# "I turn 60", "I'm retiring", "Ich gehe im Herbst in den Ruhestand": the client, up to 3 words before
_ME_BEFORE = re.compile(r"(?:\bI\b|\bI['’]m\b|(?i:\bje\b|\bj['’]|\bich\b))(?:\s+[^\s.!?;:]+){0,3}\s*$")


def _fits(role_text: str, third: re.Match) -> bool:
    """Whether "his" / "her" (or "sein" / "ihr") can point to this person."""
    groups = third.groupdict()
    if groups.get("m"):
        return not _FEMALE.fullmatch(role_text) and not _PLURAL.fullmatch(role_text)
    if groups.get("f"):
        return not _MALE.fullmatch(role_text) or bool(_PLURAL.fullmatch(role_text))
    return True                                   # French "son / sa / ses" says nothing about the person


def _refers_to(text: str, third_start: int, third: re.Match):
    """The last person named before "his" / "her" that fits it, as (role, span), or None."""
    lo = max(0, third_start - LOOK_BACK)
    for m in reversed(list(_BARE_ROLE.finditer(text, lo, third_start))):
        if _fits(m.group(0), third):
            return next(k for k in _ROLES if m.group(k)), _span(text, m.start(), m.end())
    return None


def _who(text: str, start: int, end: int, label: str, lang: Optional[str] = None):
    m = _AFTER_RE.match(text, end, min(len(text), end + WINDOW))
    if m:
        role = next(k for k in _ROLES if m.group(k))
        return role, _span(text, m.start("who"), m.end("who"))
    lo = max(_sentence_start(text, start), start - WINDOW)
    scope = text[lo:end]
    roles = list(_ROLE_RE.finditer(scope))
    inside_role = lambda x: any(r.start() <= x.start() < r.end() for r in roles)   # noqa: E731
    # each candidate: (position, kind, match); the one nearest to the occasion decides:
    # "My wife and I celebrate our 30th anniversary" is the couple's; "my husband's 60th
    # birthday" is the partner's; "My husband and I ... his 50th birthday" is the partner's
    cands = [(r.start(), "role", r) for r in roles]
    cands += [(o.start(), "owner", o) for o in _OWNER_RE.finditer(scope) if not inside_role(o)]
    third_re = _THIRD.get(lang or "")
    if third_re:
        cands += [(t.start(), "third", t) for t in third_re.finditer(scope) if not inside_role(t)]
    me = _ME_BEFORE.search(text, lo, start)
    if me:
        cands.append((me.start(), "me", me))
    if not cands:
        return None, None
    # on the same position a role ("my husband") wins over its possessive ("my")
    pos, kind, m = max(cands, key=lambda c: (c[0], c[1] == "role"))
    at = lo if kind != "me" else 0
    if kind == "role":
        return next(k for k in _ROLES if m.group(k)), _span(text, lo + m.start(), lo + m.end())
    if kind == "third":
        return _refers_to(text, lo + m.start(), m) or (None, None)
    if kind == "me":
        word = re.match(r"\S+", m.group(0))
        return "client", _span(text, at + m.start(), at + m.start() + len(word.group(0).rstrip("'’")))
    if m.group("my"):
        return "client", _span(text, lo + m.start(), lo + m.end())
    return ("couple" if label in _COUPLE_OCCASIONS else "group"), _span(text, lo + m.start(), lo + m.end())


# --- the date of the occasion and the trip ------------------------------------------------------

def _trip_spans(profile: ClientProfile) -> list[tuple[int, int]]:
    return [(e.start, e.end) for e in profile.evidence if e.field == "dates"]


def _occasion_date(text: str, start: int, end: int, profile: ClientProfile):
    trip = _trip_spans(profile)
    sentence_lo = _sentence_start(text, start)
    best = None
    for m in find_date_mentions(text):
        if m.kind not in ("date", "ambiguous", "month"):
            continue
        # a date used for the trip belongs to the trip; an ambiguous date never sets the trip
        # dates, so it may still be the occasion's
        if m.kind != "ambiguous" and any(m.start < te and ts < m.end for ts, te in trip):
            continue
        if m.start < sentence_lo or _sentence_start(text, m.start) != sentence_lo:
            continue                                   # another sentence
        gap = m.start - end if m.start >= end else start - m.end
        if gap > DATE_DISTANCE:
            continue
        if best is None or gap < best[0]:
            best = (gap, m)
    return best[1] if best else None


_MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
                "October", "November", "December")


def say_date(pd: PartialDate) -> str:
    """A date as people write it: '14 March', '14 March 2027', 'March'."""
    words = ([str(pd.day)] if pd.day else []) + [_MONTH_NAMES[pd.month - 1]] + ([str(pd.year)] if pd.year else [])
    return " ".join(words)


_REF_YEAR = 2028  # a leap year, used only to count days when the enquiry gives no year


def _as_date(pd: PartialDate, year: int) -> Optional[dt.date]:
    if pd.day is None:
        return None
    try:
        return dt.date(pd.year or year, pd.month, pd.day)
    except ValueError:
        return None


def trip_timing(occasion: PartialDate, profile: ClientProfile) -> tuple[TripTiming, Optional[int], str]:
    """Whether an occasion date falls between the trip's start and end dates."""
    start, end = profile.dates.start, profile.dates.end
    if start is None or end is None:
        return "unclear", None, "the trip's start and end dates are not both known"
    if occasion.day is not None and start.day is not None and end.day is not None:
        year = start.year or occasion.year or _REF_YEAR
        s = _as_date(start, year)
        e = _as_date(end, end.year or year)
        if s and e and e < s and end.year is None:
            e = _as_date(end, (end.year or year) + 1)     # trip over New Year, e.g. 20 Dec - 5 Jan
        o = _as_date(occasion, occasion.year or s.year) if s else None
        if o and s and o < s and occasion.year is None:
            o = _as_date(occasion, s.year + 1)          # e.g. trip 20 Dec - 5 Jan, birthday 2 Jan
        if s and e and o:
            if s <= o <= e:
                return "during the trip", (o - s).days + 1, ""
            return "outside the trip", None, "the occasion date is not between the trip's start and end dates"
    months = _months_between(start.month, end.month)
    if occasion.month not in months:
        return "outside the trip", None, "the occasion month is not in the trip's months"
    return "unclear", None, "the occasion month is in the trip's months; check the exact day"


def _months_between(a: int, b: int) -> set[int]:
    out, m = {a}, a
    while m != b:
        m = m % 12 + 1
        out.add(m)
    return out


# occasions that are the trip itself, so they have no single day
WHOLE_TRIP = {"honeymoon", "babymoon", "family reunion"}
HOLIDAY = "Christmas or New Year"


# --- words saying the occasion happens on the trip ----------------------------------------------

# "during our stay", "on our Kerala holiday", "while we are in Jaipur", "pendant notre séjour",
# "während der Reise", "auf einer Reise"
_ON_TRIP = re.compile(
    r"\b(?:during|on) (?:the|our|this) (?:\w+ )?(?:trip|holiday|stay|journey|tour|vacation|safari|cruise)\b"
    r"|\bwhile (?:we(?:'re|’re| are| will be| ['’]ll be)?|we're|travelling|traveling|there|in|on)\b"
    r"|\bpendant (?:le|notre|ce|nos) (?:voyage|s[ée]jour|circuit|vacances)\b"
    r"|\b(?:lors|au cours) (?:du|de notre|de ce) (?:voyage|s[ée]jour|circuit)\b|\bsur place\b"
    r"|\bw[äa]hrend (?:der|unserer|dieser|des|unseres) (?:\w+)?(?:reise|urlaubs?|tour|aufenthalts?)\b"
    r"|\bauf (?:der|unserer|einer|dieser) (?:\w+ )?(?:reise|tour|rundreise)\b|\bvor ort\b|\bunterwegs\b",
    _I)
# "celebrate it in Goa", "le célébrer à Goa", "in Udaipur feiern": a celebration verb next to a place
# the client is going to. Past tense ("we celebrated ... in Goa last year") is not a cue.
_CELEBRATE = re.compile(
    r"\b(?:celebrate|celebrating|spend|spending|mark|marking|f[êe]te[rz]?|f[êe]tons|f[êe]terons|f[êe]tera"
    r"|c[ée]l[ée]brer|c[ée]l[ée]brerons|passer|passerons|feiern|feiert|verbringen|verbringt)\b", _I)
_SURPRISE = re.compile(r"\bsurprise\b|\b[üu]berraschung\b|\b[üu]berraschen\b", _I)
CUE_GAP = 40         # at most this many characters between the celebration verb and the place
_CLAUSE_END = ".!?;\n"


def _clause(text: str, start: int, end: int) -> tuple[int, int]:
    """The part of the sentence around the occasion words, cut at . ! ? ; and new lines."""
    lo = max(text.rfind(c, 0, start) for c in _CLAUSE_END) + 1
    while lo > 1 and text[lo - 1] == "." and text[lo - 2].isdigit():      # "25." is an ordinal
        lo = max(text.rfind(c, 0, lo - 1) for c in _CLAUSE_END) + 1
    hi = len(text)
    for i in range(end, len(text)):
        if text[i] in _CLAUSE_END and not (text[i] == "." and i > 0 and text[i - 1].isdigit()):
            hi = i
            break
    return lo, hi


def _on_trip_cue(text: str, start: int, end: int, profile: ClientProfile, label: str) -> Optional[tuple[Span, bool]]:
    """Words saying the occasion is celebrated on the trip, as (span, strong).

    Strong cues ("celebrate it in Goa", "during our stay") win over an occasion date outside the trip;
    weak ones (a surprise, or the occasion being a proposal) only decide when no date says otherwise.
    """
    lo, hi = _clause(text, start, end)
    m = _ON_TRIP.search(text, lo, hi)
    if m:
        return _span(text, m.start(), m.end()), True
    places = [(e.start, e.end) for e in profile.evidence if e.field == "destination" and lo <= e.start and e.end <= hi]
    places += [(x.start(), x.end()) for x in re.finditer(r"\b(?:there|l[àa]-bas|dort)\b", text[:hi]) if x.start() >= lo]
    for v in _CELEBRATE.finditer(text, lo, hi):
        for ps, pe in places:
            if 0 <= ps - v.end() <= CUE_GAP or 0 <= v.start() - pe <= CUE_GAP:
                a, b = min(v.start(), ps), max(v.end(), pe)
                return _span(text, a, b), True
    m = _SURPRISE.search(text, lo, hi)
    if m:
        return _span(text, m.start(), m.end()), False
    if label == "proposal":
        return _span(text, start, end), False
    return None


_CHRISTMAS = re.compile(r"christmas|no[ëe]l|weihnacht", _I)
_HOLIDAY_DAYS = {"Christmas": [(12, 25), (12, 24)], "New Year": [(12, 31), (1, 1)]}


def holiday_timing(words: str, profile: ClientProfile) -> tuple[TripTiming, Optional[int], str]:
    """Whether the trip dates cover Christmas (24-25 December) or New Year (31 December - 1 January)."""
    name = "Christmas" if _CHRISTMAS.search(words) else "New Year"
    results = []
    for month, day in _HOLIDAY_DAYS[name]:
        pd = PartialDate(month=month, day=day)
        timing, trip_day, _ = trip_timing(pd, profile)
        if timing == "during the trip":
            return timing, trip_day, f"{say_date(pd)} ({name}) is day {trip_day} of the trip"
        results.append(timing)
    if all(t == "outside the trip" for t in results):
        return "outside the trip", None, f"the trip dates do not cover {name}"
    return "unclear", None, f"the trip dates are not exact enough to tell whether they cover {name}"


def occasion_details(text: str, profile: ClientProfile) -> list[OccasionDetail]:
    """One detail record per occasion label in the profile, using the first place it is written.

    Timing, in this order:
    1. honeymoon, babymoon and family reunion are the whole trip
    2. Christmas or New Year: during the trip when the trip dates cover it
    3. a date of the occasion written near it: during or outside the trip dates
    4. words saying it is celebrated on the trip ("celebrate it in Goa", "during our stay") make it
       "during the trip", also when its date is outside the trip (the client wants it on the trip);
       a surprise or a proposal does so only when no date says otherwise
    """
    first_hit: dict[str, tuple[int, int]] = {}
    for s, e, label in occasion_hits(text):
        first_hit.setdefault(label, (s, e))
    lang = profile.language
    details = []
    for label in profile.occasion:
        d = OccasionDetail(occasion=label)
        if label in WHOLE_TRIP:
            d.timing, d.timing_note = "during the trip", "the whole trip is the occasion"
            if label in first_hit:
                d.evidence = _span(text, *first_hit[label])
                d.who, d.who_evidence = _who(text, *first_hit[label], label, lang)
        elif label in first_hit:
            s, e = first_hit[label]
            d.evidence = _span(text, s, e)
            d.milestone, d.milestone_evidence = _milestone(text, s, e, label)
            d.who, d.who_evidence = _who(text, s, e, label, lang)
            if label == HOLIDAY:
                d.timing, d.trip_day, d.timing_note = holiday_timing(text[s:e], profile)
            else:
                m = _occasion_date(text, s, e, profile)
                if m is not None:
                    d.date_evidence = _span(text, m.start, m.end)
                    if m.kind == "ambiguous":
                        d.date_readings = list(m.readings)
                        d.timing_note = "the date of the occasion is written in a way with two readings"
                    else:
                        d.date = m.first
                        d.timing, d.trip_day, d.timing_note = trip_timing(m.first, profile)
                else:
                    d.timing_note = "the date of the occasion is not in the enquiry"
            if d.timing != "during the trip":
                cue = _on_trip_cue(text, s, e, profile, label)
                if cue and (cue[1] or d.timing == "unclear"):
                    span, _ = cue
                    was_outside = d.timing == "outside the trip"
                    d.timing, d.trip_day, d.timing_evidence = "during the trip", None, span
                    d.timing_note = (f'the enquiry says it is celebrated on the trip ("{span.text}")'
                                     + ("; its date is outside the trip, so ask which day" if was_outside
                                        else "; ask which day"))
        details.append(d)
    return details
