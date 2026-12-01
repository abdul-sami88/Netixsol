"""Prep-time prediction model & rider dispatch timing to minimize curb waiting time."""

from __future__ import annotations

import joblib
import lightgbm as lgb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error

from src.config import OUTPUTS_DIR, ROOT_DIR

MODELS_DIR = ROOT_DIR / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)

PREP_FEATURES = [
    "hour",
    "day_of_week",
    "is_weekend",
    "is_sale_day",
    "is_ramadan",
    "is_rain_day",
    "order_value_pkr",
    "zone_congestion",
    "hub_code",
]


def train_and_evaluate_prep_time(df: pd.DataFrame) -> dict:
    """Predict prep time and measure rider waiting time saved vs naive t=0 dispatch."""
    work = df.copy()
    hub_map = {h: i for i, h in enumerate(sorted(work["hub_id"].unique()))}
    work["hub_code"] = work["hub_id"].map(hub_map)

    train_df = work[work["sim_day"] <= 45]
    test_df = work[work["sim_day"] > 45]

    if len(train_df) > 250_000:
        train_df = train_df.sample(250_000, random_state=42)
    if len(test_df) > 80_000:
        test_df = test_df.sample(80_000, random_state=42)

    X_train = train_df[PREP_FEATURES].astype(float)
    y_train = train_df["prep_time_min"].to_numpy(dtype=float)
    X_test = test_df[PREP_FEATURES].astype(float)
    y_test = test_df["prep_time_min"].to_numpy(dtype=float)

    model = lgb.LGBMRegressor(
        n_estimators=180,
        learning_rate=0.06,
        num_leaves=31,
        random_state=42,
        verbose=-1,
    )
    model.fit(X_train, y_train)
    pred_prep = np.maximum(4.0, model.predict(X_test))
    prep_mae = float(mean_absolute_error(y_test, pred_prep))

    # Simulate rider travel time to pickup (mean ~5.0 min)
    rng = np.random.default_rng(42)
    travel_to_pickup = np.clip(rng.gamma(2.8, 1.8, size=len(y_test)), 1.5, 14.0)

    # Naive dispatch: rider leaves at t=0
    naive_wait = np.maximum(0.0, y_test - travel_to_pickup)

    # ML-timed dispatch: hold rider by max(0, pred_prep - travel_to_pickup - 1.0 min buffer)
    dispatch_delay = np.maximum(0.0, pred_prep - travel_to_pickup - 1.0)
    rider_arrival = dispatch_delay + travel_to_pickup
    ml_wait = np.maximum(0.0, y_test - rider_arrival)
    food_wait_for_rider = np.maximum(0.0, rider_arrival - y_test)

    mean_naive_wait = float(np.mean(naive_wait))
    mean_ml_wait = float(np.mean(ml_wait))
    saved_per_order = mean_naive_wait - mean_ml_wait
    pct_saved = (saved_per_order / max(mean_naive_wait, 1e-6)) * 100.0
    daily_hours_saved_25k = (saved_per_order * 25_000.0) / 60.0

    # Chart
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    ax.hist(naive_wait, bins=35, alpha=0.55, label=f"Naive Dispatch (mean {mean_naive_wait:.1f} min)", color="#ef4444")
    ax.hist(ml_wait, bins=35, alpha=0.65, label=f"ML-Timed Dispatch (mean {mean_ml_wait:.1f} min)", color="#10b981")
    ax.set_title("Rider Pickup Waiting Time: Naive vs ML-Timed Dispatch")
    ax.set_xlabel("Rider Waiting Time at Pickup (minutes)")
    ax.set_ylabel("Order Count")
    ax.legend()
    plt.tight_layout()
    plt.savefig(OUTPUTS_DIR / "day2_prep_wait_savings.png", dpi=150)
    plt.close(fig)

    joblib.dump({"model": model, "features": PREP_FEATURES, "hub_map": hub_map}, MODELS_DIR / "prep_time_model.joblib")

    return {
        "prep_mae_min": round(prep_mae, 3),
        "mean_true_prep_min": round(float(np.mean(y_test)), 2),
        "naive_mean_wait_min": round(mean_naive_wait, 2),
        "ml_timed_mean_wait_min": round(mean_ml_wait, 2),
        "wait_saved_per_order_min": round(saved_per_order, 2),
        "wait_reduction_pct": round(pct_saved, 2),
        "daily_rider_hours_saved_at_25k": round(daily_hours_saved_25k, 1),
        "mean_food_wait_min": round(float(np.mean(food_wait_for_rider)), 2),
    }
