"""
Traveller Profile Module
Supports solo, couple, family and group travel.
"""

from dataclasses import dataclass, field
from typing import Optional


VALID_PARTY_TYPES = {"solo", "couple", "family", "group"}
VALID_MOBILITY = {"good", "moderate", "limited", "unknown"}
VALID_FITNESS = {"high", "moderate", "low", "unknown"}
VALID_PACE = {"relaxed", "moderate", "active"}
VALID_ALTITUDE_EXPERIENCE = {
    "experienced", "some_experience", "no_experience", "unknown"
}


@dataclass
class TravellerProfile:
    traveller_id: str
    age: Optional[int] = None
    mobility_level: str = "unknown"
    fitness_level: str = "unknown"
    travel_pace: str = "moderate"
    rest_preference: str = "normal"
    altitude_experience: str = "unknown"
    accessibility_requirements: list[str] = field(default_factory=list)
    activity_preferences: list[str] = field(default_factory=list)
    additional_considerations: str = ""

    def __post_init__(self):
        if not self.traveller_id.strip():
            raise ValueError("Traveller ID cannot be empty.")

        if self.age is not None and not 0 < self.age < 120:
            raise ValueError("Age must be between 1 and 119.")

        if self.mobility_level not in VALID_MOBILITY:
            raise ValueError("Invalid mobility level.")

        if self.fitness_level not in VALID_FITNESS:
            raise ValueError("Invalid fitness level.")

        if self.travel_pace not in VALID_PACE:
            raise ValueError("Invalid travel pace.")

        if self.altitude_experience not in VALID_ALTITUDE_EXPERIENCE:
            raise ValueError("Invalid altitude experience.")

        if self.rest_preference not in {"frequent", "normal", "minimal"}:
            raise ValueError("Invalid rest preference.")

    def to_dict(self):
        return {
            "traveller_id": self.traveller_id,
            "age": self.age,
            "mobility_level": self.mobility_level,
            "fitness_level": self.fitness_level,
            "travel_pace": self.travel_pace,
            "rest_preference": self.rest_preference,
            "altitude_experience": self.altitude_experience,
            "accessibility_requirements": self.accessibility_requirements,
            "activity_preferences": self.activity_preferences,
            "additional_considerations": self.additional_considerations,
        }


@dataclass
class TravelPartyProfile:
    party_type: str
    travellers: list[TravellerProfile]

    def __post_init__(self):
        if self.party_type not in VALID_PARTY_TYPES:
            raise ValueError("Invalid party type.")

        if not self.travellers:
            raise ValueError("At least one traveller is required.")

        if self.party_type == "solo" and len(self.travellers) != 1:
            raise ValueError("Solo travel must contain exactly one traveller.")

        if self.party_type == "couple" and len(self.travellers) != 2:
            raise ValueError("Couple travel must contain exactly two travellers.")

        ids = [traveller.traveller_id for traveller in self.travellers]
        if len(ids) != len(set(ids)):
            raise ValueError("Traveller IDs must be unique.")

    def to_dict(self):
        return {
            "party_type": self.party_type,
            "traveller_count": len(self.travellers),
            "travellers": [
                traveller.to_dict()
                for traveller in self.travellers
            ],
        }

    def get_traveller_count(self):
        return len(self.travellers)

    def get_group_summary(self):
        return {
            "party_type": self.party_type,
            "traveller_count": len(self.travellers),
            "travel_paces": [
                traveller.travel_pace
                for traveller in self.travellers
            ],
            "mobility_levels": [
                traveller.mobility_level
                for traveller in self.travellers
            ],
        }
