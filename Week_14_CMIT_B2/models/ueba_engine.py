"""
User & Entity Behavior Analytics (UEBA) Engine
Builds per-user behavioral baselines, detects impossible travel, brute-force anomalies,
unusual off-hour access, and maintains an exponentially decaying risk score.
"""

import math
import time
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple


def haversine_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculates great-circle distance between two geographic coordinates in kilometers."""
    R = 6371.0 # Earth radius in km
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2.0) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2.0) ** 2)
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return R * c


class UserBaselineProfile:
    """Maintains statistical baseline and state for an individual user."""

    def __init__(self, username: str, privileged: bool = False):
        self.username = username
        self.privileged = privileged
        self.last_login_time: Optional[float] = None
        self.last_lat: Optional[float] = None
        self.last_lon: Optional[float] = None
        self.last_country: Optional[str] = None
        self.typical_countries = {"US", "CA"}
        self.typical_hours = set(range(7, 21)) # 7 AM to 8 PM
        self.consecutive_failures = 0
        self.risk_score: float = 10.0 if not privileged else 20.0 # Baseline
        self.last_risk_update_time: float = time.time()
        self.half_life_seconds: float = 4 * 3600 # 4 hours half-life
        self.decay_lambda: float = math.log(2.0) / self.half_life_seconds

    def get_decayed_risk_score(self, current_time: Optional[float] = None) -> float:
        """Applies exponential time decay: R(t) = R_0 * e^(-lambda * dt)."""
        now = current_time or time.time()
        dt = max(0.0, now - self.last_risk_update_time)
        decayed = self.risk_score * math.exp(-self.decay_lambda * dt)
        baseline = 20.0 if self.privileged else 10.0
        return max(baseline, round(decayed, 2))

    def add_risk(self, amount: float, current_time: Optional[float] = None):
        """Adds risk points and updates decay timestamp."""
        now = current_time or time.time()
        current_decayed = self.get_decayed_risk_score(now)
        self.risk_score = min(100.0, current_decayed + amount)
        self.last_risk_update_time = now


class UEBAEngine:
    """Evaluates incoming authentication and entity events for behavioral anomalies."""

    def __init__(self):
        self.profiles: Dict[str, UserBaselineProfile] = {}

    def get_or_create_profile(self, username: str, privileged: bool = False) -> UserBaselineProfile:
        if username not in self.profiles:
            self.profiles[username] = UserBaselineProfile(username, privileged=privileged)
        return self.profiles[username]

    def evaluate_auth_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """Evaluates an authentication event against user baseline and computes updated risk."""
        username = event.get("username", "anonymous")
        privileged = event.get("user.is_privileged", False) or event.get("privileged", False)
        profile = self.get_or_create_profile(username, privileged=privileged)

        # Parse timestamp
        raw_ts = event.get("timestamp") or event.get("@timestamp")
        if isinstance(raw_ts, str):
            try:
                event_time = datetime.fromisoformat(raw_ts.replace("Z", "+00:00")).timestamp()
            except Exception:
                event_time = time.time()
        else:
            event_time = time.time()

        status = event.get("status", "SUCCESS")
        country = event.get("source.geo.country_iso_code") or event.get("country_code", "US")
        lat = event.get("source.geo.location.lat") or 37.7749
        lon = event.get("source.geo.location.lon") or -122.4194

        anomalies_detected = []
        risk_delta = 0.0

        # --- 1. IMPOSSIBLE TRAVEL DETECTION ---
        if profile.last_login_time is not None and profile.last_lat is not None and profile.last_lon is not None:
            time_diff_hours = (event_time - profile.last_login_time) / 3600.0
            if time_diff_hours > 0.01: # Avoid division by zero
                distance_km = haversine_distance_km(profile.last_lat, profile.last_lon, lat, lon)
                velocity_kmh = distance_km / time_diff_hours

                # Commercial jet max speed ~ 900 km/h
                if velocity_kmh > 900.0 and distance_km > 500.0:
                    anomalies_detected.append({
                        "type": "IMPOSSIBLE_TRAVEL",
                        "severity": "CRITICAL",
                        "details": f"Travel velocity of {velocity_kmh:,.0f} km/h from {profile.last_country} to {country} ({distance_km:,.0f} km in {time_diff_hours:.2f} hrs)"
                    })
                    risk_delta += 45.0

        # --- 2. BRUTE FORCE / FAILED LOGIN ACCUMULATION ---
        if status == "FAILURE":
            profile.consecutive_failures += 1
            if profile.consecutive_failures >= 5:
                anomalies_detected.append({
                    "type": "BRUTE_FORCE_VELOCITY",
                    "severity": "HIGH",
                    "details": f"{profile.consecutive_failures} consecutive failed logins without MFA clearance"
                })
                risk_delta += 30.0
            else:
                risk_delta += 5.0
        else:
            # Successful login resets failure counter
            profile.consecutive_failures = 0

        # --- 3. UNUSUAL GEOGRAPHIC ORIGIN ---
        if country not in profile.typical_countries:
            anomalies_detected.append({
                "type": "UNUSUAL_GEO_LOCATION",
                "severity": "MEDIUM",
                "details": f"Access from non-baseline country: {country}"
            })
            risk_delta += 20.0

        # --- 4. OFF-HOURS ACCESS ---
        dt_obj = datetime.fromtimestamp(event_time, tz=timezone.utc)
        hour = dt_obj.hour
        if hour not in profile.typical_hours:
            anomalies_detected.append({
                "type": "UNUSUAL_ACCESS_TIME",
                "severity": "LOW",
                "details": f"Access at {hour:02d}:00 UTC outside learned business hours"
            })
            risk_delta += 10.0

        # Apply Risk Delta with decay
        profile.add_risk(risk_delta, current_time=event_time)
        final_risk = profile.get_decayed_risk_score(current_time=event_time)

        # Update last location
        profile.last_login_time = event_time
        profile.last_lat = lat
        profile.last_lon = lon
        profile.last_country = country

        # Determine Tier
        if final_risk >= 85:
            tier = "CRITICAL"
        elif final_risk >= 60:
            tier = "HIGH"
        elif final_risk >= 30:
            tier = "MEDIUM"
        else:
            tier = "LOW"

        return {
            "username": username,
            "user_privileged": profile.privileged,
            "risk_score": final_risk,
            "risk_tier": tier,
            "anomalies_detected": anomalies_detected,
            "is_anomaly": len(anomalies_detected) > 0,
            "consecutive_failures": profile.consecutive_failures,
            "country": country
        }
