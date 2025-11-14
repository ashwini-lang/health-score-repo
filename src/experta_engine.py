"""
experta_engine.py — Forward-chaining scoring engine using Experta

Responsibilities:
- Compute Chronic Conditions score (up to 25)
- Compute Surgery History score (up to 6)
- Compute Hospital Admissions score (up to 6)
- Compute Medication History score (up to 8) with optional inverted adherence
- Produce final Total (max 45)

Expected inputs (one of two forms):
  1) parsed_data: dict produced by data_parser.parse_medical_row +
     severity_info: dict from yaml_rule_engine.classify_severity
        {
          "severity_label": "moderate",
          "severity_score": 3,
          "description": "..."
        }
     This is for a single-condition flow.

  2) parsed_data that contains "conditions": list of dicts:
     [
       {"name":"diabetes", "severity_score":5, "duration_years":2, "duration_points": -1},
       ...
     ]
     If "conditions" present, the engine will compute chronic totals based on that list
     (uses up to 5 conditions; each condition contribution is severity_score + duration_points,
      clamped 0..5).

How to use:
    engine = MedicalScoringEngine(inverted_adherence=True)  # or False
    engine.reset()
    engine.declare(Patient(parsed=parsed_data, severity=severity_info))
    engine.run()
    result = engine.get_results()
"""

from experta import KnowledgeEngine, Fact, Rule, MATCH
import math


# ------------------------
# Facts
# ------------------------
class Patient(Fact):
    """Contains parsed_data and severity info"""
    pass


class ChronicScore(Fact):
    pass


class SurgeryScore(Fact):
    pass


class HospitalScore(Fact):
    pass


class MedicationScore(Fact):
    pass


class FinalScore(Fact):
    pass


# ------------------------
# Helpers (pure functions)
# ------------------------
def clamp(value, lo, hi):
    return max(lo, min(hi, value))


def compute_chronic_total_from_conditions(conditions_list):
    """
    conditions_list: list of dicts with keys:
        - severity_score (5/3/1)
        - duration_points (0, -1, -2, -3)
    Rules:
      - Use up to 5 conditions (best to pick the TOP 5 by (severity+duration) maybe)
      - Each condition_contribution = severity_score + duration_points
      - Clamp each contribution to [0,5]
      - Sum and clamp to max 25
    """
    if not conditions_list:
        return 0

    contributions = []
    for c in conditions_list:
        sev = c.get("severity_score", 5)
        dur = c.get("duration_points", 0)
        contrib = sev + dur
        contrib = clamp(contrib, 0, 5)
        contributions.append(contrib)

    # If there are more than 5 conditions, choose the top 5 contributions
    contributions.sort(reverse=True)
    top5 = contributions[:5]
    total = sum(top5)
    total = clamp(total, 0, 25)
    return total


def infer_condition_from_single(parsed_data, severity_info):
    """
    If parsed_data does not contain 'conditions' list, create one from
    the single category + duration in parsed_data.
    """
    cond = {
        "name": parsed_data.get("category_id", "unknown"),
        "severity_score": severity_info.get("severity_score", 5),
        "duration_years": parsed_data.get("duration_years", 0),
        "duration_points": parsed_data.get("duration_points", 0),
    }
    return [cond]


def compute_surgery_score(surgery_flag, surgery_details_text):
    """
    Mapping:
      No surgery = 6
      Minor = 4
      Major (abdominal, ortho) = 3
      Cardiac/Neuro/Oncologic = 2
      Multiple major = 1
    Use keyword matching on surgery_details_text to decide.
    """
    if not surgery_flag:
        return 6

    txt = (surgery_details_text or "").lower()
    # multiple major
    if any(k in txt for k in ["multiple major", "multiple surgeries", "multiple major surgeries"]):
        return 1

    if any(k in txt for k in ["cardiac", "heart", "neuro", "brain", "oncologic", "cancer", "oncology"]):
        return 2

    if any(k in txt for k in ["abdominal", "laparotomy", "appendix", "appendectomy", "orthopedic", "knee replacement", "hip replacement", "ortho"]):
        return 3

    # minor surgeries (biopsy, minor excision, mole removal, etc)
    if any(k in txt for k in ["biopsy", "excision", "minor", "laparoscopic", "lap"]):
        return 4

    # default if surgery_flag true but details unclear
    return 3


def compute_hospital_score(admission_flag, admission_details_text, last_consult_text=None):
    """
    Mapping:
      None = 6
      >5yrs ago = 5
      2–5yrs ago = 4
      <1yr (major) = 2
      Multiple recent/ICU = 1
    We'll look for keywords and numeric years in admission_details_text or last_consult_text.
    """
    if not admission_flag:
        return 6

    txt = (admission_details_text or "").lower() + " " + (last_consult_text or "").lower()

    if any(k in txt for k in ["icu", "intensive care", "multiple admissions", "multiple recent"]):
        return 1

    # detect "< 1 year" variations
    if any(k in txt for k in ["recent", "last year", "within 1 year", "<1", "few months", "in last 6 months"]):
        # major admission recently
        return 2

    # detect 2-5 years
    if any(k in txt for k in ["2 years", "3 years", "4 years", "2-5", "2 to 5", "2 to 5 years"]):
        return 4

    # detect >5 years
    if any(k in txt for k in ["5 years", "6 years", "more than 5", ">5", "greater than 5"]):
        return 5

    # fallback moderate
    return 4


def compute_medication_score(adherence_label,
                             meds_count,
                             high_risk_count,
                             inverted_adherence=True):
    """
    Medication scoring logic (flexible with inversion flag):

    If inverted_adherence == True (risk-oriented: higher= worse)
      Adherence mapping (inverted):
        full -> 2
        partial -> 6
        non -> 10
      Polypharmacy (>=3) -> +2  (more meds => more risk)
      High-risk drugs -> contributes up to +5 (cap)
      Adjusted = adherence_score + polyphony_bonus + high_risk_contrib
      adjusted = min(adjusted, 10)
      final = (adjusted / 10) * 8   # returned 0..8

    If inverted_adherence == False (original protective mapping: higher = better)
      adherence mapping:
        full -> 10
        partial -> 6
        non -> 2
      Polypharmacy (>=3) -> -2  (penalty)
      High-risk drugs -> contributes up to +5 (BUT in original spec it was "capped at 5")
        We interpret high risk as positive risk, so to keep consistent we will add high-risk_contrib and
        then clamp adjusted within 0..10 and convert similarly.
    """

    # adherence mapping
    if inverted_adherence:
        adherence_map = {"full": 2, "partial": 6, "non": 10}
        poly_bonus = 2 if meds_count >= 3 else 0
    else:
        adherence_map = {"full": 10, "partial": 6, "non": 2}
        poly_bonus = -2 if meds_count >= 3 else 0

    adherence_score = adherence_map.get(str(adherence_label).lower(), 6)
    high_risk_contrib = clamp(int(high_risk_count or 0), 0, 5)

    adjusted = adherence_score + poly_bonus + high_risk_contrib
    adjusted = clamp(adjusted, 0, 10)

    final = (adjusted / 10.0) * 8.0
    # return float rounded to 2 decimals
    return round(final, 2), {
        "adherence_score": adherence_score,
        "poly_bonus": poly_bonus,
        "high_risk_contrib": high_risk_contrib,
        "adjusted": adjusted
    }


# ------------------------
# Experta Engine
# ------------------------
class MedicalScoringEngine(KnowledgeEngine):
    def __init__(self, inverted_adherence=True, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.inverted_adherence = inverted_adherence
        self._results = {}

    def reset_engine(self):
        self._results = {}
        self.reset()

    # Entry rule: when Patient fact is declared, compute sub-scores and final
    @Rule(Patient(parsed=MATCH.p, severity=MATCH.s))
    def compute_all_scores(self, p, s):
        """
        Compute everything in one place — good practical approach.
        The engine can be extended with smaller rules if you want more chaining.
        """

        # ------------------
        # Chronic: build conditions list
        # ------------------
        # Use parsed 'conditions' if present; else use single severity passed in
        conditions_list = p.get("conditions")
        if not conditions_list:
            conditions_list = infer_condition_from_single(p, s)

        chronic_total = compute_chronic_total_from_conditions(conditions_list)

        # ------------------
        # Surgery
        # ------------------
        surgery_flag = p.get("surgery_flag", False)
        surgery_details = p.get("surgery_details", "")
        surgery_score = compute_surgery_score(surgery_flag, surgery_details)

        # ------------------
        # Hospital admissions
        # ------------------
        admission_flag = p.get("admission_flag", False)
        admission_details = p.get("admission_details", "")
        last_consult = p.get("when_was_your_last_consultation_details", "")
        hospital_score = compute_hospital_score(admission_flag, admission_details, last_consult)

        # ------------------
        # Medication history
        # ------------------
        adherence = p.get("adherence", "full")
        med_count = p.get("med_count", 0)
        high_risk_count = p.get("high_risk_drugs_count", 0)

        med_score, med_breakdown = compute_medication_score(
            adherence, med_count, high_risk_count, inverted_adherence=self.inverted_adherence
        )

        # ------------------
        # Sum to final total (max 45)
        # ------------------
        total = chronic_total + surgery_score + hospital_score + med_score
        total = round(float(total), 2)
        if total > 45:
            total = 45.0

        # Save results
        self._results = {
            "chronic_total": chronic_total,
            "surgery_score": surgery_score,
            "hospital_score": hospital_score,
            "medication_score": med_score,
            "medication_breakdown": med_breakdown,
            "total_score": total
        }

        # declare facts if needed for further chaining
        self.declare(ChronicScore(value=chronic_total))
        self.declare(SurgeryScore(value=surgery_score))
        self.declare(HospitalScore(value=hospital_score))
        self.declare(MedicationScore(value=med_score))
        self.declare(FinalScore(value=total))

    # Public getter
    def get_results(self):
        return self._results


# ------------------------
# Convenience wrapper function (outside Experta machinery)
# ------------------------
def score_patient(parsed_data, severity_info, inverted_adherence=True):
    """
    Simple wrapper to compute scores without working directly with the engine.
    Example:
        result = score_patient(parsed_row, severity_info)
    """
    engine = MedicalScoringEngine(inverted_adherence=inverted_adherence)
    engine.reset_engine()
    engine.declare(Patient(parsed=parsed_data, severity=severity_info))
    engine.run()
    return engine.get_results()


# ------------------------
# Quick demo / test when run directly
# ------------------------
if __name__ == "__main__":
    # small demo inputs
    parsed_example = {
        "qna_id": 123,
        "proposer_id": 10,
        "category_id": 1,
        "med_count": 4,
        "medications": ["metformin", "aspirin", "prednisone"],
        "high_risk_drugs_count": 1,
        "adherence": "partial",
        "duration_years": 3,
        "duration_points": -1,
        "surgery_flag": True,
        "surgery_details": "laparoscopic appendectomy (major abdominal)",
        "admission_flag": True,
        "admission_details": "hospitalized 3 years ago",
        "when_was_your_last_consultation_details": "3 years ago",
    }

    # single-condition severity_info (from YAML)
    severity_info = {"severity_label": "moderate", "severity_score": 3, "description": ""}

    result = score_patient(parsed_example, severity_info, inverted_adherence=True)
    print("RESULT:", result)
