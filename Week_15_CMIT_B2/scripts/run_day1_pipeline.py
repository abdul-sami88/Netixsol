"""End-to-end Day 1 orchestrator for RaftarExpress Lahore Logistics Platform."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import HUBS, OUTPUTS_DIR
from src.routing import RoutingEngine, compare_straight_vs_road
from src.indexing import explain_h3_resolution
from src.address import evaluate_address_pipeline
from src.data_gen import generate_orders_60d
from src.db import load_to_postgis_or_duckdb
from src.eda import run_geospatial_eda


def main() -> None:
    print("=== [1/5] Road Network & Routing Engine (Lahore OSMnx / OSRM) ===")
    engine = RoutingEngine()
    print(f"Routing backend active: {'OSRM' if engine.osrm_available else 'OSMnx + NetworkX'}")
    comp_df = compare_straight_vs_road(engine, n_pairs=200)
    print(
        f"Straight-line vs Road: mean straight={comp_df['straight_line_km'].mean():.2f} km, "
        f"mean road={comp_df['road_distance_km'].mean():.2f} km, "
        f"mean circuity={comp_df['circuity_factor'].mean():.3f}x"
    )

    hub_coords = [(h["lat"], h["lon"]) for h in HUBS]
    hub_labels = [h["hub_id"] for h in HUBS]
    dur_mat, dist_mat = engine.travel_time_matrix(hub_coords, hub_coords, hub_labels, hub_labels)
    dur_mat.to_csv(OUTPUTS_DIR / "hub_travel_time_matrix_min.csv")
    dist_mat.to_csv(OUTPUTS_DIR / "hub_distance_matrix_km.csv")

    print("\n=== [2/5] H3 Indexing Resolution Justification ===")
    print(json.dumps(explain_h3_resolution(), indent=2))

    print("\n=== [3/5] Address Intelligence Pipeline & 200-Address Evaluation ===")
    addr_summary = evaluate_address_pipeline(use_nominatim=True, use_llm=True)
    print(json.dumps(addr_summary, indent=2))

    print("\n=== [4/5] 60-Day Synthetic Data Generator & PostGIS/DuckDB Load ===")
    orders_df, riders_df, hubs_df = generate_orders_60d()
    db_res = load_to_postgis_or_duckdb(orders_df, riders_df, hubs_df)
    print(json.dumps(db_res, indent=2))

    print("\n=== [5/5] Geospatial EDA & Map Generation ===")
    eda_summary = run_geospatial_eda(orders_df, riders_df, hubs_df)
    print(json.dumps(eda_summary, indent=2))


if __name__ == "__main__":
    main()
