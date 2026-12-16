"""
extract_prices.py - BRONZE layer for daily stock prices
Downloads daily prices from Yahoo Finance (via yfinance) and lands them
unchanged directly in the S3 data lake. Nothing is saved on the local disk.
"""
import csv
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import boto3
import yfinance as yf
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILE = PROJECT_ROOT / "config" / "companies.csv"

load_dotenv(PROJECT_ROOT / ".env", override=True)
BUCKET = os.getenv("S3_BUCKET")

START_DATE = "2015-01-01"
END_DATE = "2026-01-01"   # end is exclusive -> last day is 31 Dec 2025


def main():
    s3 = boto3.client("s3")

    with open(CONFIG_FILE, newline="", encoding="utf-8") as f:
        companies = list(csv.DictReader(f))

    for company in companies:
        ticker = company["ticker"]
        prices = yf.Ticker(ticker).history(
            start=START_DATE, end=END_DATE, auto_adjust=False
        )

        if prices.empty:
            raise RuntimeError(f"No prices returned for {ticker}")

        key = f"bronze/prices/prices_{ticker}.csv"
        body = prices.to_csv().encode("utf-8")        # CSV text in memory, not a file
        s3.put_object(Bucket=BUCKET, Key=key, Body=body, ContentType="text/csv")

        first_day = prices.index.min().date()
        last_day = prices.index.max().date()
        print(f"{ticker}: {len(prices)} trading days ({first_day} to {last_day}) "
              f"-> s3://{BUCKET}/{key}")

        time.sleep(1)

    print(f"Finished at {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC")


if __name__ == "__main__":
    main()