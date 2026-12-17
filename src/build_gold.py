"""
build_gold.py - GOLD layer
Builds the star schema (dimensions + facts) and KPI tables with SQL in DuckDB,
then saves every table to data/gold as Parquet and CSV (for Power BI).
"""
from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "config"
SILVER_DIR = PROJECT_ROOT / "data" / "silver"
GOLD_DIR = PROJECT_ROOT / "data" / "gold"
SQL_FILE = PROJECT_ROOT / "sql" / "gold.sql"

GOLD_TABLES = [
    "dim_company", "dim_date", "dim_metric",
    "fact_financials", "fact_stock_daily",
    "kpi_annual", "kpi_stock_annual",
]


def main():
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()

    inputs = {
        "silver_financials": f"read_parquet('{(SILVER_DIR / 'silver_financials.parquet').as_posix()}')",
        "silver_prices": f"read_parquet('{(SILVER_DIR / 'silver_prices.parquet').as_posix()}')",
        "companies": f"read_csv('{(CONFIG_DIR / 'companies.csv').as_posix()}')",
        "metrics": f"read_csv('{(CONFIG_DIR / 'metrics.csv').as_posix()}')",
    }
    for view_name, source in inputs.items():
        con.execute(f"CREATE VIEW {view_name} AS SELECT * FROM {source}")

    con.execute(SQL_FILE.read_text(encoding="utf-8"))

    for table in GOLD_TABLES:
        parquet_file = (GOLD_DIR / f"{table}.parquet").as_posix()
        csv_file = (GOLD_DIR / f"{table}.csv").as_posix()
        con.execute(f"COPY {table} TO '{parquet_file}' (FORMAT PARQUET)")
        con.execute(f"COPY {table} TO '{csv_file}' (HEADER)")
        n_rows = con.sql(f"SELECT COUNT(*) FROM {table}").fetchall()[0][0]
        print(f"{table:<18} {n_rows:>6} rows")
        
    # Also store gold as a DuckDB database (the warehouse) for Power BI via ODBC
    db_file = (GOLD_DIR / "ai_chip_race.duckdb").as_posix()
    con.execute(f"ATTACH '{db_file}' AS warehouse")
    for table in GOLD_TABLES:
        con.execute(f"CREATE OR REPLACE TABLE warehouse.{table} AS SELECT * FROM {table}")
    for report in ["quality_report_sec", "quality_report_prices"]:
        report_file = (SILVER_DIR / f"{report}.csv").as_posix()
        con.execute(f"CREATE OR REPLACE TABLE warehouse.{report} AS SELECT * FROM read_csv('{report_file}')")
    con.execute("DETACH warehouse")
    print(f"Gold warehouse written: {db_file}")

    print(con.sql("""
        SELECT c.ticker, k.year,
               ROUND(k.revenue / 1e9, 1)         AS revenue_bn,
               ROUND(k.revenue_growth_yoy * 100) AS growth_pct,
               ROUND(k.rnd_intensity * 100)      AS rnd_pct,
               ROUND(k.net_margin * 100)         AS net_margin_pct,
               k.is_complete_year
        FROM kpi_annual AS k
        JOIN dim_company AS c USING (company_id)
        WHERE k.year IN (2015, 2020, 2025)
        ORDER BY c.ticker, k.year
    """))
    print(con.sql("""
        SELECT c.ticker, ROUND(s.value_of_100_invested) AS value_of_100_end_2025
        FROM kpi_stock_annual AS s
        JOIN dim_company AS c USING (company_id)
        WHERE s.year = 2025
        ORDER BY value_of_100_end_2025 DESC
    """))


if __name__ == "__main__":
    main()