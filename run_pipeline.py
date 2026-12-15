"""
run_pipeline.py - runs the whole ELT pipeline in the right order:
extract (SEC + Yahoo) -> load (S3 data lake + MongoDB) -> transform (silver, gold).

Usage:
    python run_pipeline.py                 # full run (downloads fresh data)
    python run_pipeline.py --skip-extract  # reuse local bronze files, reload cloud, rebuild silver + gold
"""
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent

EXTRACT_STEPS = [
    "src/extract_sec.py",       # bronze: SEC financials
    "src/extract_prices.py",    # bronze: stock prices
]
LOAD_STEPS = [
    "src/upload_bronze.py",     # land raw files in S3 (data lake)
    "src/load_mongo.py",        # S3 SEC JSON -> MongoDB (document store)
]
TRANSFORM_STEPS = [
    "src/transform_sec.py",     # silver: SEC financials
    "src/transform_prices.py",  # silver: stock prices
    "src/build_gold.py",        # gold: star schema + KPIs
]


def run_step(script):
    print(f"\n=== Running {script} ===")
    start = time.time()
    result = subprocess.run([sys.executable, str(PROJECT_ROOT / script)])
    if result.returncode != 0:
        print(f"FAILED: {script} - pipeline stopped")
        sys.exit(1)
    print(f"OK: {script} ({time.time() - start:.1f} s)")


def main():
    if "--skip-extract" in sys.argv:
        steps = LOAD_STEPS + TRANSFORM_STEPS
    else:
        steps = EXTRACT_STEPS + LOAD_STEPS + TRANSFORM_STEPS
    for script in steps:
        run_step(script)
    print("\nPipeline finished. Now run the tests:  pytest -v")


if __name__ == "__main__":
    main()