"""
profile_sec.py  -  look inside the raw SEC files before cleaning them.

For a few important metrics it shows, per company:
 - is the metric used at all?
 - how many rows, and which date range?
 - which filing types (10-K = yearly report, 10-Q = quarterly report)
"""
import json
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BRONZE_DIR = PROJECT_ROOT / "data" / "bronze" / "sec"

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

for file in sorted(BRONZE_DIR.glob("companyfacts_*.json")):
    data = json.loads(file.read_text(encoding="utf-8"))
    us_gaap = data["facts"]["us-gaap"]
    print("=" * 90)
    print(f"{file.name}  -  {data['entityName']}")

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
nvda = json.loads((BRONZE_DIR / "companyfacts_NVDA.json").read_text(encoding="utf-8"))
example = nvda["facts"]["us-gaap"]["NetIncomeLoss"]["units"]["USD"][-1]
print("\nExample of ONE raw row (NVIDIA, NetIncomeLoss, the latest one):")
for key, value in example.items():
    print(f"  {key:<6} = {value}")