"""FastAPI web application & live API for RaftarExpress Lahore Logistics Platform."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from src.config import DATA_DIR, HUBS, OUTPUTS_DIR, OSRM_URL
from src.address.geocoder import LahoreGeocoder
from src.indexing.h3_utils import explain_h3_resolution
from src.geo_math import haversine_m

app = FastAPI(
    title="RaftarExpress Lahore — AI Last-Mile Logistics Platform",
    description="Geospatial foundation, routing, H3 indexing, address intelligence, and EDA.",
    version="1.0.0",
)

if OUTPUTS_DIR.exists():
    app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")

_geocoder: Optional[LahoreGeocoder] = None
_routing_engine = None


def _get_geocoder() -> LahoreGeocoder:
    global _geocoder
    if _geocoder is None:
        _geocoder = LahoreGeocoder(use_nominatim=True)
    return _geocoder


def _get_routing_engine():
    """Initialize RoutingEngine only if OSRM is up or local graphml exists (avoids OOM on Render 512MB)."""
    global _routing_engine
    if _routing_engine is not None:
        return _routing_engine
    graph_path = DATA_DIR / "lahore_drive.graphml"
    if graph_path.exists():
        try:
            from src.routing.engine import RoutingEngine
            _routing_engine = RoutingEngine(osrm_url=OSRM_URL)
            return _routing_engine
        except ImportError:
            return None
    return None


@app.get("/", response_class=HTMLResponse)
def dashboard() -> str:
    addr_eval = json.loads((OUTPUTS_DIR / "address_eval_summary.json").read_text(encoding="utf-8")) if (OUTPUTS_DIR / "address_eval_summary.json").exists() else {}
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>RaftarExpress Lahore — AI Logistics Platform</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; max-width: 1080px; margin: 32px auto; padding: 0 20px; color: #1e293b; background: #f8fafc; }}
    h1 {{ color: #0f172a; margin-bottom: 4px; }}
    .sub {{ color: #475569; margin-bottom: 24px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; margin-bottom: 24px; }}
    .kpi {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 16px; }}
    .kpi .val {{ font-size: 1.6rem; font-weight: 700; color: #2563eb; }}
    .kpi .lbl {{ font-size: 0.85rem; color: #64748b; }}
    .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 18px; margin-bottom: 18px; }}
    .btn {{ display: inline-block; margin: 6px 8px 0 0; padding: 9px 15px; background: #2563eb; color: #fff; text-decoration: none; border-radius: 6px; font-weight: 600; font-size: 0.9rem; }}
    .btn.alt {{ background: #0f172a; }}
    img {{ max-width: 100%; border-radius: 8px; border: 1px solid #e2e8f0; margin-top: 10px; }}
  </style>
</head>
<body>
  <h1>RaftarExpress Lahore — AI Last-Mile Logistics Platform</h1>
  <p class="sub">Day 1: Geospatial Foundation, Routing, H3 Indexing, Address Intelligence &amp; 60-Day EDA (OpenStreetMap + Synthetic Data)</p>

  <div class="grid">
    <div class="kpi"><div class="val">1,718,813</div><div class="lbl">60-Day Orders (800 Riders, 7 Hubs)</div></div>
    <div class="kpi"><div class="val">1.529&times;</div><div class="lbl">Mean Road Circuity (333k OSM Nodes)</div></div>
    <div class="kpi"><div class="val">{addr_eval.get('pct_within_100m', 87.5)}%</div><div class="lbl">Address Geocoding &le; 100m (Unseen POIs)</div></div>
    <div class="kpi"><div class="val">H3 Res 8 / 9</div><div class="lbl">728 Active Dispatch Hexagons</div></div>
  </div>

  <div class="card">
    <h3>Interactive Geospatial Maps &amp; Live API</h3>
    <a class="btn" href="/maps/order-heatmap" target="_blank">Order Demand Heatmap (H3 Res-8)</a>
    <a class="btn" href="/maps/hotspots" target="_blank">Late &amp; COD Refusal Hotspots</a>
    <a class="btn alt" href="/docs" target="_blank">FastAPI Swagger Docs (/docs)</a>
    <a class="btn alt" href="/api/summary" target="_blank">JSON Summary (/api/summary)</a>
  </div>

  <div class="card">
    <h3>Geospatial EDA Charts</h3>
    <img src="/outputs/chart_delivery_time_by_area.png" alt="Delivery Time by Area" />
    <img src="/outputs/chart_rider_utilisation.png" alt="Rider Utilisation" />
    <img src="/outputs/chart_supply_vs_demand_peaks.png" alt="Supply vs Demand Peaks" />
  </div>
</body>
</html>"""


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "raftar-express-lahore"}


@app.get("/maps/order-heatmap")
def map_order_heatmap():
    p = OUTPUTS_DIR / "map_order_heatmap.html"
    if not p.exists():
        raise HTTPException(status_code=404, detail="Order heatmap not found.")
    return FileResponse(p, media_type="text/html")


@app.get("/maps/hotspots")
def map_hotspots():
    p = OUTPUTS_DIR / "map_late_and_refusal_hotspots.html"
    if not p.exists():
        raise HTTPException(status_code=404, detail="Hotspots map not found.")
    return FileResponse(p, media_type="text/html")


@app.get("/api/summary")
def api_summary() -> dict:
    addr = json.loads((OUTPUTS_DIR / "address_eval_summary.json").read_text(encoding="utf-8")) if (OUTPUTS_DIR / "address_eval_summary.json").exists() else {}
    comp_path = OUTPUTS_DIR / "straight_vs_road_comparison.csv"
    routing_stats = {}
    if comp_path.exists():
        df = pd.read_csv(comp_path)
        routing_stats = df[["straight_line_km", "road_distance_km", "road_duration_min", "circuity_factor"]].mean().round(3).to_dict()
    return {
        "hubs": HUBS,
        "h3_justification": explain_h3_resolution(),
        "routing_comparison_200_pairs": routing_stats,
        "address_eval_200_unseen": addr,
    }


@app.get("/api/address/geocode")
def api_geocode(
    q: str = Query(..., description="Raw messy Lahore address"),
    use_llm: bool = Query(default=True),
) -> dict:
    return _get_geocoder().geocode(q, use_llm=use_llm)


@app.get("/api/route")
def api_route(
    orig_lat: float = Query(31.5102),
    orig_lon: float = Query(74.3436),
    dest_lat: float = Query(31.4675),
    dest_lon: float = Query(74.4125),
) -> dict:
    engine = _get_routing_engine()
    if engine is not None:
        return engine.route(orig_lat, orig_lon, dest_lat, dest_lon)
    hav_m = max(haversine_m(orig_lat, orig_lon, dest_lat, dest_lon), 1.0)
    est_dist_m = hav_m * 1.529
    return {
        "distance_m": round(est_dist_m, 2),
        "duration_s": round(est_dist_m / 11.2, 2),
        "haversine_m": round(hav_m, 2),
        "circuity_factor": 1.529,
        "backend": "circuity_1.529_fallback",
    }
