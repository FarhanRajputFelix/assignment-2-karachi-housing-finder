"""Karachi Housing Finder: ETL pipeline, SQLite queries and the closest-home matcher."""

import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

# Standardises messy raw neighbourhood strings (after strip + lower).
AREA_MAP = {
    "dha phase 6": "DHA Phase 6",
    "dha-6": "DHA Phase 6",
    "clifton": "Clifton",
    "pechs": "PECHS",
    "gulshan-e-iqbal": "Gulshan-e-Iqbal",
    "gulshan": "Gulshan-e-Iqbal",
    "north nazimabad": "North Nazimabad",
    "bahria town": "Bahria Town",
}

MATCH_FEATURE_COLS = ["bedrooms", "sqft", "price_crore"]
CLEAN_COLUMNS = [
    "listing_id", "title", "area_id", "area_name",
    "bedrooms", "baths", "sqft", "price_crore", "year_built",
]
CRORE = 10_000_000


def _connect(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(str(db_path))


def run_housing_etl(
    areas_df: pd.DataFrame,
    raw_listings_df: pd.DataFrame,
    db_path: Path,
) -> tuple[pd.DataFrame, dict]:
    """Clean raw listings, load them into SQLite and write quality_report.json.

    Repeatable: inputs are never modified and tables are replaced on every run.
    """
    db_path = Path(db_path)
    clean = raw_listings_df.copy()
    report = {"raw_listings": len(raw_listings_df)}

    # 1. Duplicate listing_id rows (keep the first occurrence).
    before = len(clean)
    clean = clean.drop_duplicates(subset=["listing_id"], keep="first")
    report["duplicates_removed"] = before - len(clean)

    # 2. Standardise neighbourhood names and attach area_id.
    clean["area_name"] = clean["area_raw"].astype(str).str.strip().str.lower().map(AREA_MAP)
    area_lookup = dict(zip(areas_df["area_name"], areas_df["area_id"]))
    clean["area_id"] = clean["area_name"].map(area_lookup)
    report["unmapped_areas"] = int(clean["area_id"].isna().sum())
    clean = clean.dropna(subset=["area_id"])  # only drops rows whose area cannot be identified

    # 3. Impossible prices, then IQR outliers (computed on the plausible prices).
    before = len(clean)
    clean = clean[clean["price_crore"] > 0]
    report["negative_prices_dropped"] = before - len(clean)

    q1, q3 = clean["price_crore"].quantile([0.25, 0.75])
    upper_limit = q3 + 1.5 * (q3 - q1)
    before = len(clean)
    clean = clean[clean["price_crore"] <= upper_limit]
    report["outlier_prices_dropped"] = before - len(clean)
    report["price_upper_limit_crore"] = round(float(upper_limit), 2)

    # 4. year_built is optional: keep blank rows (no blind dropna).
    clean = clean[CLEAN_COLUMNS].reset_index(drop=True)
    clean["year_built"] = clean["year_built"].astype("Int64")  # keeps blanks as NULL, years as integers
    report["missing_year_built_kept"] = int(clean["year_built"].isna().sum())
    report["clean_listings"] = len(clean)

    # 5. Load into SQLite and write the quality report next to it.
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with _connect(db_path) as conn:
        areas_df.to_sql("areas", conn, if_exists="replace", index=False)
        clean.to_sql("listings", conn, if_exists="replace", index=False)
    (db_path.parent / "quality_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return clean, report


def query_all_listings(db_path: Path) -> pd.DataFrame:
    """INNER JOIN listings + areas so every home carries its neighbourhood name and zone."""
    sql = """
        SELECT l.listing_id, l.title, a.area_name, a.zone,
               l.bedrooms, l.baths, l.sqft, l.price_crore, l.year_built
        FROM listings AS l
        INNER JOIN areas AS a ON l.area_id = a.area_id
        ORDER BY l.listing_id ASC
    """
    with _connect(db_path) as conn:
        return pd.read_sql_query(sql, conn)


def query_area_summary(db_path: Path, min_listings: int = 1) -> pd.DataFrame:
    """Listings count, average price and average size per area, for areas with enough listings."""
    sql = """
        SELECT a.area_name, a.zone,
               COUNT(l.listing_id)         AS listing_count,
               ROUND(AVG(l.price_crore), 2) AS avg_price_crore,
               ROUND(AVG(l.sqft), 0)        AS avg_sqft
        FROM listings AS l
        INNER JOIN areas AS a ON l.area_id = a.area_id
        GROUP BY a.area_name, a.zone
        HAVING COUNT(l.listing_id) >= ?
        ORDER BY avg_price_crore DESC
    """
    with _connect(db_path) as conn:
        return pd.read_sql_query(sql, conn, params=(min_listings,))


def query_empty_areas(db_path: Path) -> pd.DataFrame:
    """Neighbourhoods with zero listings (LEFT JOIN, keep only the unmatched rows)."""
    sql = """
        SELECT a.area_id, a.area_name, a.zone
        FROM areas AS a
        LEFT JOIN listings AS l ON a.area_id = l.area_id
        WHERE l.listing_id IS NULL
        ORDER BY a.area_name
    """
    with _connect(db_path) as conn:
        return pd.read_sql_query(sql, conn)


def add_price_per_sqft(listings_df: pd.DataFrame) -> pd.DataFrame:
    """Stretch goal: add price_per_sqft in PKR (price_crore * 10,000,000 / sqft)."""
    result = listings_df.copy()
    result["price_per_sqft"] = (result["price_crore"] * CRORE / result["sqft"]).round(0).astype(int)
    return result


def find_similar_homes(
    listings_df: pd.DataFrame,
    target_bedrooms: int,
    target_sqft: int,
    target_price_crore: float,
    top_n: int = 5,
) -> pd.DataFrame:
    """Rank homes by closeness to the buyer's target on bedrooms, sqft and price.

    Each column is min-max scaled to 0..1 so Sq Ft (thousands) does not drown out Bedrooms
    (single digits); the target is scaled with the same min and span. Euclidean distance is
    used instead of cosine because cosine ignores size: a 2-bed/1.5 Cr flat and a
    4-bed/3 Cr house point the same way and would look identical.
    """
    ranked = listings_df.copy()
    if ranked.empty:
        ranked["match_pct"] = pd.Series(dtype=float)
        return ranked

    raw_matrix = ranked[MATCH_FEATURE_COLS].to_numpy(dtype=np.float64)
    col_min = raw_matrix.min(axis=0)
    span = raw_matrix.max(axis=0) - col_min
    safe_span = np.where(span == 0, 1.0, span)  # constant column: avoid divide by zero

    norm_matrix = (raw_matrix - col_min) / safe_span
    target_raw = np.array([float(target_bedrooms), float(target_sqft), float(target_price_crore)])
    target_norm = (target_raw - col_min) / safe_span

    distances = np.linalg.norm(norm_matrix - target_norm, axis=1)
    max_dist = float(np.sqrt(len(MATCH_FEATURE_COLS)))
    ranked["match_pct"] = np.round(np.clip(1.0 - distances / max_dist, 0.0, 1.0) * 100, 1)
    return ranked.sort_values("match_pct", ascending=False, kind="stable").head(top_n).reset_index(drop=True)
