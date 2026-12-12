"""
extract_sec.py  -  BRONZE layer, Source B (SEC EDGAR API)

Downloads the 'company facts' JSON for every company in config/companies.csv
and saves it UNCHANGED in data/bronze/sec/  (Extract + Load of ELT).
"""
import csv
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

# ---------- settings ----------
PROJECT_ROOT = Path(__file__).resolve().parents[1]
COMPANIES_FILE = PROJECT_ROOT / "config" / "companies.csv"
BRONZE_DIR = PROJECT_ROOT / "data" / "bronze" / "sec"

SEC_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
HEADERS = {"User-Agent": "Bharadwaj Pulipati pulipatibharadwaj@gmail.com"}


def read_companies():
    """Read Source C (the lookup table) and return a list of companies."""
    with open(COMPANIES_FILE, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def download_and_save(company):
    """Download one company's facts and save the raw bytes to bronze."""
    cik_10 = company["cik"].zfill(10)                 # 1045810 -> 0001045810
    url = SEC_URL.format(cik=cik_10)

    response = requests.get(url, headers=HEADERS, timeout=60)
    response.raise_for_status()                       # stop if the download failed

    BRONZE_DIR.mkdir(parents=True, exist_ok=True)
    out_file = BRONZE_DIR / f"companyfacts_{company['ticker']}.json"
    out_file.write_bytes(response.content)            # raw, exactly as received
    return out_file, response.json()


def main():
    companies = read_companies()
    print(f"Found {len(companies)} companies in {COMPANIES_FILE.name}")

    for company in companies:
        out_file, data = download_and_save(company)
        n_metrics = len(data["facts"].get("us-gaap", {}))
        size_mb = out_file.stat().st_size / 1_000_000
        print(f"  {company['company_name']:<7} -> {out_file.name}  "
              f"({n_metrics} metrics, {size_mb:.1f} MB)")
        time.sleep(0.5)                               # be polite to the SEC server

    finished = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(f"Bronze SEC extract finished at {finished} (UTC)")


if __name__ == "__main__":
    main()
