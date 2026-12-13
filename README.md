# Arte Voyages – AI/ML Use Cases for Luxury Travel and Tourism

## Project Overview

This repository contains AI/ML prototypes and technical documentation developed for Arte Voyages, a luxury travel and tourism initiative focused on personalised travel experiences for high-net-worth individuals (HNIs) visiting South Asia.

The project explores itinerary intelligence, hotel rate prediction, multilingual inquiry processing, special occasion planning, and trip risk monitoring to support personalised travel planning and trip operations.

## Project Modules

### Part 1: Itinerary Compatibility, Transition Analysis and Redundancy — Akanksha

#### 1.1 Multi-Country Itinerary Compatibility Checker

- Validates destination sequences and route feasibility.
- Identifies unnecessary backtracking, travel-time constraints, and connection issues.
- Analyses travel routes and upcoming flight availability to support itinerary planning.

#### 1.2 Location Transition Quality Analyzer

- Evaluates transitions between consecutive destinations in a proposed itinerary.
- Analyses travel duration, transportation modes, rest time, and destination characteristics.
- Considers traveller profiles, including age, mobility, fitness, and altitude-related factors.
- Identifies potentially difficult or unsuitable transitions based on traveller requirements.
- Supports itinerary extraction from PDF, DOCX, TXT, and CSV files.

#### 1.3 Itinerary Redundancy Detector

- Compares proposed itineraries with previous travel history and traveller preferences.
- Detects repeated or similar experiences across destinations.
- Classifies detected redundancy as Green, Yellow, or Red to help administrators review repeated activities and improve itinerary personalisation.

### Part 2: Hotel Rate Prediction, Inquiry Extraction and Special Occasion Planning — Harsha

#### 2.1 Hotel Rate Prediction and Demand Analysis

- Estimates reference nightly hotel rates using historical booking data.
- Analyses rate patterns and potential demand indicators.
- Provides predicted rates and likely price ranges to support preliminary hotel pricing decisions.

#### 2.2 Multilingual Travel Inquiry Information Extractor

- Extracts structured travel requirements from English, French, and German customer inquiries.
- Identifies details such as destinations, dates, travellers, budgets, accommodation preferences, interests, dietary requirements, and special occasions.
- Highlights supporting text and identifies missing or ambiguous information for travel manager review.

#### 2.3 Special Occasion Journey Planner

- Identifies special occasions such as birthdays, anniversaries, honeymoons, proposals, graduations, and other milestones from customer inquiries.
- Determines occasion details, including the milestone, who is celebrating, the occasion date, and whether it falls during the trip.
- Suggests personalised experiences based on the occasion, destination, and traveller interests.
- Assigns scores to suggestions based on occasion relevance, location suitability, and shared interests.
- Provides a travel manager review process to approve, reject, or refine suggestions before preparing a client proposal.

### Part 3: Trip Risk Monitoring and Partner Prediction — Charanjeeth

#### 3.1 Continuous Trip Risk Monitoring

Monitors relevant travel advisories, hazard alerts, and news for booked trips. Scores potential risks and generates Green, Watch, or Act alerts.

## Technologies

Depending on the use case, the project uses:

- Python
- Pandas and NumPy
- Scikit-learn
- Sentence Transformers and NLP
- FastAPI
- PostgreSQL
- Streamlit
- Plotly and Matplotlib
- Git and GitHub
- Additional libraries and data sources selected according to individual module requirements.
