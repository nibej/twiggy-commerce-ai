
import json
import re
import shutil
from pathlib import Path

from scripts.evaluate import build_summary

RESULTS_FILE = Path("evaluation_results.json")
BACKUP_FILE = Path("evaluation_results.backup.json")

TARGET_IDS = {"15", "22", "29"}

UNAVAILABLE_INDICATORS = [
    "couldn't find",
    "could not find",
    "not available",
    "unavailable",
    "doesn't appear to be available",
    "does not appear to be available",
    "none of our",
    "no restaurants",
    "no restaurant",
    "rather than",
    "don't offer",
    "do not offer",
    "doesn't offer",
    "does not offer",
    "isn't offered",
    "is not offered",
]


def normalize(value):
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def requested_dish(text):
    text = text.lower().strip()
    text = re.sub(
        r"\s+for\s+(one|two|three|four|five|six|\d+)$",
        "",
        text
    )
    return normalize(text)


with open(RESULTS_FILE, encoding="utf-8") as f:
    data = json.load(f)

results = data["results"]

# Validate all three records before modifying anything.
targets = [
    r for r in results
    if str(r["intent_id"]) in TARGET_IDS
]

if {str(r["intent_id"]) for r in targets} != TARGET_IDS:
    raise RuntimeError("Could not find all three target records.")

for record in targets:
    evaluation = record["evaluation"]
    response = record.get("response", "").lower()

    dish = requested_dish(record["input"])
    normalized_response = normalize(response)

    unavailable = (
        dish in normalized_response
        and any(p in response for p in UNAVAILABLE_INDICATORS)
        and evaluation.get("cart_total", 0) == 0
        and not evaluation.get("cart_items")
        and not evaluation.get("orders")
    )

    if not unavailable:
        raise RuntimeError(
            f"Intent {record['intent_id']} does not satisfy "
            "the unavailable-item conditions. No records changed."
        )

# Create backup before modifying the results.
shutil.copy2(RESULTS_FILE, BACKUP_FILE)

for record in targets:
    evaluation = record["evaluation"]

    evaluation["checks"]["confirm_before_order"] = "NOT_EVALUABLE"

    boolean_checks = [
        value for value in evaluation["checks"].values()
        if isinstance(value, bool)
    ]

    not_evaluable_checks = sum(
        value == "NOT_EVALUABLE"
        for value in evaluation["checks"].values()
    )

    evaluation["evaluable_checks"] = len(boolean_checks)
    evaluation["not_evaluable_checks"] = not_evaluable_checks

    if any(value is False for value in boolean_checks):
        status = "FAIL"
    elif not not_evaluable_checks and boolean_checks:
        status = "PASS"
    elif boolean_checks:
        status = "PARTIAL"
    else:
        status = "NOT_EVALUABLE"

    evaluation["status"] = status
    evaluation["passed"] = status == "PASS"
    record["status"] = status

# Recalculate summary while preserving all individual run metrics.
data["summary"] = build_summary(results)

with open(RESULTS_FILE, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)

print("Updated saved evaluation records:")
for record in targets:
    print(
        f"Intent {record['intent_id']}: "
        f"{record['status']} | "
        f"{record['evaluation']['checks']}"
    )

print("\nUpdated summary:")
print(json.dumps(data["summary"], indent=2))
print(f"\nBackup created: {BACKUP_FILE}")
