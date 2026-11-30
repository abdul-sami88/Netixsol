"""Vectorized 60-day synthetic order & 800-rider generator for RaftarExpress Lahore."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Tuple

import h3
import numpy as np
import pandas as pd

from src.config import (
    DAILY_ORDERS_TARGET,
    DATA_DIR,
    H3_FINE_RESOLUTION,
    H3_RESOLUTION,
    HUBS,
    LAHORE_ZONES,
    SIMULATION_DAYS,
    TOTAL_RIDERS,
)


def generate_hubs() -> pd.DataFrame:
    df = pd.DataFrame(HUBS)
    df["h3_res8"] = [h3.latlng_to_cell(r.lat, r.lon, H3_RESOLUTION) for r in df.itertuples()]
    df["h3_res9"] = [h3.latlng_to_cell(r.lat, r.lon, H3_FINE_RESOLUTION) for r in df.itertuples()]
    return df


def generate_riders(n_riders: int = TOTAL_RIDERS, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    hub_df = generate_hubs()
    hub_probs = hub_df["capacity_riders"].to_numpy(dtype=float)
    hub_probs /= hub_probs.sum()

    hub_idx = rng.choice(len(hub_df), size=n_riders, p=hub_probs)
    home_hubs = hub_df.iloc[hub_idx].reset_index(drop=True)

    lats = home_hubs["lat"].to_numpy() + rng.normal(0, 0.008, size=n_riders)
    lons = home_hubs["lon"].to_numpy() + rng.normal(0, 0.010, size=n_riders)
    shifts = rng.choice(["morning", "evening", "night"], size=n_riders, p=[0.42, 0.46, 0.12])
    vehicles = rng.choice(["bike", "van"], size=n_riders, p=[0.90, 0.10])

    riders = pd.DataFrame({
        "rider_id": [f"RDR-{i+1:04d}" for i in range(n_riders)],
        "home_hub_id": home_hubs["hub_id"].to_numpy(),
        "vehicle_type": vehicles,
        "shift": shifts,
        "base_speed_kmh": np.where(vehicles == "bike", rng.normal(28.0, 2.5, n_riders), rng.normal(23.5, 2.0, n_riders)).round(2),
        "lat": np.round(lats, 6),
        "lon": np.round(lons, 6),
        "h3_res8": [h3.latlng_to_cell(float(la), float(lo), H3_RESOLUTION) for la, lo in zip(lats, lons)],
        "h3_res9": [h3.latlng_to_cell(float(la), float(lo), H3_FINE_RESOLUTION) for la, lo in zip(lats, lons)],
    })
    return riders


def _hourly_weights(is_ramadan: bool) -> np.ndarray:
    if not is_ramadan:
        # Normal Lahore curve: lunch peak (12-14), dinner peak (19-22)
        w = np.array([
            0.3, 0.15, 0.1, 0.08, 0.08, 0.1, 0.2, 0.4,
            0.8, 1.1, 1.3, 1.5, 2.1, 2.2, 1.7, 1.4,
            1.5, 1.8, 2.1, 2.6, 2.8, 2.4, 1.6, 0.8,
        ], dtype=float)
    else:
        # Ramadan curve: quiet daytime, huge Iftar spike (17-19), post-Tarawih/Sehri (22-01)
        w = np.array([
            1.2, 0.9, 0.6, 0.4, 0.15, 0.1, 0.1, 0.2,
            0.35, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 1.2,
            2.2, 3.5, 3.8, 2.0, 1.7, 2.1, 2.4, 1.8,
        ], dtype=float)
    return w / w.sum()


def generate_orders_60d(
    days: int = SIMULATION_DAYS,
    daily_base: int = DAILY_ORDERS_TARGET,
    seed: int = 42,
    save_parquet: bool = True,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Generate 60 days of realistic Lahore orders, hubs, and 800 riders."""
    rng = np.random.default_rng(seed)
    hubs_df = generate_hubs()
    riders_df = generate_riders(seed=seed)

    start_date = datetime(2026, 9, 1, 0, 0, 0)
    rain_days = {6, 14, 21, 28, 35, 43, 49, 56}
    sale_days = {11, 25, 40, 55}
    ramadan_days = set(range(15, 45))

    zone_names = np.array([z["zone"] for z in LAHORE_ZONES])
    zone_lats = np.array([z["lat"] for z in LAHORE_ZONES])
    zone_lons = np.array([z["lon"] for z in LAHORE_ZONES])
    zone_weights = np.array([z["weight"] for z in LAHORE_ZONES], dtype=float)
    zone_weights /= zone_weights.sum()
    zone_cong = np.array([z["congestion"] for z in LAHORE_ZONES])
    zone_ref_base = np.array([z["cod_refusal_base"] for z in LAHORE_ZONES])

    hub_lats = hubs_df["lat"].to_numpy()
    hub_lons = hubs_df["lon"].to_numpy()
    hub_ids = hubs_df["hub_id"].to_numpy()

    rider_ids_by_hub = {
        hid: riders_df.loc[riders_df["home_hub_id"] == hid, "rider_id"].to_numpy()
        for hid in hub_ids
    }

    chunks = []
    order_counter = 1

    for d in range(days):
        day_dt = start_date + timedelta(days=d)
        is_weekend = day_dt.weekday() >= 4  # Fri-Sun in Pakistan
        is_rain = d in rain_days
        is_sale = d in sale_days
        is_ramadan = d in ramadan_days

        vol_mult = 1.0
        if is_weekend:
            vol_mult *= 1.12
        if is_rain:
            vol_mult *= 1.15
        if is_sale:
            vol_mult *= 1.45
        if is_ramadan:
            vol_mult *= 1.08

        n_orders = int(rng.poisson(daily_base * vol_mult))
        hw = _hourly_weights(is_ramadan)
        hours = rng.choice(24, size=n_orders, p=hw)
        mins = rng.integers(0, 60, size=n_orders)
        secs = rng.integers(0, 60, size=n_orders)
        timestamps = pd.to_datetime(day_dt) + pd.to_timedelta(hours, unit="h") + pd.to_timedelta(mins, unit="m") + pd.to_timedelta(secs, unit="s")

        z_idx = rng.choice(len(LAHORE_ZONES), size=n_orders, p=zone_weights)
        lats = zone_lats[z_idx] + rng.normal(0, 0.011, size=n_orders)
        lons = zone_lons[z_idx] + rng.normal(0, 0.013, size=n_orders)

        # Nearest hub assignment (vectorized squared Euclidean approx at Lahore latitude)
        dlat = (lats[:, None] - hub_lats[None, :]) * 111.0
        dlon = (lons[:, None] - hub_lons[None, :]) * 94.6
        dist_mat_km = np.sqrt(dlat ** 2 + dlon ** 2)
        nearest_hub_idx = np.argmin(dist_mat_km, axis=1)
        straight_km = dist_mat_km[np.arange(n_orders), nearest_hub_idx]

        # Road circuity (1.28 to 1.62 depending on zone congestion)
        circuity = 1.18 + 0.22 * zone_cong[z_idx] + rng.normal(0, 0.05, size=n_orders)
        circuity = np.clip(circuity, 1.12, 1.85)
        road_km = np.maximum(0.4, straight_km * circuity)

        # Traffic multiplier: hourly rush + zone congestion + rain + sale saturation
        hourly_traffic = np.where(
            np.isin(hours, [12, 13, 14, 18, 19, 20, 21]),
            1.35,
            np.where(np.isin(hours, [0, 1, 2, 3, 4, 5, 6]), 0.85, 1.05),
        )
        rain_mult = 1.42 if is_rain else 1.0
        sale_delay = 1.18 if is_sale else 1.0
        eff_speed_kmh = np.clip(24.0 / (zone_cong[z_idx] * hourly_traffic * rain_mult * sale_delay) + rng.normal(0, 2.0, n_orders), 6.5, 34.0)

        prep_dispatch_min = rng.gamma(shape=4.5, scale=3.5, size=n_orders) + (8.0 if is_sale else 0.0)
        travel_min = (road_km / eff_speed_kmh) * 60.0
        actual_delivery_min = np.round(prep_dispatch_min + travel_min, 2)
        eta_min = np.round(prep_dispatch_min * 0.85 + (road_km / 24.0) * 60.0, 2)
        is_late = actual_delivery_min > 45.0

        # COD vs Prepaid & COD refusal
        is_cod = rng.random(n_orders) < 0.78
        order_value_pkr = np.round(rng.lognormal(mean=7.3, sigma=0.65, size=n_orders), 0)
        lateness_excess = np.maximum(0.0, actual_delivery_min - 45.0)
        refusal_prob = (
            zone_ref_base[z_idx]
            + 0.0025 * np.minimum(lateness_excess, 40.0)
            + np.where(order_value_pkr > 5000, 0.035, 0.0)
            + (0.025 if is_rain else 0.0)
        )
        refusal_prob = np.clip(refusal_prob, 0.01, 0.45)
        is_cod_refused = is_cod & (rng.random(n_orders) < refusal_prob)

        # Assign rider from nearest hub
        assigned_riders = np.empty(n_orders, dtype=object)
        assigned_hubs = hub_ids[nearest_hub_idx]
        for hid, r_pool in rider_ids_by_hub.items():
            mask = assigned_hubs == hid
            cnt = int(mask.sum())
            if cnt > 0:
                assigned_riders[mask] = rng.choice(r_pool, size=cnt)

        day_df = pd.DataFrame({
            "order_id": [f"ORD-{order_counter + i:07d}" for i in range(n_orders)],
            "order_ts": timestamps,
            "sim_day": d + 1,
            "hour": hours,
            "hub_id": assigned_hubs,
            "rider_id": assigned_riders,
            "zone": zone_names[z_idx],
            "lat": np.round(lats, 6),
            "lon": np.round(lons, 6),
            "straight_line_km": np.round(straight_km, 3),
            "road_distance_km": np.round(road_km, 3),
            "eta_min": eta_min,
            "actual_delivery_min": actual_delivery_min,
            "is_late": is_late,
            "is_cod": is_cod,
            "order_value_pkr": order_value_pkr,
            "is_cod_refused": is_cod_refused,
            "is_rain_day": is_rain,
            "is_sale_day": is_sale,
            "is_ramadan": is_ramadan,
        })
        chunks.append(day_df)
        order_counter += n_orders

    orders_df = pd.concat(chunks, ignore_index=True)

    # Vectorized H3 indexing on unique rounded grid or direct batch
    orders_df["h3_res8"] = [
        h3.latlng_to_cell(float(la), float(lo), H3_RESOLUTION)
        for la, lo in zip(orders_df["lat"].to_numpy(), orders_df["lon"].to_numpy())
    ]

    if save_parquet:
        hubs_df.to_parquet(DATA_DIR / "hubs.parquet", index=False)
        riders_df.to_parquet(DATA_DIR / "riders.parquet", index=False)
        orders_df.to_parquet(DATA_DIR / "orders_60d.parquet", index=False)

    return orders_df, riders_df, hubs_df
