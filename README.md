# Karachi Housing Finder

PSEB AI Bootcamp, Assignment 2 (Week 2, Day 2). Pandas + NumPy + SQLite + Streamlit.

**Live app:** https://karachi-housing-finder.streamlit.app/

Cleans messy Karachi property listings into SQLite, finds the homes closest to a buyer's
Bedrooms / Sq Ft / Budget, and shows honest price charts.

## Files

```
housing_service.py   ETL pipeline, SQL queries, closest-home matcher
app.py               Streamlit app (matcher, SQL explorer, 3 charts, ETL audit)
.streamlit/          theme config
tests/               pytest suite
data/raw/            untouched input CSVs
data/cleaned/        generated: karachi_housing.db (git-ignored) and quality_report.json
```

## Install

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
pytest -v
streamlit run app.py
```

## What it does

**ETL (`run_housing_etl`)**: removes the duplicate `H101`, maps `area_raw` with
`.str.strip().str.lower().map(AREA_MAP)` and attaches `area_id`, drops the `-2.5` price, then drops
prices above `Q3 + 1.5 * IQR` (the `999.0` typo). The 4 blank `year_built` rows are kept (no blind
`dropna()`). Writes `areas` and `listings` with `if_exists="replace"` plus `quality_report.json`,
so it can be run repeatedly with the same result. 23 raw rows become 20 clean homes.

**SQL**: `query_all_listings` (INNER JOIN), `query_area_summary` (GROUP BY + parameterised
`HAVING COUNT(...) >= ?`), `query_empty_areas` (LEFT JOIN ... `IS NULL`, returns Bahria Town).

**Matcher (`find_similar_homes`)**: min-max scales bedrooms, sqft and price to 0..1 and scales the
target with the same min and span, then ranks by Euclidean distance converted to a 0-100% match.
Euclidean is used rather than cosine because cosine ignores size: a 2-bed 1.5 Cr flat and a 4-bed
3 Cr house point the same way and would look identical.

**Charts**: median price by neighborhood and by bedrooms (y-axis starts at 0, value labels on bars),
and sqft vs price scatter coloured by neighborhood (legend "Neighborhood"), each with a "How to read" caption.

**Stretch**: a `price_per_sqft` column (`price_crore * 10_000_000 / sqft`) in the matcher table.

## Deploy on Streamlit Cloud

Deployed at https://karachi-housing-finder.streamlit.app/. To redeploy, create an app from this repo, branch `main`, main file `app.py`. No secrets are needed; the database
is rebuilt from `data/raw/` on first load.
