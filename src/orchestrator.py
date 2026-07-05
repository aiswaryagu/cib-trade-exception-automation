"""
Orchestration layer. Simulates the "bot" element of the intelligent automation
workflow: checks that required input files are present, triggers the pipeline
in sequence, times each stage, and writes a run log plus a stakeholder-ready
status update. In production this would be triggered by a scheduler (cron,
Airflow) or an RPA tool (UiPath / Power Automate Desktop) watching a folder.
"""
import subprocess
import sys
import time
import json
from datetime import datetime
from pathlib import Path

REQUIRED_FILES = [
    "data/raw/trades.csv",
    "data/raw/settlements.csv",
    "data/raw/client_reference.csv",
    "data/raw/instrument_reference.csv",
    "data/raw/fx_rates.csv",
]

PIPELINE_STEPS = [
    ("Reconciliation engine", "src/reconciliation_engine.py"),
    ("Escalation engine", "src/escalation_engine.py"),
    ("Load to SQL", "src/load_to_sql.py"),
    ("Report generator", "src/report_generator.py"),
]


def check_required_files():
    missing = [f for f in REQUIRED_FILES if not Path(f).exists()]
    return missing


def run_step(label, script_path):
    start = time.time()
    result = subprocess.run([sys.executable, script_path], capture_output=True, text=True)
    duration = round(time.time() - start, 2)
    success = result.returncode == 0
    return {
        "step": label,
        "script": script_path,
        "success": success,
        "duration_sec": duration,
        "stdout_tail": result.stdout.strip().splitlines()[-3:] if result.stdout else [],
        "stderr": result.stderr.strip() if not success else "",
    }


def write_stakeholder_update(run_log):
    import pandas as pd
    exceptions = pd.read_csv("data/processed/exception_log.csv")
    trades = pd.read_csv("data/raw/trades.csv")

    total_trades = len(trades)
    total_exceptions = len(exceptions)
    critical = len(exceptions[exceptions["severity"] == "Critical"])
    high = len(exceptions[exceptions["severity"] == "High"])
    sla_breach = len(exceptions[exceptions["status"] == "escalated"])
    manual = len(exceptions[exceptions["decision"] == "analyst_queue"]) if "decision" in exceptions else total_exceptions
    kyc_issues = len(exceptions[exceptions["exception_type"] == "invalid_kyc"])
    missing_settle = len(exceptions[exceptions["exception_type"] == "missing_settlement"])

    update = f"""Daily CIB Operations Exception Update
Run: {datetime.now().strftime('%Y-%m-%d %H:%M')}

Total trades processed: {total_trades:,}
Total exceptions identified: {total_exceptions:,}
Critical exceptions: {critical}
High-priority exceptions: {high}
SLA breaches: {sla_breach}
Manual review required: {manual}

Key blockers:
- {missing_settle} trades have no matching settlement record.
- {kyc_issues} exceptions relate to invalid client KYC status.
- {sla_breach} exceptions have breached their SLA window.

Next actions:
- Risk/Control to review KYC-flagged exceptions.
- Operations to confirm missing settlement records with custodians.
- Finance Ops to validate outstanding value/currency breaks.

Pipeline status: {'SUCCESS' if all(s['success'] for s in run_log) else 'FAILED - see automation_log.json'}
"""
    Path("reports").mkdir(exist_ok=True)
    with open("reports/stakeholder_update_sample.txt", "w") as f:
        f.write(update)
    return update


def main():
    print("=== Orchestrator run started ===")
    missing = check_required_files()
    if missing:
        print(f"ABORTED: missing required input files: {missing}")
        sys.exit(1)
    print("All required input files present.")

    run_log = []
    for label, script in PIPELINE_STEPS:
        print(f"Running: {label} ...")
        result = run_step(label, script)
        run_log.append(result)
        status = "OK" if result["success"] else "FAILED"
        print(f"  [{status}] {label} ({result['duration_sec']}s)")
        if not result["success"]:
            print(f"  Error: {result['stderr']}")
            break

    Path("rpa").mkdir(exist_ok=True)
    with open("rpa/sample_automation_log.json", "w") as f:
        json.dump({
            "run_timestamp": datetime.now().isoformat(),
            "files_checked": REQUIRED_FILES,
            "steps": run_log,
        }, f, indent=2)

    if all(s["success"] for s in run_log):
        update = write_stakeholder_update(run_log)
        print("\n=== Stakeholder update ===")
        print(update)
    print("=== Orchestrator run complete ===")


if __name__ == "__main__":
    main()
