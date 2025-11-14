# ======================================================
# yaml_rule_engine.py — YAML-Based Severity Rule Engine
# ======================================================

import os
import yaml

BASE_RULE_PATH = os.path.join(os.path.dirname(__file__), "..", "rules", "categories")


# ------------------------------------------------------
# Match rule condition
# ------------------------------------------------------
def match_condition(condition_key, condition_value, parsed_data):
    value = parsed_data.get(condition_key)

    # contains(text)
    if isinstance(condition_value, str) and condition_value.startswith("contains("):
        keyword = condition_value.replace("contains(", "").replace(")", "").strip().lower()
        return keyword in str(value).lower()

    # Boolean match
    if isinstance(condition_value, bool):
        return bool(value) == condition_value

    # Numeric comparisons
    if isinstance(condition_value, str) and any(op in condition_value for op in [">", "<", ">=", "<=", "=="]):
        try:
            rule_expr = f"{value} {condition_value}"
            return eval(rule_expr)
        except:
            return False

    # Direct match
    return value == condition_value


# ------------------------------------------------------
# Evaluate conditions block ("all"/"any")
# ------------------------------------------------------
def evaluate_conditions(condition_block, parsed_data):
    if "all" in condition_block:
        return all(
            match_condition(list(cond.keys())[0], list(cond.values())[0], parsed_data)
            for cond in condition_block["all"]
        )
    if "any" in condition_block:
        return any(
            match_condition(list(cond.keys())[0], list(cond.values())[0], parsed_data)
            for cond in condition_block["any"]
        )
    return False


# ------------------------------------------------------
# Run rule file for category
# ------------------------------------------------------
def run_yaml_category_rule(category_id, parsed_data):
    filename = f"category_{category_id}.yaml"
    file_path = os.path.join(BASE_RULE_PATH, filename)

    if not os.path.exists(file_path):
        return {
            "severity_label": "mild",
            "severity_score": 5,
            "description": "No YAML rule file found"
        }

    with open(file_path, "r") as f:
        rule_data = yaml.safe_load(f)

    rules = rule_data.get("rules", [])
    stop_on_first = rule_data.get("options", {}).get("stop_on_first_match", True)

    # Evaluate rules
    for rule in rules:
        conditions = rule.get("conditions", {})
        if evaluate_conditions(conditions, parsed_data):
            outcome = rule.get("outcome", {})
            return {
                "severity_label": outcome.get("severity", "mild"),
                "severity_score": outcome.get("score", 5),
                "description": outcome.get("description", "")
            }
        if stop_on_first:
            break

    # Fallback
    last_rule = rules[-1]
    outcome = last_rule.get("outcome", {})
    return {
        "severity_label": outcome.get("severity", "mild"),
        "severity_score": outcome.get("score", 5),
        "description": outcome.get("description", "")
    }


# ------------------------------------------------------
# External API function
# ------------------------------------------------------
def classify_severity(parsed_data):
    category_id = parsed_data.get("category_id")
    return run_yaml_category_rule(category_id, parsed_data)
