-- silver_prices.sql : cleaning rules for daily stock prices (SILVER layer)
-- Input view (created by transform_prices.py): raw_prices
-- Output tables: prices_quarantine, silver_prices, quality_report_prices

-- 1. Typed: keep only the date part, turn text into numbers
CREATE OR REPLACE TABLE typed AS
SELECT
    regexp_extract(filename, 'prices_([A-Z]+)\.csv', 1) AS ticker,
    CAST(LEFT("Date", 10) AS DATE)   AS trade_date,
    CAST("Open"         AS DOUBLE)   AS open_price,
    CAST("High"         AS DOUBLE)   AS high_price,
    CAST("Low"          AS DOUBLE)   AS low_price,
    CAST("Close"        AS DOUBLE)   AS close_price,
    CAST("Adj Close"    AS DOUBLE)   AS adj_close,
    CAST("Volume"       AS BIGINT)   AS volume,
    CAST("Dividends"    AS DOUBLE)   AS dividend,
    CAST("Stock Splits" AS DOUBLE)   AS stock_split
FROM raw_prices;

-- 2. QUARANTINE: prices that cannot be real
CREATE OR REPLACE TABLE prices_quarantine AS
SELECT *,
    CASE
        WHEN adj_close IS NULL OR close_price IS NULL THEN 'missing price'
        WHEN adj_close <= 0 OR close_price <= 0       THEN 'price not positive'
        WHEN high_price < low_price                   THEN 'high lower than low'
        WHEN volume < 0                               THEN 'negative volume'
    END AS reason
FROM typed
WHERE adj_close IS NULL OR close_price IS NULL
   OR adj_close <= 0 OR close_price <= 0
   OR high_price < low_price
   OR volume < 0;

-- 3. Valid rows, one per company + day (remove duplicate days)
CREATE OR REPLACE TABLE valid_prices AS
SELECT * EXCLUDE (rn)
FROM (
    SELECT *,
        ROW_NUMBER() OVER (PARTITION BY ticker, trade_date ORDER BY trade_date) AS rn
    FROM typed
    WHERE NOT (adj_close IS NULL OR close_price IS NULL
               OR adj_close <= 0 OR close_price <= 0
               OR high_price < low_price
               OR volume < 0)
)
WHERE rn = 1;

-- 4. Final silver table + daily return (change vs previous trading day)
CREATE OR REPLACE TABLE silver_prices AS
SELECT *,
    adj_close / LAG(adj_close) OVER (PARTITION BY ticker ORDER BY trade_date) - 1
        AS daily_return
FROM valid_prices
ORDER BY ticker, trade_date;

-- 5. Quality report: every input row is accounted for
CREATE OR REPLACE TABLE quality_report_prices AS
SELECT 'rows_in (bronze)' AS check_name, (SELECT COUNT(*) FROM typed) AS n_rows UNION ALL
SELECT 'quarantined',        (SELECT COUNT(*) FROM prices_quarantine) UNION ALL
SELECT 'duplicates_removed', (SELECT COUNT(*) FROM typed) - (SELECT COUNT(*) FROM prices_quarantine) - (SELECT COUNT(*) FROM valid_prices) UNION ALL
SELECT 'silver_rows_out',    (SELECT COUNT(*) FROM silver_prices);