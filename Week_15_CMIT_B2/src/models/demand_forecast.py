"""24-hour-ahead H3 hexagon hourly demand forecasting: Seasonal Naive vs LightGBM."""

from __future__ import annotations

import joblib
import lightgbm as lgb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.config import OUTPUTS_DIR, ROOT_DIR

MODELS_DIR = ROOT_DIR / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)


def wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = float(np.sum(np.abs(y_true)))
    if denom == 0:
        return 0.0
    return float(np.sum(np.abs(y_true - y_pred)) / denom * 100.0)


def train_and_evaluate_demand(df: pd.DataFrame, top_k_hexes: int = 200) -> dict:
    """Forecast orders per H3 hexagon per hour for the next 24h (Seasonal Naive vs LightGBM)."""
    top_hexes = df["h3_res8"].value_counts().head(top_k_hexes).index.tolist()
    sub = df[df["h3_res8"].isin(top_hexes)].copy()

    # Complete (h3_res8, sim_day, hour) grid for 60 days * 24 hours
    agg = (
        sub.groupby(["h3_res8", "sim_day", "hour"], as_index=False)
        .agg(orders=("order_id", "count"))
    )
    day_flags = (
        df.groupby("sim_day", as_index=False)
        .agg(
            is_ramadan=("is_ramadan", "max"),
            is_sale_day=("is_sale_day", "max"),
            is_rain_day=("is_rain_day", "max"),
            day_of_week=("day_of_week", "first"),
            is_weekend=("is_weekend", "first"),
        )
    )

    grid = pd.MultiIndex.from_product(
        [top_hexes, range(1, 61), range(24)],
        names=["h3_res8", "sim_day", "hour"],
    ).to_frame(index=False)
    grid = grid.merge(agg, on=["h3_res8", "sim_day", "hour"], how="left")
    grid["orders"] = grid["orders"].fillna(0.0)
    grid = grid.merge(day_flags, on="sim_day", how="left")
    grid["time_idx"] = (grid["sim_day"] - 1) * 24 + grid["hour"]
    grid = grid.sort_values(["h3_res8", "time_idx"]).reset_index(drop=True)

    # 24h+ lags (valid for next-24-hour forecast)
    grp = grid.groupby("h3_res8")["orders"]
    grid["lag_24h"] = grp.shift(24)
    grid["lag_48h"] = grp.shift(48)
    grid["lag_168h"] = grp.shift(168)
    grid["roll_7d_same_hr"] = grp.transform(lambda s: s.shift(24).rolling(7, min_periods=1).mean())

    hex_code = {h: i for i, h in enumerate(top_hexes)}
    grid["hex_id"] = grid["h3_res8"].map(hex_code)

    # Drop first 7 days (168h) where seasonal lag is NaN
    model_df = grid[grid["sim_day"] >= 8].copy()
    features = [
        "hex_id", "hour", "day_of_week", "is_weekend",
        "is_ramadan", "is_sale_day", "is_rain_day",
        "lag_24h", "lag_48h", "lag_168h", "roll_7d_same_hr",
    ]

    # Train on Days 8-37 + 45-52; holdout test on Days 38-44 (Ramadan) + 53-60 (Normal/Sale/Rain)
    test_days = set(range(38, 45)) | set(range(53, 61))
    train_df = model_df[~model_df["sim_day"].isin(test_days)]
    test_df = model_df[model_df["sim_day"].isin(test_days)].copy()

    lgb_dem = lgb.LGBMRegressor(
        n_estimators=240,
        learning_rate=0.06,
        num_leaves=63,
        subsample=0.85,
        colsample_bytree=0.85,
        random_state=42,
        verbose=-1,
    )
    lgb_dem.fit(train_df[features], train_df["orders"])

    test_df["pred_lgbm"] = np.maximum(0.0, lgb_dem.predict(test_df[features]))
    test_df["pred_naive"] = test_df["lag_168h"]

    y_true = test_df["orders"].to_numpy()
    overall = {
        "seasonal_naive_wape_pct": round(wape(y_true, test_df["pred_naive"].to_numpy()), 2),
        "lightgbm_wape_pct": round(wape(y_true, test_df["pred_lgbm"].to_numpy()), 2),
    }

    by_regime = {}
    for name, mask in [
        ("normal", (~test_df["is_ramadan"].astype(bool)) & (~test_df["is_sale_day"].astype(bool)) & (~test_df["is_rain_day"].astype(bool))),
        ("ramadan", test_df["is_ramadan"].astype(bool)),
        ("sale_day", test_df["is_sale_day"].astype(bool)),
        ("rain_day", test_df["is_rain_day"].astype(bool)),
    ]:
        sub_t = test_df[mask]
        if len(sub_t) > 0:
            by_regime[name] = {
                "rows": int(len(sub_t)),
                "seasonal_naive_wape_pct": round(wape(sub_t["orders"].to_numpy(), sub_t["pred_naive"].to_numpy()), 2),
                "lightgbm_wape_pct": round(wape(sub_t["orders"].to_numpy(), sub_t["pred_lgbm"].to_numpy()), 2),
            }

    # Plot 24h sample forecasts: Ramadan Day 42 (Iftar surge) vs Sale Day 55
    d42 = test_df[test_df["sim_day"] == 42].groupby("hour", as_index=False)[["orders", "pred_naive", "pred_lgbm"]].sum()
    d55 = test_df[test_df["sim_day"] == 55].groupby("hour", as_index=False)[["orders", "pred_naive", "pred_lgbm"]].sum()
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.4))
    for ax, sub_d, title in [
        (axes[0], d42, "Ramadan Day 42 (Pre-Iftar Surge)"),
        (axes[1], d55, "Mega Sale Day 55"),
    ]:
        ax.plot(sub_d["hour"], sub_d["orders"], label="Actual Orders", color="#0f172a", linewidth=2.2, marker="o")
        ax.plot(sub_d["hour"], sub_d["pred_lgbm"], label="LightGBM 24h Forecast", color="#2563eb", linewidth=2.0, linestyle="--")
        ax.plot(sub_d["hour"], sub_d["pred_naive"], label="Seasonal Naive (t-7d)", color="#94a3b8", linewidth=1.8, linestyle=":")
        ax.set_title(title)
        ax.set_xlabel("Hour of Day (PKT)")
        ax.set_ylabel("Total Orders / Hour")
        ax.legend()
    plt.tight_layout()
    plt.savefig(OUTPUTS_DIR / "day2_demand_forecast.png", dpi=150)
    plt.close(fig)

    joblib.dump({"model": lgb_dem, "features": features, "top_hexes": top_hexes}, MODELS_DIR / "demand_model.joblib")

    return {
        "top_k_hexes": top_k_hexes,
        "overall": overall,
        "by_regime": by_regime,
    }
