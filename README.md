# Arte Voyages – AI/ML Use Cases for Luxury Travel and Tourism

## Project Overview

This repository contains AI/ML prototypes and technical documentation developed for Arte Voyages, a luxury travel and tourism initiative focused on personalised travel experiences for high-net-worth individuals (HNIs) visiting South Asia.

This contribution focuses on itinerary intelligence, destination compatibility, travel transition analysis, and itinerary redundancy detection to support personalised and efficient travel planning.

## Project Modules – Akanksha

### 1. Multi-Country Itinerary Compatibility Checker

- Validates multi-country itinerary sequences and destination compatibility.
- Analyses route feasibility and travel connections between destinations.
- Identifies unnecessary backtracking and potential itinerary constraints.
- Integrates upcoming flight information to support travel planning.
- Helps assess whether a proposed itinerary is practical and well-structured.

### 2. Location Transition Quality Analyzer

- Evaluates transitions between destinations in a proposed itinerary.
- Analyses travel duration, transportation modes, rest time, and destination characteristics.
- Considers traveller profiles, including age, mobility, fitness, and altitude-related factors.
- Identifies potentially difficult or unsuitable transitions based on traveller requirements.
- Supports itinerary input through PDF, DOCX, TXT, and CSV formats.

### 3. Itinerary Redundancy Detector

- Compares proposed itinerary experiences with previous travel history and traveller preferences.
- Identifies repeated or similar experiences across destinations.
- Classifies detected redundancy using Green, Yellow, and Red indicators.
- Helps administrators review repeated activities and make more personalised itinerary recommendations.

## Technologies

Depending on the module, the project uses:

- Python
- Pandas and NumPy
- Scikit-learn
- Streamlit
- Plotly and Matplotlib
- Flight data APIs and route datasets
- Git and GitHub
- Additional libraries and data sources selected according to individual module requirements.
