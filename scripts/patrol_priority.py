#!/usr/bin/env python3
"""Shared analytics used by the dashboard and reproducible data outputs."""

from __future__ import annotations

import os
import argparse

import numpy as np
import pandas as pd


SPECIAL_DISTRICT_CODES = {"031", "061"}


def standardize(matrix: np.ndarray) -> np.ndarray:
    matrix = np.asarray(matrix, dtype=float)
    means = matrix.mean(axis=0)
    scales = matrix.std(axis=0)
    scales = np.where(scales > 0, scales, 1.0)
    return (matrix - means) / scales


def kmeans_numpy(matrix: np.ndarray, k: int, seed: int = 42):
    """Small deterministic NumPy KMeans fallback for restricted runtimes."""
    rng = np.random.default_rng(seed)
    if len(matrix) < k:
        raise ValueError(f"Only {len(matrix)} rows are available; choose k <= {len(matrix)}.")
    indices = rng.choice(len(matrix), size=k, replace=False)
    centroids = matrix[indices].copy()
    labels = np.zeros(len(matrix), dtype=int)
    for _ in range(100):
        distances = np.sum((matrix[:, None, :] - centroids[None, :, :]) ** 2, axis=2)
        new_labels = distances.argmin(axis=1)
        if np.array_equal(labels, new_labels):
            break
        labels = new_labels
        for cluster in range(k):
            members = matrix[labels == cluster]
            if len(members):
                centroids[cluster] = members.mean(axis=0)
    inertia = sum(
        np.sum((matrix[labels == cluster] - centroids[cluster]) ** 2)
        for cluster in range(k)
    )
    return labels, float(inertia)


def load_cleaned(data_dir: str) -> pd.DataFrame:
    path = os.path.join(data_dir, "chicago_crimes_2025_cleaned.csv")
    if not os.path.exists(path):
        raise FileNotFoundError(path)

    df = pd.read_csv(path)
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["district"] = df["district"].fillna("").astype(str).str.zfill(3)
    df["hour"] = pd.to_numeric(df["hour"], errors="coerce")
    df["community_area"] = pd.to_numeric(df["community_area"], errors="coerce")
    df["sample_weight"] = pd.to_numeric(
        df["sample_weight"], errors="coerce"
    ).fillna(1)
    df["arrest"] = df["arrest"].astype(str).str.lower().isin(
        ["true", "1", "yes", "t"]
    )
    df["domestic"] = df["domestic"].astype(str).str.lower().isin(
        ["true", "1", "yes", "t"]
    )
    df["crime_category"] = df["crime_category"].fillna("Other")
    df["weekday_name"] = df["date"].dt.day_name()
    return df


def weighted_mean(values: pd.Series, weight: pd.Series) -> float:
    mask = values.notna() & weight.notna()
    denominator = weight.loc[mask].sum()
    if denominator <= 0:
        return np.nan
    return float((values.loc[mask] * weight.loc[mask]).sum() / denominator)


def community_area_features(
    df: pd.DataFrame, population_table: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Build one weighted community-area profile for maps and clustering."""
    pop = population_table
    if pop is not None:
        pop = pop.rename(
            columns={
                "community_area": "area_code",
                "community_area_name": "community_area_name_from_pop",
            }
        ).copy()
        pop["area_code"] = pd.to_numeric(pop["area_code"], errors="coerce")

    grouped = (
        df.dropna(subset=["community_area"])
        .groupby("community_area", as_index=False)
        .agg(
            community_area_name=("community_area_name", "first"),
            population=("population", "first"),
            sample_n=("id", "count"),
            weighted_incidents=("sample_weight", "sum"),
        )
    )

    for name, mask_name in [
        ("arrest_rate", "arrest"),
        ("violent_share", "crime_category"),
        ("night_share", "hour"),
        ("domestic_share", "domestic"),
    ]:
        if mask_name == "arrest":
            values = df.assign(_value=df["arrest"].astype(float))
        elif mask_name == "crime_category":
            values = df.assign(_value=(df["crime_category"] == "Violent").astype(float))
        elif mask_name == "hour":
            values = df.assign(
                _value=df["hour"].isin([22, 23, 0, 1, 2, 3, 4]).astype(float)
            )
        else:
            values = df.assign(_value=df["domestic"].astype(float))

        result = (
            values.dropna(subset=["community_area"])
            .groupby("community_area")
            .apply(
                lambda g: weighted_mean(g["_value"], g["sample_weight"]),
                include_groups=False,
            )
            .rename(name)
            .reset_index()
        )
        grouped = grouped.merge(result, on="community_area", how="left")

    if pop is not None:
        pop_columns = ["area_code", "population"]
        if "community_area_name_from_pop" in pop.columns:
            pop_columns.append("community_area_name_from_pop")
        grouped = grouped.merge(
            pop[pop_columns],
            left_on="community_area",
            right_on="area_code",
            how="left",
            suffixes=("", "_acs"),
        )
        grouped["population"] = grouped["population_acs"].combine_first(
            grouped["population"]
        )
        grouped = grouped.drop(columns=["area_code", "population_acs"], errors="ignore")
        name_col = "community_area_name_from_pop"
        if name_col in grouped:
            grouped["community_area_name"] = grouped[name_col].combine_first(
                grouped["community_area_name"]
            )
            grouped = grouped.drop(columns=[name_col])

    grouped["rate_per_10k"] = (
        grouped["weighted_incidents"] / grouped["population"] * 10_000
    )
    grouped["log_rate_per_10k"] = np.log1p(grouped["rate_per_10k"].clip(lower=0))
    grouped["rank_by_count"] = grouped["weighted_incidents"].rank(
        method="min", ascending=False
    )
    grouped["rank_by_rate"] = grouped["rate_per_10k"].rank(
        method="min", ascending=False
    )
    grouped["rank_difference"] = (
        grouped["rank_by_count"] - grouped["rank_by_rate"]
    )
    return grouped


def patrol_priority_table(
    df: pd.DataFrame,
    weights: dict[str, float] | None = None,
    min_sample_n: int = 10,
) -> pd.DataFrame:
    weights = weights or {"volume": 0.50, "violent": 0.30, "low_arrest": 0.20}
    work = df[
        df["district"].notna()
        & ~df["district"].isin(SPECIAL_DISTRICT_CODES)
    ].copy()
    work["_violent"] = (work["crime_category"] == "Violent").astype(float)
    work["_domestic"] = work["domestic"].astype(float)

    rows = []
    for (district, hour), group in work.groupby(["district", "hour"]):
        sample_n = len(group)
        if sample_n < min_sample_n:
            continue
        weighted = group["sample_weight"].sum()
        rows.append(
            {
                "district": district,
                "hour": int(hour),
                "hour_label": f"{int(hour):02d}:00-{int(hour):02d}:59",
                "sample_n": sample_n,
                "weighted_incidents": weighted,
                "violent_share": weighted_mean(
                    group["_violent"], group["sample_weight"]
                ),
                "arrest_rate": weighted_mean(
                    group["arrest"].astype(float), group["sample_weight"]
                ),
                "domestic_share": weighted_mean(
                    group["_domestic"], group["sample_weight"]
                ),
                "night_share": float(
                    int(hour) in [22, 23, 0, 1, 2, 3, 4]
                ),
            }
        )
    if not rows:
        return pd.DataFrame()

    priority = pd.DataFrame(rows)
    priority["volume_pct"] = priority["weighted_incidents"].rank(
        pct=True, method="average"
    )
    priority["violent_pct"] = priority["violent_share"].rank(
        pct=True, method="average"
    )
    priority["low_arrest_pct"] = (1 - priority["arrest_rate"]).rank(
        pct=True, method="average"
    )
    priority["priority_score"] = 100 * (
        weights["volume"] * priority["volume_pct"]
        + weights["violent"] * priority["violent_pct"]
        + weights["low_arrest"] * priority["low_arrest_pct"]
    )
    priority["rank_priority"] = priority["priority_score"].rank(
        method="first", ascending=False
    ).astype(int)
    priority["rank_count_only"] = priority["weighted_incidents"].rank(
        method="first", ascending=False
    ).astype(int)
    priority["priority_rank"] = priority["priority_score"].rank(
        method="first", ascending=False
    ).astype(int)
    priority["rank_change_vs_count"] = (
        priority["rank_priority"] - priority["rank_count_only"]
    )
    priority["low_support"] = priority["sample_n"] < min_sample_n
    return priority.sort_values(
        ["priority_score", "weighted_incidents"], ascending=[False, False]
    ).reset_index(drop=True)


def elbow_curve(features: pd.DataFrame) -> pd.DataFrame:
    feature_cols = [
        "log_rate_per_10k",
        "arrest_rate",
        "violent_share",
        "night_share",
        "domestic_share",
    ]
    data = features.dropna(subset=feature_cols)
    if len(data) < 7:
        return pd.DataFrame()
    scaled = standardize(data[feature_cols].to_numpy())
    rows = []
    for k in range(2, min(7, len(data))):
        _, inertia = kmeans_numpy(scaled, k)
        rows.append({"k": k, "inertia": inertia})
    return pd.DataFrame(rows)


def cluster_community_areas(features: pd.DataFrame, k: int = 4):
    feature_cols = [
        "log_rate_per_10k",
        "arrest_rate",
        "violent_share",
        "night_share",
        "domestic_share",
    ]
    data = features.dropna(subset=feature_cols).copy()
    if len(data) < k:
        raise ValueError(
            f"Only {len(data)} community areas have complete profiles; "
            f"choose k <= {len(data)}."
        )
    scaled = standardize(data[feature_cols].to_numpy())
    data["cluster"], _ = kmeans_numpy(scaled, k)

    profile_rows = []
    city_medians = data[["rate_per_10k", "arrest_rate", "violent_share",
                         "night_share", "domestic_share"]].median()
    for cluster, group in data.groupby("cluster"):
        profile = group[
            ["weighted_incidents", "population", "rate_per_10k",
             "arrest_rate", "violent_share", "night_share", "domestic_share"]
        ].mean()
        descriptors = []
        if profile["rate_per_10k"] > city_medians["rate_per_10k"]:
            descriptors.append("higher rate")
        if profile["violent_share"] > city_medians["violent_share"]:
            descriptors.append("more violent mix")
        if profile["night_share"] > city_medians["night_share"]:
            descriptors.append("more night-time")
        if profile["domestic_share"] > city_medians["domestic_share"]:
            descriptors.append("more domestic")
        if not descriptors:
            descriptors = ["profile close to city median"]
        profile_rows.append({
            "cluster": int(cluster),
            "profile_label": ", ".join(descriptors),
            "n_community_areas": len(group),
            "community_areas": ", ".join(
                sorted(group["community_area_name"].dropna().astype(str).unique())
            ),
            **profile.to_dict(),
        })

    profiles = pd.DataFrame(profile_rows).sort_values(
        ["rate_per_10k", "violent_share"], ascending=False
    ).reset_index(drop=True)
    label_by_cluster = {
        int(row["cluster"]): f"Cluster {i + 1} — {row['profile_label']}"
        for i, row in profiles.iterrows()
        for _ in [0]
    }
    data["cluster_label"] = data["cluster"].map(label_by_cluster)
    profiles["cluster"] = range(1, len(profiles) + 1)
    return data, profiles


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--data-dir",
        default=os.path.join(os.path.dirname(__file__), "..", "data"),
    )
    args = parser.parse_args()
    data_dir = os.path.abspath(args.data_dir)

    df = load_cleaned(data_dir)
    population_path = os.path.join(data_dir, "community_area_population.csv")
    population = (
        pd.read_csv(population_path)
        if os.path.exists(population_path)
        else None
    )
    priority = patrol_priority_table(
        df, weights={"volume": 0.50, "violent": 0.30, "low_arrest": 0.20},
        min_sample_n=30,
    )
    priority.to_csv(os.path.join(data_dir, "patrol_priority.csv"), index=False)

    features = community_area_features(df, population)
    clustered, _ = cluster_community_areas(features, k=4)
    clustered.to_csv(
        os.path.join(data_dir, "community_area_clusters.csv"), index=False
    )
    print(
        f"Wrote {len(priority)} priority rows and "
        f"{len(clustered)} community-area cluster rows."
    )


if __name__ == "__main__":
    main()
