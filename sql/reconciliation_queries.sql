-- Reconciliation & exception summary queries
-- Run against reconciliation.db (SQLite)

-- 1. Missing settlements: trades with no matching settlement record
SELECT t.trade_id, t.client_id, t.trade_value, t.currency
FROM trades_stg t
LEFT JOIN settlements_stg s ON t.trade_id = s.trade_id
WHERE s.trade_id IS NULL;

-- 2. Value mismatches beyond tolerance (£100 or 0.1% of trade value)
SELECT t.trade_id, t.trade_value, s.settled_value,
       ABS(t.trade_value - s.settled_value) AS value_diff
FROM trades_stg t
JOIN settlements_stg s ON t.trade_id = s.trade_id
WHERE ABS(t.trade_value - s.settled_value) >
      MAX(100.0, t.trade_value * 0.001);

-- 3. Duplicate settlement records
SELECT trade_id, COUNT(*) AS record_count
FROM settlements_stg
GROUP BY trade_id
HAVING COUNT(*) > 1;

-- 4. Clients with invalid KYC status appearing in today's trade population
SELECT DISTINCT t.client_id, c.client_name, c.kyc_status
FROM trades_stg t
JOIN client_reference c ON t.client_id = c.client_id
WHERE c.kyc_status IN ('expired', 'incomplete', 'blocked');

-- 5. Exception volume and severity mix by owner team
SELECT owner_team, severity, COUNT(*) AS exception_count
FROM exception_log
GROUP BY owner_team, severity
ORDER BY owner_team, severity;

-- 6. SLA breaches: open/escalated exceptions past their due date
SELECT exception_id, trade_id, exception_type, severity, sla_due_date, ageing_days
FROM exception_log
WHERE status = 'escalated'
ORDER BY ageing_days DESC;

-- 7. Auto-resolution rate
SELECT decision, COUNT(*) AS cnt,
       ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM exception_log), 1) AS pct_of_total
FROM exception_log
GROUP BY decision;

-- 8. Top 10 highest priority open exceptions for the analyst queue
SELECT exception_id, trade_id, exception_type, severity, priority_score, owner_team, recommended_action
FROM exception_log
WHERE decision = 'analyst_queue'
ORDER BY priority_score DESC
LIMIT 10;
