"""
transform_sec.py - SILVER layer for SEC financials
Part A: flatten the raw JSON (bronze) into one flat table.
One row = one number a company reported to the SEC.
"""
import json
from pathlib import Path

import duckdb
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "config"
BRONZE_DIR = PROJECT_ROOT / "data" / "bronze" / "sec"
SILVER_DIR = PROJECT_ROOT / "data" / "silver"


def flatten_company(json_path, ticker, wanted_tags):
    data = json.loads(json_path.read_text(encoding="utf-8"))
    us_gaap = data["facts"]["us-gaap"]
    rows = []
    for tag in wanted_tags:
        if tag not in us_gaap:
            continue
        for fact in us_gaap[tag]["units"].get("USD", []):
            rows.append({
                "ticker": ticker,
                "sec_tag": tag,
                "start_date": fact.get("start"),
                "end_date": fact.get("end"),
                "value": fact.get("val"),
                "accn": fact.get("accn"),
                "fy": fact.get("fy"),
                "fp": fact.get("fp"),
                "form": fact.get("form"),
                "filed": fact.get("filed"),
                "frame": fact.get("frame"),
            })
    return rows


def main():
    companies = pd.read_csv(CONFIG_DIR / "companies.csv")
    metrics = pd.read_csv(CONFIG_DIR / "metrics.csv")
    wanted_tags = metrics["sec_tag"].tolist()

    # ---------- Part A: flatten JSON into one table ----------
    all_rows = []
    for ticker in companies["ticker"]:
        json_path = BRONZE_DIR / f"companyfacts_{ticker}.json"
        rows = flatten_company(json_path, ticker, wanted_tags)
        print(f"{ticker}: {len(rows)} rows")
        all_rows.extend(rows)

    flat = pd.DataFrame(all_rows)
    SILVER_DIR.mkdir(parents=True, exist_ok=True)
    out_file = SILVER_DIR / "sec_facts_flat.parquet"
    flat.to_parquet(out_file, index=False)
    print(f"TOTAL: {len(flat)} rows saved to {out_file}")

    # ---------- Part B: clean with SQL (DuckDB) ----------
    con = duckdb.connect()
    metrics_file = (CONFIG_DIR / "metrics.csv").as_posix()
    con.execute(f"CREATE VIEW flat AS SELECT * FROM read_parquet('{out_file.as_posix()}')")
    con.execute(f"CREATE VIEW metrics AS SELECT * FROM read_csv('{metrics_file}')")

    sql_file = PROJECT_ROOT / "sql" / "silver_sec.sql"
    con.execute(sql_file.read_text(encoding="utf-8"))

    quarantine_dir = PROJECT_ROOT / "data" / "quarantine"
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    silver_file = (SILVER_DIR / "silver_financials.parquet").as_posix()
    quarantine_file = (quarantine_dir / "sec_quarantine.csv").as_posix()
    report_file = (SILVER_DIR / "quality_report_sec.csv").as_posix()

    con.execute(f"COPY silver_financials TO '{silver_file}' (FORMAT PARQUET)")
    con.execute(f"COPY sec_quarantine TO '{quarantine_file}' (HEADER)")
    con.execute(f"COPY quality_report TO '{report_file}' (HEADER)")

    print(con.sql("SELECT * FROM quality_report"))
    print(con.sql("""
        SELECT ticker, metric_id, cal_year, cal_quarter, COUNT(*) AS n
        FROM silver_financials
        GROUP BY ALL
        HAVING COUNT(*) > 1
    """))


if __name__ == "__main__":
    main()