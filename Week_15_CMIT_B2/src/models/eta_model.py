"""ETA point models (OSRM baseline, Linear Regression, LightGBM, XGBoost) & Quantile Confidence."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, Tuple

import joblib
import lightgbm as lgb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
import xgboost as xgb

from src.config import OUTPUTS_DIR, ROOT_DIR
from src.models.inference_utils import format_customer_eta_range, update_live_eta

MODELS_DIR = ROOT_DIR / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)

ETA_FEATURES = [
    "road_distance_km",
    "straight_line_km",
    "circuity",
    "hour",
    "day_of_week",
    "is_weekend",
    "is_rain_day",
    "is_sale_day",
    "is_ramadan",
    "zone_congestion",
    "prep_time_min",
    "rider_hist_speed_kmh",
    "rider_hist_orders",
    "stops_before",
]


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
    # Uncertainty shrinks as rider gets closer
    total_p50 = elapsed_min + rem_p50
    total_p90 = elapsed_min + rem_p50 + (rem_p90 - rem_p50) * math.sqrt(rem_ratio)
    return {
        "elapsed_min": round(elapsed_min, 1),
        "remaining_p50_min": round(rem_p50, 1),
        "remaining_p90_min": round(elapsed_min + total_p90 - elapsed_min, 1) if False else round(total_p90 - elapsed_min, 1),
        "customer_message": format_customer_eta_range(total_p50 - elapsed_min, total_p90 - elapsed_min),
    }


def _eval_eta(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    within_5 = float(np.mean(np.abs(y_true - y_pred) <= 5.0) * 100.0)
    return {
        "mae_min": round(mae, 3),
        "rmse_min": round(rmse, 3),
        "pct_within_5min": round(within_5, 2),
    }


def train_and_evaluate_eta(df: pd.DataFrame) -> dict:
    """Train OSRM baseline, Linear Regression, LightGBM, XGBoost, and Quantile P10/P50/P90 models."""
    train_df = df[df["sim_day"] <= 45]
    test_df = df[df["sim_day"] > 45]

    if len(train_df) > 250_000:
        train_df = train_df.sample(250_000, random_state=42)
    if len(test_df) > 80_000:
        test_df = test_df.sample(80_000, random_state=42)

    X_train = train_df[ETA_FEATURES].astype(float)
    y_train = train_df["actual_delivery_min_v2"].to_numpy(dtype=float)
    X_test = test_df[ETA_FEATURES].astype(float)
    y_test = test_df["actual_delivery_min_v2"].to_numpy(dtype=float)

    # 1. OSRM/Road naive baseline
    baseline_pred = test_df["eta_min"].to_numpy(dtype=float)

    # 2. Linear Regression (Ridge)
    lr = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
    lr.fit(X_train, y_train)
    lr_pred = lr.predict(X_test)

    # 3. LightGBM Regressor
    lgb_reg = lgb.LGBMRegressor(
        n_estimators=220,
        learning_rate=0.06,
        num_leaves=47,
        subsample=0.85,
        colsample_bytree=0.85,
        random_state=42,
        verbose=-1,
    )
    lgb_reg.fit(X_train, y_train)
    lgb_pred = lgb_reg.predict(X_test)

    # 4. XGBoost Regressor
    xgb_reg = xgb.XGBRegressor(
        n_estimators=220,
        learning_rate=0.06,
        max_depth=6,
        subsample=0.85,
        colsample_bytree=0.85,
        tree_method="hist",
        random_state=42,
        n_jobs=-1,
    )
    xgb_reg.fit(X_train, y_train)
    xgb_pred = xgb_reg.predict(X_test)

    comparison = {
        "osrm_baseline": _eval_eta(y_test, baseline_pred),
        "linear_regression": _eval_eta(y_test, lr_pred),
        "lightgbm": _eval_eta(y_test, lgb_pred),
        "xgboost": _eval_eta(y_test, xgb_pred),
    }

    # Task 2: Quantile Regression (P10, P50, P90)
    q_models = {}
    q_preds = {}
    for alpha in (0.10, 0.50, 0.90):
        qm = lgb.LGBMRegressor(
            objective="quantile",
            alpha=alpha,
            n_estimators=200,
            learning_rate=0.06,
            num_leaves=40,
            random_state=42,
            verbose=-1,
        )
        qm.fit(X_train, y_train)
        q_models[f"p{int(alpha*100)}"] = qm
        q_preds[f"p{int(alpha*100)}"] = qm.predict(X_test)

    # Ensure monotonic quantiles
    p10 = np.minimum(q_preds["p10"], q_preds["p50"])
    p50 = q_preds["p50"]
    p90 = np.maximum(q_preds["p90"], p50)

    calibration = {
        "empirical_le_p10_pct": round(float(np.mean(y_test <= p10) * 100.0), 2),
        "empirical_le_p50_pct": round(float(np.mean(y_test <= p50) * 100.0), 2),
        "empirical_le_p90_pct": round(float(np.mean(y_test <= p90) * 100.0), 2),
        "interval_p10_p90_coverage_pct": round(float(np.mean((y_test >= p10) & (y_test <= p90)) * 100.0), 2),
        "mean_interval_width_min": round(float(np.mean(p90 - p10)), 2),
    }

    sample_ranges = [
        {
            "actual_min": round(float(y_test[i]), 1),
            "p50_min": round(float(p50[i]), 1),
            "p90_min": round(float(p90[i]), 1),
            "customer_range": format_customer_eta_range(p50[i], p90[i]),
            "live_update_midroute": update_live_eta(p50[i], p90[i], elapsed_min=12.0, remaining_dist_ratio=0.45),
        }
        for i in range(3)
    ]

    # Save chart
    comp_df = pd.DataFrame(comparison).T.reset_index().rename(columns={"index": "model"})
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    axes[0].bar(comp_df["model"], comp_df["mae_min"], color=["#94a3b8", "#60a5fa", "#2563eb", "#1d4ed8"])
    axes[0].set_title("ETA MAE (minutes, lower is better)")
    axes[0].set_ylabel("MAE (min)")
    axes[0].tick_params(axis="x", rotation=15)

    axes[1].bar(comp_df["model"], comp_df["pct_within_5min"], color=["#94a3b8", "#34d399", "#10b981", "#059669"])
    axes[1].set_title("ETA Accuracy (% within ±5 min, higher is better)")
    axes[1].set_ylabel("% within ±5 min")
    axes[1].tick_params(axis="x", rotation=15)
    plt.tight_layout()
    plt.savefig(OUTPUTS_DIR / "day2_eta_comparison.png", dpi=150)
    plt.close(fig)

    joblib.dump({"lgb_point": lgb_reg, "q_models": q_models, "features": ETA_FEATURES}, MODELS_DIR / "eta_models.joblib")

    return {
        "model_comparison": comparison,
        "quantile_calibration": calibration,
        "sample_customer_ranges": sample_ranges,
    }
