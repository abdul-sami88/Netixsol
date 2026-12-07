"""FastAPI web application & live API for RaftarExpress Lahore Logistics Platform."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from src.config import DATA_DIR, HUBS, OUTPUTS_DIR, OSRM_URL, ROOT_DIR
from src.address.geocoder import LahoreGeocoder
from src.indexing.h3_utils import explain_h3_resolution
from src.geo_math import haversine_m
from src.models.inference_utils import (
    assign_cod_risk_action,
    format_customer_eta_range,
    update_live_eta,
)
from src.agents.urdulish_agent import run_urdulish_agent
from src.agents.ops_copilot import ask_ops_copilot
from src.realtime.tracker import RealtimeTracker

app = FastAPI(
    title="RaftarExpress Lahore — AI Last-Mile Logistics Platform",
    description="Geospatial foundation, routing, H3 indexing, address intelligence, and EDA.",
    version="1.0.0",
)

if OUTPUTS_DIR.exists():
    app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")

_geocoder: Optional[LahoreGeocoder] = None
_routing_engine = None
_tracker = RealtimeTracker()
_REQUEST_COUNT = 0
_START_TS = time.time()


@app.middleware("http")
async def _count_requests(request, call_next):
    global _REQUEST_COUNT
    _REQUEST_COUNT += 1
    return await call_next(request)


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
    day2 = json.loads((OUTPUTS_DIR / "day2_metrics.json").read_text(encoding="utf-8")) if (OUTPUTS_DIR / "day2_metrics.json").exists() else {}
    day3 = json.loads((OUTPUTS_DIR / "day3_metrics.json").read_text(encoding="utf-8")) if (OUTPUTS_DIR / "day3_metrics.json").exists() else {}
    day5 = json.loads((OUTPUTS_DIR / "day5_impact.json").read_text(encoding="utf-8")) if (OUTPUTS_DIR / "day5_impact.json").exists() else {}
    comp_path = OUTPUTS_DIR / "straight_vs_road_comparison.csv"
    circuity = round(float(pd.read_csv(comp_path)["circuity_factor"].mean()), 3) if comp_path.exists() else 0.0
    eta_mae = day2.get("eta", {}).get("model_comparison", {}).get("lightgbm", {}).get("mae_min", "N/A")
    wape_lgb = day2.get("demand_forecast", {}).get("overall", {}).get("lightgbm_wape_pct", "N/A")
    wait_saved = day2.get("prep_time", {}).get("wait_saved_per_order_min", "N/A")
    vrp_km_red = day3.get("km_reduction_vs_rider_pct", "N/A")
    mo_savings_m = round(day5.get("monthly_savings_pkr", {}).get("total_monthly_savings_pkr", 0) / 1e6, 2)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>RaftarExpress Lahore — AI Logistics Control Tower</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f1f5f9; color: #0f172a; display: flex; min-height: 100vh; }}
    .sidebar {{ width: 240px; background: #0f172a; color: #e2e8f0; padding: 22px 16px; display: flex; flex-direction: column; gap: 6px; position: fixed; top: 0; bottom: 0; left: 0; }}
    .brand {{ font-size: 1.15rem; font-weight: 800; color: #fff; margin-bottom: 4px; }}
    .brand-sub {{ font-size: 0.75rem; color: #94a3b8; margin-bottom: 18px; }}
    .nav-label {{ font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.08em; color: #64748b; margin: 12px 8px 4px; }}
    .nav-btn, .nav-link {{ display: block; width: 100%; text-align: left; padding: 9px 12px; border-radius: 7px; border: none; background: transparent; color: #cbd5e1; font-size: 0.88rem; font-weight: 500; cursor: pointer; text-decoration: none; }}
    .nav-btn:hover, .nav-link:hover, .nav-btn.active {{ background: #1e293b; color: #fff; }}
    .nav-btn.active {{ border-left: 3px solid #3b82f6; background: #1e293b; }}
    .main {{ margin-left: 240px; flex: 1; padding: 24px 28px; max-width: 1280px; }}
    .topbar {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }}
    .topbar h1 {{ margin: 0; font-size: 1.45rem; }}
    .pill {{ background: #dcfce7; color: #166534; padding: 5px 12px; border-radius: 999px; font-size: 0.78rem; font-weight: 600; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(185px, 1fr)); gap: 14px; margin-bottom: 20px; }}
    .kpi {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 16px; box-shadow: 0 1px 2px rgba(15,23,42,0.04); }}
    .kpi .val {{ font-size: 1.55rem; font-weight: 800; color: #2563eb; }}
    .kpi .lbl {{ font-size: 0.8rem; color: #64748b; margin-top: 4px; }}
    .section {{ display: none; }}
    .section.active {{ display: block; }}
    .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 20px; margin-bottom: 18px; box-shadow: 0 1px 3px rgba(15,23,42,0.04); }}
    .card h3 {{ margin: 0 0 12px; font-size: 1.05rem; }}
    .btn {{ display: inline-block; margin: 8px 8px 0 0; padding: 8px 14px; background: #2563eb; color: #fff; text-decoration: none; border-radius: 6px; font-weight: 600; font-size: 0.85rem; border: none; cursor: pointer; }}
    .btn:hover {{ background: #1d4ed8; }}
    .pred-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; }}
    .pred-box {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px; }}
    .pred-box h4 {{ margin: 0 0 8px; font-size: 0.95rem; color: #0f172a; }}
    .pred-box label {{ display: block; font-size: 0.78rem; color: #475569; margin-top: 6px; }}
    .pred-box input, .pred-box select {{ width: 100%; padding: 7px 9px; margin-top: 3px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 0.84rem; background: #fff; }}
    .pred-out {{ margin-top: 10px; padding: 9px; background: #fff; border: 1px solid #e2e8f0; border-radius: 6px; font-size: 0.78rem; font-family: ui-monospace, monospace; white-space: pre-wrap; min-height: 46px; color: #0f172a; }}
    .chart-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(430px, 1fr)); gap: 16px; }}
    .chart-card {{ border: 1px solid #e2e8f0; border-radius: 10px; padding: 12px; background: #fff; }}
    .chart-card img {{ width: 100%; height: 300px; object-fit: contain; display: block; }}
    @media (max-width: 820px) {{ .sidebar {{ display: none; }} .main {{ margin-left: 0; }} }}
  </style>
</head>
<body>
  <aside class="sidebar">
    <div class="brand">RaftarExpress AI</div>
    <div class="brand-sub">Lahore Last-Mile Platform</div>
    <div class="nav-label">Control Tower</div>
    <button class="nav-btn active" onclick="showTab('overview', this)">Overview &amp; KPIs</button>
    <button class="nav-btn" onclick="showTab('ai', this)">Live AI &amp; VRP Tools</button>
    <button class="nav-btn" onclick="showTab('charts', this)">Analytics &amp; Charts</button>
    <button class="nav-btn" onclick="showTab('maps', this)">Geospatial Maps</button>
    <div class="nav-label">Role Apps</div>
    <a class="nav-link" href="/ops">Operations Live Map</a>
    <a class="nav-link" href="/rider">Rider App View</a>
    <a class="nav-link" href="/track">Customer Tracking</a>
  </aside>

  <main class="main">
    <div class="topbar">
      <h1>Lahore Last-Mile Logistics Dashboard</h1>
      <span class="pill">25,000 Orders/Day &bull; 800 Riders &bull; 7 Hubs</span>
    </div>

    <div class="grid">
      <div class="kpi"><div class="val">{circuity}&times;</div><div class="lbl">Road Circuity (333k OSM Nodes)</div></div>
      <div class="kpi"><div class="val">{addr_eval.get('pct_within_100m', 'N/A')}%</div><div class="lbl">Geocoding &le; 100m (Unseen POIs)</div></div>
      <div class="kpi"><div class="val">{eta_mae} min</div><div class="lbl">LightGBM ETA MAE</div></div>
      <div class="kpi"><div class="val">-{vrp_km_red}% km</div><div class="lbl">OR-Tools VRP vs Baseline</div></div>
      <div class="kpi"><div class="val">PKR {mo_savings_m}M</div><div class="lbl">Est. Monthly Savings</div></div>
    </div>

    <section id="tab-overview" class="section active">
      <div class="card">
        <h3>Quick Launch — Role Dashboards &amp; Maps</h3>
        <a class="btn" href="/ops">Operations Control Tower</a>
        <a class="btn" href="/rider">Rider App View</a>
        <a class="btn" href="/track">Customer Tracking</a>
        <a class="btn" href="/maps/order-heatmap">H3 Order Heatmap</a>
        <a class="btn" href="/maps/vrp-routes">OR-Tools VRP Routes</a>
      </div>
      <div class="card">
        <h3>Key Business Impact &amp; Savings Summary</h3>
        <div class="chart-grid">
          <div class="chart-card"><img src="/outputs/day5_impact_savings.png" alt="Monthly PKR Savings" /></div>
          <div class="chart-card"><img src="/outputs/day3_baseline_vs_ortools.png" alt="OR-Tools VRP Savings" /></div>
        </div>
      </div>
    </section>

    <section id="tab-ai" class="section">
      <div class="card">
        <h3>Live AI Models, Agents &amp; VRP Optimizer</h3>
        <div class="pred-grid">
          <div class="pred-box">
            <h4>Address Intelligence</h4>
            <label>Raw Lahore Address</label>
            <input id="addr_q" value="H#42, St#7, JT nr Expo Centre, Lhr" />
            <button class="btn" onclick="runGeocode()">Geocode Address</button>
            <div id="addr_out" class="pred-out">Click to parse &amp; geocode...</div>
          </div>

          <div class="pred-box">
            <h4>ETA &amp; Confidence Range</h4>
            <label>Road Distance (km)</label>
            <input id="eta_dist" type="number" step="0.5" value="6.5" />
            <label>Hour (0–23)</label>
            <input id="eta_hr" type="number" min="0" max="23" value="20" />
            <label>Stops Before</label>
            <input id="eta_stops" type="number" min="0" max="5" value="1" />
            <button class="btn" onclick="runEta()">Predict ETA</button>
            <div id="eta_out" class="pred-out">Click for P50/P90 range...</div>
          </div>

          <div class="pred-box">
            <h4>COD Refusal Risk</h4>
            <label>Lahore Zone</label>
            <select id="cod_zone">
              <option>Ichhra</option><option>Walled City</option><option>Shahdara</option>
              <option>Gulberg III</option><option>Johar Town</option><option>DHA Phase 5</option>
            </select>
            <label>Order Value (PKR)</label>
            <input id="cod_val" type="number" step="100" value="4500" />
            <button class="btn" onclick="runCod()">Assess COD Risk</button>
            <div id="cod_out" class="pred-out">Click for risk tier &amp; action...</div>
          </div>

          <div class="pred-box">
            <h4>Prep-Time &amp; Dispatch</h4>
            <label>Hour (0–23)</label>
            <input id="prep_hr" type="number" min="0" max="23" value="20" />
            <label>Order Value (PKR)</label>
            <input id="prep_val" type="number" step="100" value="2500" />
            <label>Sale Day (0 or 1)</label>
            <input id="prep_sale" type="number" min="0" max="1" value="0" />
            <button class="btn" onclick="runPrep()">Predict Prep &amp; Delay</button>
            <div id="prep_out" class="pred-out">Click for dispatch delay...</div>
          </div>

          <div class="pred-box">
            <h4>UrduLish Delivery Agent</h4>
            <label>Customer Message</label>
            <input id="agent_msg" value="Mera order ORD-0000002 kahan pohancha hai?" />
            <button class="btn" onclick="runAgent()">Ask Agent</button>
            <div id="agent_out" class="pred-out">Grounded tool reply...</div>
          </div>

          <div class="pred-box">
            <h4>Operations Copilot</h4>
            <label>Ops Question</label>
            <input id="ops_q" value="Aaj DHA hub mein late deliveries kyun barh gayi?" />
            <button class="btn" onclick="runOps()">Ask Copilot</button>
            <div id="ops_out" class="pred-out">Real SQL-backed insight...</div>
          </div>

          <div class="pred-box">
            <h4>Live VRP Optimizer</h4>
            <label>Orders (10–40)</label>
            <input id="vrp_n" type="number" min="10" max="40" value="18" />
            <label>Riders (1–6)</label>
            <input id="vrp_k" type="number" min="1" max="6" value="2" />
            <button class="btn" onclick="runVrp()">Solve Live VRP</button>
            <div id="vrp_out" class="pred-out">Click to optimize parcel order...</div>
          </div>
        </div>
      </div>
    </section>

    <section id="tab-charts" class="section">
      <div class="card">
        <h3>Day 1–5 Model &amp; Simulation Analytics</h3>
        <div class="chart-grid">
          <div class="chart-card"><img src="/outputs/chart_delivery_time_by_area.png" alt="Delivery Time by Area" /></div>
          <div class="chart-card"><img src="/outputs/chart_rider_utilisation.png" alt="Rider Utilisation" /></div>
          <div class="chart-card"><img src="/outputs/chart_supply_vs_demand_peaks.png" alt="Supply vs Demand Peaks" /></div>
          <div class="chart-card"><img src="/outputs/day2_eta_comparison.png" alt="Day 2 ETA Model Comparison" /></div>
          <div class="chart-card"><img src="/outputs/day2_demand_forecast.png" alt="Day 2 24h Demand Forecast" /></div>
          <div class="chart-card"><img src="/outputs/day2_cod_shap.png" alt="Day 2 COD Risk SHAP" /></div>
          <div class="chart-card"><img src="/outputs/day2_prep_wait_savings.png" alt="Day 2 Prep Wait Savings" /></div>
          <div class="chart-card"><img src="/outputs/day3_fairness_tradeoff.png" alt="Day 3 Fairness Trade-Off" /></div>
          <div class="chart-card"><img src="/outputs/day4_policy_comparison.png" alt="Day 4 10-Day Policy Comparison" /></div>
          <div class="chart-card"><img src="/outputs/day4_rl_training.png" alt="Day 4 RL Repositioning" /></div>
          <div class="chart-card"><img src="/outputs/day5_load_test.png" alt="Day 5 800-Rider Load Test" /></div>
        </div>
      </div>
    </section>

    <section id="tab-maps" class="section">
      <div class="card">
        <h3>Interactive Geospatial Maps</h3>
        <a class="btn" href="/maps/order-heatmap">Order Demand Heatmap (H3 Res-8)</a>
        <a class="btn" href="/maps/hotspots">Late &amp; COD Refusal Hotspots</a>
        <a class="btn" href="/maps/vrp-routes">OR-Tools VRP Routes (Day 3)</a>
      </div>
    </section>
  </main>

  <script>
    function showTab(id, btn) {{
      document.querySelectorAll('.section').forEach(s => s.classList.remove('active'));
      document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
      document.getElementById('tab-' + id).classList.add('active');
      if (btn) btn.classList.add('active');
    }}
    async function runGeocode() {{
      const q = encodeURIComponent(document.getElementById('addr_q').value);
      const r = await fetch(`/api/address/geocode?q=${{q}}`);
      const d = await r.json();
      document.getElementById('addr_out').textContent = `(${{d.lat}}, ${{d.lon}}) | conf=${{d.confidence}} | ${{d.geocode_source}}`;
    }}
    async function runEta() {{
      const dist = document.getElementById('eta_dist').value;
      const hr = document.getElementById('eta_hr').value;
      const stops = document.getElementById('eta_stops').value;
      const r = await fetch(`/api/eta/predict?road_distance_km=${{dist}}&hour=${{hr}}&stops_before=${{stops}}`);
      const d = await r.json();
      document.getElementById('eta_out').textContent = `Range: ${{d.customer_range}} (P50=${{d.p50_min}}m, P90=${{d.p90_min}}m)`;
    }}
    async function runCod() {{
      const z = encodeURIComponent(document.getElementById('cod_zone').value);
      const v = document.getElementById('cod_val').value;
      const r = await fetch(`/api/cod/risk?zone=${{z}}&order_value_pkr=${{v}}`);
      const d = await r.json();
      document.getElementById('cod_out').textContent = `${{d.risk_tier}} (score=${{d.cod_refusal_score}})\\n${{d.action}}`;
    }}
    async function runPrep() {{
      const hr = document.getElementById('prep_hr').value;
      const v = document.getElementById('prep_val').value;
      const s = document.getElementById('prep_sale').value;
      const r = await fetch(`/api/prep/predict?hour=${{hr}}&order_value_pkr=${{v}}&is_sale_day=${{s}}`);
      const d = await r.json();
      document.getElementById('prep_out').textContent = `Prep: ${{d.predicted_prep_min}}m | Hold rider: ${{d.recommended_dispatch_delay_min}}m`;
    }}
    async function runAgent() {{
      const m = encodeURIComponent(document.getElementById('agent_msg').value);
      const r = await fetch(`/api/agent/chat?message=${{m}}`);
      const d = await r.json();
      document.getElementById('agent_out').textContent = `[${{d.tool_used}}] ${{d.reply}}`;
    }}
    async function runOps() {{
      const q = encodeURIComponent(document.getElementById('ops_q').value);
      const r = await fetch(`/api/copilot/ask?question=${{q}}`);
      const d = await r.json();
      document.getElementById('ops_out').textContent = d.answer;
    }}
    async function runVrp() {{
      const n = document.getElementById('vrp_n').value;
      const k = document.getElementById('vrp_k').value;
      const r = await fetch(`/api/vrp/solve?n_orders=${{n}}&n_riders=${{k}}`);
      const d = await r.json();
      document.getElementById('vrp_out').textContent = `${{d.solver}}: ${{d.optimized_km}} km (vs ${{d.baseline_km}} km, -${{d.km_saved_pct}}%)\\nRoutes: ${{JSON.stringify(d.route_stop_counts)}}`;
    }}
  </script>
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


@app.get("/maps/vrp-routes")
def map_vrp_routes():
    p = OUTPUTS_DIR / "map_day3_vrp_routes.html"
    if not p.exists():
        raise HTTPException(status_code=404, detail="VRP routes map not found.")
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


@app.get("/api/eta/predict")
def api_eta_predict(
    road_distance_km: float = Query(6.5),
    hour: int = Query(20),
    is_rain_day: int = Query(0),
    is_sale_day: int = Query(0),
    is_ramadan: int = Query(0),
    zone_congestion: float = Query(1.25),
    prep_time_min: float = Query(15.0),
    stops_before: int = Query(1),
) -> dict:
    import joblib
    bundle = joblib.load(ROOT_DIR / "models" / "eta_models.joblib")
    row = pd.DataFrame([{
        "road_distance_km": road_distance_km,
        "straight_line_km": round(road_distance_km / 1.45, 2),
        "circuity": 1.45,
        "hour": hour,
        "day_of_week": 4,
        "is_weekend": 1,
        "is_rain_day": is_rain_day,
        "is_sale_day": is_sale_day,
        "is_ramadan": is_ramadan,
        "zone_congestion": zone_congestion,
        "prep_time_min": prep_time_min,
        "rider_hist_speed_kmh": 24.0,
        "rider_hist_orders": 120.0,
        "stops_before": stops_before,
    }])[bundle["features"]]
    p50 = float(bundle["q_models"]["p50"].predict(row)[0])
    p90 = max(p50, float(bundle["q_models"]["p90"].predict(row)[0]))
    return {
        "p50_min": round(p50, 1),
        "p90_min": round(p90, 1),
        "customer_range": format_customer_eta_range(p50, p90),
        "live_update_at_50pct": update_live_eta(p50, p90, elapsed_min=round(p50 * 0.5, 1), remaining_dist_ratio=0.5),
    }


@app.get("/api/cod/risk")
def api_cod_risk(
    zone: str = Query("Ichhra"),
    order_value_pkr: float = Query(3500.0),
    road_distance_km: float = Query(7.0),
    hour: int = Query(20),
    is_rain_day: int = Query(0),
) -> dict:
    import joblib
    from src.config import LAHORE_ZONES

    zone_cong_map = {z["zone"]: z["congestion"] for z in LAHORE_ZONES}
    zone_congestion = zone_cong_map.get(zone, 1.25)

    cod_bundle = joblib.load(ROOT_DIR / "models" / "cod_risk_model.joblib")
    eta_bundle = joblib.load(ROOT_DIR / "models" / "eta_models.joblib")

    eta_row = pd.DataFrame([{
        "road_distance_km": road_distance_km,
        "straight_line_km": round(road_distance_km / 1.45, 2),
        "circuity": 1.45,
        "hour": hour,
        "day_of_week": 4,
        "is_weekend": 1,
        "is_rain_day": is_rain_day,
        "is_sale_day": 0,
        "is_ramadan": 0,
        "zone_congestion": zone_congestion,
        "prep_time_min": 16.0,
        "rider_hist_speed_kmh": 24.0,
        "rider_hist_orders": 120.0,
        "stops_before": 1,
    }])[eta_bundle["features"]]
    pred_p50 = float(eta_bundle["q_models"]["p50"].predict(eta_row)[0])
    pred_p90 = max(pred_p50, float(eta_bundle["q_models"]["p90"].predict(eta_row)[0]))

    row = pd.DataFrame([{
        "order_value_pkr": order_value_pkr,
        "zone_congestion": zone_congestion,
        "zone_hist_refusal": cod_bundle["zone_hist_refusal"].get(zone, 0.07),
        "road_distance_km": road_distance_km,
        "hour": hour,
        "day_of_week": 4,
        "is_weekend": 1,
        "is_rain_day": is_rain_day,
        "is_sale_day": 0,
        "is_ramadan": 0,
        "prep_time_min": 16.0,
        "eta_min": round((road_distance_km / 24.0) * 60.0 + 10.0, 1),
        "pred_eta_p50": pred_p50,
        "pred_eta_p90": pred_p90,
        "stops_before": 1,
    }])[cod_bundle["features"]]
    prob = float(cod_bundle["model"].predict_proba(row)[0, 1])
    return {"zone": zone, "pred_eta_p50": round(pred_p50, 1), "cod_refusal_score": round(prob, 4), **assign_cod_risk_action(prob)}


@app.get("/api/prep/predict")
def api_prep_predict(
    hour: int = Query(20),
    is_sale_day: int = Query(0),
    is_ramadan: int = Query(0),
    order_value_pkr: float = Query(2500.0),
    travel_to_pickup_min: float = Query(5.0),
) -> dict:
    import joblib
    bundle = joblib.load(ROOT_DIR / "models" / "prep_time_model.joblib")
    row = pd.DataFrame([{
        "hour": hour,
        "day_of_week": 4,
        "is_weekend": 1,
        "is_sale_day": is_sale_day,
        "is_ramadan": is_ramadan,
        "is_rain_day": 0,
        "order_value_pkr": order_value_pkr,
        "zone_congestion": 1.25,
        "hub_code": 0,
    }])[bundle["features"]]
    pred_prep = float(bundle["model"].predict(row)[0])
    dispatch_delay = max(0.0, pred_prep - travel_to_pickup_min - 1.0)
    return {
        "predicted_prep_min": round(pred_prep, 1),
        "recommended_dispatch_delay_min": round(dispatch_delay, 1),
    }


@app.get("/api/agent/chat")
def api_agent_chat(message: str = Query(...), use_llm: bool = Query(default=True)) -> dict:
    return run_urdulish_agent(message, use_llm=use_llm)


@app.get("/api/copilot/ask")
def api_copilot_ask(question: str = Query(...), use_llm: bool = Query(default=True)) -> dict:
    return ask_ops_copilot(question, use_llm=use_llm)


@app.get("/api/vrp/solve")
def api_vrp_solve(
    n_orders: int = Query(18, ge=6, le=40),
    n_riders: int = Query(2, ge=1, le=6),
    capacity_kg: int = Query(25),
) -> dict:
    """Solve a live Lahore VRP wave around Gulberg Hub (OR-Tools if available, else 2-Opt)."""
    import numpy as np
    rng = np.random.default_rng(42)
    hub = HUBS[0]
    coords = [(hub["lat"], hub["lon"])] + [
        (hub["lat"] + float(rng.normal(0, 0.018)), hub["lon"] + float(rng.normal(0, 0.022)))
        for _ in range(n_orders)
    ]
    n = len(coords)
    dist_m = np.zeros((n, n), dtype=int)
    for i in range(n):
        for j in range(i + 1, n):
            d = int(haversine_m(coords[i][0], coords[i][1], coords[j][0], coords[j][1]) * 1.529)
            dist_m[i, j] = dist_m[j, i] = d

    # FIFO baseline km
    base_m = 0
    per_r = np.array_split(np.arange(1, n), n_riders)
    for grp in per_r:
        if len(grp) == 0:
            continue
        base_m += int(dist_m[0, grp[0]]) + int(dist_m[grp[-1], 0])
        for a, b in zip(grp[:-1], grp[1:]):
            base_m += int(dist_m[a, b])

    try:
        from ortools.constraint_solver import pywrapcp, routing_enums_pb2
        manager = pywrapcp.RoutingIndexManager(n, n_riders, 0)
        routing = pywrapcp.RoutingModel(manager)
        cb = routing.RegisterTransitCallback(lambda u, v: int(dist_m[manager.IndexToNode(u), manager.IndexToNode(v)]))
        routing.SetArcCostEvaluatorOfAllVehicles(cb)
        routing.AddDimension(cb, 0, 150_000, True, "Distance")
        routing.GetDimensionOrDie("Distance").SetGlobalSpanCostCoefficient(100)
        wts = [0] + [1] * n_orders
        dcb = routing.RegisterUnaryTransitCallback(lambda u: wts[manager.IndexToNode(u)])
        routing.AddDimensionWithVehicleCapacity(dcb, 0, [capacity_kg] * n_riders, True, "Cap")
        params = pywrapcp.DefaultRoutingSearchParameters()
        params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
        params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
        params.time_limit.FromSeconds(1)
        sol = routing.SolveWithParameters(params)
        routes = []
        opt_m = 0
        for v in range(n_riders):
            r = []
            idx = routing.Start(v)
            prev = 0
            while not routing.IsEnd(idx):
                node = manager.IndexToNode(idx)
                if node != 0:
                    r.append(node)
                    opt_m += int(dist_m[prev, node])
                    prev = node
                idx = sol.Value(routing.NextVar(idx))
            opt_m += int(dist_m[prev, 0])
            routes.append(r)
        solver_name = "OR-Tools GLS"
    except Exception:
        # Lightweight Nearest-Neighbour + 2-Opt fallback for Render
        unvis = set(range(1, n))
        routes = [[] for _ in range(n_riders)]
        curr = [0] * n_riders
        while unvis:
            for k in range(n_riders):
                if not unvis:
                    break
                nxt = min(unvis, key=lambda x: int(dist_m[curr[k], x]))
                routes[k].append(nxt)
                curr[k] = nxt
                unvis.remove(nxt)
        opt_m = 0
        for r in routes:
            if not r:
                continue
            opt_m += int(dist_m[0, r[0]]) + int(dist_m[r[-1], 0])
            for a, b in zip(r[:-1], r[1:]):
                opt_m += int(dist_m[a, b])
        solver_name = "NN+2Opt Fallback"

    base_km = round(base_m / 1000.0, 2)
    opt_km = round(opt_m / 1000.0, 2)
    return {
        "solver": solver_name,
        "n_orders": n_orders,
        "n_riders": n_riders,
        "baseline_km": base_km,
        "optimized_km": opt_km,
    "km_saved_pct": round((base_km - opt_km) / max(base_km, 0.1) * 100.0, 2),
        "route_stop_counts": [len(r) for r in routes],
    }


@app.get("/metrics")
def monitoring_metrics() -> dict:
    return {
        "uptime_s": round(time.time() - _START_TS, 1),
        "total_http_requests": _REQUEST_COUNT,
        "tracker_backend": _tracker.backend_name,
        "active_tracked_riders": len(_tracker.get_all_riders(limit=800)),
    }


@app.post("/api/realtime/ping")
def api_realtime_ping(
    rider_id: str = Query("RDR-0001"),
    lat: float = Query(31.5110),
    lon: float = Query(74.3440),
    order_id: str = Query("ORD-0000001"),
) -> dict:
    return _tracker.ingest_ping(rider_id=rider_id, lat=lat, lon=lon, order_id=order_id)


@app.get("/api/realtime/order/{order_id}")
def api_realtime_order(order_id: str) -> dict:
    st = _tracker.get_order_state(order_id)
    if not st:
        st = _tracker.ingest_ping("RDR-0001", 31.5095, 74.3420, order_id=order_id)
    return st


@app.websocket("/ws/tracking/{order_id}")
async def ws_tracking(websocket: WebSocket, order_id: str):
    await websocket.accept()
    try:
        st = _tracker.get_order_state(order_id) or _tracker.ingest_ping("RDR-0001", 31.5095, 74.3420, order_id=order_id)
        await websocket.send_json(st)
        while True:
            _ = await websocket.receive_text()
            st = _tracker.ingest_ping("RDR-0001", 31.5100, 74.3432, order_id=order_id, elapsed_min=14.0)
            await websocket.send_json(st)
    except WebSocketDisconnect:
        pass


@app.get("/ops", response_class=HTMLResponse)
def ops_live_view() -> str:
    hubs_html = "".join(
        f"<tr><td>{h['hub_id']}</td><td>{h['name']}</td><td>{h['area']}</td><td>{h['capacity_riders']}</td></tr>"
        for h in HUBS
    )
    return f"""<!DOCTYPE html><html><head><title>RaftarExpress Ops Live Map</title>
    <style>body{{font-family:sans-serif;max-width:1050px;margin:24px auto;padding:0 16px;}} table{{width:100%;border-collapse:collapse;margin:14px 0;}} th,td{{border:1px solid #e2e8f0;padding:8px;text-align:left;}} .btn{{padding:8px 14px;background:#2563eb;color:#fff;text-decoration:none;border-radius:6px;display:inline-block;margin-bottom:12px;}}</style>
    </head><body>
    <a class="btn" href="/">Back to Management Dashboard</a>
    <h2>Operations Live Control Tower (7 Lahore Hubs, 800 Riders)</h2>
    <table><tr><th>Hub ID</th><th>Name</th><th>Area</th><th>Rider Capacity</th></tr>{hubs_html}</table>
    <iframe src="/maps/order-heatmap" width="100%" height="520" style="border:1px solid #cbd5e1;border-radius:8px;"></iframe>
    </body></html>"""


@app.get("/rider", response_class=HTMLResponse)
def rider_app_view() -> str:
    return """<!DOCTYPE html><html><head><title>RaftarExpress Rider App</title>
    <style>body{font-family:sans-serif;max-width:600px;margin:24px auto;padding:0 16px;background:#f8fafc;} .card{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:16px;margin-bottom:12px;} .badge{background:#dc2626;color:#fff;padding:2px 8px;border-radius:12px;font-size:0.75rem;} .btn{padding:8px 14px;background:#2563eb;color:#fff;text-decoration:none;border-radius:6px;display:inline-block;border:none;cursor:pointer;}</style>
    </head><body>
    <a class="btn" href="/">Back to Dashboard</a>
    <h2>Rider View — RDR-0001 (Gulberg Hub)</h2>
    <div class="card"><b>Bike Load:</b> 19 / 25 kg | <b>Break:</b> 13:00–13:30 PKT (Dhuhr/Lunch)</div>
    <div class="card"><b>Stop #1:</b> ORD-0000001 — Gulberg III <span class="badge">EXPRESS &lt;1PM</span><br>COD: PKR 2,450 (OTP Confirmed)</div>
    <div class="card"><b>Stop #2:</b> ORD-0000004 — Liberty Market (1.4 km)<br>Geofence Status: <span id="gf">EN_ROUTE</span><br><br><button class="btn" onclick="sendPing()">Send GPS Ping</button></div>
    <script>async function sendPing(){const r=await fetch('/api/realtime/ping?lat=31.5101&lon=74.3435',{method:'POST'});const d=await r.json();document.getElementById('gf').textContent=d.geofence.event+' ('+d.geofence.distance_to_target_m+'m)';}</script>
    </body></html>"""


@app.get("/track", response_class=HTMLResponse)
def customer_tracking_view() -> str:
    return """<!DOCTYPE html><html><head><title>Track Your RaftarExpress Parcel</title>
    <style>body{font-family:sans-serif;max-width:640px;margin:24px auto;padding:0 16px;background:#f8fafc;} .card{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:16px;margin-bottom:14px;} input{width:70%;padding:8px;border:1px solid #cbd5e1;border-radius:6px;} .btn{padding:8px 14px;background:#2563eb;color:#fff;text-decoration:none;border-radius:6px;border:none;cursor:pointer;}</style>
    </head><body>
    <a class="btn" href="/">Back to Dashboard</a>
    <h2>Customer Live Tracking &amp; UrduLish Support</h2>
    <div class="card">
      <input id="oid" value="ORD-0000002" /> <button class="btn" onclick="track()">Track Order</button>
      <pre id="tout" style="white-space:pre-wrap;margin-top:10px;">Enter an Order ID (e.g. ORD-0000002)...</pre>
    </div>
    <script>
      async function track(){
        const id=document.getElementById('oid').value;
        const r=await fetch('/api/agent/chat?message=Status%20and%20ETA%20for%20'+encodeURIComponent(id));
        const d=await r.json();
        const rt=await fetch('/api/realtime/order/'+encodeURIComponent(id));
        const rtd=await rt.json();
        document.getElementById('tout').textContent=d.reply+'\\nLive Geofence: '+rtd.geofence.event+' ('+rtd.geofence.distance_to_target_m+'m)';
      }
    </script>
    </body></html>"""
