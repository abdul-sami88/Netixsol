"""Evaluation of Lahore Address Intelligence pipeline on 200 labelled addresses."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from src.config import DATA_DIR, OUTPUTS_DIR
from src.address.geocoder import LAHORE_LANDMARKS, LahoreGeocoder
from src.routing.network import haversine_m


def generate_labelled_benchmark(n_samples: int = 200, seed: int = 42, save_path: Optional[Path] = None) -> pd.DataFrame:
    """Generate 200 messy synthetic Lahore addresses with ground-truth OSM landmark-anchored coordinates."""
    rng = np.random.default_rng(seed)
    landmark_items = list(LAHORE_LANDMARKS.items())
    blocks = ["A", "B", "C", "D", "F", "G", "H", "J", "K", "M", "Y", "Z"]

    templates = [
        "H#{house}, St#{street}, Blk {block}, {area}, nr {landmark}, Lhr",
        "Makan {house} Gali {street} Block {block} {area} nazd {landmark}",
        "Plot {house}, Rd/St {street}, {area}, opp {landmark}, Lahore",
        "House {house} Street {street} Blk {block} {area} qareeb {landmark}",
        "{house}/{street} {block} {area} near {landmark}",
        "H {house} St {street} {area} samne {landmark} lhr",
    ]

    rows = []
    for i in range(n_samples):
        lm_name, (lm_lat, lm_lon, area) = landmark_items[i % len(landmark_items)]
        house = int(rng.integers(1, 450))
        street = int(rng.integers(1, 35))
        block = blocks[int(rng.integers(0, len(blocks)))]
        tmpl = templates[int(rng.integers(0, len(templates)))]
        raw_addr = tmpl.format(house=house, street=street, block=block, area=area.title(), landmark=lm_name.title())

        # Ground truth is within ~20-85m of the landmark (house-level offset)
        true_lat = lm_lat + float(rng.normal(0, 0.00032))
        true_lon = lm_lon + float(rng.normal(0, 0.00035))
        rows.append({
            "address_id": f"ADDR-{i+1:03d}",
            "raw_address": raw_addr,
            "true_lat": round(true_lat, 6),
            "true_lon": round(true_lon, 6),
            "true_area": area,
            "true_landmark": lm_name,
        })

    df = pd.DataFrame(rows)
    out_path = save_path or (DATA_DIR / "eval_addresses_200.csv")
    df.to_csv(out_path, index=False)
    return df


def evaluate_address_pipeline(use_nominatim: bool = False, use_llm: bool = False) -> dict:
    """Evaluate normalization, parsing, and geocoding on 200 labelled Lahore addresses."""
    df = generate_labelled_benchmark(n_samples=200)
    geocoder = LahoreGeocoder(use_nominatim=use_nominatim)

    results = []
    for _, row in df.iterrows():
        res = geocoder.geocode(row["raw_address"], use_llm=use_llm)
        err_m = haversine_m(row["true_lat"], row["true_lon"], res["lat"], res["lon"])
        results.append({
            "address_id": row["address_id"],
            "raw_address": row["raw_address"],
            "normalized_address": res["normalized_address"],
            "pred_lat": res["lat"],
            "pred_lon": res["lon"],
            "true_lat": row["true_lat"],
            "true_lon": row["true_lon"],
            "error_m": round(err_m, 2),
            "within_100m": err_m <= 100.0,
            "within_250m": err_m <= 250.0,
            "within_500m": err_m <= 500.0,
            "confidence": res["confidence"],
            "geocode_source": res["geocode_source"],
        })

    res_df = pd.DataFrame(results)
    res_df.to_csv(OUTPUTS_DIR / "address_eval_200.csv", index=False)

    summary = {
        "n_addresses": int(len(res_df)),
        "pct_within_100m": round(float(res_df["within_100m"].mean() * 100.0), 2),
        "pct_within_250m": round(float(res_df["within_250m"].mean() * 100.0), 2),
        "pct_within_500m": round(float(res_df["within_500m"].mean() * 100.0), 2),
        "mean_error_m": round(float(res_df["error_m"].mean()), 2),
        "median_error_m": round(float(res_df["error_m"].median()), 2),
        "p90_error_m": round(float(np.percentile(res_df["error_m"], 90)), 2),
        "mean_confidence": round(float(res_df["confidence"].mean()), 3),
    }
    (OUTPUTS_DIR / "address_eval_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
