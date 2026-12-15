"""Step 19: load the raw SEC company facts from S3 into MongoDB (document store)."""
import json
import os

import boto3
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(override=True)

BUCKET = os.getenv("S3_BUCKET")
TICKERS = ["AMD", "INTC", "NVDA"]


def main():
    s3 = boto3.client("s3")
    client = MongoClient(os.getenv("MONGODB_URI"))
    collection = client["ai_chip_race"]["sec_facts"]   # database / collection

    collection.delete_many({})   # full reload: running it twice gives the same result

    for ticker in TICKERS:
        key = f"bronze/sec/companyfacts_{ticker}.json"
        body = s3.get_object(Bucket=BUCKET, Key=key)["Body"].read()
        data = json.loads(body)

        docs = []
        for taxonomy, metrics in data["facts"].items():      # e.g. "dei", "us-gaap"
            for metric, fact in metrics.items():             # e.g. "Revenues"
                docs.append({
                    "ticker": ticker,
                    "cik": data["cik"],
                    "entity_name": data["entityName"],
                    "taxonomy": taxonomy,
                    "metric": metric,
                    "label": fact.get("label"),
                    "units": fact["units"],                  # nested list of filings, kept as-is
                })

        collection.insert_many(docs)
        print(f"{ticker}: {len(docs)} metric documents loaded from s3://{BUCKET}/{key}")

    collection.create_index([("ticker", 1), ("metric", 1)])
    print(f"Total documents in MongoDB: {collection.count_documents({})}")


if __name__ == "__main__":
    main()