# RaftarExpress — AI Last-Mile Logistics Platform (Day 1)

Geospatial foundation, road-network routing, H3 indexing, Lahore address intelligence, 60-day synthetic data generation (PostgreSQL + PostGIS), and geospatial EDA for **RaftarExpress** (Lahore: 25,000 orders/day, 800 riders).

> **Note:** Built 100% with OpenStreetMap + synthetic data. Zero real customer PII.

## Architecture

- **Road Network & Routing (`src/routing/`):**
  - Lahore drivable road network via `OSMnx` (`data/lahore_drive.graphml`)
  - `RoutingEngine` supporting **OSRM (Docker)** (`docker-compose.yml` + `scripts/setup_osrm.ps1`) with automatic **OSMnx + NetworkX** fallback
  - Hub-to-hub travel-time/distance matrices and straight-line vs real road distance circuity analysis
- **H3 Spatial Indexing (`src/indexing/`):**
  - Resolution 8 (~0.737 km², ~461 m edge) for primary dispatch & demand-supply balancing, plus Resolution 9 (~0.105 km²) for micro-hotspot COD refusal analysis
- **Address Intelligence (`src/address/`):**
  - Text normalization for Pakistani/Roman-Urdu abbreviations (`H#`, `St#`, `Makan`, `Gali`, `Blk`, `Ph`, `Nazd`, `Samne`, `JT`, `Lhr`)
  - Structured parsing (`house`, `street`, `block`, `area`, `landmark`) via Gemini/Groq LLM with deterministic rule-based fallback
  - Hybrid **Nominatim + Lahore OSM Landmark Gazetteer** geocoding with confidence scoring
  - Benchmarked on 200 labelled Lahore addresses (`% within 100 m`)
- **Synthetic Data Generator & PostGIS (`src/data_gen/`, `src/db/`):**
  - 60 days (~1.5M orders) & 800 riders across 7 Lahore hubs with lunch/dinner peaks, Ramadan Iftar/Sehri shifts, rain days, sale days, traffic congestion, and COD refusal behavior
  - PostgreSQL + PostGIS schema (`src/db/schema.sql`) with `GEOMETRY(Point, 4326)` and `GIST` indexes (plus DuckDB/Parquet fallback)
- **Geospatial EDA (`src/eda/`, `notebooks/geospatial_eda.ipynb`):**
  - Interactive Folium maps (`outputs/map_order_heatmap.html`, `outputs/map_late_and_refusal_hotspots.html`, also mirrored in `docs/` for GitHub Pages)
  - Analytical charts (`chart_delivery_time_by_area.png`, `chart_rider_utilisation.png`, `chart_supply_vs_demand_peaks.png`)
  - Actionable insights (`outputs/eda_insights.md`) and full EDA notebook (`notebooks/geospatial_eda.ipynb`)

## Live App (FastAPI + Render Free Tier)
Run locally:
```bash
uvicorn src.api.app:app --reload --port 8000
```
Deploy on **Render** (free tier) using the included [render.yaml](render.yaml) (`requirements-render.txt`, `uvicorn src.api.app:app --host 0.0.0.0 --port $PORT`).
Endpoints: `/` (dashboard), `/maps/order-heatmap`, `/maps/hotspots`, `/docs`, `/api/summary`, `/api/address/geocode?q=...`, `/api/route`.

## Quickstart

```bash
pip install -r requirements.txt
cp .env.example .env  # Add your PostgreSQL password & optional GEMINI_API_KEY
python scripts/run_day1_pipeline.py
pytest tests/
```

### Optional Docker (OSRM + PostGIS)
```bash
./scripts/setup_osrm.ps1   # or ./scripts/setup_osrm.sh
docker compose up -d
```
