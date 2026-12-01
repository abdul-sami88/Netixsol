"""Shared data loading and temporal feature engineering for Day 2 models."""

from __future__ import annotations

import numpy as np
import pandas as pd
import psycopg2

from src.config import DATABASE_URL, DATA_DIR, LAHORE_ZONES


def load_orders_for_day2(limit_days: int = 60) -> pd.DataFrame:
    """Load orders from PostgreSQL+PostGIS (or Parquet fallback) and enrich with Day 2 operational features."""
    try:
        conn = psycopg2.connect(DATABASE_URL, connect_timeout=4)
        df = pd.read_sql(
            f"""
            SELECT order_id, order_ts, sim_day, hour, hub_id, rider_id, zone,
                   h3_res8, straight_line_km, road_distance_km, eta_min,
                   actual_delivery_min, is_late, is_cod, order_value_pkr,
                   is_cod_refused, is_rain_day, is_sale_day, is_ramadan
            FROM orders
            WHERE sim_day <= {int(limit_days)}
            """,
            conn,
        )
        conn.close()
    except Exception:
        pq = DATA_DIR / "orders_60d.parquet"
        if not pq.exists():
            pq = DATA_DIR.parent / "not_in_task" / "orders_60d.parquet"
        df = pd.read_parquet(pq)
        df = df[df["sim_day"] <= limit_days].copy()

    df["order_ts"] = pd.to_datetime(df["order_ts"])
    df["day_of_week"] = df["order_ts"].dt.dayofweek
    df["is_weekend"] = (df["day_of_week"] >= 4).astype(int)
    df["circuity"] = np.clip(df["road_distance_km"] / np.maximum(df["straight_line_km"], 0.1), 1.0, 2.5)

    # Zone congestion lookup
    cong_map = {z["zone"]: z["congestion"] for z in LAHORE_ZONES}
    df["zone_congestion"] = df["zone"].map(cong_map).fillna(1.25)

    # Deterministic, reproducible Day 2 operational features (prep_time, stops_before, hub_load)
    rng = np.random.default_rng(2026)
    n = len(df)
    is_peak = df["hour"].isin([12, 13, 14, 18, 19, 20, 21]).to_numpy()
    df["stops_before"] = rng.choice([0, 1, 2, 3], size=n, p=[0.48, 0.30, 0.15, 0.07])
    df["prep_time_min"] = np.round(
        np.clip(
            8.5
            + 3.5 * is_peak
            + 5.0 * df["is_sale_day"].to_numpy()
            + 2.5 * df["is_ramadan"].to_numpy()
            + 0.0006 * np.minimum(df["order_value_pkr"].to_numpy(), 8000.0)
            + rng.gamma(2.5, 1.8, size=n),
            4.0,
            40.0,
        ),
        2,
    )
    # Effective delivery time incorporates multi-stop batching & prep time
    df["actual_delivery_min_v2"] = np.round(
        df["actual_delivery_min"].to_numpy()
        + df["stops_before"].to_numpy() * rng.normal(4.8, 0.8, size=n)
        + 0.35 * (df["prep_time_min"].to_numpy() - 10.0),
        2,
    )
    df["actual_delivery_min_v2"] = np.maximum(8.0, df["actual_delivery_min_v2"])
    df["is_late_v2"] = df["actual_delivery_min_v2"] > 45.0

    # Leakage-free rider history: expanding mean speed/delivery time shifted by 1 day
    df["implied_speed_kmh"] = np.clip(
        df["road_distance_km"] / np.maximum((df["actual_delivery_min"] - 10.0) / 60.0, 0.08),
        6.0,
        40.0,
    )
    rider_daily = (
        df.groupby(["rider_id", "sim_day"], as_index=False)
        .agg(day_speed=("implied_speed_kmh", "mean"), day_orders=("order_id", "count"))
        .sort_values(["rider_id", "sim_day"])
    )
    rider_daily["rider_hist_speed_kmh"] = (
        rider_daily.groupby("rider_id")["day_speed"]
        .transform(lambda s: s.shift(1).expanding().mean())
        .fillna(24.0)
    )
    rider_daily["rider_hist_orders"] = (
        rider_daily.groupby("rider_id")["day_orders"]
        .transform(lambda s: s.shift(1).expanding().sum())
        .fillna(0.0)
    )
    df = df.merge(
        rider_daily[["rider_id", "sim_day", "rider_hist_speed_kmh", "rider_hist_orders"]],
        on=["rider_id", "sim_day"],
        how="left",
    )
    return df
