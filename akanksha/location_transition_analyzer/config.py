"""
C1 Location Transition Quality Analyzer
Central Configuration

All thresholds are prototype planning settings.
They are configurable and are not medically validated standards.
"""


# -----------------------------------------
# 1. TRANSITION RULES
# -----------------------------------------

DEFAULT_RULES = {
    "long_transfer_hours": 6,

    "large_elevation_gain_m": 1000,

    "rest_hours": {
        "frequent": 12,
        "normal": 8,
        "minimal": 6
    }
}


# -----------------------------------------
# 2. TRANSITION SCORING
# -----------------------------------------

SCORING_WEIGHTS = {
    "transfer_comfort": 30,
    "rest_compatibility": 25,
    "travel_style_compatibility": 15
}


# -----------------------------------------
# 3. TRANSFER SCORE THRESHOLDS
# -----------------------------------------

TRANSFER_SCORE_THRESHOLDS = {
    "short_hours": 3,
    "moderate_hours": 6
}


# -----------------------------------------
# 4. SCORE CATEGORIES
# -----------------------------------------

SCORE_CATEGORIES = {
    "smooth": 80,
    "moderate": 70,
    "difficult": 60
}

MINIMUM_ACCEPTABLE_SCORE = 60


# -----------------------------------------
# 5. DATA CONFIDENCE LEVELS
# -----------------------------------------

CONFIDENCE_LEVELS = [
    "high",
    "medium",
    "low",
    "unknown"
]


# -----------------------------------------
# 6. GENERAL SETTINGS
# -----------------------------------------

ANALYZER_NAME = "Location Transition Quality Analyzer"

VERSION = "1.0.0"

ALTITUDE_SCORING_ENABLED = False

AGE_BASED_REST_SCORING_ENABLED = False
