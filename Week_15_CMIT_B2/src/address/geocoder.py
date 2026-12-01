"""Hybrid Lahore geocoder: Nominatim + Lahore Landmark Gazetteer + Confidence Scoring."""

from __future__ import annotations

import json
import time
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, Optional, Tuple

import requests

from src.config import DATA_DIR, NOMINATIM_BASE_URL, NOMINATIM_USER_AGENT
from src.address.parser import ParsedAddress, parse_address
from src.routing.network import haversine_m

# Curated OpenStreetMap-derived Lahore Landmark & Block Gazetteer (lat, lon, area)
LAHORE_LANDMARKS: Dict[str, Tuple[float, float, str]] = {
    "liberty market": (31.5117, 74.3418, "gulberg iii"),
    "main boulevard gulberg": (31.5125, 74.3465, "gulberg iii"),
    "gaddafi stadium": (31.5137, 74.3335, "gulberg iii"),
    "mm alam road": (31.5130, 74.3490, "gulberg iii"),
    "pace gulberg": (31.5162, 74.3452, "gulberg iii"),
    "hali road": (31.5190, 74.3435, "gulberg ii"),
    "packages mall": (31.4713, 74.3547, "cantt"),
    "cavalry ground": (31.4988, 74.3645, "cantt"),
    "fortress stadium": (31.5315, 74.3652, "cantt"),
    "mall of lahore": (31.5475, 74.3672, "cantt"),
    "expo centre": (31.4660, 74.2610, "johar town"),
    "emporium mall": (31.4673, 74.2659, "johar town"),
    "doctors hospital": (31.4796, 74.2804, "johar town"),
    "shaukat khanum": (31.4547, 74.2695, "johar town"),
    "ucp": (31.4469, 74.2682, "johar town"),
    "allah hoo chowk": (31.4744, 74.2943, "johar town"),
    "model town park": (31.4836, 74.3257, "model town"),
    "model town link road": (31.4785, 74.3160, "model town"),
    "barkat market": (31.5008, 74.3204, "garden town"),
    "kalma chowk": (31.5037, 74.3315, "garden town"),
    "dha phase 5 penta square": (31.4622, 74.4105, "dha phase 5"),
    "lumsu": (31.4706, 74.4103, "dha phase 5"),
    "lums": (31.4706, 74.4103, "dha phase 5"),
    "y block market": (31.4747, 74.3832, "dha phase 3"),
    "h block market": (31.4795, 74.3910, "dha phase 1"),
    "raya golf": (31.4602, 74.4472, "dha phase 6"),
    "bahria grand mosque": (31.3672, 74.1846, "bahria town"),
    "eiffel tower bahria": (31.3562, 74.1852, "bahria town"),
    "badshahi mosque": (31.5880, 74.3109, "walled city"),
    "delhi gate": (31.5825, 74.3260, "walled city"),
    "data darbar": (31.5767, 74.3046, "walled city"),
    "anarkali bazaar": (31.5685, 74.3125, "anarkali"),
    "ichhra bazaar": (31.5298, 74.3195, "ichhra"),
    "shadman market": (31.5405, 74.3270, "shadman"),
    "township market": (31.4518, 74.3032, "township"),
    "shahdara metro": (31.6138, 74.2935, "shahdara"),
}

AREA_CENTROIDS: Dict[str, Tuple[float, float]] = {
    "gulberg iii": (31.5102, 74.3436),
    "gulberg ii": (31.5180, 74.3460),
    "gulberg": (31.5120, 74.3440),
    "dha phase 5": (31.4675, 74.4125),
    "dha phase 6": (31.4620, 74.4420),
    "dha phase 3": (31.4745, 74.3830),
    "dha phase 1": (31.4795, 74.3910),
    "dha": (31.4700, 74.4050),
    "johar town": (31.4697, 74.2728),
    "model town": (31.4839, 74.3257),
    "bahria town": (31.3688, 74.1852),
    "garden town": (31.4985, 74.3180),
    "cantt": (31.5318, 74.3792),
    "walled city": (31.5820, 74.3160),
    "ichhra": (31.5295, 74.3190),
    "township": (31.4510, 74.3030),
    "shahdara": (31.6120, 74.2940),
    "shadman": (31.5405, 74.3270),
    "anarkali": (31.5685, 74.3125),
}


class LahoreGeocoder:
    """Geocodes parsed Lahore addresses via Nominatim + landmark matching + confidence scoring."""

    def __init__(self, use_nominatim: bool = True, cache_path: Optional[Path] = None):
        self.use_nominatim = use_nominatim
        self.cache_path = cache_path or (DATA_DIR / "nominatim_cache.json")
        self._cache: Dict[str, Optional[dict]] = {}
        self._last_req_ts = 0.0
        if self.cache_path.exists():
            try:
                self._cache = json.loads(self.cache_path.read_text(encoding="utf-8"))
            except Exception:
                self._cache = {}

    def _save_cache(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(self._cache, indent=2), encoding="utf-8")

    def query_nominatim(self, query: str) -> Optional[Tuple[float, float, str]]:
        if not self.use_nominatim:
            return None
        if query in self._cache:
            cached = self._cache[query]
            return (cached["lat"], cached["lon"], cached["display_name"]) if cached else None

        elapsed = time.time() - self._last_req_ts
        if elapsed < 1.05:
            time.sleep(1.05 - elapsed)

        try:
            resp = requests.get(
                f"{NOMINATIM_BASE_URL}/search",
                params={
                    "q": query,
                    "format": "json",
                    "limit": 1,
                    "countrycodes": "pk",
                    "viewbox": "74.15,31.65,74.55,31.32",
                    "bounded": 1,
                },
                headers={"User-Agent": NOMINATIM_USER_AGENT},
                timeout=6,
            )
            self._last_req_ts = time.time()
            data = resp.json()
            if data:
                hit = {"lat": float(data[0]["lat"]), "lon": float(data[0]["lon"]), "display_name": data[0].get("display_name", "")}
                self._cache[query] = hit
                self._save_cache()
                return (hit["lat"], hit["lon"], hit["display_name"])
            self._cache[query] = None
            self._save_cache()
        except Exception:
            pass
        return None

    def match_landmark(self, landmark_text: Optional[str], normalized_text: str = "") -> Optional[Tuple[str, float, float, float]]:
        """Fuzzy-match landmark text against curated Lahore OSM landmark gazetteer."""
        candidates = [landmark_text] if landmark_text else []
        if normalized_text:
            candidates.append(normalized_text)

        best = None
        best_score = 0.0
        for cand in candidates:
            if not cand:
                continue
            for lm_name, (lat, lon, _) in LAHORE_LANDMARKS.items():
                if lm_name in cand:
                    return (lm_name, lat, lon, 1.0)
                score = SequenceMatcher(None, cand, lm_name).ratio()
                if score > best_score and score >= 0.72:
                    best_score = score
                    best = (lm_name, lat, lon, score)
        return best

    def geocode(self, raw_address: str, use_llm: bool = False) -> dict:
        """Full pipeline: normalize -> parse -> Nominatim + landmark match -> confidence score."""
        parsed: ParsedAddress = parse_address(raw_address, use_llm=use_llm)

        lm_match = self.match_landmark(parsed.landmark, parsed.normalized_text)
        area_coords = AREA_CENTROIDS.get(parsed.area) if parsed.area else None

        # Query Nominatim using landmark first if not in local gazetteer, then street/block/area
        nom_hit = None
        if parsed.landmark and not lm_match:
            lm_q = ", ".join([p for p in [parsed.landmark, parsed.area, "Lahore", "Pakistan"] if p])
            nom_hit = self.query_nominatim(lm_q)
        if not nom_hit:
            nom_query_parts = [p for p in [parsed.street, parsed.block, parsed.area, "Lahore", "Pakistan"] if p]
            if len(nom_query_parts) >= 3:
                nom_hit = self.query_nominatim(", ".join(nom_query_parts))

        # Coordinate fusion & confidence scoring
        lat, lon = 31.5204, 74.3587
        source = "city_fallback"
        base_conf = 0.25

        if lm_match and nom_hit:
            lm_name, lm_lat, lm_lon, lm_score = lm_match
            n_lat, n_lon, _ = nom_hit
            dist_m = haversine_m(lm_lat, lm_lon, n_lat, n_lon)
            if dist_m <= 400:
                lat, lon = (0.55 * lm_lat + 0.45 * n_lat), (0.55 * lm_lon + 0.45 * n_lon)
                source = "nominatim+landmark_fused"
                base_conf = 0.92
            else:
                lat, lon = lm_lat, lm_lon
                source = "landmark_gazetteer"
                base_conf = 0.84 * lm_score
        elif lm_match:
            lm_name, lm_lat, lm_lon, lm_score = lm_match
            lat, lon = lm_lat, lm_lon
            source = "landmark_gazetteer"
            base_conf = 0.85 * lm_score
        elif nom_hit:
            lat, lon, _ = nom_hit
            source = "nominatim"
            base_conf = 0.78
        elif area_coords:
            lat, lon = area_coords
            source = "area_centroid"
            base_conf = 0.55

        # Field completeness bonus (up to +0.08)
        present_fields = sum(bool(x) for x in [parsed.house, parsed.street, parsed.block, parsed.area, parsed.landmark])
        confidence = round(min(0.99, base_conf + 0.015 * present_fields), 3)

        return {
            "raw_address": raw_address,
            "normalized_address": parsed.normalized_text,
            "parsed": parsed.model_dump(),
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "geocode_source": source,
            "confidence": confidence,
        }
