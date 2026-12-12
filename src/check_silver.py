"""
check_silver.py - look at the rows behind a duplicate calendar quarter
"""
import duckdb

print(duckdb.sql("""
    SELECT ticker, metric_id, start_date, end_date, period_days,
           value, value_source, form, filed
    FROM 'data/silver/silver_financials.parquet'
    WHERE metric_id = 'revenue'
      AND ((ticker = 'INTC' AND cal_year = 2009 AND cal_quarter = 2)
        OR (ticker = 'NVDA' AND cal_year = 2010 AND cal_quarter = 2))
    ORDER BY ticker, start_date
"""))