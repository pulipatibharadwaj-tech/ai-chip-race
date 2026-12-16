"""
profile_sec.py  -  look inside the raw SEC files (in the S3 data lake) before cleaning them.

For a few important metrics it shows, per company:
 - is the metric used at all?
 - how many rows, and which date range?
 - which filing types (10-K = yearly report, 10-Q = quarterly report)
"""
import json
import os
from collections import Counter
from pathlib import Path

import boto3
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env", override=True)
BUCKET = os.getenv("S3_BUCKET")
TICKERS = ["AMD", "INTC", "NVDA"]

# metric names (called "tags") we might need
CANDIDATE_TAGS = [
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "SalesRevenueNet",
    "ResearchAndDevelopmentExpense",
    "GrossProfit",
    "OperatingIncomeLoss",
    "NetIncomeLoss",
]

s3 = boto3.client("s3")


def read_from_s3(ticker):
    key = f"bronze/sec/companyfacts_{ticker}.json"
    body = s3.get_object(Bucket=BUCKET, Key=key)["Body"].read()
    return key, json.loads(body)


for ticker in TICKERS:
    key, data = read_from_s3(ticker)
    us_gaap = data["facts"]["us-gaap"]
    print("=" * 90)
    print(f"s3://{BUCKET}/{key}  -  {data['entityName']}")

    for tag in CANDIDATE_TAGS:
        if tag not in us_gaap:
            print(f"  {tag:<52} not used")
            continue
        rows = us_gaap[tag]["units"].get("USD", [])
        end_dates = sorted(r["end"] for r in rows)
        forms = Counter(r["form"] for r in rows)
        print(f"  {tag:<52} {len(rows):>4} rows  "
              f"{end_dates[0]} -> {end_dates[-1]}  {dict(forms)}")

# show what ONE raw row looks like
_, nvda = read_from_s3("NVDA")
example = nvda["facts"]["us-gaap"]["NetIncomeLoss"]["units"]["USD"][-1]
print("\nExample of ONE raw row (NVIDIA, NetIncomeLoss, the latest one):")
for key, value in example.items():
    print(f"  {key:<6} = {value}")