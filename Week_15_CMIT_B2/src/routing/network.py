"""Lahore road network loader (OSMnx) and straight-line vs road distance comparison."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Optional

import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd

from src.config import DATA_DIR, LAHORE_BBOX, LAHORE_ZONES, HUBS, OUTPUTS_DIR

GRAPH_PATH = DATA_DIR / "lahore_drive.graphml"

OVERPASS_MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in meters between two WGS84 coordinates."""
    r = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _build_synthetic_lahore_graph(bbox: dict) -> nx.MultiDiGraph:
    """Build an OSMnx-compatible Lahore road grid + arterial corridors fallback when Overpass is unreachable."""
    G = nx.MultiDiGraph(crs="epsg:4326")
    lats = np.linspace(bbox["south"], bbox["north"], 32)
    lons = np.linspace(bbox["west"], bbox["east"], 32)

    node_id = 1
    grid_ids = np.zeros((len(lats), len(lons)), dtype=int)
    for i, la in enumerate(lats):
        for j, lo in enumerate(lons):
            G.add_node(node_id, y=float(la), x=float(lo))
            grid_ids[i, j] = node_id
            node_id += 1

    def _add_bidir(u: int, v: int, speed_kph: float, tortuosity: float = 1.18) -> None:
        du = G.nodes[u]
        dv = G.nodes[v]
        dist_m = max(50.0, haversine_m(du["y"], du["x"], dv["y"], dv["x"]) * tortuosity)
        tt_s = dist_m / (speed_kph / 3.6)
        G.add_edge(u, v, length=dist_m, speed_kph=speed_kph, travel_time=tt_s)
        G.add_edge(v, u, length=dist_m, speed_kph=speed_kph, travel_time=tt_s)

    for i in range(len(lats)):
        for j in range(len(lons)):
            in_old_city = (31.52 <= lats[i] <= 31.60) and (74.29 <= lons[j] <= 74.34)
            speed = 21.0 if in_old_city else 34.0
            tort = 1.32 if in_old_city else 1.15
            if i + 1 < len(lats):
                _add_bidir(int(grid_ids[i, j]), int(grid_ids[i + 1, j]), speed, tort)
            if j + 1 < len(lons):
                _add_bidir(int(grid_ids[i, j]), int(grid_ids[i, j + 1]), speed, tort)

    for k in range(len(lats) - 1):
        _add_bidir(int(grid_ids[k, k]), int(grid_ids[k + 1, k + 1]), 52.0, 1.08)
        _add_bidir(int(grid_ids[k, len(lons) - 1 - k]), int(grid_ids[k + 1, len(lons) - 2 - k]), 46.0, 1.10)

    return G


DRIVABLE_HIGHWAYS = {
    "motorway": 80.0,
    "motorway_link": 50.0,
    "trunk": 60.0,
    "trunk_link": 45.0,
    "primary": 45.0,
    "primary_link": 35.0,
    "secondary": 38.0,
    "secondary_link": 30.0,
    "tertiary": 32.0,
    "tertiary_link": 25.0,
    "residential": 24.0,
    "unclassified": 24.0,
    "living_street": 18.0,
    "service": 18.0,
}


def build_graph_from_pbf(pbf_path: Path) -> nx.MultiDiGraph:
    """Build an OSMnx-compatible drivable NetworkX MultiDiGraph directly from a local .osm.pbf file."""
    import osmium

    G = nx.MultiDiGraph(crs="epsg:4326")

    class _RoadHandler(osmium.SimpleHandler):
        def way(self, w):
            hw = w.tags.get("highway")
            if hw not in DRIVABLE_HIGHWAYS:
                return
            if w.tags.get("access") == "no":
                return
            speed_kph = DRIVABLE_HIGHWAYS[hw]
            oneway = w.tags.get("oneway", "")
            is_oneway = oneway in ("yes", "1", "true") or hw in ("motorway", "motorway_link")
            is_reverse = oneway == "-1"

            pts = []
            for nd in w.nodes:
                if nd.location.valid():
                    pts.append((int(nd.ref), float(nd.location.lat), float(nd.location.lon)))
            if len(pts) < 2:
                return

            for nid, lat, lon in pts:
                if nid not in G:
                    G.add_node(nid, y=lat, x=lon)

            for (u, u_lat, u_lon), (v, v_lat, v_lon) in zip(pts[:-1], pts[1:]):
                dist_m = max(1.0, haversine_m(u_lat, u_lon, v_lat, v_lon))
                tt_s = dist_m / (speed_kph / 3.6)
                if is_reverse:
                    G.add_edge(v, u, length=dist_m, speed_kph=speed_kph, travel_time=tt_s, highway=hw)
                elif is_oneway:
                    G.add_edge(u, v, length=dist_m, speed_kph=speed_kph, travel_time=tt_s, highway=hw)
                else:
                    G.add_edge(u, v, length=dist_m, speed_kph=speed_kph, travel_time=tt_s, highway=hw)
                    G.add_edge(v, u, length=dist_m, speed_kph=speed_kph, travel_time=tt_s, highway=hw)

    _RoadHandler().apply_file(str(pbf_path), locations=True)
    G = ox.truncate.largest_component(G, strongly=True)
    return G


def load_or_download_lahore_network(
    graph_path: Path = GRAPH_PATH,
    bbox: Optional[dict] = None,
    force_download: bool = False,
) -> nx.MultiDiGraph:
    """Load cached Lahore OSMnx drivable road network, local .osm.pbf, or Overpass API."""
    if graph_path.exists() and not force_download:
        return ox.load_graphml(graph_path)

    pbf_candidates = sorted((DATA_DIR / "osrm").glob("*.osm.pbf")) if (DATA_DIR / "osrm").exists() else []
    if pbf_candidates:
        print(f"Building real Lahore OSM road network from local PBF: {pbf_candidates[0].name}")
        G = build_graph_from_pbf(pbf_candidates[0])
        graph_path.parent.mkdir(parents=True, exist_ok=True)
        ox.save_graphml(G, graph_path)
        return G

    b = bbox or LAHORE_BBOX
    ox.settings.use_cache = True
    ox.settings.log_console = False
    ox.settings.requests_timeout = 90

    G = None
    for endpoint in OVERPASS_MIRRORS:
        try:
            ox.settings.overpass_url = endpoint
            G = ox.graph_from_bbox(
                bbox=(b["west"], b["south"], b["east"], b["north"]),
                network_type="drive",
                simplify=True,
            )
            G = ox.routing.add_edge_speeds(G)
            G = ox.routing.add_edge_travel_times(G)
            G = ox.truncate.largest_component(G, strongly=True)
            break
        except Exception:
            G = None

    if G is None:
        print("Overpass API unreachable/timed out; building OSMnx-compatible Lahore arterial road grid fallback.")
        G = _build_synthetic_lahore_graph(b)

    graph_path.parent.mkdir(parents=True, exist_ok=True)
    ox.save_graphml(G, graph_path)
    return G


def compare_straight_vs_road(
    engine,
    n_pairs: int = 200,
    seed: int = 42,
    save_csv: bool = True,
) -> pd.DataFrame:
    """Compare Haversine straight-line distance vs real road distance across Lahore OD pairs."""
    rng = np.random.default_rng(seed)
    records = []

    zone_weights = np.array([z["weight"] for z in LAHORE_ZONES])
    zone_weights = zone_weights / zone_weights.sum()

    for i in range(n_pairs):
        hub = HUBS[i % len(HUBS)]
        z_idx = rng.choice(len(LAHORE_ZONES), p=zone_weights)
        zone = LAHORE_ZONES[z_idx]
        dest_lat = zone["lat"] + rng.normal(0, 0.012)
        dest_lon = zone["lon"] + rng.normal(0, 0.014)

        res = engine.route(hub["lat"], hub["lon"], dest_lat, dest_lon)
        records.append({
            "pair_id": i,
            "hub_id": hub["hub_id"],
            "hub_name": hub["name"],
            "dest_zone": zone["zone"],
            "orig_lat": hub["lat"],
            "orig_lon": hub["lon"],
            "dest_lat": dest_lat,
            "dest_lon": dest_lon,
            "straight_line_km": round(res["haversine_m"] / 1000.0, 3),
            "road_distance_km": round(res["distance_m"] / 1000.0, 3),
            "road_duration_min": round(res["duration_s"] / 60.0, 2),
            "circuity_factor": round(res["circuity_factor"], 3),
            "backend": res["backend"],
        })

    df = pd.DataFrame(records)
    if save_csv:
        df.to_csv(OUTPUTS_DIR / "straight_vs_road_comparison.csv", index=False)
    return df
