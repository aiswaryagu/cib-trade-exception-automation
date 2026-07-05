"""
Reconciliation engine: joins trades to settlements, joins reference data,
and detects exceptions per the documented rule set. Outputs a classified
exception log with severity, owner team, and recommended action.
"""
import pandas as pd
from datetime import datetime

VALUE_TOLERANCE_ABS = 100.0
VALUE_TOLERANCE_PCT = 0.001  # 0.1%
HIGH_VALUE_THRESHOLD = 500_000
CRITICAL_VALUE_THRESHOLD = 1_500_000
STANDARD_SLA_DAYS = 2
CRITICAL_SLA_DAYS = 1
TODAY = datetime(2026, 7, 5).date()


def load_data(raw_dir="data/raw"):
    trades = pd.read_csv(f"{raw_dir}/trades.csv", parse_dates=["trade_date", "settlement_date"])
    settlements = pd.read_csv(f"{raw_dir}/settlements.csv", parse_dates=["settlement_date"])
    clients = pd.read_csv(f"{raw_dir}/client_reference.csv")
    instruments = pd.read_csv(f"{raw_dir}/instrument_reference.csv")
    fx = pd.read_csv(f"{raw_dir}/fx_rates.csv")
    return trades, settlements, clients, instruments, fx


def value_break(trade_value, settled_value):
    diff = abs(trade_value - settled_value)
    tolerance = max(VALUE_TOLERANCE_ABS, trade_value * VALUE_TOLERANCE_PCT)
    return diff > tolerance, diff


def severity_from_value(value):
    if value >= CRITICAL_VALUE_THRESHOLD:
        return "Critical"
    if value >= HIGH_VALUE_THRESHOLD:
        return "High"
    return "Medium"


def sla_due_date(detected_date, severity):
    days = CRITICAL_SLA_DAYS if severity == "Critical" else STANDARD_SLA_DAYS
    return detected_date + pd.Timedelta(days=days)


def detect_exceptions(trades, settlements, clients, instruments, fx):
    exceptions = []
    exc_counter = 0

    # Merge trade with settlement (outer to catch missing settlements + duplicates)
    merged = trades.merge(settlements, on="trade_id", how="left", suffixes=("", "_stl"))
    merged = merged.merge(clients, on="client_id", how="left")
    merged = merged.merge(instruments, on="instrument_id", how="left", suffixes=("", "_ref"))

    # --- Duplicate settlement detection ---
    dup_counts = settlements.groupby("trade_id").size()
    dup_trade_ids = set(dup_counts[dup_counts > 1].index)

    seen_trade_ids = set()

    for _, row in merged.iterrows():
        trade_id = row["trade_id"]
        if trade_id in seen_trade_ids and trade_id in dup_trade_ids:
            continue  # already logged the duplicate exception once
        trade_value = row["trade_value"]
        owner_client_row = row
        # Detection is realistically pinned to the actual settlement event date
        # (or the expected settlement date if none occurred), capped at today.
        actual_settle = row.get("settlement_date_stl")
        detected_default = actual_settle.date() if pd.notna(actual_settle) else row["settlement_date"].date()
        detected_default = min(detected_default, TODAY)

        def new_exception(exc_type, severity, owner_team, action, detected=None):
            if detected is None:
                detected = detected_default
            nonlocal exc_counter
            exc_counter += 1
            due = sla_due_date(detected, severity)
            ageing = (TODAY - detected).days
            exceptions.append({
                "exception_id": f"EXC{exc_counter:06d}",
                "trade_id": trade_id,
                "exception_type": exc_type,
                "severity": severity,
                "owner_team": owner_team,
                "detected_date": detected,
                "sla_due_date": due,
                "ageing_days": ageing,
                "status": "escalated" if ageing > (CRITICAL_SLA_DAYS if severity == "Critical" else STANDARD_SLA_DAYS) else "open",
                "recommended_action": action,
                "trade_value_gbp": trade_value,
            })

        # 1. Missing settlement
        if pd.isna(row.get("settlement_id")):
            sev = "High" if trade_value >= HIGH_VALUE_THRESHOLD else "Medium"
            new_exception("missing_settlement", sev, "Operations",
                          "Confirm settlement instruction was sent; chase custodian for status.")
            seen_trade_ids.add(trade_id)
            continue

        # 2. Duplicate trade/settlement
        if trade_id in dup_trade_ids and trade_id not in seen_trade_ids:
            new_exception("duplicate_trade", "Medium", "Operations",
                          "Investigate duplicate settlement booking; cancel redundant record.")
            seen_trade_ids.add(trade_id)

        # 3. Value mismatch
        is_break, diff = value_break(trade_value, row["settled_value"])
        if is_break:
            sev = severity_from_value(diff)
            new_exception("value_mismatch", sev, "Finance Ops",
                          f"Investigate value break of {diff:,.2f}; validate FX/price applied at settlement.")

        # 4. Quantity mismatch
        if row["quantity"] != row["settled_quantity"]:
            qty_diff = abs(row["quantity"] - row["settled_quantity"])
            sev = "High" if qty_diff * row["price"] >= HIGH_VALUE_THRESHOLD else "Medium"
            new_exception("quantity_mismatch", sev, "Operations",
                          "Check for partial fill or unreflected amendment at custodian.")

        # 5. Currency mismatch
        if row["currency"] != row["settlement_currency"]:
            new_exception("currency_mismatch", "High", "Finance Ops",
                          "Validate FX conversion basis and confirm correct settlement currency.")

        # 6. Late settlement
        if pd.notna(row["settlement_date_stl"]) and row["settlement_date_stl"] > row["settlement_date"]:
            days_late = (row["settlement_date_stl"] - row["settlement_date"]).days
            sev = "High" if days_late > STANDARD_SLA_DAYS else "Medium"
            new_exception("late_settlement", sev, "Operations",
                          f"Settlement {days_late} day(s) late; confirm custodian processing status.")

        # 7. Missing client reference
        if pd.isna(row.get("client_name")):
            new_exception("missing_client_reference", "High", "Reference Data",
                          "Client ID not found in reference data; escalate to data management.")

        # 8. Invalid KYC
        elif row.get("kyc_status") in ("expired", "incomplete", "blocked"):
            new_exception("invalid_kyc", "Critical", "Risk/Control",
                          f"KYC status is '{row['kyc_status']}'; hold further settlement pending review.")

        # 9. Missing instrument reference
        if pd.isna(row.get("isin")):
            new_exception("invalid_instrument_reference", "High", "Reference Data",
                          "Instrument ID not found in reference data; verify booking system feed.")

        # 10. High-value overlay
        if trade_value >= CRITICAL_VALUE_THRESHOLD:
            new_exception("high_value_review", "Critical", "Team lead",
                          "Trade value exceeds critical threshold; requires team lead sign-off regardless of other checks.")

        seen_trade_ids.add(trade_id)

    return pd.DataFrame(exceptions)


def priority_score(row):
    score = 0
    value_weight = {"Critical": 40, "High": 25, "Medium": 10, "Low": 0}
    score += value_weight.get(row["severity"], 0)
    score += min(row["ageing_days"] * 10, 30)
    if row["exception_type"] == "invalid_kyc":
        score += 30
    if row["trade_value_gbp"] >= CRITICAL_VALUE_THRESHOLD:
        score += 20
    elif row["trade_value_gbp"] >= HIGH_VALUE_THRESHOLD:
        score += 10
    return min(score, 100)


def priority_band(score):
    if score >= 80:
        return "Critical"
    if score >= 60:
        return "High"
    if score >= 35:
        return "Medium"
    return "Low"


def main():
    trades, settlements, clients, instruments, fx = load_data()
    exceptions = detect_exceptions(trades, settlements, clients, instruments, fx)
    exceptions["priority_score"] = exceptions.apply(priority_score, axis=1)
    exceptions["priority_band"] = exceptions["priority_score"].apply(priority_band)

    exceptions.to_csv("data/processed/exception_log.csv", index=False)

    print(f"Total exceptions detected: {len(exceptions)}")
    print(exceptions["exception_type"].value_counts())
    print("\nSeverity breakdown:")
    print(exceptions["severity"].value_counts())
    print("\nSLA status:")
    print(exceptions["status"].value_counts())


if __name__ == "__main__":
    main()
