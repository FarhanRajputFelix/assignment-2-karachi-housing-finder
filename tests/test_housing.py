"""Automated pytest verification for the Karachi Housing Finder take-home exercise."""

import sys
from pathlib import Path
import pandas as pd

APP_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))

from housing_service import (
    add_price_per_sqft,
    find_similar_homes,
    query_all_listings,
    query_area_summary,
    query_empty_areas,
    run_housing_etl,
)

RAW_DIR = APP_DIR / "data" / "raw"


def test_etl_cleans_and_is_repeatable(tmp_path: Path) -> None:
    areas_df = pd.read_csv(RAW_DIR / "areas.csv")
    raw_listings_df = pd.read_csv(RAW_DIR / "listings_raw.csv")
    db_path = tmp_path / "karachi_housing.db"

    # Run twice to confirm repeatability (idempotency)
    clean1, report1 = run_housing_etl(areas_df, raw_listings_df, db_path)
    clean2, report2 = run_housing_etl(areas_df, raw_listings_df, db_path)

    assert len(clean1) == 20
    assert len(clean2) == 20
    assert report1["duplicates_removed"] == 1
    assert report1["negative_prices_dropped"] == 1
    assert report1["outlier_prices_dropped"] == 1
    assert report1["missing_year_built_kept"] == 4
    assert report1 == report2
    assert (tmp_path / "quality_report.json").exists()


def test_sql_joins_and_having(tmp_path: Path) -> None:
    areas_df = pd.read_csv(RAW_DIR / "areas.csv")
    raw_listings_df = pd.read_csv(RAW_DIR / "listings_raw.csv")
    db_path = tmp_path / "karachi_housing.db"
    run_housing_etl(areas_df, raw_listings_df, db_path)

    all_listings = query_all_listings(db_path)
    assert len(all_listings) == 20

    summary = query_area_summary(db_path, min_listings=4)
    assert len(summary) == 5

    empty_areas = query_empty_areas(db_path)
    assert empty_areas["area_name"].tolist() == ["Bahria Town"]


def test_similar_homes_matcher(tmp_path: Path) -> None:
    areas_df = pd.read_csv(RAW_DIR / "areas.csv")
    raw_listings_df = pd.read_csv(RAW_DIR / "listings_raw.csv")
    db_path = tmp_path / "karachi_housing.db"
    run_housing_etl(areas_df, raw_listings_df, db_path)

    all_listings = query_all_listings(db_path)
    matches = find_similar_homes(all_listings, target_bedrooms=3, target_sqft=1800, target_price_crore=3.8, top_n=3)

    assert len(matches) == 3
    # Closest homes to (3 bed, 1800 sqft, 3.8 Cr) should be H108 (3, 1750, 3.9) and H109 (3, 1800, 3.6)
    assert set(matches["listing_id"].head(2)) == {"H108", "H109"}
    assert matches["match_pct"].iloc[0] >= 95.0


# ---- extra tests ----------------------------------------------------------

def _clean_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "karachi_housing.db"
    run_housing_etl(pd.read_csv(RAW_DIR / "areas.csv"), pd.read_csv(RAW_DIR / "listings_raw.csv"), db_path)
    return db_path


def test_etl_standardises_areas_and_keeps_blank_years(tmp_path: Path) -> None:
    listings = query_all_listings(_clean_db(tmp_path))
    assert set(listings["area_name"]) == {"DHA Phase 6", "Clifton", "PECHS", "Gulshan-e-Iqbal", "North Nazimabad"}
    assert listings["year_built"].isna().sum() == 4
    assert listings["price_crore"].between(0, 20).all()


def test_etl_does_not_modify_raw_inputs(tmp_path: Path) -> None:
    raw = pd.read_csv(RAW_DIR / "listings_raw.csv")
    snapshot = raw.copy()
    run_housing_etl(pd.read_csv(RAW_DIR / "areas.csv"), raw, tmp_path / "karachi_housing.db")
    pd.testing.assert_frame_equal(raw, snapshot)


def test_area_summary_having_filters_small_areas(tmp_path: Path) -> None:
    db_path = _clean_db(tmp_path)
    assert len(query_area_summary(db_path, min_listings=1)) == 5
    assert len(query_area_summary(db_path, min_listings=5)) == 0


def test_matcher_exact_home_scores_100_and_top_n_respected(tmp_path: Path) -> None:
    listings = query_all_listings(_clean_db(tmp_path))
    home = listings.iloc[0]
    matches = find_similar_homes(
        listings, int(home["bedrooms"]), int(home["sqft"]), float(home["price_crore"]), top_n=4
    )
    assert len(matches) == 4
    assert matches["match_pct"].iloc[0] == 100.0
    assert matches["match_pct"].is_monotonic_decreasing


def test_price_per_sqft_stretch(tmp_path: Path) -> None:
    listings = add_price_per_sqft(query_all_listings(_clean_db(tmp_path)))
    h101 = listings[listings["listing_id"] == "H101"].iloc[0]
    assert h101["price_per_sqft"] == round(4.2 * 10_000_000 / 1850)
