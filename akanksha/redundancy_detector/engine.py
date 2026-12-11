"""
Arte Voyages - Itinerary Redundancy Detector

Compares proposed travel experiences with a traveller's recorded
visit history using TF-IDF weighted cosine similarity.
"""

import math
import re
from collections import Counter


def normalize(value):
    """Normalize text for comparisons."""
    return re.sub(r"\s+", " ", str(value or "").strip().lower())


def tokenize(value):
    """Extract simple word tokens."""
    return re.findall(r"[a-z0-9]+", normalize(value))


def build_document(record):
    """
    Build a searchable document.

    Destination and experience title receive extra weight.
    """
    destination = normalize(record.get("destination", ""))
    experience = normalize(record.get("experience", ""))
    category = normalize(record.get("category", ""))
    notes = normalize(record.get("notes", ""))

    text = (
        f"{destination} {destination} "
        f"{experience} {experience} {experience} "
        f"{category} {category} {notes}"
    )
    return tokenize(text)


def cosine_similarity(vector_a, vector_b):
    """Calculate cosine similarity between sparse vectors."""
    if not vector_a or not vector_b:
        return 0.0

    dot_product = sum(
        value * vector_b.get(term, 0.0)
        for term, value in vector_a.items()
    )

    magnitude_a = math.sqrt(sum(value * value for value in vector_a.values()))
    magnitude_b = math.sqrt(sum(value * value for value in vector_b.values()))

    if not magnitude_a or not magnitude_b:
        return 0.0

    return dot_product / (magnitude_a * magnitude_b)


def build_tfidf_vectors(records):
    """Create TF-IDF vectors for a collection of records."""
    documents = [build_document(record) for record in records]
    document_count = len(documents)

    document_frequency = Counter()
    for document in documents:
        document_frequency.update(set(document))

    vectors = []

    for document in documents:
        term_counts = Counter(document)
        total_terms = max(len(document), 1)
        vector = {}

        for term, count in term_counts.items():
            tf = count / total_terms
            idf = math.log(
                (1 + document_count) /
                (1 + document_frequency[term])
            ) + 1

            vector[term] = tf * idf

        vectors.append(vector)

    return vectors


def analyse_experiences(
    planned_experiences,
    history_records,
    similarity_threshold=0.35,
):
    """
    Compare planned experiences with traveller history and with
    other experiences in the proposed itinerary.

    RED    - Exact previous experience the traveller wants to avoid.
    YELLOW - Similar previous or planned experience needs review.
    GREEN  - No sufficiently similar match found.
    """
    results = []

    history = [
        record for record in history_records
        if record.get("experience") and record.get("destination")
    ]

    planned = [
        record for record in planned_experiences
        if record.get("experience") and record.get("destination")
    ]

    if not planned:
        return results

    combined_records = history + planned
    vectors = build_tfidf_vectors(combined_records)

    history_vectors = vectors[:len(history)]
    planned_vectors = vectors[len(history):]

    for planned_index, (planned_record, planned_vector) in enumerate(
        zip(planned, planned_vectors)
    ):
        best_history_score = 0.0
        best_history_match = None
        exact_match = False

        for history_record, history_vector in zip(history, history_vectors):
            score = cosine_similarity(planned_vector, history_vector)

            same_destination = (
                normalize(planned_record.get("destination"))
                == normalize(history_record.get("destination"))
            )
            same_experience = (
                normalize(planned_record.get("experience"))
                == normalize(history_record.get("experience"))
            )

            is_exact = same_destination and same_experience

            if is_exact:
                score = max(score, 1.0)

            if score > best_history_score:
                best_history_score = score
                best_history_match = history_record
                exact_match = is_exact

        # Compare with other planned experiences in different destinations.
        best_itinerary_score = 0.0
        best_itinerary_match = None

        for other_index, other_record in enumerate(planned):
            if other_index == planned_index:
                continue

            if (
                normalize(planned_record.get("destination"))
                == normalize(other_record.get("destination"))
            ):
                continue

            score = cosine_similarity(
                planned_vector,
                planned_vectors[other_index],
            )

            if score > best_itinerary_score:
                best_itinerary_score = score
                best_itinerary_match = other_record

        preference = normalize(
            best_history_match.get("revisit_preference", "unknown")
            if best_history_match else "unknown"
        )

        if (
            exact_match
            and preference in {"no", "never", "avoid", "not interested"}
        ):
            status = "RED"
            explanation = (
                "The traveller has already visited this experience "
                "at this destination and does not want to revisit."
            )

        elif (
            best_itinerary_match
            and best_itinerary_score >= similarity_threshold
            and best_itinerary_score >= best_history_score
        ):
            status = "YELLOW"
            explanation = (
                "A similar experience is also planned at another destination. "
                "Review whether both experiences offer meaningfully different "
                "value to the traveller."
            )

        elif best_history_match and (
            exact_match or best_history_score >= similarity_threshold
        ):
            status = "YELLOW"

            if exact_match:
                explanation = (
                    "This experience was visited before, but the traveller "
                    "has not ruled out revisiting it."
                )
            else:
                explanation = (
                    "A similar experience appears in the traveller's "
                    "history. Review whether this is meaningfully different."
                )

        else:
            status = "GREEN"
            explanation = (
                "No sufficiently similar experience was found in the "
                "supplied history or elsewhere in the proposed itinerary."
            )

        best_score = max(best_history_score, best_itinerary_score)

        results.append({
            "planned_experience": planned_record,
            "status": status,
            "similarity": round(best_score, 3),
            "matched_history": best_history_match,
            "matched_itinerary": best_itinerary_match,
            "explanation": explanation,
        })

    return results
