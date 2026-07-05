# RPA Workflow Design (Power Automate Desktop / UiPath)

**Status: documented design, not yet implemented in an RPA tool.** The Python
orchestrator (`src/orchestrator.py`) currently performs these steps natively.
This document specifies how the same logic would be implemented as an actual
RPA workflow, and is the next step if the RPA tool integration is added.

## Workflow steps

1. **Monitor input folder** — watch `data/raw/` for the five required daily
   files (trades, settlements, client reference, instrument reference, FX rates).
2. **Validate file presence** — check all five files exist and are non-empty
   before proceeding. If any are missing, log the failure and stop (do not
   run a partial reconciliation).
3. **Move files to a dated processing folder** — e.g. `data/processed/2026-07-05/`,
   to preserve an immutable record of what was actually processed that day.
4. **Trigger the Python pipeline** via a command-line action:
   `python src/orchestrator.py`
5. **Check for successful output** — confirm `reports/daily_exception_report.xlsx`
   and `reports/stakeholder_update_sample.txt` were created and are non-empty.
6. **Save/distribute the Excel report** to the designated output location
   (in production: a shared drive or emailed to the ops distribution list).
7. **Write the automation log** — file names processed, timestamp, record
   counts, and success/failure status. This is currently produced by the
   Python orchestrator as `rpa/sample_automation_log.json`.
8. **Draft the stakeholder update** — generated automatically by the pipeline
   as `reports/stakeholder_update_sample.txt`; in production this would be
   attached to an email or posted to a Teams/Slack channel.

## What still requires human judgement

- Reviewing and closing out analyst-queue exceptions (anything not auto-resolved).
- Confirming KYC-flagged clients with Risk/Control before further settlement.
- Deciding whether a genuinely new break type needs a new detection rule
  added to `reconciliation_engine.py`, rather than falling into the generic
  manual-review bucket.
- Any exception the automation log reports as a pipeline failure.

## Why this matters for the JD

"Works on one or many Intelligent Automation tools" in CIB ops contexts
usually means reducing repetitive manual file-handling and status-reporting
work while keeping a human in the loop for judgement calls — not replacing
the analyst. This project's escalation engine (`src/escalation_engine.py`)
is deliberately conservative: only well-defined, low-risk cases (small value
breaks, 1-day-late settlements with no value impact) are auto-resolved.
Everything else, including all KYC and duplicate-trade cases, is routed to
a human regardless of confidence.
