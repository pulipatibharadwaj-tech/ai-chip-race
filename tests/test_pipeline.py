"""
test_pipeline.py - data quality tests for the silver and gold layers.
Run after the pipeline with:  pytest -v
"""
from pathlib import Path

import duckdb
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SILVER = PROJECT_ROOT / "data" / "silver"
GOLD = PROJECT_ROOT / "data" / "gold"


def query(sql):
    """Run a SQL query and return all rows as a list of tuples."""
    return duckdb.sql(sql).fetchall()


def path(folder, file_name):
    return (folder / file_name).as_posix()


def read_report(file_name):
    """Read a quality report CSV into a dict {check_name: n_rows}."""
    rows = query(f"SELECT check_name, n_rows FROM read_csv('{path(SILVER, file_name)}')")
    return dict(rows)


# ---------- 1. Reconciliation: no row disappears without a reason ----------

def test_sec_rows_reconcile():
    r = read_report("quality_report_sec.csv")
    accounted = (r["quarantined"] + r["excluded_ytd_or_other"] + r["duplicates_removed"]
                 + r["unique_quarters_reported"] + r["unique_years_reported"])
    assert r["rows_in (flat)"] == accounted


def test_sec_silver_rows_match_report():
    r = read_report("quality_report_sec.csv")
    assert r["silver_rows_out"] == r["unique_quarters_reported"] + r["q4_derived"]


def test_price_rows_reconcile():
    r = read_report("quality_report_prices.csv")
    assert r["rows_in (bronze)"] == r["quarantined"] + r["duplicates_removed"] + r["silver_rows_out"]


# ---------- 2. Uniqueness: the grain of each table holds ----------

@pytest.mark.parametrize("file_name, key", [
    ("silver_financials.parquet", "ticker, metric_id, cal_year, cal_quarter"),
    ("silver_prices.parquet", "ticker, trade_date"),
])
def test_silver_has_no_duplicates(file_name, key):
    dupes = query(f"""
        SELECT {key}, COUNT(*) FROM '{path(SILVER, file_name)}'
        GROUP BY ALL HAVING COUNT(*) > 1
    """)
    assert dupes == []


@pytest.mark.parametrize("table, key", [
    ("fact_financials", "company_id, metric_id, date_key"),
    ("fact_stock_daily", "company_id, date_key"),
    ("dim_company", "company_id"),
    ("dim_date", "date_key"),
    ("dim_metric", "metric_id"),
])
def test_gold_grain_is_unique(table, key):
    dupes = query(f"""
        SELECT {key}, COUNT(*) FROM '{path(GOLD, table + '.parquet')}'
        GROUP BY ALL HAVING COUNT(*) > 1
    """)
    assert dupes == []


# ---------- 3. Referential integrity: every fact row finds its dimension ----------

@pytest.mark.parametrize("fact", ["fact_financials", "fact_stock_daily"])
@pytest.mark.parametrize("dim, key", [("dim_company", "company_id"), ("dim_date", "date_key")])
def test_facts_link_to_dimensions(fact, dim, key):
    orphans = query(f"""
        SELECT COUNT(*) FROM '{path(GOLD, fact + '.parquet')}' AS f
        WHERE f.{key} NOT IN (SELECT {key} FROM '{path(GOLD, dim + '.parquet')}')
    """)[0][0]
    assert orphans == 0


def test_financials_link_to_dim_metric():
    orphans = query(f"""
        SELECT COUNT(*) FROM '{path(GOLD, 'fact_financials.parquet')}'
        WHERE metric_id NOT IN (SELECT metric_id FROM '{path(GOLD, 'dim_metric.parquet')}')
    """)[0][0]
    assert orphans == 0


# ---------- 4. Gold = silver: no money is lost or invented ----------

def test_gold_financials_total_equals_silver():
    silver_total = query(f"""
        SELECT SUM(value) FROM '{path(SILVER, 'silver_financials.parquet')}'
        WHERE cal_year BETWEEN 2015 AND 2025
    """)[0][0]
    gold_total = query(f"SELECT SUM(value_usd) FROM '{path(GOLD, 'fact_financials.parquet')}'")[0][0]
    assert gold_total == pytest.approx(silver_total)


# ---------- 5. Business rules: values must make sense ----------

def test_revenue_is_always_positive():
    bad = query(f"""
        SELECT COUNT(*) FROM '{path(GOLD, 'fact_financials.parquet')}'
        WHERE metric_id = 'revenue' AND value_usd <= 0
    """)[0][0]
    assert bad == 0


def test_gross_margin_between_0_and_1():
    bad = query(f"""
        SELECT COUNT(*) FROM '{path(GOLD, 'kpi_annual.parquet')}'
        WHERE gross_margin NOT BETWEEN 0 AND 1
    """)[0][0]
    assert bad == 0


def test_stock_prices_are_positive():
    bad = query(f"""
        SELECT COUNT(*) FROM '{path(GOLD, 'fact_stock_daily.parquet')}'
        WHERE adj_close <= 0
    """)[0][0]
    assert bad == 0