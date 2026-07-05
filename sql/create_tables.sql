-- CIB Trade Exception Automation: staging and exception schema
-- Target: SQLite (portable to PostgreSQL/SQL Server with minor type changes)

CREATE TABLE IF NOT EXISTS trades_stg (
    trade_id            TEXT PRIMARY KEY,
    trade_date          DATE,
    settlement_date     DATE,
    client_id           TEXT,
    instrument_id       TEXT,
    asset_class         TEXT,
    buy_sell            TEXT,
    quantity            INTEGER,
    price               REAL,
    trade_value         REAL,
    currency            TEXT,
    booking_system      TEXT,
    status              TEXT
);

CREATE TABLE IF NOT EXISTS settlements_stg (
    settlement_id       TEXT PRIMARY KEY,
    trade_id            TEXT,
    settlement_date     DATE,
    settled_quantity    INTEGER,
    settled_value       REAL,
    settlement_currency TEXT,
    custodian           TEXT,
    settlement_status   TEXT
);

CREATE TABLE IF NOT EXISTS client_reference (
    client_id           TEXT PRIMARY KEY,
    client_name         TEXT,
    kyc_status          TEXT,
    risk_rating         TEXT,
    onboarding_date     DATE
);

CREATE TABLE IF NOT EXISTS instrument_reference (
    instrument_id       TEXT PRIMARY KEY,
    isin                TEXT,
    asset_class         TEXT,
    currency            TEXT
);

CREATE TABLE IF NOT EXISTS fx_rates (
    currency            TEXT PRIMARY KEY,
    fx_rate_to_gbp      REAL
);

CREATE TABLE IF NOT EXISTS exception_log (
    exception_id        TEXT PRIMARY KEY,
    trade_id            TEXT,
    exception_type      TEXT,
    severity            TEXT,
    owner_team          TEXT,
    detected_date       DATE,
    sla_due_date        DATE,
    ageing_days         INTEGER,
    status              TEXT,
    recommended_action  TEXT,
    trade_value_gbp     REAL,
    priority_score       INTEGER,
    priority_band        TEXT,
    decision             TEXT,
    reason_code          TEXT
);

CREATE TABLE IF NOT EXISTS automation_audit_log (
    run_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_timestamp       TEXT,
    files_processed     INTEGER,
    trades_loaded       INTEGER,
    settlements_loaded  INTEGER,
    exceptions_created  INTEGER,
    auto_resolved       INTEGER,
    analyst_queue       INTEGER,
    status              TEXT
);
