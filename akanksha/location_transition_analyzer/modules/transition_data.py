"""
Transition Data Module

Stores verified information about transitions between destinations.
Missing information is represented as None, never guessed.
"""

from dataclasses import dataclass
from typing import Optional


VALID_TRANSPORT_MODES = {
    "flight",
    "road",
    "train",
    "bus",
    "boat",
    "mixed",
    "unknown"
}

VALID_TRAVEL_STYLES = {
    "busy_city",
    "relaxed_city",
    "mountain",
    "remote_retreat",
    "adventure",
    "beach",
    "countryside",
    "unknown"
}


@dataclass
class TransitionData:
    origin: str
    destination: str

    transfer_duration_hours: Optional[float] = None
    transport_mode: str = "unknown"

    origin_elevation_m: Optional[float] = None
    destination_elevation_m: Optional[float] = None

    origin_travel_style: str = "unknown"
    destination_travel_style: str = "unknown"

    transfer_difficulty: str = "unknown"
    rest_time_available_hours: Optional[float] = None

    data_source: str = "not_available"
    confidence: str = "unknown"

    def __post_init__(self):
        if not self.origin.strip() or not self.destination.strip():
            raise ValueError("Origin and destination are required.")

        if self.origin.strip().lower() == self.destination.strip().lower():
            raise ValueError("Origin and destination must be different.")

        if self.transfer_duration_hours is not None:
            if self.transfer_duration_hours < 0:
                raise ValueError("Transfer duration cannot be negative.")

        if self.rest_time_available_hours is not None:
            if self.rest_time_available_hours < 0:
                raise ValueError("Rest time cannot be negative.")

        if self.transport_mode not in VALID_TRANSPORT_MODES:
            raise ValueError("Invalid transport mode.")

        if self.origin_travel_style not in VALID_TRAVEL_STYLES:
            raise ValueError("Invalid origin travel style.")

        if self.destination_travel_style not in VALID_TRAVEL_STYLES:
            raise ValueError("Invalid destination travel style.")

        if self.origin_elevation_m is not None and self.origin_elevation_m < 0:
            raise ValueError("Origin elevation cannot be negative.")

        if self.destination_elevation_m is not None and self.destination_elevation_m < 0:
            raise ValueError("Destination elevation cannot be negative.")

    def get_elevation_change(self):
        if (
            self.origin_elevation_m is None
            or self.destination_elevation_m is None
        ):
            return None

        return self.destination_elevation_m - self.origin_elevation_m

    def get_missing_fields(self):
        fields = {
            "transfer_duration_hours": self.transfer_duration_hours,
            "origin_elevation_m": self.origin_elevation_m,
            "destination_elevation_m": self.destination_elevation_m,
            "rest_time_available_hours": self.rest_time_available_hours,
            "origin_travel_style": self.origin_travel_style,
            "destination_travel_style": self.destination_travel_style,
        }

        return [
            field_name
            for field_name, value in fields.items()
            if value is None or value == "unknown"
        ]

    def to_dict(self):
        return {
            "origin": self.origin,
            "destination": self.destination,
            "transfer_duration_hours": self.transfer_duration_hours,
            "transport_mode": self.transport_mode,
            "origin_elevation_m": self.origin_elevation_m,
            "destination_elevation_m": self.destination_elevation_m,
            "elevation_change_m": self.get_elevation_change(),
            "origin_travel_style": self.origin_travel_style,
            "destination_travel_style": self.destination_travel_style,
            "transfer_difficulty": self.transfer_difficulty,
            "rest_time_available_hours": self.rest_time_available_hours,
            "data_source": self.data_source,
            "confidence": self.confidence,
            "missing_fields": self.get_missing_fields(),
        }
