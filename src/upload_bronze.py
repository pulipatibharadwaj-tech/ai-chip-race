"""Step 17: land the raw (bronze) files in the S3 data lake."""
import os
from pathlib import Path

import boto3
from dotenv import load_dotenv

load_dotenv(override=True)              # read the keys from .env

BUCKET = os.getenv("S3_BUCKET")         # ai-chip-race-bronze-bp
BRONZE_DIR = Path("data/bronze")        # local raw files


def main():
    if not BRONZE_DIR.exists():
        raise SystemExit(f"Folder not found: {BRONZE_DIR}")

    s3 = boto3.client("s3")             # connection to AWS S3

    files = [p for p in BRONZE_DIR.rglob("*") if p.is_file()]
    print(f"Found {len(files)} files in {BRONZE_DIR}")

    for path in files:
        key = "bronze/" + path.relative_to(BRONZE_DIR).as_posix()
        s3.upload_file(str(path), BUCKET, key)
        print(f"uploaded {path} -> s3://{BUCKET}/{key}")

    # check: does S3 now hold the same number of files?
    response = s3.list_objects_v2(Bucket=BUCKET, Prefix="bronze/")
    in_s3 = response.get("KeyCount", 0)
    print(f"Local files: {len(files)} | Files in S3: {in_s3}")
    if in_s3 != len(files):
        raise SystemExit("Mismatch: not every file reached S3")


if __name__ == "__main__":
    main()