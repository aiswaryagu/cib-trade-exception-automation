"""
Builds the daily Excel exception report: Summary, Exception Detail, Owner View,
SLA Breaches, Data Quality Checks, and Audit Log sheets.
"""
import sqlite3
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from datetime import datetime

DB_PATH = "db/reconciliation.db"
OUT_PATH = "reports/daily_exception_report.xlsx"

HEADER_FILL = PatternFill("solid", start_color="1F3864", end_color="1F3864")
HEADER_FONT = Font(bold=True, color="FFFFFF", name="Arial", size=10)
BODY_FONT = Font(name="Arial", size=10)
TITLE_FONT = Font(bold=True, name="Arial", size=14, color="1F3864")
BORDER = Border(bottom=Side(style="thin", color="D9D9D9"))
CRITICAL_FILL = PatternFill("solid", start_color="F8CBAD", end_color="F8CBAD")
HIGH_FILL = PatternFill("solid", start_color="FCE4D6", end_color="FCE4D6")


def style_header_row(ws, row_num, ncols):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row_num, column=c)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")


def write_df(ws, df, start_row=1):
    for c, col in enumerate(df.columns, start=1):
        ws.cell(row=start_row, column=c, value=col)
    style_header_row(ws, start_row, len(df.columns))
    for r, (_, row) in enumerate(df.iterrows(), start=start_row + 1):
        for c, val in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.font = BODY_FONT
            cell.border = BORDER
            if df.columns[c - 1] == "severity":
                if val == "Critical":
                    cell.fill = CRITICAL_FILL
                elif val == "High":
                    cell.fill = HIGH_FILL
    for c, col in enumerate(df.columns, start=1):
        max_len = max([len(str(col))] + [len(str(v)) for v in df[col].astype(str)])
        ws.column_dimensions[get_column_letter(c)].width = min(max(max_len + 2, 10), 40)
    ws.freeze_panes = ws.cell(row=start_row + 1, column=1)


def main():
    conn = sqlite3.connect(DB_PATH)
    exceptions = pd.read_sql("SELECT * FROM exception_log", conn)
    trades = pd.read_sql("SELECT * FROM trades_stg", conn)
    audit = pd.read_sql("SELECT * FROM automation_audit_log ORDER BY run_id DESC", conn)
    conn.close()

    total_trades = len(trades)
    total_exceptions = len(exceptions)
    critical_count = len(exceptions[exceptions["severity"] == "Critical"])
    high_count = len(exceptions[exceptions["severity"] == "High"])
    sla_breaches = len(exceptions[exceptions["status"] == "escalated"])
    auto_resolved = len(exceptions[exceptions["decision"] == "auto_resolved"])

    wb = Workbook()

    # --- Summary sheet ---
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = "CIB Trade Exception Report"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = f"Run date: {datetime.now().strftime('%Y-%m-%d')}"
    ws["A2"].font = BODY_FONT

    summary_rows = [
        ("Total trades processed", total_trades),
        ("Total exceptions identified", total_exceptions),
        ("Exception rate", f"{total_exceptions/total_trades:.1%}"),
        ("Critical exceptions", critical_count),
        ("High-priority exceptions", high_count),
        ("SLA breaches (escalated)", sla_breaches),
        ("Auto-resolved", auto_resolved),
        ("Analyst review required", total_exceptions - auto_resolved),
        ("Auto-resolution rate", f"{auto_resolved/total_exceptions:.1%}"),
    ]
    ws["A4"] = "Metric"
    ws["B4"] = "Value"
    style_header_row(ws, 4, 2)
    for i, (label, val) in enumerate(summary_rows, start=5):
        ws.cell(row=i, column=1, value=label).font = BODY_FONT
        ws.cell(row=i, column=2, value=val).font = Font(bold=True, name="Arial", size=10)
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 16

    by_type = exceptions["exception_type"].value_counts().reset_index()
    by_type.columns = ["exception_type", "count"]
    ws2 = wb.create_sheet("Summary_ByType_data")
    write_df(ws2, by_type)
    wb.move_sheet("Summary_ByType_data", offset=-len(wb.sheetnames) + 1)

    # --- Exception Detail ---
    detail_cols = ["exception_id", "trade_id", "exception_type", "severity", "owner_team",
                   "detected_date", "sla_due_date", "ageing_days", "status", "priority_band",
                   "decision", "recommended_action"]
    ws_detail = wb.create_sheet("Exception Detail")
    write_df(ws_detail, exceptions[detail_cols])

    # --- Owner View ---
    owner_view = exceptions.groupby(["owner_team", "severity"]).size().reset_index(name="count")
    owner_pivot = owner_view.pivot(index="owner_team", columns="severity", values="count").fillna(0).astype(int).reset_index()
    ws_owner = wb.create_sheet("Owner View")
    write_df(ws_owner, owner_pivot)

    # --- SLA Breaches ---
    breaches = exceptions[exceptions["status"] == "escalated"][
        ["exception_id", "trade_id", "exception_type", "severity", "owner_team",
         "sla_due_date", "ageing_days", "recommended_action"]
    ].sort_values("ageing_days", ascending=False)
    ws_sla = wb.create_sheet("SLA Breaches")
    write_df(ws_sla, breaches)

    # --- Data Quality Checks ---
    dq_rows = pd.DataFrame([
        {"check": "Trades with missing settlement", "count": len(exceptions[exceptions.exception_type == "missing_settlement"])},
        {"check": "Duplicate settlement records", "count": len(exceptions[exceptions.exception_type == "duplicate_trade"])},
        {"check": "Missing client reference", "count": len(exceptions[exceptions.exception_type == "missing_client_reference"])},
        {"check": "Missing instrument reference", "count": len(exceptions[exceptions.exception_type == "invalid_instrument_reference"])},
        {"check": "Invalid KYC status", "count": len(exceptions[exceptions.exception_type == "invalid_kyc"])},
    ])
    ws_dq = wb.create_sheet("Data Quality Checks")
    write_df(ws_dq, dq_rows)

    # --- Audit Log ---
    ws_audit = wb.create_sheet("Audit Log")
    write_df(ws_audit, audit)

    wb.save(OUT_PATH)
    print(f"Report written to {OUT_PATH}")


if __name__ == "__main__":
    main()
