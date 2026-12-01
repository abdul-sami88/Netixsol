"""Lightweight inference and formatting helpers (zero heavy training/plotting imports)."""

from __future__ import annotations

import math
import numpy as np


def format_customer_eta_range(p50: float, p90: float) -> str:
    """Format P50/P90 into a friendly 5-minute rounded customer ETA window, e.g., '30–40 min'."""
    low = max(5, int(5 * math.floor((p50 - 2.0) / 5.0)))
    high = max(low + 5, int(5 * math.ceil(p90 / 5.0)))
    return f"{low}–{high} min"


def update_live_eta(
    p50_initial: float,
    p90_initial: float,
    elapsed_min: float,
    remaining_dist_ratio: float,
    live_traffic_mult: float = 1.0,
) -> dict:
    """Recompute live customer ETA range as the rider progresses toward drop-off."""
    rem_ratio = float(np.clip(remaining_dist_ratio, 0.05, 1.0))
    rem_p50 = max(2.0, (p50_initial * rem_ratio) * live_traffic_mult)
    rem_p90 = max(rem_p50 + 2.0, (p90_initial * rem_ratio) * live_traffic_mult)
    total_p50 = elapsed_min + rem_p50
    total_p90 = elapsed_min + rem_p50 + (rem_p90 - rem_p50) * math.sqrt(rem_ratio)
    return {
        "elapsed_min": round(elapsed_min, 1),
        "remaining_p50_min": round(rem_p50, 1),
        "remaining_p90_min": round(total_p90 - elapsed_min, 1),
        "customer_message": format_customer_eta_range(total_p50 - elapsed_min, total_p90 - elapsed_min),
    }


def assign_cod_risk_action(prob: float) -> dict:
    """Map predicted COD refusal score to operational action."""
    if prob >= 0.65:
        return {
            "risk_tier": "HIGH",
            "action": "Require digital prepayment / PKR 500 advance OR offer off-peak delivery slot",
        }
    if prob >= 0.45:
        return {
            "risk_tier": "MEDIUM",
            "action": "Send automated WhatsApp / IVR OTP confirmation before rider dispatch",
        }
    return {
        "risk_tier": "LOW",
        "action": "Standard COD dispatch",
    }
