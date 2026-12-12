-- silver_sec.sql : cleaning rules for SEC financials (SILVER layer)
-- Input views (created by transform_sec.py): flat, metrics
-- Output tables: sec_quarantine, silver_financials, quality_report

-- 1. Map each SEC tag to our metric (from config/metrics.csv)
CREATE OR REPLACE TABLE mapped AS
SELECT
    f.ticker,
    m.metric_id,
    f.sec_tag,
    m.priority,
    CAST(f.start_date AS DATE) AS start_date,
    CAST(f.end_date   AS DATE) AS end_date,
    CAST(f.value AS DOUBLE)    AS value,
    f.form,
    CAST(f.filed AS DATE)      AS filed,
    f.accn
FROM flat AS f
JOIN metrics AS m ON f.sec_tag = m.sec_tag;

-- 2. QUARANTINE: rows we cannot trust, kept with a reason
CREATE OR REPLACE TABLE sec_quarantine AS
SELECT *,
    CASE
        WHEN form NOT IN ('10-K', '10-Q', '10-K/A', '10-Q/A')
            THEN 'not a periodic financial report'
        WHEN value IS NULL
            THEN 'missing value'
        WHEN start_date IS NULL OR end_date IS NULL
            THEN 'missing period dates'
    END AS reason
FROM mapped
WHERE form NOT IN ('10-K', '10-Q', '10-K/A', '10-Q/A')
   OR value IS NULL
   OR start_date IS NULL OR end_date IS NULL;

-- 3. Valid rows + period type from the length of the period
CREATE OR REPLACE TABLE classified AS
SELECT *,
    end_date - start_date AS period_days,
        start_date + CAST((end_date - start_date) / 2 AS INTEGER) AS mid_date,
    
    CASE
        WHEN end_date - start_date BETWEEN 80 AND 100  THEN 'QUARTER'
        WHEN end_date - start_date BETWEEN 350 AND 380 THEN 'YEAR'
        ELSE 'YTD_OTHER'
    END AS period_type
FROM mapped
WHERE form IN ('10-K', '10-Q', '10-K/A', '10-Q/A')
  AND value IS NOT NULL
  AND start_date IS NOT NULL AND end_date IS NOT NULL;

-- 4. Deduplicate: one value per company + metric + period
--    best tag (lowest priority) first, then the latest filing (restatements)
CREATE OR REPLACE TABLE deduped AS
SELECT * EXCLUDE (rn)
FROM (
    SELECT *,
        ROW_NUMBER() OVER (
                       PARTITION BY ticker, metric_id, period_type,
                         YEAR(mid_date), QUARTER(mid_date)
            ORDER BY priority ASC, filed DESC
        ) AS rn
    FROM classified
    WHERE period_type IN ('QUARTER', 'YEAR')
)
WHERE rn = 1;

-- 5. Derive Q4 = full year - (Q1 + Q2 + Q3)
CREATE OR REPLACE TABLE derived_q4 AS
SELECT
    y.ticker,
    y.metric_id,
    y.sec_tag,
    y.priority,
    CAST(MAX(q.end_date) + INTERVAL 1 DAY AS DATE) AS start_date,
    y.end_date,
    y.value - SUM(q.value) AS value,
    y.form,
    y.filed,
    y.accn
FROM deduped AS y
JOIN deduped AS q
  ON  q.ticker = y.ticker
  AND q.metric_id = y.metric_id
  AND q.period_type = 'QUARTER'
  AND q.start_date >= y.start_date
  AND q.end_date   <  y.end_date
WHERE y.period_type = 'YEAR'
  AND NOT EXISTS (                      -- only if Q4 was not reported
      SELECT 1 FROM deduped AS q4
      WHERE q4.ticker = y.ticker
        AND q4.metric_id = y.metric_id
        AND q4.period_type = 'QUARTER'
        AND q4.end_date = y.end_date
  )
GROUP BY y.ticker, y.metric_id, y.sec_tag, y.priority,
         y.end_date, y.value, y.form, y.filed, y.accn
HAVING COUNT(*) = 3;                    -- we need exactly Q1, Q2, Q3

-- 6. Final silver table: one row per company + metric + calendar quarter
CREATE OR REPLACE TABLE silver_financials AS
WITH all_quarters AS (
    SELECT ticker, metric_id, sec_tag, start_date, end_date, value,
           form, filed, accn, 'reported' AS value_source
    FROM deduped
    WHERE period_type = 'QUARTER'
    UNION ALL
    SELECT ticker, metric_id, sec_tag, start_date, end_date, value,
           form, filed, accn, 'derived_q4' AS value_source
    FROM derived_q4
)
SELECT *,
    end_date - start_date AS period_days,
    YEAR(start_date + CAST((end_date - start_date) / 2 AS INTEGER))    AS cal_year,
    QUARTER(start_date + CAST((end_date - start_date) / 2 AS INTEGER)) AS cal_quarter
FROM all_quarters
ORDER BY ticker, metric_id, start_date;

-- 7. Quality report: every input row is accounted for
CREATE OR REPLACE TABLE quality_report AS
SELECT 'rows_in (flat)' AS check_name, (SELECT COUNT(*) FROM flat) AS n_rows UNION ALL
SELECT 'quarantined',              (SELECT COUNT(*) FROM sec_quarantine) UNION ALL
SELECT 'excluded_ytd_or_other',    (SELECT COUNT(*) FROM classified WHERE period_type = 'YTD_OTHER') UNION ALL
SELECT 'duplicates_removed',       (SELECT COUNT(*) FROM classified WHERE period_type <> 'YTD_OTHER') - (SELECT COUNT(*) FROM deduped) UNION ALL
SELECT 'unique_quarters_reported', (SELECT COUNT(*) FROM deduped WHERE period_type = 'QUARTER') UNION ALL
SELECT 'unique_years_reported',    (SELECT COUNT(*) FROM deduped WHERE period_type = 'YEAR') UNION ALL
SELECT 'q4_derived',               (SELECT COUNT(*) FROM derived_q4) UNION ALL
SELECT 'silver_rows_out',          (SELECT COUNT(*) FROM silver_financials);