"""H3 hexagonal spatial indexing and aggregation for Lahore last-mile logistics."""

from __future__ import annotations

import json
from typing import Dict, List

import h3
import numpy as np
import pandas as pd

from src.config import H3_RESOLUTION, H3_FINE_RESOLUTION


def explain_h3_resolution() -> Dict[str, dict]:
    """Return quantitative justification for choosing H3 Resolution 8 (primary) and 9 (micro)."""
    return {
        "res_7": {
            "avg_area_km2": 5.161,
            "avg_edge_m": 1220.6,
            "verdict": "Too coarse — merges distinct Lahore neighborhoods (e.g., Gulberg & Model Town), hiding street-level bottlenecks.",
        },
        "res_8": {
            "avg_area_km2": 0.737,
            "avg_edge_m": 461.4,
            "verdict": "SELECTED (Primary Dispatch) — matches Lahore block/sector scale (~0.74 km^2); ~40-50 orders/cell/day at 25k/day with ~1.3 riders/cell.",
        },
        "res_9": {
            "avg_area_km2": 0.105,
            "avg_edge_m": 174.4,
            "verdict": "SECONDARY (Micro-Hotspots) — captures street/bazaar-level COD refusal and late-delivery clusters.",
        },
    }


def latlon_to_h3(lat: float, lon: float, res: int = H3_RESOLUTION) -> str:
    """Convert WGS84 lat/lon to H3 cell ID (h3 v4 API)."""
    return h3.latlng_to_cell(float(lat), float(lon), int(res))


def index_dataframe_h3(
    df: pd.DataFrame,
    lat_col: str = "lat",
    lon_col: str = "lon",
    res: int = H3_RESOLUTION,
    include_fine: bool = True,
) -> pd.DataFrame:
    """Add H3 cell index columns to a DataFrame containing lat/lon coordinates."""
    out = df.copy()
    out[f"h3_res{res}"] = [
        h3.latlng_to_cell(float(la), float(lo), res)
        for la, lo in zip(out[lat_col].to_numpy(), out[lon_col].to_numpy())
    ]
    if include_fine and H3_FINE_RESOLUTION != res:
        out[f"h3_res{H3_FINE_RESOLUTION}"] = [
            h3.latlng_to_cell(float(la), float(lo), H3_FINE_RESOLUTION)
            for la, lo in zip(out[lat_col].to_numpy(), out[lon_col].to_numpy())
        ]
    return out


def aggregate_orders_by_h3(
    orders_df: pd.DataFrame,
    h3_col: str = f"h3_res{H3_RESOLUTION}",
) -> pd.DataFrame:
    """Aggregate order volume, delivery time, late rate, and COD refusal rate per H3 cell."""
    agg = (
        orders_df.groupby(h3_col, as_index=False)
        .agg(
            order_count=("order_id", "count"),
            avg_delivery_min=("actual_delivery_min", "mean"),
            p90_delivery_min=("actual_delivery_min", lambda s: float(np.percentile(s, 90))),
            late_rate=("is_late", "mean"),
            cod_refusal_rate=("is_cod_refused", "mean"),
            avg_distance_km=("road_distance_km", "mean"),
        )
        .sort_values("order_count", ascending=False)
        .reset_index(drop=True)
    )
    centroids = [h3.cell_to_latlng(c) for c in agg[h3_col]]
    agg["center_lat"] = [c[0] for c in centroids]
    agg["center_lon"] = [c[1] for c in centroids]
    return agg


def h3_cells_to_geojson(
    agg_df: pd.DataFrame,
    h3_col: str = f"h3_res{H3_RESOLUTION}",
) -> dict:
    """Convert aggregated H3 DataFrame into a GeoJSON FeatureCollection for Folium/Kepler."""
    features: List[dict] = []
    for _, row in agg_df.iterrows():
        cell = row[h3_col]
        # h3.cell_to_boundary returns [(lat, lon), ...]; GeoJSON expects [lon, lat]
        boundary = h3.cell_to_boundary(cell)
        coords = [[lon, lat] for lat, lon in boundary]
        coords.append(coords[0])
        props = {
            k: (float(v) if isinstance(v, (np.floating, float)) else int(v) if isinstance(v, (np.integer, int)) else str(v))
            for k, v in row.items()
        }
        features.append({
            "type": "Feature",
            "id": cell,
            "geometry": {"type": "Polygon", "coordinates": [coords]},
            "properties": props,
        })
    return {"type": "FeatureCollection", "features": features}
