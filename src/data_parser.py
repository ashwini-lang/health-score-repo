# ======================================================
# data_parser.py — Central Medical Data Parser
# Extracts structured medical data needed by:
#   • YAML rule engine  (severity: mild=5, moderate=3, severe=1)
#   • Experta engine    (scores: chronic, surgery, admissions, medication)
# ======================================================

import re
import pandas as pd


# -------------------------------
# Utility helpers
# -------------------------------

def clean_text(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return ""
    return str(value).strip().lower()


def extract_duration_years(text):
    """
    Convert diagnosis duration text into numeric years.
    """
    if not text:
        return 0

    t = text.lower()

    # Examples:
    # "6 months", "3 months"
    if "month" in t:
        return 0

    # "1 year", "2 years"
    match = re.search(r"(\d+)\s*year", t)
    if match:
        return int(match.group(1))

    # fallback
    return 0


def classify_duration_points(years):
    """
    Duration scoring logic:
        <1yr = 0
        1–5yr = -1
        6–10yr = -2
        >10yr = -3
    """
    if years < 1:
        return 0
    if 1 <= years <= 5:
        return -1
    if 6 <= years <= 10:
        return -2
    if years > 10:
        return -3
    return 0


def detect_high_risk_drugs(text):
    """
    Detect chemo, biologics, anticoagulants, steroids.
    Cap = 5
    """
    risky_keywords = [
        "chemo", "chemotherapy",
        "biologic", "immunotherapy",
        "anticoagulant", "blood thinner",
        "warfarin", "heparin",
        "steroid", "prednisolone", "prednisone"
    ]

    if not text:
        return 0

    risk_count = sum(1 for k in risky_keywords if k in text.lower())
    return min(risk_count, 5)


# ======================================================
# Main Parser
# ======================================================

def parse_medical_row(row):
    """
    Input: One row from DB (pandas Series)
    Output: Structured dictionary for YAML + Experta
    """

    # Combine all free-text fields into one block for rule matching
    free_text = " ".join([
        clean_text(row.get("are_you_on_any_medication_details")),
        clean_text(row.get("when_were_you_diagnosed_details")),
        clean_text(row.get("have_you_experienced_any_complications_details")),
        clean_text(row.get("have_you_been_hospitalized_details")),
        clean_text(row.get("any_recent_tests_details")),
        clean_text(row.get("any_recent_treatment_details")),
        clean_text(row.get("has_any_surgery_or_biopsy_been_performed_details")),
        clean_text(row.get("any_recurrences_details")),
        clean_text(row.get("when_was_your_last_consultation_details")),
        clean_text(row.get("additional_answer1")),
        clean_text(row.get("additional_answer2")),
        clean_text(row.get("additional_answer3")),
        clean_text(row.get("additional_answer4")),
        clean_text(row.get("additional_answer5")),
        clean_text(row.get("additional_answer6")),
        clean_text(row.get("additional_answer7")),
        clean_text(row.get("additional_answer8")),
    ])

    # ----------------------------
    # Extract Medications
    # ----------------------------
    medication_text = clean_text(row.get("are_you_on_any_medication_details"))

    medications = re.findall(r"[a-zA-Z]+", medication_text)
    med_count = len(medications)

    high_risk_count = detect_high_risk_drugs(medication_text)

    # ----------------------------
    # Adherence (you may refine later)
    # ----------------------------
    adherence = "full"
    if "irregular" in medication_text or "sometimes" in medication_text:
        adherence = "partial"
    if "not taking" in medication_text or "stopped" in medication_text:
        adherence = "non"

    # ----------------------------
    # Surgery extraction
    # ----------------------------
    surgery_flag = row.get("has_any_surgery_or_biopsy_been_performed")
    surgery_details = clean_text(row.get("has_any_surgery_or_biopsy_been_performed_details"))

    # ----------------------------
    # Hospital admission extraction
    # ----------------------------
    admission_flag = row.get("have_you_been_hospitalized")
    admission_details = clean_text(row.get("have_you_been_hospitalized_details"))

    # ----------------------------
    # Duration (years since diagnosis)
    # ----------------------------
    duration_text = clean_text(row.get("when_were_you_diagnosed_details"))
    duration_years = extract_duration_years(duration_text)
    duration_points = classify_duration_points(duration_years)

    # ----------------------------
    # Output structured dictionary
    # ----------------------------
    return {
        "qna_id": row.get("qna_id"),
        "proposer_id": row.get("proposer_id"),
        "category_id": row.get("category_id"),
        "free_text": free_text,

        # Medication
        "medications": medications,
        "med_count": med_count,
        "high_risk_drugs_count": high_risk_count,
        "adherence": adherence,

        # Duration
        "duration_years": duration_years,
        "duration_points": duration_points,

        # Surgery
        "surgery_flag": bool(surgery_flag),
        "surgery_details": surgery_details,

        # Hospitalization
        "admission_flag": bool(admission_flag),
        "admission_details": admission_details,

        # Additional combined free-text for YAML
        "conditions_text": free_text,
    }


# ======================================================
# Parse an entire DataFrame
# ======================================================
def parse_dataframe(df):
    parsed = []
    for _, row in df.iterrows():
        parsed.append(parse_medical_row(row))
    return parsed
