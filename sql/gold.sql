-- gold.sql : star schema + KPI tables (GOLD layer)
-- Input views (created by build_gold.py): silver_financials, silver_prices, companies, metrics
-- Project scope: calendar years 2015-2025

-- ===================== DIMENSIONS =====================

-- dim_company: one row per company (from config/companies.csv)
CREATE OR REPLACE TABLE dim_company AS
SELECT
    CAST(company_id AS INTEGER) AS company_id,
    company_name,
    ticker,
    CAST(cik AS INTEGER)        AS cik,
    CAST(fiscal_year_end_month AS INTEGER) AS fiscal_year_end_month,
    hq_country
FROM companies;

-- dim_date: one row per calendar day 2015-2025 (shared by both facts)
CREATE OR REPLACE TABLE dim_date AS
SELECT
    CAST(strftime(d, '%Y%m%d') AS INTEGER)       AS date_key,
    CAST(d AS DATE)                               AS full_date,
    YEAR(d)                                       AS year,
    QUARTER(d)                                    AS quarter,
    YEAR(d) || '-Q' || QUARTER(d)                 AS year_quarter,
    MONTH(d)                                      AS month,
    strftime(d, '%b')                             AS month_name,
    ISODOW(d)                                     AS day_of_week,
    ISODOW(d) IN (6, 7)                           AS is_weekend,
    CAST(d AS DATE) = CAST(last_day(d) AS DATE)
        AND MONTH(d) IN (3, 6, 9, 12)             AS is_quarter_end
FROM generate_series(DATE '2015-01-01', DATE '2025-12-31', INTERVAL 1 DAY) AS t(d);

-- dim_metric: one row per metric (best-priority row from config/metrics.csv)
CREATE OR REPLACE TABLE dim_metric AS
SELECT metric_id, metric_name, description, 'USD' AS unit, TRUE AS is_additive
FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY metric_id ORDER BY priority) AS rn
    FROM metrics
)
WHERE rn = 1;

-- ===================== FACTS =====================

-- fact_financials: grain = company x metric x calendar quarter
-- date_key = last day of the calendar quarter (links to dim_date)
CREATE OR REPLACE TABLE fact_financials AS
SELECT
    c.company_id,
    CAST(strftime(last_day(make_date(s.cal_year, s.cal_quarter * 3, 1)), '%Y%m%d') AS INTEGER) AS date_key,
    s.metric_id,
    s.value        AS value_usd,
    s.value_source,
    s.start_date   AS period_start,
    s.end_date     AS period_end,
    s.sec_tag,
    s.accn
FROM silver_financials AS s
JOIN dim_company AS c ON c.ticker = s.ticker
WHERE s.cal_year BETWEEN 2015 AND 2025;

-- fact_stock_daily: grain = company x trading day
CREATE OR REPLACE TABLE fact_stock_daily AS
SELECT
    c.company_id,
    CAST(strftime(p.trade_date, '%Y%m%d') AS INTEGER) AS date_key,
    p.open_price, p.high_price, p.low_price, p.close_price,
    p.adj_close, p.volume, p.daily_return
FROM silver_prices AS p
JOIN dim_company AS c ON c.ticker = p.ticker
WHERE YEAR(p.trade_date) BETWEEN 2015 AND 2025;

-- ===================== KPI TABLES (for the dashboard) =====================

-- kpi_annual: one row per company x year, ratios always SUM / SUM
-- a metric is only used for a year if all 4 quarters exist (else NULL, never a partial year)
CREATE OR REPLACE TABLE kpi_annual AS
WITH quarterly AS (
    SELECT f.company_id, d.year, f.metric_id,
           SUM(f.value_usd)          AS value_usd,
           COUNT(DISTINCT d.quarter) AS n_quarters
    FROM fact_financials AS f
    JOIN dim_date AS d ON d.date_key = f.date_key
    GROUP BY f.company_id, d.year, f.metric_id
),
yearly AS (
    SELECT
        company_id,
        year,
        MAX(CASE WHEN metric_id = 'revenue'          AND n_quarters = 4 THEN value_usd END) AS revenue,
        MAX(CASE WHEN metric_id = 'rnd'              AND n_quarters = 4 THEN value_usd END) AS rnd,
        MAX(CASE WHEN metric_id = 'gross_profit'     AND n_quarters = 4 THEN value_usd END) AS gross_profit,
        MAX(CASE WHEN metric_id = 'operating_income' AND n_quarters = 4 THEN value_usd END) AS operating_income,
        MAX(CASE WHEN metric_id = 'net_income'       AND n_quarters = 4 THEN value_usd END) AS net_income,
        MIN(n_quarters) = 4 AND COUNT(*) = 5                                                AS is_complete_year
    FROM quarterly
    GROUP BY company_id, year
)
SELECT
    company_id,
    year,
    revenue, rnd, gross_profit, operating_income, net_income,
    is_complete_year,
    revenue / LAG(revenue) OVER (PARTITION BY company_id ORDER BY year) - 1
                                       AS revenue_growth_yoy,
    rnd / revenue                      AS rnd_intensity,
    gross_profit / revenue             AS gross_margin,
    operating_income / revenue         AS operating_margin,
    net_income / revenue               AS net_margin
FROM yearly
ORDER BY company_id, year;

-- kpi_stock_annual: yearly return + growth of 100 USD invested at the start of 2015
CREATE OR REPLACE TABLE kpi_stock_annual AS
WITH bounds AS (
    SELECT
        s.company_id,
        d.year,
        arg_min(s.adj_close, d.full_date) AS first_adj_close,
        arg_max(s.adj_close, d.full_date) AS last_adj_close
    FROM fact_stock_daily AS s
    JOIN dim_date AS d ON d.date_key = s.date_key
    GROUP BY s.company_id, d.year
),
start_price AS (
    SELECT company_id, first_adj_close AS adj_close_2015_start
    FROM bounds
    WHERE year = 2015
)
SELECT
    b.company_id,
    b.year,
    b.first_adj_close,
    b.last_adj_close,
    b.last_adj_close / LAG(b.last_adj_close) OVER (PARTITION BY b.company_id ORDER BY b.year) - 1
                                                             AS annual_return,
    100 * b.last_adj_close / sp.adj_close_2015_start         AS value_of_100_invested
FROM bounds AS b
JOIN start_price AS sp ON sp.company_id = b.company_id
ORDER BY b.company_id, b.year;