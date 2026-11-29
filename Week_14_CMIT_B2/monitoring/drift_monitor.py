"""
PayRah Concept Drift Monitor
Detects feature distribution shifts in network and authentication telemetry using:
1. Population Stability Index (PSI): <0.1 No Drift, 0.1-0.2 Moderate, >0.2 Significant Drift
2. Two-sample Kolmogorov-Smirnov (KS) Test
"""

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp
from typing import Dict, Any, List


def compute_psi(expected: np.ndarray, actual: np.ndarray, buckets: int = 10) -> float:
    """Computes Population Stability Index between baseline and current distributions."""
    eps = 1e-6
    quantiles = np.linspace(0, 100, buckets + 1)
    bin_edges = np.unique(np.percentile(expected, quantiles))
    if len(bin_edges) < 2:
        return 0.0

    exp_counts, _ = np.histogram(expected, bins=bin_edges)
    act_counts, _ = np.histogram(actual, bins=bin_edges)

    exp_pct = np.maximum(exp_counts / max(1, len(expected)), eps)
    act_pct = np.maximum(act_counts / max(1, len(actual)), eps)

    psi = np.sum((act_pct - exp_pct) * np.log(act_pct / exp_pct))
    return round(float(psi), 4)


class ConceptDriftMonitor:
    """Monitors production feature streams for concept drift against a training baseline."""

    MONITORED_FEATURES = ["duration_ms", "src_bytes", "dst_bytes", "bytes_per_sec", "packets_per_sec"]

    def __init__(self, psi_threshold: float = 0.2):
        self.psi_threshold = psi_threshold

    def evaluate_drift(self, baseline_df: pd.DataFrame, current_df: pd.DataFrame) -> Dict[str, Any]:
        feature_reports: Dict[str, Dict[str, Any]] = {}
        drifted_features: List[str] = []

        for col in self.MONITORED_FEATURES:
            if col not in baseline_df.columns or col not in current_df.columns:
                continue
            base_vals = baseline_df[col].dropna().values
            curr_vals = current_df[col].dropna().values

            psi_val = compute_psi(base_vals, curr_vals)
            ks_stat, ks_p = ks_2samp(base_vals, curr_vals)
            is_drifted = psi_val >= self.psi_threshold

            if is_drifted:
                drifted_features.append(col)

            feature_reports[col] = {
                "psi": psi_val,
                "ks_stat": round(float(ks_stat), 4),
                "ks_pvalue": round(float(ks_p), 6),
                "status": "DRIFT_DETECTED" if is_drifted else "STABLE"
            }

        overall_status = "RETRAIN_RECOMMENDED" if drifted_features else "HEALTHY"
        return {
            "overall_status": overall_status,
            "psi_threshold": self.psi_threshold,
            "drifted_features": drifted_features,
            "features": feature_reports
        }
