"""Unified RoutingEngine supporting OSRM (Docker) with OSMnx/NetworkX fallback."""

from __future__ import annotations

from typing import List, Optional, Tuple
import networkx as nx
import numpy as np
import pandas as pd
import requests
from scipy.spatial import cKDTree

from src.config import OSRM_URL
from src.routing.network import haversine_m, load_or_download_lahore_network


class RoutingEngine:
    """Computes road routes and travel-time matrices via OSRM HTTP or OSMnx graph."""

    def __init__(self, osrm_url: str = OSRM_URL, graph: Optional[nx.MultiDiGraph] = None):
        self.osrm_url = osrm_url.rstrip("/")
        self.graph = graph
        self.osrm_available = self._check_osrm()
        self._node_ids: Optional[np.ndarray] = None
        self._kdtree: Optional[cKDTree] = None

        if not self.osrm_available:
            if self.graph is None:
                self.graph = load_or_download_lahore_network()
            self._build_spatial_index()

    def _check_osrm(self) -> bool:
        if self.graph is not None:
            return False
        try:
            r = requests.get(
                f"{self.osrm_url}/route/v1/driving/74.3587,31.5204;74.3436,31.5102?overview=false",
                timeout=1.5,
            )
            return r.status_code == 200 and r.json().get("code") == "Ok"
        except Exception:
            return False

    def _build_spatial_index(self) -> None:
        nodes = list(self.graph.nodes(data=True))
        self._node_ids = np.array([n[0] for n in nodes], dtype=np.int64)
        coords = np.array([[d["y"], d["x"]] for _, d in nodes], dtype=np.float64)
        self._kdtree = cKDTree(coords)

    def nearest_node(self, lat: float, lon: float) -> int:
        if self._kdtree is None or self._node_ids is None:
            raise RuntimeError("Spatial index not initialized.")
        _, idx = self._kdtree.query([lat, lon])
        return int(self._node_ids[idx])

    def route(self, orig_lat: float, orig_lon: float, dest_lat: float, dest_lon: float) -> dict:
        """Return road distance (m), duration (s), haversine (m), and circuity factor."""
        hav_m = max(haversine_m(orig_lat, orig_lon, dest_lat, dest_lon), 1.0)

        if self.osrm_available:
            url = (
                f"{self.osrm_url}/route/v1/driving/"
                f"{orig_lon},{orig_lat};{dest_lon},{dest_lat}?overview=false"
            )
            resp = requests.get(url, timeout=5)
            data = resp.json()
            if data.get("code") == "Ok" and data.get("routes"):
                r = data["routes"][0]
                dist_m = float(r["distance"])
                dur_s = float(r["duration"])
                return {
                    "distance_m": dist_m,
                    "duration_s": dur_s,
                    "haversine_m": hav_m,
                    "circuity_factor": dist_m / hav_m,
                    "backend": "osrm",
                }

        # OSMnx + NetworkX fallback
        u = self.nearest_node(orig_lat, orig_lon)
        v = self.nearest_node(dest_lat, dest_lon)
        if u == v:
            return {
                "distance_m": hav_m * 1.2,
                "duration_s": (hav_m * 1.2) / 8.33,
                "haversine_m": hav_m,
                "circuity_factor": 1.2,
                "backend": "osmnx_nx",
            }
        try:
            path = nx.shortest_path(self.graph, u, v, weight="travel_time")
            dist_m = 0.0
            dur_s = 0.0
            for a, b in zip(path[:-1], path[1:]):
                edge_data = min(
                    self.graph.get_edge_data(a, b).values(),
                    key=lambda d: d.get("travel_time", 1e9),
                )
                dist_m += float(edge_data.get("length", 0.0))
                dur_s += float(edge_data.get("travel_time", 0.0))
            dist_m = max(dist_m, hav_m)
            return {
                "distance_m": dist_m,
                "duration_s": dur_s,
                "haversine_m": hav_m,
                "circuity_factor": dist_m / hav_m,
                "backend": "osmnx_nx",
            }
        except nx.NetworkXNoPath:
            est_dist = hav_m * 1.38
            return {
                "distance_m": est_dist,
                "duration_s": est_dist / 7.5,
                "haversine_m": hav_m,
                "circuity_factor": 1.38,
                "backend": "haversine_fallback",
            }

    def travel_time_matrix(
        self,
        origins: List[Tuple[float, float]],
        destinations: List[Tuple[float, float]],
        origin_labels: Optional[List[str]] = None,
        dest_labels: Optional[List[str]] = None,
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """Compute N x M duration (minutes) and distance (km) matrices."""
        o_labels = origin_labels or [f"O{i}" for i in range(len(origins))]
        d_labels = dest_labels or [f"D{j}" for j in range(len(destinations))]

        if self.osrm_available and (len(origins) + len(destinations)) <= 100:
            all_pts = origins + destinations
            coords_str = ";".join(f"{lon},{lat}" for lat, lon in all_pts)
            src_idx = ";".join(str(i) for i in range(len(origins)))
            dst_idx = ";".join(str(len(origins) + j) for j in range(len(destinations)))
            url = (
                f"{self.osrm_url}/table/v1/driving/{coords_str}"
                f"?sources={src_idx}&destinations={dst_idx}&annotations=duration,distance"
            )
            resp = requests.get(url, timeout=15).json()
            if resp.get("code") == "Ok":
                dur_min = np.array(resp["durations"], dtype=float) / 60.0
                dist_km = np.array(resp["distances"], dtype=float) / 1000.0
                return (
                    pd.DataFrame(np.round(dur_min, 2), index=o_labels, columns=d_labels),
                    pd.DataFrame(np.round(dist_km, 2), index=o_labels, columns=d_labels),
                )

        # OSMnx NetworkX single-source Dijkstra per origin
        dur_mat = np.zeros((len(origins), len(destinations)), dtype=float)
        dist_mat = np.zeros((len(origins), len(destinations)), dtype=float)
        dest_nodes = [self.nearest_node(lat, lon) for lat, lon in destinations]

        for i, (olat, olon) in enumerate(origins):
            onode = self.nearest_node(olat, olon)
            lengths_s, paths = nx.single_source_dijkstra(self.graph, onode, weight="travel_time")
            for j, dnode in enumerate(dest_nodes):
                if dnode in lengths_s:
                    dur_mat[i, j] = lengths_s[dnode] / 60.0
                    path = paths[dnode]
                    d_m = sum(
                        min(self.graph.get_edge_data(a, b).values(), key=lambda d: d.get("travel_time", 1e9)).get("length", 0.0)
                        for a, b in zip(path[:-1], path[1:])
                    )
                    dist_mat[i, j] = d_m / 1000.0
                else:
                    hav = haversine_m(olat, olon, destinations[j][0], destinations[j][1])
                    dist_mat[i, j] = (hav * 1.38) / 1000.0
                    dur_mat[i, j] = (dist_mat[i, j] / 27.0) * 60.0

        return (
            pd.DataFrame(np.round(dur_mat, 2), index=o_labels, columns=d_labels),
            pd.DataFrame(np.round(dist_mat, 2), index=o_labels, columns=d_labels),
        )
