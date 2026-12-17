# The AI Chip Race: how NVIDIA overtook Intel

An end-to-end **cloud ELT pipeline and Power BI dashboard** that compares **NVIDIA, Intel and AMD from 2015 to 2025**, using official SEC financial filings and daily stock prices. Raw data lands in an **AWS S3 data lake**, the SEC documents are stored in **MongoDB Atlas**, and **DuckDB** joins both sources with SQL (**polyglot persistence**).

> ⚠️ **Educational data project, not investment advice.** Past performance does not predict future results.

**Course:** Big Data & Business Intelligence (BST-CS4BD-08), SRH University Leipzig · **Author:** Bharadwaj Pulipati · **Date:** December 2026

---

## 1. Business question

> **To help a private investor decide whether NVIDIA, Intel or AMD is the stronger long-term chip investment, this project compares their revenue growth, R&D efficiency, profit margins and stock performance from 2015 to 2025.**

| | |
|---|---|
| **Stakeholder** | A private (retail) investor |
| **Decision** | Which chip company has been the strongest business and investment |
| **KPIs** | Revenue growth, R&D intensity, gross / operating / net margin, value of $100 invested |
| **Dimensions** | Company, calendar year / quarter, day |
| **Period** | 2015–2025 (calendar years) |

## 2. Key findings

| | NVIDIA | AMD | Intel |
|---|---|---|---|
| **$100 invested on 2 Jan 2015 → end of 2025** | **$38,612** | $8,021 | $132 |
| **Revenue 2025** | **$215.9 bn** | $34.6 bn | $52.9 bn |
| **Net margin 2025** | **56%** | 13% | −1% (−35% in 2024) |
| **Gross margin 2015 → 2025** | 56% → **71%** | 27% → 50% | 63% → 35% |
| **R&D intensity 2025** | 9% | 23% | 26% |

1. **NVIDIA overtook Intel in revenue in 2023–24** and now sells about 4× more.
2. **Until 2021, AMD kept pace with NVIDIA** on the stock market; NVIDIA broke away with the AI boom from 2023.
3. **Intel had the best margins in 2015 and the worst in 2025**, a complete reversal.
4. **Spending on R&D is not enough:** Intel spends the largest share of revenue on R&D (26%) but is not profitable; NVIDIA's R&D ratio fell to 9% because its revenue grew much faster than its R&D.

**Answer for the investor:** over 2015–2025, NVIDIA was clearly the strongest business and investment of the three. The data describes the past only.

## 3. Dashboard

Power BI report with 3 pages: **What happened → Why → Can we trust it?**
Files: [`dashboard/ai_chip_race.pbix`](dashboard/ai_chip_race.pbix) · PDF export: [`dashboard/ai_chip_race.pdf`](dashboard/ai_chip_race.pdf)

**Page 1, Overview:** growth of $100 (log scale) and the value at the end of 2025
![Overview](dashboard/dashboard_overview.png)

**Page 2, Business performance:** revenue, net margin, R&D intensity, gross margin
![Business performance](dashboard/dashboard_business.png)

**Page 3, Data quality:** reconciliation reports and test results
![Data quality](dashboard/dashboard_quality.png)

## 4. Architecture

```mermaid
![Architecture](dashboard/architecture.png)
flowchart LR
    A[SEC EDGAR API<br/>companyfacts JSON] -->|extract_sec.py<br/>put_object| S3[(AWS S3 data lake<br/>bronze/sec, bronze/prices)]
    P[Yahoo Finance<br/>via yfinance] -->|extract_prices.py<br/>put_object| S3
    S3 -->|load_mongo.py| M[(MongoDB Atlas<br/>sec_facts documents)]
    M -->|PyMongo| S1[Silver<br/>silver_sec.sql]
    S3 -->|DuckDB httpfs<br/>s3://| S2[Silver<br/>silver_prices.sql]
    C[config/companies.csv<br/>config/metrics.csv] --> S1
    S1 -. rejected rows .-> Q[(Quarantine<br/>+ reason)]
    S2 -. rejected rows .-> Q
    S1 --> G[Gold<br/>gold.sql<br/>star schema + KPIs]
    S2 --> G
    C --> G
    G --> T{19 pytest<br/>tests}
    G --> W[(DuckDB warehouse<br/>ai_chip_race.duckdb)]
    W -->|ODBC| BI[Power BI<br/>dashboard]
```

**ELT:** data is **E**xtracted from the APIs and **L**oaded raw, straight from memory into the cloud (S3, then MongoDB), with no local copy; only then is it **T**ransformed with **SQL inside DuckDB** (silver, gold). Python only orchestrates.

| Layer | What happens | Where |
|---|---|---|
| **Bronze (landing)** | API responses written unchanged, directly from memory into the data lake (no local file) | AWS S3 `s3://ai-chip-race-bronze-bp/bronze/` (6 files) |
| **Bronze (documents)** | SEC JSON split into one document per company × metric, nested filings kept as-is | MongoDB Atlas `ai_chip_race.sec_facts` (2,138 documents) |
| **Silver** | Typed, cleaned, deduplicated; bad rows go to quarantine with a reason; quality report | `data/silver/*.parquet`, `data/quarantine/*.csv` |
| **Gold** | Star schema (dimensions + facts) and KPI tables for the dashboard | `data/gold/*.parquet` + `.csv`, and the DuckDB warehouse `data/gold/ai_chip_race.duckdb` |

### Polyglot persistence: why two stores?

| Data | Shape | Store | Why this store |
|---|---|---|---|
| Stock prices | Flat table, 8,298 rows | **AWS S3** (CSV) | Cheap, durable object storage; DuckDB reads `s3://` files directly with SQL, so storage and compute are separate |
| SEC company facts | Deeply nested JSON (company → taxonomy → metric → units → filings) | **MongoDB Atlas** (documents) | A document store keeps the JSON shape without designing tables first (schema-on-read); queries by `ticker` + `metric` use an index |

The two stores are connected in the silver layer through the shared key **`ticker`** (and SEC **CIK** in `config/companies.csv`), and the gold star schema puts both on one conformed `dim_company` / `dim_date` timeline.

**The cloud migration changed no number:** after switching the silver layer from local files to S3 and MongoDB, every reconciliation count stayed identical (SEC 3,911 → 1,059 rows; prices 8,298 → 8,298; gold 660 fact rows) and all 19 tests still pass.

## 5. Data sources

| | Source | Access | Content |
|---|---|---|---|
| **A** | [Yahoo Finance](https://finance.yahoo.com) via the `yfinance` library | Free, no key | Daily prices 2015–2025 (open, high, low, close, adjusted close, volume) |
| **B** | [SEC EDGAR companyfacts API](https://www.sec.gov/edgar/sec-api-documentation) | Free, no key; User-Agent header required; ≤ 10 requests/s | All financial facts reported in 10-K / 10-Q filings (XBRL) |
| **C** | `config/companies.csv`, `config/metrics.csv` | Own lookup tables | Company list (ticker, CIK) and mapping of SEC tags to metrics |

**Storage services:** AWS S3 (bucket in `eu-north-1`, Stockholm; private, all public access blocked) and MongoDB Atlas (free M0 cluster in `eu-central-1`, Frankfurt; access limited to an IP allow-list).

## 6. Data model: galaxy schema

Two fact tables share conformed dimensions (`dim_company`, `dim_date`), so revenue and stock prices sit on the same timeline.

![Star schema](dashboard/Star%20schema.png)

| Table | Grain (one row =) | Rows |
|---|---|---|
| `dim_company` | one company | 3 |
| `dim_date` | one calendar day, 2015–2025 | 4,018 |
| `dim_metric` | one financial metric | 5 |
| `fact_financials` | one company × metric × calendar quarter | 660 |
| `fact_stock_daily` | one company × trading day | 8,298 |
| `kpi_annual` | one company × year (revenue, margins, R&D intensity) | 33 |
| `kpi_stock_annual` | one company × year (annual return, value of $100) | 33 |

**Ratios are always calculated as SUM ÷ SUM** (e.g. yearly net income ÷ yearly revenue), never by averaging percentages, because ratios are non-additive.

## 7. Data quality

**SEC silver: every row is accounted for**

| Check | Rows |
|---|---|
| Rows in (flattened JSON) | 3,911 |
| Quarantined (8-K and DEF 14A: not periodic financial reports) | 20 |
| Excluded (6- and 9-month year-to-date values) | 1,045 |
| Duplicates removed (same period in several filings; latest filing kept) | 1,677 |
| Unique quarters reported | 893 |
| Unique years reported | 276 |
| Q4 derived (Q4 = year − Q1 − Q2 − Q3) | 166 |
| **Silver rows out** | **1,059** |

3,911 = 20 + 1,045 + 1,677 + 893 + 276 ✅ · Stock prices: 8,298 in = 8,298 out (0 quarantined, 0 duplicates) ✅
**Completeness:** 660 of 660 quarterly values present (3 companies × 5 metrics × 44 quarters).

**Issue found and fixed:** a duplicate test found 8 quarters (2009–10) that were reported twice with period dates shifted by one day. The deduplication key was changed from the exact dates to the calendar quarter of the period's midpoint. After the fix: 0 duplicates, and 5 more Q4 values could be derived.

**19 automated tests (pytest), all passing:**
- **Reconciliation:** rows in = quarantined + excluded + duplicates + kept
- **Uniqueness:** each table's grain holds (no duplicate keys)
- **Referential integrity:** every fact row links to a company, a date and a metric
- **Gold = silver:** total dollar value unchanged by the star schema
- **Business rules:** revenue > 0, prices > 0, gross margin between 0% and 100%

## 8. Repository structure

```
ai-chip-race/
├── config/
│   ├── companies.csv          # Source C: companies (ticker, SEC CIK)
│   └── metrics.csv            # SEC tag → metric mapping with priority
├── src/
│   ├── extract_sec.py         # Bronze: SEC API -> S3 (no local file)
│   ├── extract_prices.py      # Bronze: yfinance prices -> S3 (no local file)
│   ├── load_mongo.py          # Load: SEC JSON from S3 -> MongoDB Atlas
│   ├── transform_sec.py       # Silver: read MongoDB, flatten + run silver_sec.sql
│   ├── transform_prices.py    # Silver: read S3 via DuckDB + run silver_prices.sql
│   ├── build_gold.py          # Gold: run gold.sql, export Parquet + CSV + DuckDB warehouse
│   ├── profile_sec.py         # Data profiling used to design the rules
│   └── check_silver.py        # Investigation script for the duplicate issue
├── sql/
│   ├── silver_sec.sql         # 7 cleaning rules for SEC data
│   ├── silver_prices.sql      # Cleaning rules + daily return
│   └── gold.sql               # Star schema + KPI tables
├── tests/
│   └── test_pipeline.py       # 19 data quality tests
├── dashboard/                 # Power BI file, PDF export, screenshots
├── run_pipeline.py            # Runs the whole pipeline in order
├── requirements.txt
├── .env                       # Your own cloud keys (never in Git)
├── .gitignore
└── data/                      # Created by the pipeline (not in Git)
```

## 9. How to run

Requirements: Windows/macOS/Linux, Python 3.14, Power BI Desktop (for the dashboard).

```bash
git clone https://github.com/pulipatibharadwaj-tech/ai-chip-race.git
cd ai-chip-race
py -3.14 -m venv .venv
.venv\Scripts\activate              # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

1. In `src/extract_sec.py`, put **your own name and email** in the `User-Agent` header (the SEC requires it).
2. Create your own cloud resources and a `.env` file in the project folder (it is listed in `.gitignore`):
   - **AWS:** a private S3 bucket and an IAM user with an access key (S3 permissions only)
   - **MongoDB Atlas:** a free M0 cluster, a database user, and your IP in the Network Access list
   ```
   AWS_ACCESS_KEY_ID=...
   AWS_SECRET_ACCESS_KEY=...
   AWS_DEFAULT_REGION=eu-north-1
   S3_BUCKET=your-bucket-name
   MONGODB_URI=mongodb+srv://user:password@your-cluster.mongodb.net/
   ```
3. Run the full pipeline (APIs → S3 → MongoDB → silver → gold):
   ```bash
   python run_pipeline.py
   ```
   To reuse the bronze files already in S3 without calling the APIs again: `python run_pipeline.py --skip-extract` (reloads MongoDB from S3, then rebuilds silver and gold)
4. Run the tests:
   ```bash
   pytest -v
   ```
5. Power BI connects to the gold DuckDB warehouse through the **DuckDB ODBC driver** (no files are imported by hand). Install the driver once from duckdb.org (Windows, same version as the Python `duckdb` package), then open `dashboard/ai_chip_race.pbix` and click **Refresh**. Each query uses
   ```
   Odbc.Query("Driver={DuckDB Driver};Database=<project>\data\gold\ai_chip_race.duckdb;access_mode=READ_ONLY", "SELECT * FROM <table>")
   ```
   If your project folder is in a different place, change the path in each query (**Transform data → Advanced Editor**). Close Power BI before rerunning the pipeline: DuckDB allows only one writer.

## 10. Design decisions

| # | Decision | Reason |
|---|---|---|
| 1 | **DuckDB + Parquet on one laptop, not Spark** | All data is under 100 MB. A cluster would add overhead without benefit (see the COST paper, McSherry et al. 2015). |
| 2 | **ELT with SQL files** | Transformations live in versioned SQL that can be read and reviewed; Python only orchestrates. |
| 3 | **Bronze kept raw and unchanged** | Any rule can be fixed and silver/gold rebuilt without downloading again. |
| 4 | **Quarantine instead of delete** | Rejected rows are kept with a reason, so every decision can be audited. |
| 5 | **Calendar quarters from the period midpoint** | NVIDIA's fiscal year ends in January, Intel's and AMD's in December; calendar quarters compare them fairly on one timeline. |
| 6 | **Galaxy star schema, not one wide table** | Power BI works best with dimensions filtering facts; one company slicer filters every chart. |
| 7 | **Long `fact_financials` (one row per metric)** | A new metric only needs one line in `metrics.csv`, no schema change. |
| 8 | **Adjusted close for returns** | Corrects for stock splits (NVIDIA 4:1 in 2021, 10:1 in 2024) and dividends; raw prices would show false crashes. |
| 9 | **yfinance for prices** | Free and simple; Stooq now requires an API key. |
| 10 | **AWS S3 as the landing zone, no local bronze** | The extract scripts write each API response straight into S3 (`put_object`); raw data exists once, unchanged, in the cloud, and everything downstream reads it from there. |
| 11 | **MongoDB for the SEC JSON** | Nested JSON fits a document store; the shape is kept as delivered and flattened later in silver (schema-on-read). |
| 12 | **One MongoDB document per company × metric** | A whole SEC file can be many MB and MongoDB documents are limited to 16 MB; this split also matches the query pattern ("Revenues for NVDA"). |
| 13 | **Idempotent load steps** | S3 overwrites objects with the same key and `load_mongo.py` empties the collection first, so rerunning the pipeline never creates duplicates. |
| 14 | **Keys in `.env`, never in code** | Credentials are read with `python-dotenv`; DuckDB gets the S3 key through a `SECRET`, so no key is hard-coded or committed. |
| 15 | **Power BI reads a database, not files** | `build_gold.py` also writes gold into a DuckDB warehouse; Power BI connects through ODBC in read-only Import mode, so a pipeline run plus **Refresh** updates every page. |

## 11. Limitations and next steps

- **yfinance is an unofficial API** and may change or rate-limit requests.
- **SEC tag names change over time**; new tags must be added to `metrics.csv`.
- Only **3 companies**; the design supports more by adding rows to `companies.csv`.
- **Calendar quarters** differ slightly from NVIDIA's official fiscal quarters.
- Power BI connects to a **local** DuckDB warehouse through ODBC; refresh is manual (automatic refresh would need the Power BI Service and a gateway).
- The cloud steps need **your own AWS and MongoDB Atlas accounts**; the free tiers are enough for this data size (a few MB).
- Silver and the gold warehouse are still **local**; a next step would be to write them back to S3 too.
- **Next steps:** write silver/gold to S3; add GitHub developer-activity data (GH Archive) for the CUDA vs ROCm ecosystems; schedule the pipeline (e.g. Airflow); add more companies (TSMC, Qualcomm, Broadcom).

## 12. Privacy and responsible use

All sources are public company data; no personal data is processed. The S3 bucket is private, the MongoDB cluster only accepts allow-listed IP addresses (a new network must be added to the Atlas IP access list), and all credentials stay in a local `.env` file that is never committed. Results are for education only and are **not investment advice**.

## 13. AI use

An AI assistant helped draft parts of the code and SQL, this README. I designed the pipeline, set up AWS S3, MongoDB Atlas and Power BI, ran and debugged everything, and reviewed all results.

## 14. License


[MIT](LICENSE)
