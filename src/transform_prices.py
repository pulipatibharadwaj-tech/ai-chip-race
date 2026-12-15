"""
transform_prices.py - SILVER layer for daily stock prices
Reads the bronze CSV files directly from the S3 data lake
and cleans them with SQL in DuckDB.
"""
import os
from pathlib import Path

import duckdb
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SILVER_DIR = PROJECT_ROOT / "data" / "silver"
QUARANTINE_DIR = PROJECT_ROOT / "data" / "quarantine"
SQL_FILE = PROJECT_ROOT / "sql" / "silver_prices.sql"

load_dotenv(PROJECT_ROOT / ".env", override=True)
BUCKET = os.getenv("S3_BUCKET")


def main():
    SILVER_DIR.mkdir(parents=True, exist_ok=True)
    QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()

    # let DuckDB read from S3 (httpfs extension + our AWS key from .env)
    con.execute("INSTALL httpfs; LOAD httpfs;")
    con.execute(f"""
        CREATE OR REPLACE SECRET s3_secret (
            TYPE s3,
            KEY_ID '{os.getenv("AWS_ACCESS_KEY_ID")}',
            SECRET '{os.getenv("AWS_SECRET_ACCESS_KEY")}',
            REGION '{os.getenv("AWS_DEFAULT_REGION")}'
        )
    """)

    bronze_files = f"s3://{BUCKET}/bronze/prices/prices_*.csv"
    con.execute(f"""
        CREATE VIEW raw_prices AS
        SELECT * FROM read_csv('{bronze_files}', all_varchar = true, filename = true)
    """)

    con.execute(SQL_FILE.read_text(encoding="utf-8"))

    silver_file = (SILVER_DIR / "silver_prices.parquet").as_posix()
    quarantine_file = (QUARANTINE_DIR / "prices_quarantine.csv").as_posix()
    report_file = (SILVER_DIR / "quality_report_prices.csv").as_posix()

    con.execute(f"COPY silver_prices TO '{silver_file}' (FORMAT PARQUET)")
    con.execute(f"COPY prices_quarantine TO '{quarantine_file}' (HEADER)")
    con.execute(f"COPY quality_report_prices TO '{report_file}' (HEADER)")

    print(con.sql("SELECT * FROM quality_report_prices"))
    print(con.sql("""
        SELECT ticker,
               COUNT(*)        AS trading_days,
               MIN(trade_date) AS first_day,
               MAX(trade_date) AS last_day,
               ROUND(MAX(adj_close), 2) AS max_adj_close
        FROM silver_prices
        GROUP BY ticker
        ORDER BY ticker
    """))


if __name__ == "__main__":
    main()