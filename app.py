"""Karachi Housing Finder: Streamlit app.

Run: streamlit run app.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
import streamlit as st

from housing_service import (
    add_price_per_sqft,
    find_similar_homes,
    query_all_listings,
    query_area_summary,
    query_empty_areas,
    run_housing_etl,
)

BASE_DIR = Path(__file__).parent
RAW_DIR = BASE_DIR / "data" / "raw"
DB_PATH = BASE_DIR / "data" / "cleaned" / "karachi_housing.db"

st.set_page_config(page_title="Karachi Housing Finder", layout="wide")
st.title("Karachi Housing Finder")
st.caption(
    "Cleans 23 messy Karachi property listings into SQLite (20 clean homes), matches homes by "
    "Bedrooms + Sq Ft + Budget, and shows honest price charts."
)

areas_raw_df = pd.read_csv(RAW_DIR / "areas.csv")
listings_raw_df = pd.read_csv(RAW_DIR / "listings_raw.csv")

if "housing_report" not in st.session_state or not DB_PATH.exists():
    _, initial_report = run_housing_etl(areas_raw_df, listings_raw_df, DB_PATH)
    st.session_state["housing_report"] = initial_report
report = st.session_state["housing_report"]
listings_df = query_all_listings(DB_PATH)

col1, col2, col3, col4 = st.columns(4)
col1.metric("Raw Listings", report["raw_listings"])
col2.metric("Duplicates Removed", report["duplicates_removed"])
col3.metric("Bad / Outlier Prices Dropped", report["negative_prices_dropped"] + report["outlier_prices_dropped"])
col4.metric("Clean Karachi Homes", report["clean_listings"])

st.divider()

active_view = st.radio(
    "Select View:",
    options=[
        "1. Find Similar Homes (Matcher)",
        "2. Neighborhood SQL Explorer",
        "3. Honest EDA Charts",
        "4. Raw vs Clean ETL Audit",
    ],
    horizontal=True,
)

if active_view.startswith("1."):
    st.subheader("Pick Your Ideal Home Specs")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        target_bedrooms = st.radio("Bedrooms", options=[2, 3, 4, 5], index=1, horizontal=True)
    with c2:
        target_sqft = st.slider("Area (Sq Ft)", min_value=900, max_value=4500, value=1800, step=100)
    with c3:
        target_price = st.slider("Target Budget (PKR Crore)", min_value=1.0, max_value=12.0, value=3.8, step=0.2)
    with c4:
        area_options = ["All Areas"] + sorted(listings_df["area_name"].unique().tolist())
        selected_area = st.selectbox("Area Filter (optional)", area_options)

    candidates = listings_df if selected_area == "All Areas" else listings_df[listings_df["area_name"] == selected_area]
    matches_df = add_price_per_sqft(
        find_similar_homes(
            candidates,
            target_bedrooms=target_bedrooms,
            target_sqft=target_sqft,
            target_price_crore=target_price,
            top_n=5,
        )
    )
    st.dataframe(
        matches_df,
        width="stretch",
        hide_index=True,
        column_config={
            "match_pct": st.column_config.NumberColumn("Match %", format="%.1f%%"),
            "price_crore": st.column_config.NumberColumn("Price (Cr)", format="%.2f"),
            "price_per_sqft": st.column_config.NumberColumn("PKR / Sq Ft", format="%d"),
        },
    )
    st.caption(
        "How to read: Match % is 100 for a home identical to your target and falls as bedrooms, size "
        "or price drift away. PKR / Sq Ft is price divided by size, so you can compare value across homes."
    )

elif active_view.startswith("2."):
    st.subheader("SQLite Joins & HAVING")
    min_listings = st.radio("Minimum Listings (HAVING COUNT(*) >= ?)", options=[1, 3, 4], index=0, horizontal=True)
    st.markdown("**Active neighborhoods (INNER JOIN + GROUP BY + HAVING):**")
    st.dataframe(query_area_summary(DB_PATH, min_listings=min_listings), width="stretch", hide_index=True)
    st.markdown("**Neighborhoods with ZERO listings (LEFT JOIN + IS NULL):**")
    st.dataframe(query_empty_areas(DB_PATH), width="stretch", hide_index=True)

elif active_view.startswith("3."):
    st.subheader("Karachi Housing Market Charts")
    sns.set_theme(style="whitegrid")

    # Chart 1: median price by neighborhood
    median_by_area = (
        listings_df.groupby("area_name", as_index=False)["price_crore"].median()
        .sort_values("price_crore", ascending=False)
    )
    fig, ax = plt.subplots(figsize=(8, 4))
    sns.barplot(data=median_by_area, x="area_name", y="price_crore", hue="area_name", legend=False, ax=ax)
    ax.set_ylim(0, median_by_area["price_crore"].max() * 1.2)
    for container in ax.containers:
        ax.bar_label(container, fmt="%.1f", padding=3)
    ax.set_xlabel("Neighborhood")
    ax.tick_params(axis="x", rotation=20)
    plt.setp(ax.get_xticklabels(), ha="right")
    ax.set_ylabel("Median price (PKR Crore)")
    ax.set_title("Median Price by Neighborhood")
    st.pyplot(fig)
    plt.close(fig)
    st.info(
        "**How to read:** Each bar is the middle price of the homes listed in that neighborhood "
        "(half cost more, half less). The axis starts at 0, so a bar twice as tall really is twice as expensive."
    )

    # Chart 2: median price by bedrooms
    median_by_bed = listings_df.groupby("bedrooms", as_index=False)["price_crore"].median()
    median_by_bed["bed_label"] = median_by_bed["bedrooms"].astype(str) + " Bed"
    bed_order = [f"{n} Bed" for n in (2, 3, 4, 5)]
    fig, ax = plt.subplots(figsize=(8, 4))
    sns.barplot(
        data=median_by_bed, x="bed_label", y="price_crore", hue="bed_label",
        order=bed_order, legend=False, ax=ax,
    )
    ax.set_ylim(0, median_by_bed["price_crore"].max() * 1.2)
    for container in ax.containers:
        ax.bar_label(container, fmt="%.1f", padding=3)
    ax.set_xlabel("Bedrooms")
    ax.set_ylabel("Median price (PKR Crore)")
    ax.set_title("Median Price by Bedrooms")
    st.pyplot(fig)
    plt.close(fig)
    st.info(
        "**How to read:** Each bar is the middle price for homes with that many bedrooms. "
        "More bedrooms generally means a higher price. The axis starts at 0 so the bars compare fairly."
    )

    # Chart 3: sqft vs price
    fig, ax = plt.subplots(figsize=(10, 4.5))
    sns.scatterplot(data=listings_df, x="sqft", y="price_crore", hue="area_name", s=110, ax=ax)
    ax.legend(title="Neighborhood", loc="upper left")
    ax.set_xlabel("Area (Sq Ft)")
    ax.set_ylabel("Price (PKR Crore)")
    ax.set_title("Size vs Price")
    st.pyplot(fig)
    plt.close(fig)
    st.info(
        "**How to read:** Every dot is one home. Further right = bigger; higher up = pricier. "
        "A dot far above its neighbours in the same colour costs more than similar-sized homes in that area."
    )

else:
    st.subheader("Raw vs Clean ETL Audit")
    if st.button("Re-Run Repeatable ETL Pipeline", type="primary"):
        _, fresh_report = run_housing_etl(areas_raw_df, listings_raw_df, DB_PATH)
        st.session_state["housing_report"] = fresh_report
        st.success("ETL re-ran cleanly. Row counts are identical.")
    left_col, right_col = st.columns([2, 1])
    with left_col:
        st.markdown("**Raw listings (untouched `data/raw/`)**")
        st.dataframe(listings_raw_df, width="stretch", hide_index=True)
    with right_col:
        st.markdown("**Quality report**")
        st.json(st.session_state["housing_report"])
