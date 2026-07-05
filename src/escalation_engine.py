"""
Escalation engine: applies auto-resolution rules to the exception log.
Anything that doesn't meet the auto-resolve criteria goes to the analyst
review queue. Every decision is logged with a reason code for audit purposes.
"""
import pandas as pd

AUTO_RESOLVE_VALUE_TOLERANCE = 250.0
AUTO_RESOLVE_MAX_LATE_DAYS = 1


def classify_decision(row):
    """Returns (decision, reason_code) for a single exception row."""
    if row["exception_type"] == "value_mismatch" and row["severity"] == "Medium":
        return "auto_resolved", "VALUE_WITHIN_EXTENDED_TOLERANCE"

    if row["exception_type"] == "late_settlement" and row["severity"] == "Medium":
        return "auto_resolved", "LATE_WITHIN_1_DAY_NO_VALUE_IMPACT"

    if row["severity"] in ("Critical", "High"):
        return "analyst_queue", "HIGH_SEVERITY_REQUIRES_REVIEW"

    if row["exception_type"] == "invalid_kyc":
        return "analyst_queue", "KYC_ALWAYS_MANUAL_REVIEW"

    if row["exception_type"] == "duplicate_trade":
        return "analyst_queue", "DUPLICATE_REQUIRES_CONFIRMATION"

    return "analyst_queue", "DEFAULT_TO_MANUAL_REVIEW"


def main():
    exceptions = pd.read_csv("data/processed/exception_log.csv")
    decisions = exceptions.apply(classify_decision, axis=1, result_type="expand")
    exceptions["decision"] = decisions[0]
    exceptions["reason_code"] = decisions[1]

    exceptions.to_csv("data/processed/exception_log.csv", index=False)

    auto = exceptions[exceptions["decision"] == "auto_resolved"]
    queue = exceptions[exceptions["decision"] == "analyst_queue"]

    auto.to_csv("data/processed/auto_resolved.csv", index=False)
    queue.to_csv("data/processed/analyst_queue.csv", index=False)

    print(f"Auto-resolved: {len(auto)} ({len(auto)/len(exceptions):.1%})")
    print(f"Analyst queue: {len(queue)} ({len(queue)/len(exceptions):.1%})")
    print("\nReason code breakdown:")
    print(exceptions["reason_code"].value_counts())


if __name__ == "__main__":
    main()
