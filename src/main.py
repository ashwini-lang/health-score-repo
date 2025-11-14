# ======================================================
# main.py — Master Pipeline for Medical Severity Engine
#
# Pipeline:
#   1. Fetch data from DB
#   2. Parse medical row into structured facts
#   3. Run YAML rule engine for severity (5/3/1)
#   4. Run Experta engine for full scoring (max 45)
#   5. Return final structured results
#
# ======================================================

from .data_parser import parse_medical_row
from .yaml_rule_engine import classify_severity
from .experta_engine import score_patient
from .db_connector import fetch_medical_data
import pandas as pd


# ------------------------------------------------------
# Run full scoring for ALL rows from DB
# ------------------------------------------------------
def run_full_engine():
    """
    Fetches all rows, processes each, computes:
      • YAML severity
      • Experta scoring
    Returns: DataFrame with all results.
    """

    print("\n🔄 Fetching medical data from database...")
    df = fetch_medical_data()

    if df.empty:
        print("❌ No data found. Exiting.")
        return pd.DataFrame()

    output_rows = []

    for idx, row in df.iterrows():
        print(f"\n➡ Processing QNA_ID: {row.get('qna_id')}")

        # ------------------------
        # 1. PARSE ROW
        # ------------------------
        parsed = parse_medical_row(row)

        # ------------------------
        # 2. YAML SEVERITY CLASSIFICATION
        # ------------------------
        severity_info = classify_severity(parsed)

        # ------------------------
        # 3. EXPERTA SCORING (max 45)
        # ------------------------
        scoring = score_patient(parsed, severity_info, inverted_adherence=True)

        # ------------------------
        # 4. COMBINE RESULT
        # ------------------------
        combined = {
            "qna_id": parsed["qna_id"],
            "proposer_id": parsed["proposer_id"],
            "category_id": parsed["category_id"],
            "severity_label": severity_info["severity_label"],
            "severity_score": severity_info["severity_score"],
            "severity_description": severity_info["description"],
            "chronic_total": scoring["chronic_total"],
            "surgery_score": scoring["surgery_score"],
            "hospital_score": scoring["hospital_score"],
            "medication_score": scoring["medication_score"],
            "total_score": scoring["total_score"],
        }

        output_rows.append(combined)

    print("\n✅ All records processed successfully!\n")
    return pd.DataFrame(output_rows)


# ------------------------------------------------------
# For direct execution
# ------------------------------------------------------
if __name__ == "__main__":
    print("\n🚀 Running Full Medical Scoring Engine...\n")

    results_df = run_full_engine()

    if not results_df.empty:
        print(results_df.head(10))
        print("\n📁 Saving results to 'medical_results.csv'")
        results_df.to_csv("medical_results.csv", index=False)

    print("\n🎉 Completed.\n")
