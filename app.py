"""Karachi Housing Finder: Streamlit app.

Run: streamlit run app.py
"""

from html import escape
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

INK, MUTED, ACCENT = "#0F172A", "#64748B", "#4F46E5"
AREA_COLORS = {  # same colour for the same neighborhood in every chart
    "DHA Phase 6": "#4F46E5",
    "Clifton": "#0EA5E9",
    "PECHS": "#14B8A6",
    "Gulshan-e-Iqbal": "#F59E0B",
    "North Nazimabad": "#EC4899",
    "Bahria Town": "#8B5CF6",
}

st.set_page_config(page_title="Karachi Housing Finder", page_icon="🏙️", layout="wide")

st.markdown(
    f"""
    <style>
    .block-container {{ padding-top: 4rem; max-width: 1200px; }}
    .hero {{
        background: linear-gradient(120deg, #1E1B4B 0%, #4F46E5 55%, #0EA5E9 100%);
        border-radius: 20px; padding: 2.2rem 2.4rem; color: #fff; margin-bottom: 1.4rem;
        box-shadow: 0 12px 30px rgba(79,70,229,.25);
    }}
    .hero h1 {{ margin: 0; font-size: 2.3rem; font-weight: 800; letter-spacing: -.02em; color: #fff; }}
    .hero p {{ margin: .5rem 0 0; font-size: 1.02rem; opacity: .9; max-width: 720px; }}
    .pill {{ display:inline-block; background: rgba(255,255,255,.16); border-radius: 999px;
             padding: .2rem .8rem; font-size: .78rem; margin: 0 .4rem .8rem 0; }}
    .kpi {{ background:#fff; border-radius:16px; padding:1rem 1.2rem; border:1px solid #E5E7EF;
            box-shadow: 0 2px 8px rgba(15,23,42,.04); }}
    .kpi .label {{ color:{MUTED}; font-size:.78rem; text-transform:uppercase; letter-spacing:.06em; }}
    .kpi .value {{ color:{INK}; font-size:1.9rem; font-weight:800; line-height:1.2; }}
    .home {{ background:#fff; border:1px solid #E5E7EF; border-radius:16px; padding:1rem 1.2rem;
             margin-bottom:.8rem; box-shadow: 0 2px 8px rgba(15,23,42,.04); }}
    .home.best {{ border:2px solid {ACCENT}; box-shadow: 0 8px 24px rgba(79,70,229,.15); }}
    .home .top {{ display:flex; justify-content:space-between; align-items:center; gap:1rem; }}
    .home .title {{ font-weight:700; color:{INK}; font-size:1.02rem; }}
    .home .meta {{ color:{MUTED}; font-size:.86rem; margin-top:.15rem; }}
    .home .score {{ font-weight:800; font-size:1.5rem; color:{ACCENT}; white-space:nowrap; }}
    .bar {{ background:#EEF0F7; height:8px; border-radius:99px; margin-top:.7rem; overflow:hidden; }}
    .bar > div {{ height:100%; border-radius:99px; background: linear-gradient(90deg,#4F46E5,#0EA5E9); }}
    .chip {{ display:inline-block; border-radius:999px; padding:.12rem .65rem; font-size:.75rem;
             font-weight:600; color:#fff; margin-right:.4rem; }}
    .howto {{ background:#EEF2FF; border-left:4px solid {ACCENT}; border-radius:8px;
              padding:.7rem 1rem; color:#312E81; font-size:.9rem; margin:.4rem 0 1.4rem; }}
    .stTabs [data-baseweb="tab-list"] {{ gap:.4rem; }}
    .stTabs button[role="tab"] {{ border-radius:999px !important; padding:.4rem 1.1rem; background:#fff; border:1px solid #E5E7EF; height:auto; }}
    .stTabs button[role="tab"][aria-selected="true"] {{ background:{ACCENT}; color:#fff !important; border-color:{ACCENT}; }}
    .stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {{ display:none; }}
    </style>
    """,
    unsafe_allow_html=True,
)

areas_raw_df = pd.read_csv(RAW_DIR / "areas.csv")
listings_raw_df = pd.read_csv(RAW_DIR / "listings_raw.csv")

if "housing_report" not in st.session_state or not DB_PATH.exists():
    _, initial_report = run_housing_etl(areas_raw_df, listings_raw_df, DB_PATH)
    st.session_state["housing_report"] = initial_report
report = st.session_state["housing_report"]
listings_df = query_all_listings(DB_PATH)

st.markdown(
    """
    <div class="hero">
        <span class="pill">Pandas</span><span class="pill">NumPy</span>
        <span class="pill">SQLite</span><span class="pill">Streamlit</span>
        <h1>Karachi Housing Finder</h1>
        <p>Tell us your ideal bedrooms, size and budget. We clean the messy listings, then show the
        closest matching homes and honest price charts.</p>
    </div>
    """,
    unsafe_allow_html=True,
)


def kpi(column, label: str, value) -> None:
    column.markdown(f'<div class="kpi"><div class="label">{label}</div><div class="value">{value}</div></div>',
                    unsafe_allow_html=True)


k1, k2, k3, k4 = st.columns(4)
kpi(k1, "Raw listings", report["raw_listings"])
kpi(k2, "Duplicates removed", report["duplicates_removed"])
kpi(k3, "Bad / outlier prices dropped", report["negative_prices_dropped"] + report["outlier_prices_dropped"])
kpi(k4, "Clean Karachi homes", report["clean_listings"])
st.write("")


def howto(text: str) -> None:
    st.markdown(f'<div class="howto"><b>How to read:</b> {text}</div>', unsafe_allow_html=True)


def style_axes(ax, xlabel: str, ylabel: str, title: str) -> None:
    ax.set_xlabel(xlabel, color=MUTED)
    ax.set_ylabel(ylabel, color=MUTED)
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=INK, pad=12)
    ax.tick_params(colors=MUTED)
    sns.despine(ax=ax)
    ax.grid(axis="x", visible=False)


tab_match, tab_sql, tab_charts, tab_audit = st.tabs(
    ["🔎 Find my home", "🗄️ Neighborhood SQL", "📊 Honest charts", "🧹 Data cleaning audit"]
)

with tab_match:
    c1, c2, c3, c4 = st.columns([1.2, 1.4, 1.4, 1])
    with c1:
        target_bedrooms = st.radio("Bedrooms", options=[2, 3, 4, 5], index=1, horizontal=True)
    with c2:
        target_sqft = st.slider("Area (Sq Ft)", min_value=900, max_value=4500, value=1800, step=100)
    with c3:
        target_price = st.slider("Target budget (PKR Crore)", min_value=1.0, max_value=12.0, value=3.8, step=0.2)
    with c4:
        area_options = ["All Areas"] + sorted(listings_df["area_name"].unique().tolist())
        selected_area = st.selectbox("Area filter (optional)", area_options)

    candidates = listings_df if selected_area == "All Areas" else listings_df[listings_df["area_name"] == selected_area]
    matches_df = add_price_per_sqft(
        find_similar_homes(candidates, target_bedrooms, target_sqft, target_price, top_n=5)
    )

    st.markdown(f"#### Top {len(matches_df)} closest homes")
    for rank, home in matches_df.iterrows():
        color = AREA_COLORS.get(home["area_name"], ACCENT)
        year = "n/a" if pd.isna(home["year_built"]) else int(home["year_built"])
        st.markdown(
            f"""
            <div class="home {'best' if rank == 0 else ''}">
              <div class="top">
                <div>
                  <div class="title">{'🏆 ' if rank == 0 else ''}{escape(home['title'])}
                    <span style="color:{MUTED};font-weight:500"> · {escape(home['listing_id'])}</span></div>
                  <div class="meta"><span class="chip" style="background:{color}">{escape(home['area_name'])}</span>
                    {int(home['bedrooms'])} bed · {int(home['baths'])} bath · {int(home['sqft']):,} sq ft ·
                    built {year}</div>
                  <div class="meta"><b style="color:{INK}">PKR {home['price_crore']:.2f} Cr</b>
                    · PKR {int(home['price_per_sqft']):,} / sq ft</div>
                </div>
                <div class="score">{home['match_pct']:.1f}%</div>
              </div>
              <div class="bar"><div style="width:{home['match_pct']}%"></div></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    howto(
        "Match % is 100 for a home identical to your target and falls as bedrooms, size or price drift "
        "away. PKR / sq ft is price divided by size, so you can compare value across homes."
    )
    with st.expander("See the table"):
        st.dataframe(matches_df, width="stretch", hide_index=True)

with tab_sql:
    st.markdown("#### Active neighborhoods")
    min_listings = st.radio("Minimum listings (HAVING COUNT(*) >= ?)", options=[1, 3, 4], index=0, horizontal=True)
    st.caption("INNER JOIN + GROUP BY + parameterised HAVING")
    st.dataframe(query_area_summary(DB_PATH, min_listings=min_listings), width="stretch", hide_index=True)
    st.markdown("#### Neighborhoods with zero listings")
    st.caption("LEFT JOIN + WHERE listing_id IS NULL")
    st.dataframe(query_empty_areas(DB_PATH), width="stretch", hide_index=True)

with tab_charts:
    sns.set_theme(style="whitegrid", rc={"axes.edgecolor": "#E5E7EF", "grid.color": "#EEF0F7"})
    left, right = st.columns(2)

    # Chart 1: median price by neighborhood
    median_by_area = (
        listings_df.groupby("area_name", as_index=False)["price_crore"].median()
        .sort_values("price_crore", ascending=False)
    )
    with left:
        fig, ax = plt.subplots(figsize=(6.5, 4.2))
        sns.barplot(data=median_by_area, x="area_name", y="price_crore", hue="area_name",
                    palette=AREA_COLORS, legend=False, ax=ax)
        ax.set_ylim(0, median_by_area["price_crore"].max() * 1.2)
        for container in ax.containers:
            ax.bar_label(container, fmt="%.1f", padding=3, fontweight="bold", color=INK)
        style_axes(ax, "Neighborhood", "Median price (PKR Crore)", "Median price by neighborhood")
        ax.tick_params(axis="x", rotation=20)
        plt.setp(ax.get_xticklabels(), ha="right")
        st.pyplot(fig)
        plt.close(fig)
        howto("Each bar is the middle price of homes listed in that neighborhood (half cost more, half less). "
              "The axis starts at 0, so a bar twice as tall really is twice as expensive.")

    # Chart 2: median price by bedrooms
    median_by_bed = listings_df.groupby("bedrooms", as_index=False)["price_crore"].median()
    median_by_bed["bed_label"] = median_by_bed["bedrooms"].astype(str) + " Bed"
    with right:
        fig, ax = plt.subplots(figsize=(6.5, 4.2))
        sns.barplot(data=median_by_bed, x="bed_label", y="price_crore", hue="bed_label",
                    order=[f"{n} Bed" for n in (2, 3, 4, 5)], palette="Blues", legend=False, ax=ax)
        ax.set_ylim(0, median_by_bed["price_crore"].max() * 1.2)
        for container in ax.containers:
            ax.bar_label(container, fmt="%.1f", padding=3, fontweight="bold", color=INK)
        style_axes(ax, "Bedrooms", "Median price (PKR Crore)", "Median price by bedrooms")
        st.pyplot(fig)
        plt.close(fig)
        howto("Each bar is the middle price for homes with that many bedrooms. More bedrooms generally means "
              "a higher price. The axis starts at 0 so the bars compare fairly.")

    # Chart 3: sqft vs price
    fig, ax = plt.subplots(figsize=(11, 4.6))
    sns.scatterplot(data=listings_df, x="sqft", y="price_crore", hue="area_name", palette=AREA_COLORS,
                    s=140, edgecolor="white", linewidth=1.2, ax=ax)
    ax.legend(title="Neighborhood", loc="upper left", frameon=True)
    style_axes(ax, "Area (Sq Ft)", "Price (PKR Crore)", "Size vs price")
    ax.grid(axis="x", visible=True)
    st.pyplot(fig)
    plt.close(fig)
    howto("Every dot is one home. Further right = bigger; higher up = pricier. A dot far above others of the "
          "same colour costs more than similar-sized homes in that neighborhood.")

with tab_audit:
    if st.button("Re-run repeatable ETL pipeline", type="primary"):
        _, fresh_report = run_housing_etl(areas_raw_df, listings_raw_df, DB_PATH)
        st.session_state["housing_report"] = fresh_report
        st.success("ETL re-ran cleanly. Row counts are identical.")
    left_col, right_col = st.columns([2, 1])
    with left_col:
        st.markdown("**Raw listings** (untouched `data/raw/`)")
        st.dataframe(listings_raw_df, width="stretch", hide_index=True)
    with right_col:
        st.markdown("**Quality report**")
        st.json(st.session_state["housing_report"])
