"""
extract_sec.py  -  BRONZE layer, Source B (SEC EDGAR API)

Downloads the 'company facts' JSON for every company in config/companies.csv
and lands it UNCHANGED directly in the S3 data lake (Extract + Load of ELT).
Nothing is saved on the local disk.
"""
import csv
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import boto3
import requests
from dotenv import load_dotenv

# ---------- settings ----------
PROJECT_ROOT = Path(__file__).resolve().parents[1]
COMPANIES_FILE = PROJECT_ROOT / "config" / "companies.csv"

load_dotenv(PROJECT_ROOT / ".env", override=True)
BUCKET = os.getenv("S3_BUCKET")

SEC_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
HEADERS = {"User-Agent": "Bharadwaj Pulipati pulipatibharadwaj@gmail.com"}


def read_companies():
    """Read Source C (the lookup table) and return a list of companies."""
    with open(COMPANIES_FILE, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def download_to_s3(s3, company):
    """Download one company's facts and put the raw bytes straight into S3."""
    cik_10 = company["cik"].zfill(10)                 # 1045810 -> 0001045810
    url = SEC_URL.format(cik=cik_10)

    response = requests.get(url, headers=HEADERS, timeout=60)
    response.raise_for_status()                       # stop if the download failed

    key = f"bronze/sec/companyfacts_{company['ticker']}.json"
    s3.put_object(Bucket=BUCKET, Key=key, Body=response.content,
                  ContentType="application/json")     # raw, exactly as received
    return key, response


def main():
    s3 = boto3.client("s3")
    companies = read_companies()
    print(f"Found {len(companies)} companies in {COMPANIES_FILE.name}")

    for company in companies:
        key, response = download_to_s3(s3, company)
        n_metrics = len(response.json()["facts"].get("us-gaap", {}))
        size_mb = len(response.content) / 1_000_000
        print(f"  {company['company_name']:<7} -> s3://{BUCKET}/{key}  "
              f"({n_metrics} metrics, {size_mb:.1f} MB)")
        time.sleep(0.5)                               # be polite to the SEC server

    finished = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(f"Bronze SEC extract finished at {finished} (UTC)")


if __name__ == "__main__":
    main()