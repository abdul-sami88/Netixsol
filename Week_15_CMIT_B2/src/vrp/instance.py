"""Lahore VRP instance builder using real PostGIS orders & real OSMnx/OSRM road matrices."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
import psycopg2

from src.config import DATABASE_URL, DATA_DIR, HUBS
from src.routing.engine import RoutingEngine


@dataclass
class VRPInstance:
    hub_id: str
    hub_name: str
    coords: List[Tuple[float, float]]       # index 0 = depot, 1..N = stops
    distance_m: np.ndarray                  # (N+1) x (N+1) integer meters
    duration_min: np.ndarray                # (N+1) x (N+1) integer minutes
    weights_kg: np.ndarray                  # length N+1 (0 at depot)
    service_min: np.ndarray                 # length N+1 (0 at depot)
    tw_start_min: np.ndarray                # minutes from 09:00 AM (0 = 09:00, 240 = 13:00)
    tw_end_min: np.ndarray
    is_express: np.ndarray                  # bool length N+1
    cod_risk_score: np.ndarray              # float length N+1
    cod_confirmed: np.ndarray               # bool length N+1
    pickup_delivery_pairs: List[Tuple[int, int]]  # (pickup_node_idx, delivery_node_idx)
    num_vehicles: int
    vehicle_capacity_kg: int                # 25 kg bike limit
    shift_end_min: int                      # e.g. 480 min (09:00 -> 17:00)
    break_window: Tuple[int, int]           # e.g. (240, 270) -> 13:00-13:30 prayer/lunch break
    zones: List[str]
    order_ids: List[str]


def build_lahore_vrp_instance(
    hub_id: str = "HUB-01",
    n_orders: int = 90,
    num_vehicles: int = 6,
    seed: int = 42,
) -> VRPInstance:
    """Build a realistic Lahore VRP instance from PostGIS orders + real OSM road matrix."""
    hub = next(h for h in HUBS if h["hub_id"] == hub_id)
    rng = np.random.default_rng(seed)

    try:
        conn = psycopg2.connect(DATABASE_URL, connect_timeout=4)
        df = pd.read_sql(
            f"""
            SELECT order_id, zone, lat, lon, is_cod, order_value_pkr, is_cod_refused
            FROM orders
            WHERE hub_id = '{hub_id}' AND sim_day = 50
            ORDER BY order_ts
            LIMIT {int(n_orders * 2)}
            """,
            conn,
        )
        conn.close()
    except Exception:
        pq = DATA_DIR.parent / "not_in_task" / "orders_60d.parquet"
        df = pd.read_parquet(pq)
        df = df[(df["hub_id"] == hub_id) & (df["sim_day"] == 50)].head(n_orders * 2)

    df = df.sample(n=min(n_orders, len(df)), random_state=seed).reset_index(drop=True)
    n = len(df)

    coords: List[Tuple[float, float]] = [(hub["lat"], hub["lon"])] + list(
        zip(df["lat"].astype(float), df["lon"].astype(float))
    )

    engine = RoutingEngine()
    # Restrict OSM graph to local bounding box around hub + orders for fast exact Dijkstra
    lats = [c[0] for c in coords]
    lons = [c[1] for c in coords]
    pad = 0.025
    sub_nodes = [
        nid for nid, d in engine.graph.nodes(data=True)
        if (min(lats) - pad <= d["y"] <= max(lats) + pad) and (min(lons) - pad <= d["x"] <= max(lons) + pad)
    ]
    if len(sub_nodes) > 500:
        sub_g = engine.graph.subgraph(sub_nodes).copy()
        engine = RoutingEngine(graph=sub_g)
    dur_df, dist_df = engine.travel_time_matrix(coords, coords)
    dist_m = np.rint(dist_df.to_numpy(dtype=float) * 1000.0).astype(int)
    # Realistic Lahore urban speed adjustment (peak/intersection factor)
    dur_min = np.maximum(1, np.rint(dur_df.to_numpy(dtype=float) * 1.25)).astype(int)
    np.fill_diagonal(dist_m, 0)
    np.fill_diagonal(dur_min, 0)

    # Parcel weights (0.8 - 2.6 kg, avg ~1.4 kg -> 15-18 stops fits 25 kg bike limit)
    weights = np.zeros(n + 1, dtype=int)
    weights[1:] = rng.choice([1, 1, 2, 2, 3], size=n, p=[0.35, 0.25, 0.20, 0.12, 0.08])

    service_min = np.zeros(n + 1, dtype=int)
    service_min[1:] = rng.integers(3, 6, size=n)

    # Shift: 09:00 (t=0) to 17:00 (t=480)
    # Express "before 1 pm" = tw_end 240 (13:00); ~20% of orders are express
    tw_start = np.zeros(n + 1, dtype=int)
    tw_end = np.full(n + 1, 480, dtype=int)
    is_express = np.zeros(n + 1, dtype=bool)
    express_idx = rng.choice(np.arange(1, n + 1), size=max(3, int(0.20 * n)), replace=False)
    is_express[express_idx] = True
    tw_end[express_idx] = 240  # Must arrive before 1:00 PM

    # Pickup-Delivery Pairs (4 C2C / merchant pickup -> dropoff pairs)
    pdp_pairs: List[Tuple[int, int]] = []
    avail = [i for i in range(1, n + 1) if not is_express[i]]
    for k in range(4):
        if len(avail) >= 2:
            p, d = int(avail[2 * k]), int(avail[2 * k + 1])
            weights[p] = 1
            weights[d] = 0  # pickup adds 1 kg, dropoff releases it or net <= 25 kg
            tw_end[p] = 260
            tw_end[d] = 440
            pdp_pairs.append((p, d))

    # COD Risk & Confirmation Gate
    cod_risk = np.zeros(n + 1, dtype=float)
    cod_risk[1:] = np.where(
        df["is_cod"].to_numpy(),
        np.clip(rng.beta(1.5, 6.0, size=n) + np.where(df["order_value_pkr"].to_numpy() > 5000, 0.25, 0.0), 0.02, 0.95),
        0.0,
    )
    # ~70% of high-risk COD (>0.65) confirm via WhatsApp/OTP; unconfirmed ones are held
    cod_confirmed = np.ones(n + 1, dtype=bool)
    high_risk = np.where(cod_risk >= 0.65)[0]
    for idx in high_risk:
        if rng.random() < 0.35:
            cod_confirmed[idx] = False

    return VRPInstance(
        hub_id=hub["hub_id"],
        hub_name=hub["name"],
        coords=coords,
        distance_m=dist_m,
        duration_min=dur_min,
        weights_kg=weights,
        service_min=service_min,
        tw_start_min=tw_start,
        tw_end_min=tw_end,
        is_express=is_express,
        cod_risk_score=cod_risk,
        cod_confirmed=cod_confirmed,
        pickup_delivery_pairs=pdp_pairs,
        num_vehicles=num_vehicles,
        vehicle_capacity_kg=25,
        shift_end_min=480,
        break_window=(240, 270),
        zones=["Depot"] + df["zone"].astype(str).tolist(),
        order_ids=["DEPOT"] + df["order_id"].astype(str).tolist(),
    )
