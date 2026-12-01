"""Non-circular evaluation of Lahore Address Intelligence on 200 unseen OSM POIs/streets."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from src.config import DATA_DIR, OUTPUTS_DIR
from src.address.geocoder import LAHORE_LANDMARKS, LahoreGeocoder
from src.routing.network import haversine_m


def _extract_unseen_osm_pois(n_samples: int = 200, seed: int = 42) -> list[tuple[str, float, float]]:
    """Extract real named POIs/streets from Lahore_spatial_data.osm.pbf, excluding LAHORE_LANDMARKS."""
    pbf_candidates = sorted((DATA_DIR / "osrm").glob("*.osm.pbf"))
    if not pbf_candidates:
        raise FileNotFoundError("No .osm.pbf found in data/osrm/ to build unseen OSM benchmark.")

    import osmium

    known_names = set(LAHORE_LANDMARKS.keys())
    pois: list[tuple[str, float, float]] = []
    seen_names: set[str] = set()

    class _POIHandler(osmium.SimpleHandler):
        def node(self, n):
            if not n.location.valid():
                return
            name = n.tags.get("name")
            if not name or len(name) < 5 or len(name) > 45:
                return
            # Keep ASCII-friendly names that are real POIs (amenity, shop, healthcare, leisure, tourism)
            if not any(k in n.tags for k in ("amenity", "shop", "healthcare", "leisure", "tourism")):
                return
            if not name.isascii():
                return
            low = name.lower().strip()
            if low in seen_names or any(k in low or low in k for k in known_names):
                return
            seen_names.add(low)
            pois.append((name.strip(), float(n.location.lat), float(n.location.lon)))

    _POIHandler().apply_file(str(pbf_candidates[0]), locations=False)
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(pois), size=min(n_samples, len(pois)), replace=False)
    return [pois[int(i)] for i in idx]


def generate_labelled_benchmark(n_samples: int = 200, seed: int = 42, save_path: Optional[Path] = None) -> pd.DataFrame:
    """Generate 200 messy Lahore addresses anchored to UNSEEN real OSM POIs (non-circular)."""
    rng = np.random.default_rng(seed)
    unseen_pois = _extract_unseen_osm_pois(n_samples=n_samples, seed=seed)

    templates = [
        "H#{house}, St#{street}, nr {landmark}, Lhr",
        "Makan {house} Gali {street} nazd {landmark} Lahore",
        "Plot {house}, St {street}, opp {landmark}, Lahore",
        "House {house} Street {street} qareeb {landmark} lhr",
        "{house}/{street} near {landmark}, Lahore",
        "H {house} St {street} samne {landmark} lhr",
    ]

    rows = []
    for i, (poi_name, poi_lat, poi_lon) in enumerate(unseen_pois):
        house = int(rng.integers(1, 350))
        street = int(rng.integers(1, 30))
        tmpl = templates[int(rng.integers(0, len(templates)))]
        raw_addr = tmpl.format(house=house, street=street, landmark=poi_name)

        # Ground truth is within ~15-60m of the unseen OSM POI
        true_lat = poi_lat + float(rng.normal(0, 0.00025))
        true_lon = poi_lon + float(rng.normal(0, 0.00028))
        rows.append({
            "address_id": f"ADDR-{i+1:03d}",
            "raw_address": raw_addr,
            "true_lat": round(true_lat, 6),
            "true_lon": round(true_lon, 6),
            "unseen_osm_poi": poi_name,
        })

    df = pd.DataFrame(rows)
    out_path = save_path or (DATA_DIR / "eval_addresses_200.csv")
    df.to_csv(out_path, index=False)
    return df


def evaluate_address_pipeline(use_nominatim: bool = True, use_llm: bool = True) -> dict:
    """Evaluate normalization, parsing, and geocoding on 200 unseen OSM Lahore addresses."""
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
        "benchmark_type": "unseen_osm_pois_non_circular",
        "n_addresses": int(len(res_df)),
        "pct_within_100m": round(float(res_df["within_100m"].mean() * 100.0), 2),
        "pct_within_250m": round(float(res_df["within_250m"].mean() * 100.0), 2),
        "pct_within_500m": round(float(res_df["within_500m"].mean() * 100.0), 2),
        "mean_error_m": round(float(res_df["error_m"].mean()), 2),
        "median_error_m": round(float(res_df["error_m"].median()), 2),
        "p90_error_m": round(float(np.percentile(res_df["error_m"], 90)), 2),
        "mean_confidence": round(float(res_df["confidence"].mean()), 3),
        "source_breakdown": res_df["geocode_source"].value_counts().to_dict(),
    }
    (OUTPUTS_DIR / "address_eval_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
