#!/usr/bin/env python3
"""
DSC327 Data Visualization Techniques — Group G16 Public Safety (Chicago Crimes)
Streamlit dashboard: allocating limited patrols across districts and hours
without relying on a single misleading hotspot map. Fall 2026.

Team: Athar Ali Khan (CIIT/SP24-BDS-008/ISB) and
      Touheed Bhatti (CIIT/SP24-BDS-051/ISB)

Run from the project root:
    streamlit run dashboard/app.py

Data (see docs/dashboard_user_guide.md):
    data/chicago_crimes_2025_cleaned.csv   1-in-3 sample, sample_weight = 3
    data/community_area_population.csv     ACS 2023 population + rates
    data/community_areas.geojson           community-area polygons (optional)
Set DSC327_DATA_DIR to point at another folder with the same files
(used only for smoke-testing; normal runs need no configuration).

Views: Executive Overview | Analytical Exploration | Detail / Geographic |
       Patrol Allocation (visual analytics) | About & Methods.
Sidebar filters apply across all views; choosing a district in the
exploration drill-down carries into the detail view (linked filtering).
All statistics are computed live from the data — nothing is hard-coded.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# --------------------------------------------------------------------------- #
# Paths and shared analytics logic (single source of truth: patrol_priority)
# --------------------------------------------------------------------------- #
APP_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(APP_DIR)


def _load_patrol_module():
    path = os.path.join(PROJECT_ROOT, "scripts", "patrol_priority.py")
    spec = importlib.util.spec_from_file_location("patrol_priority", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("patrol_priority", module)
    spec.loader.exec_module(module)
    return module


pp = _load_patrol_module()

# Colour-blind-safe palettes: Okabe-Ito (categorical), cividis/viridis (sequential)
OKABE_ITO = ["#0072B2", "#E69F00", "#009E73", "#CC79A7",
             "#56B4E9", "#D55E00", "#F0E442", "#000000"]
SEQUENTIAL = "cividis"
HEATMAP_SCALE = "viridis"
WEEKDAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday",
                 "Friday", "Saturday", "Sunday"]

st.set_page_config(
    page_title="G16 Chicago Crimes — Patrol Allocation Dashboard",
    page_icon="🗺️",
    layout="wide",
)


def find_data_dir() -> str | None:
    """Resolve the data folder relative to this file, then the working dir."""
    candidates = []
    env_dir = os.environ.get("DSC327_DATA_DIR")
    if env_dir:
        candidates.append(env_dir)
    candidates += [
        os.path.join(PROJECT_ROOT, "data"),
        os.path.join(os.getcwd(), "data"),
        os.path.join(os.getcwd(), "..", "data"),
        os.path.join(APP_DIR, "data"),
    ]
    for cand in candidates:
        if os.path.exists(os.path.join(cand, "chicago_crimes_2025_cleaned.csv")):
            return os.path.normpath(cand)
    return None


@st.cache_data(show_spinner="Loading Chicago Crimes 2025 sample…")
def load_data(data_dir: str) -> pd.DataFrame:
    df = pp.load_cleaned(data_dir)
    if "date" in df.columns:
        df["date_only"] = df["date"].dt.date
        df["month_start"] = df["date"].dt.to_period("M").dt.to_timestamp()
        df["weekday_name"] = df["date"].dt.day_name()
    return df


@st.cache_data(show_spinner=False)
def load_population_table(data_dir: str) -> pd.DataFrame | None:
    path = os.path.join(data_dir, "community_area_population.csv")
    if not os.path.exists(path):
        return None
    return pd.read_csv(path)


@st.cache_data(show_spinner=False)
def load_geojson(data_dir: str) -> dict | None:
    path = os.path.join(data_dir, "community_areas.geojson")
    if not os.path.exists(path):
        return None
    with open(path) as fh:
        geo = json.load(fh)
    # Normalise the join key to str(int) so '01', '1' and 1 all match.
    for feat in geo.get("features", []):
        props = feat.setdefault("properties", {})
        raw = props.get("area_numbe", props.get("community_area"))
        try:
            props["area_key"] = str(int(float(raw)))
        except (TypeError, ValueError):
            props["area_key"] = str(raw)
    return geo


@st.cache_data(show_spinner=False)
def cached_community_features(df: pd.DataFrame,
                              population_table: pd.DataFrame | None) -> pd.DataFrame:
    return pp.community_area_features(df, population_table)


@st.cache_data(show_spinner=False)
def cached_priority(df: pd.DataFrame, w_vol: float, w_viol: float,
                    w_arr: float, min_n: int) -> pd.DataFrame:
    return pp.patrol_priority_table(
        df,
        weights={"volume": w_vol, "violent": w_viol, "low_arrest": w_arr},
        min_sample_n=min_n,
    )


@st.cache_data(show_spinner=False)
def cached_clusters(features: pd.DataFrame, k: int):
    return pp.cluster_community_areas(features, k=k)


@st.cache_data(show_spinner=False)
def cached_elbow(features: pd.DataFrame) -> pd.DataFrame:
    return pp.elbow_curve(features)


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def takeaway(text: str) -> None:
    """Alt-text-like caption: what a reader should take from the chart."""
    st.caption(f"**Takeaway:** {text}")


def style_fig(fig: go.Figure, height: int = 420) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=40, r=20, t=50, b=40),
        legend_title_text="",
    )
    return fig


def weighted_share(df: pd.DataFrame, mask: pd.Series) -> float:
    total = df["sample_weight"].sum()
    return float(df.loc[mask, "sample_weight"].sum() / total) if total > 0 else np.nan


def fmt_pct(x: float, digits: int = 1) -> str:
    return "—" if x is None or not np.isfinite(x) else f"{x:.{digits}%}"


def map_chart(kind: str, **kwargs):
    """px choropleth/scatter map across plotly versions (mapbox -> map rename)."""
    fn = getattr(px, f"{kind}_map", None) or getattr(px, f"{kind}_mapbox")
    kwargs.setdefault("map_style", "carto-positron")
    try:
        return fn(**kwargs)
    except TypeError:
        kwargs["mapbox_style"] = kwargs.pop("map_style")
        return getattr(px, f"{kind}_mapbox")(**kwargs)


# --------------------------------------------------------------------------- #
# Load + sidebar filters (apply across every view)
# --------------------------------------------------------------------------- #
DATA_DIR = find_data_dir()
st.title("Chicago Crimes 2025 — Where should limited patrols go?")
st.caption(
    "DSC327 Data Visualization Techniques · Group G16 Public Safety · Fall 2026 · "
    "Athar Ali Khan (CIIT/SP24-BDS-008/ISB) & Touheed Bhatti (CIIT/SP24-BDS-051/ISB). "
    "Counts are weighted estimates from a systematic 1-in-3 sample "
    "(sample_weight = 3); rates use ACS 2023 resident population."
)

if DATA_DIR is None:
    st.error(
        "Cleaned data not found. Expected `data/chicago_crimes_2025_cleaned.csv` "
        "relative to the project root. Run the data-preparation scripts first, "
        "then start the dashboard from the project root with "
        "`streamlit run dashboard/app.py`."
    )
    st.stop()

DF = load_data(DATA_DIR)
POP_TABLE = load_population_table(DATA_DIR)
GEOJSON = load_geojson(DATA_DIR)

with st.sidebar:
    st.header("Filters (apply to all views)")
    min_date, max_date = DF["date"].min().date(), DF["date"].max().date()
    date_range = st.date_input(
        "Date range", value=(min_date, max_date),
        min_value=min_date, max_value=max_date,
        help="Incident date within calendar year 2025.",
    )
    categories = sorted(DF["crime_category"].dropna().unique())
    selected_categories = st.multiselect(
        "Crime category", categories, default=categories,
        key="category_filter",
    )
    districts = sorted(DF["district"].dropna().unique())
    selected_districts = st.multiselect(
        "Police district", districts, default=districts,
        key="district_filter",
        help="Picking a district in the exploration drill-down can set this "
             "filter, and the detail view follows the same selection.",
    )
    hour_range = st.slider(
        "Hour of day (24h)", 0, 23, (0, 23),
        help="Incident hour, local time as recorded in the source data.",
    )
    arrest_only = st.toggle("Arrest made only", value=False)
    domestic_only = st.toggle("Domestic incidents only", value=False)
    st.divider()
    page = st.radio(
        "View",
        ["Executive Overview", "Analytical Exploration", "Detail / Geographic",
         "Patrol Allocation", "About & Methods"],
    )
    st.caption(
        f"Sample: {len(DF):,} incidents · weighted estimate "
        f"{DF['sample_weight'].sum():,.0f}. Recorded crime reflects reporting "
        "and enforcement as well as incidence — see About & Methods."
    )

if isinstance(date_range, (list, tuple)) and len(date_range) == 2:
    start_date, end_date = date_range
else:  # user is mid-selection
    start_date, end_date = min_date, max_date

mask = (
    DF["date_only"].between(start_date, end_date)
    & DF["crime_category"].isin(selected_categories or categories)
    & DF["district"].isin(selected_districts or districts)
    & DF["hour"].between(hour_range[0], hour_range[1])
)
if arrest_only:
    mask &= DF["arrest"]
if domestic_only:
    mask &= DF["domestic"]
FDF = DF.loc[mask].copy()

if FDF.empty:
    st.warning("No incidents match the current filters. Widen the date, "
               "category, district or hour selection in the sidebar.")
    st.stop()

st.caption(
    f"Showing **{len(FDF):,}** sampled incidents "
    f"(weighted estimate **{FDF['sample_weight'].sum():,.0f}**) after filters."
)


# --------------------------------------------------------------------------- #
# View 1 — Executive Overview
# --------------------------------------------------------------------------- #
def view_overview() -> None:
    st.header("Executive Overview")
    st.write(
        "For a police commander and a community leader deciding together: how "
        "much recorded crime there is, when it peaks, where volume concentrates "
        "— and why the busiest place on a count map is not always the place "
        "with the highest burden per resident."
    )

    city_arrest = weighted_share(DF, DF["arrest"])
    city_domestic = weighted_share(DF, DF["domestic"])
    arrest_rate = weighted_share(FDF, FDF["arrest"])
    domestic_share = weighted_share(FDF, FDF["domestic"])

    by_hour = FDF.groupby("hour")["sample_weight"].sum()
    peak_hour = int(by_hour.idxmax())
    peak_share = float(by_hour.max() / by_hour.sum())

    by_district = FDF.groupby("district")["sample_weight"].sum().sort_values(ascending=False)
    top_district, top_district_share = by_district.index[0], float(
        by_district.iloc[0] / by_district.sum())

    # Citywide resident denominator (all community areas, unfiltered).
    features_full = cached_community_features(DF, POP_TABLE)
    total_population = features_full["population"].sum(skipna=True)
    rate_per_10k = (FDF["sample_weight"].sum() / total_population * 10_000
                    if total_population > 0 else np.nan)

    cols = st.columns(3)
    cols[0].metric(
        "Weighted incidents (filtered)",
        f"{FDF['sample_weight'].sum():,.0f}",
        help="Estimate for the full year from the 1-in-3 sample.",
    )
    cols[0].caption(f"From {len(FDF):,} sampled incidents (weight ×3). "
                    "Sampling error is small at city scale, larger for "
                    "small subgroups.")
    cols[1].metric(
        "Arrest rate", fmt_pct(arrest_rate),
        delta=f"{(arrest_rate - city_arrest) * 100:+.1f} pts vs citywide",
    )
    cols[1].caption(f"Citywide (unfiltered) arrest rate is {fmt_pct(city_arrest)}. "
                    "Arrest reflects enforcement and evidence, not just harm.")
    cols[2].metric(
        "Domestic share", fmt_pct(domestic_share),
        delta=f"{(domestic_share - city_domestic) * 100:+.1f} pts vs citywide",
    )
    cols[2].caption(f"Citywide domestic share is {fmt_pct(city_domestic)}. "
                    "Domestic incidents are widely under-reported.")

    cols = st.columns(3)
    cols[0].metric("Peak hour", f"{peak_hour:02d}:00",
                   delta=f"{fmt_pct(peak_share)} of filtered incidents")
    cols[0].caption("Single busiest recorded hour in the current selection; "
                    "see the hour × weekday heatmap before staffing to it.")
    cols[1].metric("Top district share", fmt_pct(top_district_share),
                   delta=f"District {top_district}")
    cols[1].caption("Share of filtered weighted incidents in the busiest "
                    "district. Districts differ in population and land use.")
    cols[2].metric("Rate per 10,000 residents",
                   f"{rate_per_10k:,.0f}" if np.isfinite(rate_per_10k) else "—")
    cols[2].caption("Filtered weighted incidents over the full city resident "
                    "population (ACS 2023). For a filtered subset this is a "
                    "burden indicator, not an individual risk estimate.")

    # Monthly trend with 3-month rolling average (seasonality)
    st.subheader("Monthly trend and seasonality")
    monthly = (FDF.groupby("month_start")["sample_weight"].sum()
               .rename("weighted_incidents").reset_index())
    monthly["rolling_3m"] = monthly["weighted_incidents"].rolling(
        3, center=True, min_periods=1).mean()
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=monthly["month_start"], y=monthly["weighted_incidents"],
        mode="lines+markers", name="Weighted incidents",
        line=dict(color=OKABE_ITO[0], width=2.5)))
    fig.add_trace(go.Scatter(
        x=monthly["month_start"], y=monthly["rolling_3m"],
        mode="lines", name="3-month rolling average",
        line=dict(color=OKABE_ITO[1], width=2.5, dash="dash")))
    fig.update_layout(title="Weighted incidents by month (2025)",
                      xaxis_title="Month", yaxis_title="Weighted incidents",
                      yaxis=dict(rangemode="tozero"))
    st.plotly_chart(style_fig(fig), width="stretch")
    if len(monthly) >= 3:
        peak_month = monthly.loc[monthly["weighted_incidents"].idxmax()]
        trough_month = monthly.loc[monthly["weighted_incidents"].idxmin()]
        takeaway(
            f"recorded volume peaks in {peak_month['month_start']:%B} "
            f"({peak_month['weighted_incidents']:,.0f} weighted) and is lowest in "
            f"{trough_month['month_start']:%B} ({trough_month['weighted_incidents']:,.0f}). "
            "The dashed rolling average separates that seasonal swing from "
            "month-to-month noise; patrol plans should flex by season, not "
            "assume a flat year.")
    else:
        takeaway("the current date filter covers too few months to read "
                 "seasonality — widen it to see the annual pattern.")

    left, right = st.columns(2)
    with left:
        st.subheader("Busiest districts (volume)")
        top10 = by_district.head(10).rename("weighted_incidents").reset_index()
        top10["share"] = top10["weighted_incidents"] / by_district.sum()
        fig = px.bar(
            top10.sort_values("weighted_incidents"),
            x="weighted_incidents", y="district", orientation="h",
            color="weighted_incidents", color_continuous_scale=SEQUENTIAL,
            labels={"weighted_incidents": "Weighted incidents",
                    "district": "Police district"},
            hover_data={"share": ":.1%"},
            title="Top 10 districts by weighted incidents",
        )
        fig.update_layout(coloraxis_showscale=False,
                          xaxis=dict(rangemode="tozero"))
        st.plotly_chart(style_fig(fig), width="stretch")
        takeaway(
            f"District {top_district} alone accounts for "
            f"{fmt_pct(top_district_share)} of the filtered volume. Volume "
            "justifies presence, but districts serve different populations — "
            "compare with the per-resident view before ranking need.")

    with right:
        st.subheader("Count rank vs rate rank (community areas)")
        features = cached_community_features(FDF, POP_TABLE).dropna(
            subset=["rank_by_rate"])
        movers = (features.reindex(
            features["rank_difference"].abs().sort_values(ascending=False).index)
            .head(12).sort_values("rank_by_count"))
        fig = go.Figure()
        for _, r in movers.iterrows():
            fig.add_trace(go.Scatter(
                x=[r["rank_by_count"], r["rank_by_rate"]],
                y=[r["community_area_name"]] * 2, mode="lines",
                line=dict(color="#999999", width=2), showlegend=False,
                hoverinfo="skip"))
        fig.add_trace(go.Scatter(
            x=movers["rank_by_count"], y=movers["community_area_name"],
            mode="markers", name="Rank by count",
            marker=dict(color=OKABE_ITO[0], size=11, symbol="circle"),
            customdata=movers[["weighted_incidents"]],
            hovertemplate="%{y}<br>Count rank %{x:.0f}<br>"
                          "Weighted incidents %{customdata[0]:,.0f}<extra></extra>"))
        fig.add_trace(go.Scatter(
            x=movers["rank_by_rate"], y=movers["community_area_name"],
            mode="markers", name="Rank by rate per 10k",
            marker=dict(color=OKABE_ITO[5], size=11, symbol="diamond"),
            customdata=movers[["rate_per_10k"]],
            hovertemplate="%{y}<br>Rate rank %{x:.0f}<br>"
                          "Rate %{customdata[0]:,.0f} per 10k<extra></extra>"))
        fig.update_layout(
            title="Areas whose rank changes most: count vs rate (1 = highest)",
            xaxis_title="Rank (1 = highest)", yaxis_title="Community area",
            xaxis=dict(autorange="reversed"))
        st.plotly_chart(style_fig(fig), width="stretch")
        if len(movers):
            biggest = movers.loc[movers["rank_difference"].abs().idxmax()]
            takeaway(
                f"{biggest['community_area_name']} ranks "
                f"#{int(biggest['rank_by_count'])} by count but "
                f"#{int(biggest['rank_by_rate'])} per 10,000 residents — the "
                "clearest example of why a single hotspot count map "
                "misallocates patrols. Small-population and daytime-"
                "population areas (e.g. the Loop) need the caveat in About.")


# --------------------------------------------------------------------------- #
# View 2 — Analytical Exploration
# --------------------------------------------------------------------------- #
def view_exploration() -> None:
    st.header("Analytical Exploration")
    st.write("When and where recorded crime concentrates, and what it is made "
             "of. Use the drill-down to focus one district; the detail view "
             "follows your choice.")

    st.subheader("Hour × weekday pattern")
    heat = (FDF.groupby(["weekday_name", "hour"])["sample_weight"].sum()
            .unstack(fill_value=0).reindex(WEEKDAY_ORDER).fillna(0))
    fig = px.imshow(
        heat, color_continuous_scale=HEATMAP_SCALE, aspect="auto",
        labels=dict(x="Hour of day", y="Weekday", color="Weighted incidents"),
        title="Weighted incidents by weekday and hour",
    )
    st.plotly_chart(style_fig(fig, 380), width="stretch")
    peak_cell = heat.stack().idxmax()
    takeaway(
        f"the single busiest cell is {peak_cell[0]} at {int(peak_cell[1]):02d}:00. "
        "Staffing to one peak cell wastes cover elsewhere — the Patrol "
        "Allocation view ranks every district-hour cell jointly.")

    left, right = st.columns(2)
    with left:
        st.subheader("Crime mix")
        mix = (FDF.groupby(["crime_category", "primary_type"])["sample_weight"]
               .sum().rename("weighted_incidents").reset_index())
        fig = px.treemap(
            mix, path=["crime_category", "primary_type"],
            values="weighted_incidents", color="crime_category",
            color_discrete_sequence=OKABE_ITO,
            title="Weighted incidents by category and primary type",
        )
        st.plotly_chart(style_fig(fig), width="stretch")
        top_cat = mix.groupby("crime_category")["weighted_incidents"].sum()
        takeaway(
            f"{top_cat.idxmax()} is the largest category "
            f"({fmt_pct(top_cat.max() / top_cat.sum())} of filtered volume). "
            "High-volume, lower-harm categories dominate counts, which is "
            "why the priority score also weights violent share.")

    with right:
        st.subheader("Population vs incidents (community areas)")
        features = cached_community_features(FDF, POP_TABLE).dropna(
            subset=["population", "rate_per_10k"])
        fig = px.scatter(
            features, x="population", y="weighted_incidents",
            size="rate_per_10k", color="rate_per_10k",
            color_continuous_scale=SEQUENTIAL,
            hover_name="community_area_name",
            hover_data={"community_area": True, "rate_per_10k": ":,.0f",
                        "rank_by_count": True, "rank_by_rate": True},
            labels={"population": "Resident population (ACS 2023)",
                    "weighted_incidents": "Weighted incidents",
                    "rate_per_10k": "Rate per 10k"},
            title="Bigger areas have more incidents — but not proportionally",
        )
        fig.update_layout(xaxis=dict(rangemode="tozero"),
                          yaxis=dict(rangemode="tozero"))
        st.plotly_chart(style_fig(fig), width="stretch")
        corr = features["population"].corr(features["weighted_incidents"])
        takeaway(
            f"population and incident volume correlate at r = {corr:.2f}, yet "
            "bubble size/colour (rate per 10k) varies widely at similar "
            "populations. Count-only allocation rewards size; rate reveals "
            "burden per resident.")

    st.subheader("District × hour patrol-priority heatmap")
    metric = st.radio("Heatmap metric", ["Priority score", "Weighted volume"],
                      horizontal=True, key="heatmap_metric")
    priority = cached_priority(FDF, 0.50, 0.30, 0.20, min_n=10)
    if priority.empty:
        st.info("Not enough district-hour cells under the current filters.")
    else:
        value_col = "priority_score" if metric == "Priority score" else "weighted_incidents"
        grid = priority.pivot(index="district", columns="hour", values=value_col)
        fig = px.imshow(
            grid, color_continuous_scale=HEATMAP_SCALE, aspect="auto",
            labels=dict(x="Hour of day", y="Police district", color=metric),
            title=f"{metric} by district and hour "
                  "(50% volume + 30% violent share + 20% low arrest rate)",
        )
        st.plotly_chart(style_fig(fig, 520), width="stretch")
        best = priority.iloc[0]
        takeaway(
            f"the highest-priority cell is District {best['district']} at "
            f"{best['hour_label']} (score {best['priority_score']:.0f}/100; "
            f"{best['weighted_incidents']:,.0f} weighted incidents, "
            f"{fmt_pct(best['violent_share'])} violent, arrest rate "
            f"{fmt_pct(best['arrest_rate'])}). Switch the metric to volume to "
            "see how the ranking changes.")

    st.subheader("District drill-down")
    district_options = sorted(FDF["district"].dropna().unique())
    default_focus = st.session_state.get("focus_district", district_options[0])
    if default_focus not in district_options:
        default_focus = district_options[0]
    focus = st.selectbox("Focus district", district_options,
                         index=district_options.index(default_focus),
                         key="focus_district")
    st.button(
        f"Apply District {focus} as the sidebar district filter",
        on_click=lambda: st.session_state.update(district_filter=[focus]),
        help="Linked filtering: every view, including Detail / Geographic, "
             "then shows only this district. Clear it in the sidebar to reset.",
    )
    ddf = FDF[FDF["district"] == focus]
    st.caption(
        f"District {focus}: {len(ddf):,} sampled incidents, "
        f"{ddf['sample_weight'].sum():,.0f} weighted, arrest rate "
        f"{fmt_pct(weighted_share(ddf, ddf['arrest']))}, domestic share "
        f"{fmt_pct(weighted_share(ddf, ddf['domestic']))} (within current filters)."
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        types = (ddf.groupby("primary_type")["sample_weight"].sum()
                 .sort_values(ascending=False).head(10)
                 .rename("weighted_incidents").reset_index())
        fig = px.bar(types.sort_values("weighted_incidents"),
                     x="weighted_incidents", y="primary_type", orientation="h",
                     color_discrete_sequence=[OKABE_ITO[0]],
                     labels={"weighted_incidents": "Weighted incidents",
                             "primary_type": "Primary type"},
                     title=f"District {focus}: top primary types")
        fig.update_layout(xaxis=dict(rangemode="tozero"))
        st.plotly_chart(style_fig(fig, 380), width="stretch")
    with c2:
        hourly = (ddf.groupby("hour")["sample_weight"].sum()
                  .reindex(range(24), fill_value=0).rename("weighted_incidents")
                  .reset_index())
        city_hourly = (FDF.groupby("hour")["sample_weight"].sum()
                       .reindex(range(24), fill_value=0))
        hourly["district_share_of_hour"] = (
            hourly["weighted_incidents"].values
            / np.where(city_hourly.values > 0, city_hourly.values, np.nan))
        fig = px.bar(hourly, x="hour", y="weighted_incidents",
                     color_discrete_sequence=[OKABE_ITO[2]],
                     labels={"hour": "Hour of day",
                             "weighted_incidents": "Weighted incidents"},
                     title=f"District {focus}: hourly profile")
        fig.update_layout(yaxis=dict(rangemode="tozero"), xaxis=dict(dtick=2))
        st.plotly_chart(style_fig(fig, 380), width="stretch")
    with c3:
        areas = (ddf.groupby(["community_area", "community_area_name"])
                 ["sample_weight"].sum().sort_values(ascending=False).head(10)
                 .rename("weighted_incidents").reset_index())
        fig = px.bar(areas.sort_values("weighted_incidents"),
                     x="weighted_incidents", y="community_area_name",
                     orientation="h", color_discrete_sequence=[OKABE_ITO[3]],
                     labels={"weighted_incidents": "Weighted incidents",
                             "community_area_name": "Community area"},
                     title=f"District {focus}: top community areas")
        fig.update_layout(xaxis=dict(rangemode="tozero"))
        st.plotly_chart(style_fig(fig, 380), width="stretch")
    top_type = ddf.groupby("primary_type")["sample_weight"].sum().idxmax()
    peak_h = int(ddf.groupby("hour")["sample_weight"].sum().idxmax())
    takeaway(
        f"in District {focus} the largest primary type is {top_type} and "
        f"volume peaks at {peak_h:02d}:00 under the current filters. Compare "
        "the hourly shape with the citywide heatmap before moving shifts.")


# --------------------------------------------------------------------------- #
# View 3 — Detail / Geographic
# --------------------------------------------------------------------------- #
def view_detail() -> None:
    st.header("Detail / Geographic")
    focus = st.session_state.get("focus_district")
    if focus:
        st.caption(f"Focus district from exploration drill-down: **{focus}** "
                   "(sidebar district filter governs what is plotted below).")
    features = cached_community_features(FDF, POP_TABLE)

    st.subheader("Community-area choropleth: count vs rate")
    measure = st.radio(
        "Map measure",
        ["Weighted incident count", "Rate per 10,000 residents"],
        horizontal=True, key="map_measure",
        help="Same data, two stories. Count follows population and daytime "
             "activity; rate shows burden per resident.",
    )
    value_col = ("weighted_incidents" if measure.startswith("Weighted")
                 else "rate_per_10k")
    plot_df = features.dropna(subset=[value_col]).copy()
    plot_df["area_key"] = plot_df["community_area"].astype(int).astype(str)

    if GEOJSON is not None and not plot_df.empty:
        fig = map_chart(
            "choropleth", data_frame=plot_df, geojson=GEOJSON,
            locations="area_key", featureidkey="properties.area_key",
            color=value_col, color_continuous_scale=SEQUENTIAL,
            hover_name="community_area_name",
            hover_data={"community_area": True, "population": ":,.0f",
                        "weighted_incidents": ":,.0f", "rate_per_10k": ":,.0f",
                        "area_key": False},
            labels={"weighted_incidents": "Weighted incidents",
                    "rate_per_10k": "Rate per 10k"},
            center={"lat": 41.878, "lon": -87.65}, zoom=9, opacity=0.75,
            title=f"{measure} by community area",
        )
        st.plotly_chart(style_fig(fig, 560), width="stretch")
    else:
        st.info("Community-area polygons (data/community_areas.geojson) not "
                "available, so a point map is shown instead of a choropleth.")
        _point_map()

    top_count = features.loc[features["weighted_incidents"].idxmax()]
    top_rate = features.loc[features["rate_per_10k"].idxmax()]
    takeaway(
        f"by count the highest area is {top_count['community_area_name']} "
        f"({top_count['weighted_incidents']:,.0f} weighted); by rate it is "
        f"{top_rate['community_area_name']} ({top_rate['rate_per_10k']:,.0f} "
        "per 10,000 residents). Toggle the measure — if the 'hotspot' moves, "
        "a single map was never enough to allocate patrols. Areas with small "
        "resident but large daytime populations (the Loop) inflate rates.")

    st.subheader("Incident point map (sample)")
    _point_map()

    st.subheader("Community areas: rank by count vs rank by rate")
    table = features.copy()
    table["rank_difference"] = table["rank_by_count"] - table["rank_by_rate"]
    table = table.sort_values("rank_by_count")
    display = table[[
        "community_area", "community_area_name", "population", "sample_n",
        "weighted_incidents", "rate_per_10k", "rank_by_count", "rank_by_rate",
        "rank_difference", "arrest_rate",
    ]].rename(columns={
        "community_area": "Area code", "community_area_name": "Community area",
        "population": "Population (ACS 2023)", "sample_n": "Sampled n",
        "weighted_incidents": "Weighted incidents",
        "rate_per_10k": "Rate per 10k", "rank_by_count": "Rank (count)",
        "rank_by_rate": "Rank (rate)", "rank_difference": "Rank change",
        "arrest_rate": "Arrest rate",
    })

    def highlight_big_moves(row):
        big = pd.notna(row["Rank change"]) and abs(row["Rank change"]) >= 20
        return ["background-color: #FDE8C8" if big else "" for _ in row]

    st.dataframe(
        display.style.apply(highlight_big_moves, axis=1).format({
            "Population (ACS 2023)": "{:,.0f}", "Sampled n": "{:,.0f}",
            "Weighted incidents": "{:,.0f}", "Rate per 10k": "{:,.0f}",
            "Rank (rate)": "{:,.0f}", "Rank change": "{:+,.0f}",
            "Arrest rate": "{:.1%}",
        }),
        width="stretch", height=460,
    )
    n_big = int((table["rank_difference"].abs() >= 20).sum())
    takeaway(
        f"{n_big} of {len(table)} community areas move at least 20 rank "
        "places between the count and rate rankings (highlighted). Positive "
        "'rank change' means the area looks worse per resident than its raw "
        "count suggests — those are the places a count-only hotspot map "
        "under-serves.")

    st.download_button(
        "Download filtered incidents (CSV)",
        data=FDF.to_csv(index=False).encode("utf-8"),
        file_name="chicago_crimes_2025_filtered.csv",
        mime="text/csv",
        help="Exactly the sampled rows behind the current filters, with "
             "sample_weight so weighted estimates can be reproduced.",
    )


def _point_map() -> None:
    points = FDF.dropna(subset=["latitude", "longitude"]).copy()
    if points.empty:
        st.info("No latitude/longitude values under the current filters.")
        return
    max_points = 3000
    if len(points) > max_points:
        points = points.sample(max_points, random_state=42)
        st.caption(f"Showing a random sample of {max_points:,} of "
                   f"{len(FDF):,} filtered incidents for rendering speed; "
                   "patterns, not individual points, are the message. "
                   "Exact locations are as published in the source data.")
    fig = map_chart(
        "scatter", data_frame=points, lat="latitude", lon="longitude",
        color="crime_category", color_discrete_sequence=OKABE_ITO,
        hover_data={"primary_type": True, "district": True, "hour": True,
                    "latitude": False, "longitude": False},
        center={"lat": 41.878, "lon": -87.65}, zoom=9, opacity=0.55,
        title="Sampled incident locations by crime category",
    )
    fig.update_traces(marker=dict(size=5))
    st.plotly_chart(style_fig(fig, 520), width="stretch")
    takeaway("points cluster along commercial corridors and transport hubs "
             "as well as residential blocks — land use and footfall shape "
             "this map, so read it beside the rate choropleth, not alone.")


# --------------------------------------------------------------------------- #
# View 4 — Patrol Allocation (visual analytics)
# --------------------------------------------------------------------------- #
def view_patrol() -> None:
    st.header("Patrol Allocation — visual analytics")
    st.write(
        "Two live models, computed from the data in front of you (nothing "
        "hard-coded): a district × hour priority score, and KMeans clusters "
        "of community-area profiles. Both support — never replace — "
        "commander judgement and community input."
    )
    use_full = st.toggle(
        "Use full-year (unfiltered) data for allocation", value=True,
        help="Recommended for staffing decisions. Turn off to see how the "
             "current sidebar filters change the ranking.",
    )
    base = DF if use_full else FDF
    st.caption(f"Allocation base: {len(base):,} sampled incidents "
               f"({base['sample_weight'].sum():,.0f} weighted).")

    st.subheader("(a) District × hour patrol-priority score")
    st.markdown(
        "**Score = 100 × (w₁·volume percentile + w₂·violent-share percentile "
        "+ w₃·low-arrest-rate percentile)**, percentiles taken across all "
        "district-hour cells with enough sampled incidents. Volume = demand, "
        "violent share = harm concentration, low arrest rate = incidents "
        "recorded but rarely cleared by arrest. Adjust the weights to test "
        "how sensitive the ranking is to your values. Non-geographic "
        "district codes holding under 0.5% of incidents (031, 061 in 2025) "
        "are excluded from the ranking — they are not staffable patrol "
        "districts."
    )
    c1, c2, c3 = st.columns(3)
    w_vol = c1.slider("Weight: volume", 0, 100, 50)
    w_viol = c2.slider("Weight: violent share", 0, 100, 30)
    w_arr = c3.slider("Weight: low arrest rate", 0, 100, 20)
    if w_vol + w_viol + w_arr == 0:
        st.warning("At least one weight must be above zero.")
        return
    min_n = 30 if use_full else 10
    priority = cached_priority(base, w_vol / 100, w_viol / 100, w_arr / 100, min_n)
    if priority.empty:
        st.info("Not enough district-hour cells to rank under this selection.")
        return

    top15 = priority.head(15).copy()
    display = top15[[
        "priority_rank", "district", "hour_label", "sample_n",
        "weighted_incidents", "violent_share", "arrest_rate",
        "domestic_share", "priority_score", "rank_count_only",
        "rank_change_vs_count",
    ]].rename(columns={
        "priority_rank": "Priority rank", "district": "District",
        "hour_label": "Hour", "sample_n": "Sampled n",
        "weighted_incidents": "Weighted incidents",
        "violent_share": "Violent share", "arrest_rate": "Arrest rate",
        "domestic_share": "Domestic share", "priority_score": "Score /100",
        "rank_count_only": "Rank by count only",
        "rank_change_vs_count": "Rank change vs count",
    })
    st.dataframe(display.style.format({
        "Sampled n": "{:,.0f}", "Weighted incidents": "{:,.0f}",
        "Violent share": "{:.1%}", "Arrest rate": "{:.1%}",
        "Domestic share": "{:.1%}", "Score /100": "{:.1f}",
        "Rank change vs count": "{:+,.0f}",
    }), width="stretch", hide_index=True)

    fig = px.bar(
        top15.sort_values("priority_score"), x="priority_score",
        y=top15.sort_values("priority_score").apply(
            lambda r: f"D{r['district']} {r['hour_label']}", axis=1),
        orientation="h", color="rank_change_vs_count",
        color_continuous_scale="RdBu", color_continuous_midpoint=0,
        labels={"priority_score": "Priority score /100", "y": "District-hour",
                "rank_change_vs_count": "Rank change vs count-only"},
        title="Top 15 district-hour cells (colour = movement vs count-only rank)",
    )
    fig.update_layout(xaxis=dict(rangemode="tozero", range=[0, 100]))
    st.plotly_chart(style_fig(fig, 520), width="stretch")

    top3 = priority.head(3)
    top25 = priority.head(25)
    riser = top25.loc[top25["rank_change_vs_count"].idxmax()]
    recs = "; ".join(
        f"District {r['district']} {r['hour_label']} "
        f"({r['weighted_incidents']:,.0f} weighted, "
        f"{fmt_pct(r['violent_share'])} violent, arrest "
        f"{fmt_pct(r['arrest_rate'])})"
        for _, r in top3.iterrows())
    st.success(
        f"**Recommendation:** add visible patrols first at {recs} — these "
        "cells combine the highest demand with the most harmful mix and "
        "the weakest arrest clearance. "
        f"Contrast with count-only ranking: District {riser['district']} at "
        f"{riser['hour_label']} is only #{int(riser['rank_count_only'])} by "
        f"volume but #{int(riser['priority_rank'])} once violent share "
        f"({fmt_pct(riser['violent_share'])}) and arrest rate "
        f"({fmt_pct(riser['arrest_rate'])}) count — a count-only hotspot "
        "plan would under-cover it. Re-run with different weights before "
        "committing shifts; stable top cells are the safest bets."
    )
    takeaway("the adjusted ranking deliberately differs from the volume "
             "ranking: harm and clearance move some quieter but more "
             "violent cells up, which is the point of the exercise.")
    st.download_button(
        "Download full district-hour priority table (CSV)",
        data=priority.to_csv(index=False).encode("utf-8"),
        file_name="patrol_priority.csv", mime="text/csv",
    )

    st.subheader("(b) Community-area profile clusters (KMeans)")
    st.markdown(
        "Features per community area (weighted): **log rate per 10k, arrest "
        "rate, violent share, night share (22:00–04:59), domestic share**, "
        "standardised (z-scores) before KMeans. **k = 4** by default: enough "
        "to separate high-rate/high-harm, high-volume and quieter "
        "residential profiles while keeping every cluster large enough to "
        "explain to stakeholders — check the elbow curve below rather than "
        "trusting the default."
    )
    features = cached_community_features(base, POP_TABLE)
    elbow = cached_elbow(features)
    k = st.slider("Number of clusters (k)", 2, 6, 4)
    left, right = st.columns([1, 2])
    with left:
        if not elbow.empty:
            fig = px.line(elbow, x="k", y="inertia", markers=True,
                          color_discrete_sequence=[OKABE_ITO[0]],
                          labels={"k": "k (clusters)",
                                  "inertia": "Within-cluster inertia"},
                          title="Elbow curve")
            fig.add_vline(x=k, line_dash="dash", line_color=OKABE_ITO[5])
            st.plotly_chart(style_fig(fig, 360), width="stretch")
            takeaway("inertia always falls as k grows; look for the bend "
                     "where extra clusters stop buying much separation.")
    try:
        clustered, profiles = cached_clusters(features, k)
    except ValueError as exc:
        st.info(str(exc))
        return
    with right:
        fig = px.scatter(
            clustered, x="rate_per_10k", y="arrest_rate",
            color="cluster_label", size="population",
            color_discrete_sequence=OKABE_ITO,
            hover_name="community_area_name",
            hover_data={"community_area": True, "weighted_incidents": ":,.0f",
                        "violent_share": ":.1%", "night_share": ":.1%",
                        "domestic_share": ":.1%"},
            labels={"rate_per_10k": "Rate per 10,000 residents",
                    "arrest_rate": "Arrest rate",
                    "cluster_label": "Cluster"},
            title="Community areas by rate and arrest rate, coloured by cluster",
        )
        fig.update_layout(yaxis_tickformat=".0%",
                          xaxis=dict(rangemode="tozero"))
        st.plotly_chart(style_fig(fig, 420), width="stretch")

    profile_display = profiles[[
        "cluster", "profile_label", "n_community_areas",
        "weighted_incidents", "population", "rate_per_10k", "arrest_rate",
        "violent_share", "night_share", "domestic_share",
    ]].rename(columns={
        "cluster": "Cluster", "profile_label": "Profile (vs city median)",
        "n_community_areas": "Areas", "weighted_incidents": "Weighted incidents",
        "population": "Population", "rate_per_10k": "Mean rate /10k",
        "arrest_rate": "Mean arrest rate", "violent_share": "Mean violent share",
        "night_share": "Mean night share", "domestic_share": "Mean domestic share",
    })
    st.dataframe(profile_display.style.format({
        "Weighted incidents": "{:,.0f}", "Population": "{:,.0f}",
        "Mean rate /10k": "{:,.0f}", "Mean arrest rate": "{:.1%}",
        "Mean violent share": "{:.1%}", "Mean night share": "{:.1%}",
        "Mean domestic share": "{:.1%}",
    }), width="stretch", hide_index=True)
    with st.expander("Which community areas are in each cluster?"):
        for _, row in profiles.iterrows():
            st.markdown(f"**Cluster {int(row['cluster'])} — "
                        f"{row['profile_label']}** "
                        f"({int(row['n_community_areas'])} areas): "
                        f"{row['community_areas']}")
    high = profiles.iloc[0]
    takeaway(
        f"Cluster 1 ({high['profile_label']}) holds "
        f"{int(high['n_community_areas'])} areas averaging "
        f"{high['rate_per_10k']:,.0f} incidents per 10k residents. Clusters "
        "describe recorded-crime profiles, not neighbourhood worth — pair "
        "patrol changes there with community-led prevention, and never use "
        "a cluster label alone to justify enforcement intensity.")
    st.download_button(
        "Download community-area clusters (CSV)",
        data=clustered.to_csv(index=False).encode("utf-8"),
        file_name="community_area_clusters.csv", mime="text/csv",
    )


# --------------------------------------------------------------------------- #
# View 5 — About & Methods
# --------------------------------------------------------------------------- #
def view_about() -> None:
    st.header("About & Methods")
    st.markdown(
        """
**Problem.** Allocate limited patrols across Chicago police districts and
hours without relying on a single misleading hotspot map. Stakeholders: a
police commander (demand, harm, clearance) and a community leader (burden
per resident, fairness, what patrols cannot fix).

**Team.** Athar Ali Khan (CIIT/SP24-BDS-008/ISB) and Touheed Bhatti
(CIIT/SP24-BDS-051/ISB) — DSC327 Data Visualization Techniques, Group G16
Public Safety, Fall 2026.

**Data sources.**
- Chicago Crimes, City of Chicago Data Portal dataset `ijzp-q8t2`,
  calendar year 2025. A systematic 1-in-3 sample is analysed with
  `sample_weight = 3`, so weighted totals estimate the full year
  (238,351 recorded incidents) while the dashboard stays responsive.
- ACS 5-year data by community area, dataset `t68z-cikk` (2023), for
  resident-population denominators and rates per 10,000 residents.
- Community-area boundaries, dataset `igwz-8jzy`, for the choropleth.

**Methods.** Weighted aggregation throughout; 3-month rolling average for
seasonality; district × hour priority score (percentile blend of volume,
violent share and low arrest rate — weights adjustable in the Patrol
Allocation view); KMeans clustering (k = 4 default, elbow shown) of
community areas on standardised log rate, arrest rate, violent share,
night share (22:00–04:59) and domestic share. "Violent" is a transparent
analytic grouping of primary types (homicide, criminal sexual assault,
robbery, assault, battery, kidnapping, human trafficking, intimidation),
not a legal classification. Reproduce the tables with
`python scripts/patrol_priority.py`.

**Accessibility & honesty.** Colour-blind-safe palettes (Okabe-Ito
categorical; cividis/viridis sequential), bars start at zero, every chart
carries a plain-language "Takeaway" caption, and count and rate views are
always shown side by side so neither story can be cherry-picked.

**Limitations and ethics.**
- Recorded crime ≠ crime. Reporting propensity, police presence and
  recording practice shape every map here; sending more patrols to a
  "hotspot" can itself generate more recorded incidents there
  (feedback loop), so evaluate changes against harm and community
  experience, not counts alone.
- Rates use *resident* population. The Loop and other daytime/commercial
  areas have small resident but huge daytime populations, inflating their
  per-resident rates; treat those rates as burden indicators, not
  personal risk.
- Domestic and sexual offences are under-reported; low recorded volume
  must never be read as low need.
- Sampling: subgroup estimates (small district-hour cells, rare types)
  carry sampling error; cells below the minimum sample size are excluded
  from the priority ranking.
- Cluster and priority labels describe recorded-incident profiles. They
  must not be used to stigmatise neighbourhoods or as the sole basis for
  enforcement decisions.

        """
    )


VIEWS = {
    "Executive Overview": view_overview,
    "Analytical Exploration": view_exploration,
    "Detail / Geographic": view_detail,
    "Patrol Allocation": view_patrol,
    "About & Methods": view_about,
}
VIEWS[page]()

st.divider()
st.caption(
    "G16 Public Safety · DSC327 · Fall 2026 · Athar Ali Khan "
    "(CIIT/SP24-BDS-008/ISB) & Touheed Bhatti (CIIT/SP24-BDS-051/ISB) · "
    "Sources: City of Chicago Data Portal ijzp-q8t2, t68z-cikk, igwz-8jzy. "
    "All figures are computed live from the data — see About & Methods."
)
