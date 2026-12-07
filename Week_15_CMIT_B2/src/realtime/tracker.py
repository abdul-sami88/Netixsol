"""Real-time GPS tracking, Redis/in-memory state store, geofencing & live ETA push."""

from __future__ import annotations

import json
import os
import time
from typing import Dict, List, Optional

from src.geo_math import haversine_m
from src.models.inference_utils import update_live_eta


class RealtimeTracker:
    """Tracks 800 riders and active orders in Redis (or in-memory fallback)."""

    def __init__(self, redis_url: Optional[str] = None):
        self.redis_url = redis_url or os.getenv("REDIS_URL", "")
        self._redis = None
        self._riders: Dict[str, dict] = {}
        self._orders: Dict[str, dict] = {}
        if self.redis_url:
            try:
                import redis
                client = redis.from_url(self.redis_url, decode_responses=True, socket_connect_timeout=1.5)
                client.ping()
                self._redis = client
            except Exception:
                self._redis = None

    @property
    def backend_name(self) -> str:
        return "redis" if self._redis is not None else "in_memory_dict"

    def check_geofence(
        self,
        rider_lat: float,
        rider_lon: float,
        target_lat: float,
        target_lon: float,
        radius_m: float = 150.0,
    ) -> dict:
        dist_m = haversine_m(rider_lat, rider_lon, target_lat, target_lon)
        inside = dist_m <= radius_m
        event = "ARRIVED_GEOFENCE" if inside else ("APPROACHING" if dist_m <= radius_m * 3.0 else "EN_ROUTE")
        return {"distance_to_target_m": round(dist_m, 1), "inside_geofence": inside, "event": event}

    def ingest_ping(
        self,
        rider_id: str,
        lat: float,
        lon: float,
        order_id: Optional[str] = None,
        dest_lat: float = 31.5102,
        dest_lon: float = 74.3436,
        elapsed_min: float = 10.0,
        p50_initial: float = 28.0,
        p90_initial: float = 38.0,
    ) -> dict:
        ts = time.time()
        geo = self.check_geofence(lat, lon, dest_lat, dest_lon)
        rem_ratio = min(1.0, max(0.05, geo["distance_to_target_m"] / 5000.0))
        live_eta = update_live_eta(p50_initial, p90_initial, elapsed_min, rem_ratio)

        rider_state = {
            "rider_id": rider_id,
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "order_id": order_id,
            "geofence": geo,
            "updated_ts": ts,
        }
        if self._redis is not None:
            self._redis.set(f"rider:{rider_id}", json.dumps(rider_state), ex=3600)
        else:
            self._riders[rider_id] = rider_state

        if order_id:
            order_state = {
                "order_id": order_id,
                "rider_id": rider_id,
                "rider_lat": round(lat, 6),
                "rider_lon": round(lon, 6),
                "geofence": geo,
                "live_eta": live_eta,
                "updated_ts": ts,
            }
            if self._redis is not None:
                self._redis.set(f"order:{order_id}", json.dumps(order_state), ex=3600)
            else:
                self._orders[order_id] = order_state
            return order_state

        return rider_state

    def get_order_state(self, order_id: str) -> Optional[dict]:
        if self._redis is not None:
            raw = self._redis.get(f"order:{order_id}")
            return json.loads(raw) if raw else None
        return self._orders.get(order_id)

    def get_all_riders(self, limit: int = 100) -> List[dict]:
        if self._redis is not None:
            keys = self._redis.keys("rider:*")[:limit]
            return [json.loads(self._redis.get(k)) for k in keys if self._redis.get(k)]
        return list(self._riders.values())[:limit]
