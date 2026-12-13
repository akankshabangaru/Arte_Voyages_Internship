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

# Running Integrated Application

This project contains three integrated Streamlit modules:

1. **Multi-Country Itinerary Compatibility Checker**
2. **Location Transition Quality Analyzer**
3. **Itinerary Redundancy Detector**

All three modules are accessible through a single Streamlit application.

## 1. Prerequisites

Make sure the following are installed:

- Python 3
- Git
- Git LFS

## 2. Clone the Repository

Clone the branch containing Akanksha's modules:

```bash
git lfs install
git clone --branch akanksha/arte-voyages-final --single-branch https://github.com/akankshabangaru/Arte_Voyages_Internship.git
```

Navigate to the project directory:

```bash
cd Arte_Voyages_Internship
```

## 3. Set Up the Environment

Create a Python virtual environment:

```bash
python3 -m venv .venv
```

Activate the environment:

**macOS / Linux:**
```bash
source .venv/bin/activate
```

**Windows:**
```bash
.venv\Scripts\activate
```

Install the required dependencies:

```bash
pip install -r requirements.txt
```

## 4. Launch the Application

From the root directory of the project, execute:

```bash
PYTHONPATH=akanksha/compatibility_checker streamlit run app.py
```

This launches the integrated Streamlit application containing all three modules.

Once the application starts, open the local URL displayed in the terminal:

```text
http://localhost:8501
```

Use the application's navigation to switch between the three modules.

## 5. Sabre API Credentials (Optional)

Sabre API credentials are required only for accessing live flight offers in the Multi-Country Itinerary Compatibility Checker.

The application can be launched and the itinerary analysis functionality can be tested without Sabre credentials.

For live flight searches, authorised Sabre CERT API credentials must be configured locally using the environment variables documented in the module's `.env.example` file.

**Note:** Never commit or share actual API credentials through GitHub.

## 6. Notes

- Run the launch command from the root `Arte_Voyages_Internship` directory.
- The application runs locally on the machine where it is launched.
- Keep the virtual environment activated while running the application.
- Git LFS is required to download the large Parquet dataset used by the project.
