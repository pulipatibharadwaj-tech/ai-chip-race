"""
extract_prices.py - BRONZE layer for daily stock prices
Downloads daily prices from Yahoo Finance (via yfinance) and saves them unchanged.
"""
import csv
import time
from datetime import datetime, timezone
from pathlib import Path

import yfinance as yf

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILE = PROJECT_ROOT / "config" / "companies.csv"
OUT_DIR = PROJECT_ROOT / "data" / "bronze" / "prices"

START_DATE = "2015-01-01"
END_DATE = "2026-01-01"   # end is exclusive -> last day is 31 Dec 2025


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    with open(CONFIG_FILE, newline="", encoding="utf-8") as f:
        companies = list(csv.DictReader(f))

    for company in companies:
        ticker = company["ticker"]
        prices = yf.Ticker(ticker).history(
            start=START_DATE, end=END_DATE, auto_adjust=False
        )

        if prices.empty:
            raise RuntimeError(f"No prices returned for {ticker}")

        out_file = OUT_DIR / f"prices_{ticker}.csv"
        prices.to_csv(out_file)
        first_day = prices.index.min().date()
        last_day = prices.index.max().date()
        print(f"{ticker}: {len(prices)} trading days ({first_day} to {last_day}) -> {out_file.name}")

        time.sleep(1)

    print(f"Finished at {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC")


if __name__ == "__main__":
    main()