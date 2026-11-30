"""Central configuration for RaftarExpress Lahore Last-Mile Logistics Platform."""

from pathlib import Path
import os
from urllib.parse import quote_plus
from dotenv import load_dotenv

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
OUTPUTS_DIR = ROOT_DIR / "outputs"
DATA_DIR.mkdir(parents=True, exist_ok=True)
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

# Lahore Metropolitan Area Bounding Box (south, west, north, east)
LAHORE_BBOX = {
    "south": 31.3700,
    "west": 74.1800,
    "north": 31.6200,
    "east": 74.4800,
}
LAHORE_CENTER = (31.5204, 74.3587)

# H3 Resolution: Resolution 8 (~0.737 km^2, ~461m edge length)
# Ideal for urban last-mile courier dispatch: granular enough to capture block/sector
# demand hotspots and rider staging, coarse enough to avoid sparse empty cells at 25k orders/day.
H3_RESOLUTION = 8
H3_FINE_RESOLUTION = 9  # ~0.105 km^2 (~174m edge) for micro-hotspot COD refusal analysis

# RaftarExpress Operational Scale
DAILY_ORDERS_TARGET = 25_000
TOTAL_RIDERS = 800
SIMULATION_DAYS = 60

# RaftarExpress Lahore Dispatch Hubs (real Lahore commercial/residential zones)
HUBS = [
    {"hub_id": "HUB-01", "name": "Gulberg Central Hub", "area": "Gulberg III", "lat": 31.5102, "lon": 74.3436, "capacity_riders": 140},
    {"hub_id": "HUB-02", "name": "DHA Phase 5 Hub", "area": "DHA Phase 5", "lat": 31.4675, "lon": 74.4125, "capacity_riders": 120},
    {"hub_id": "HUB-03", "name": "Johar Town Hub", "area": "Johar Town", "lat": 31.4697, "lon": 74.2728, "capacity_riders": 130},
    {"hub_id": "HUB-04", "name": "Model Town Hub", "area": "Model Town", "lat": 31.4839, "lon": 74.3257, "capacity_riders": 100},
    {"hub_id": "HUB-05", "name": "Walled City / Shahdara Hub", "area": "Shahdara / Data Nagar", "lat": 31.5925, "lon": 74.3095, "capacity_riders": 110},
    {"hub_id": "HUB-06", "name": "Bahria Town Hub", "area": "Bahria Town", "lat": 31.3688, "lon": 74.1852, "capacity_riders": 90},
    {"hub_id": "HUB-07", "name": "Cantt / Cavalry Hub", "area": "Cantt", "lat": 31.5318, "lon": 74.3792, "capacity_riders": 110},
]

# Major Lahore Delivery Zones with demand weights, base traffic factor, and COD refusal propensity
LAHORE_ZONES = [
    {"zone": "Gulberg III", "lat": 31.5102, "lon": 74.3436, "weight": 0.13, "congestion": 1.28, "cod_refusal_base": 0.055},
    {"zone": "DHA Phase 5", "lat": 31.4675, "lon": 74.4125, "weight": 0.11, "congestion": 1.12, "cod_refusal_base": 0.045},
    {"zone": "DHA Phase 6", "lat": 31.4620, "lon": 74.4420, "weight": 0.07, "congestion": 1.08, "cod_refusal_base": 0.040},
    {"zone": "Johar Town", "lat": 31.4697, "lon": 74.2728, "weight": 0.13, "congestion": 1.25, "cod_refusal_base": 0.070},
    {"zone": "Model Town", "lat": 31.4839, "lon": 74.3257, "weight": 0.09, "congestion": 1.20, "cod_refusal_base": 0.055},
    {"zone": "Bahria Town", "lat": 31.3688, "lon": 74.1852, "weight": 0.07, "congestion": 1.05, "cod_refusal_base": 0.050},
    {"zone": "Cantt", "lat": 31.5318, "lon": 74.3792, "weight": 0.09, "congestion": 1.22, "cod_refusal_base": 0.050},
    {"zone": "Walled City", "lat": 31.5820, "lon": 74.3160, "weight": 0.08, "congestion": 1.55, "cod_refusal_base": 0.115},
    {"zone": "Ichhra", "lat": 31.5295, "lon": 74.3190, "weight": 0.07, "congestion": 1.48, "cod_refusal_base": 0.105},
    {"zone": "Garden Town", "lat": 31.4985, "lon": 74.3180, "weight": 0.06, "congestion": 1.24, "cod_refusal_base": 0.060},
    {"zone": "Township", "lat": 31.4510, "lon": 74.3030, "weight": 0.05, "congestion": 1.30, "cod_refusal_base": 0.095},
    {"zone": "Shahdara", "lat": 31.6120, "lon": 74.2940, "weight": 0.05, "congestion": 1.42, "cod_refusal_base": 0.120},
]

# External Services
_pg_host = os.getenv("POSTGRES_HOST", "localhost")
_pg_port = os.getenv("POSTGRES_PORT", "5432")
_pg_db = os.getenv("POSTGRES_DB", "raftar_logistics")
_pg_user = os.getenv("POSTGRES_USER", "postgres")
_pg_pass = os.getenv("POSTGRES_PASSWORD") or os.getenv("DB_PASS", "")
_default_db_url = (
    f"postgresql://{_pg_user}:{quote_plus(_pg_pass)}@{_pg_host}:{_pg_port}/{_pg_db}"
    if _pg_pass
    else f"postgresql://{_pg_user}@{_pg_host}:{_pg_port}/{_pg_db}"
)
DATABASE_URL = os.getenv("DATABASE_URL", _default_db_url)
OSRM_URL = os.getenv("OSRM_URL", "http://localhost:5000")
NOMINATIM_BASE_URL = os.getenv("NOMINATIM_BASE_URL", "https://nominatim.openstreetmap.org")
NOMINATIM_USER_AGENT = os.getenv("NOMINATIM_USER_AGENT", "RaftarExpress-Lahore-Logistics/1.0")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
