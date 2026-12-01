"""End-to-end Day 2 orchestrator: ETA, Quantile Confidence, Demand Forecast, COD Risk & Prep Time."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import OUTPUTS_DIR
from src.models.data_prep import load_orders_for_day2
from src.models.eta_model import train_and_evaluate_eta
from src.models.demand_forecast import train_and_evaluate_demand
from src.models.cod_risk import train_and_evaluate_cod_risk
from src.models.prep_time import train_and_evaluate_prep_time


def _write_report(metrics: dict) -> None:
    eta = metrics["eta"]
    comp = eta["model_comparison"]
    cal = eta["quantile_calibration"]
    dem = metrics["demand_forecast"]
    cod = metrics["cod_risk"]
    prep = metrics["prep_time"]

    md = f"""# RaftarExpress Lahore — Day 2 Predictive Models Evaluation Report

All models were trained on **Days 1–45** and evaluated on a strict temporal holdout (**Days 46–60**) from PostgreSQL + PostGIS (`raftar_logistics`, 1.72M synthetic orders).

---

## 1. ETA Prediction (OSRM Baseline vs. Linear Regression vs. LightGBM vs. XGBoost)

| Model | MAE (min) | RMSE (min) | % within ±5 min |
| :--- | :---: | :---: | :---: |
| OSRM / Naive Baseline | {comp['osrm_baseline']['mae_min']} | {comp['osrm_baseline']['rmse_min']} | {comp['osrm_baseline']['pct_within_5min']}% |
| Linear Regression (Ridge) | {comp['linear_regression']['mae_min']} | {comp['linear_regression']['rmse_min']} | {comp['linear_regression']['pct_within_5min']}% |
| **LightGBM** | **{comp['lightgbm']['mae_min']}** | **{comp['lightgbm']['rmse_min']}** | **{comp['lightgbm']['pct_within_5min']}%** |
| **XGBoost** | **{comp['xgboost']['mae_min']}** | **{comp['xgboost']['rmse_min']}** | **{comp['xgboost']['pct_within_5min']}%** |

![ETA Comparison](day2_eta_comparison.png)

---

## 2. ETA with Confidence (Quantile Regression P10 / P50 / P90)

- **Calibration Check (Holdout Days 46–60):**
  - Empirical `actual <= P10`: **{cal['empirical_le_p10_pct']}%** (target 10%)
  - Empirical `actual <= P50`: **{cal['empirical_le_p50_pct']}%** (target 50%)
  - Empirical `actual <= P90`: **{cal['empirical_le_p90_pct']}%** (target 90%)
  - `[P10, P90]` 80% Interval Coverage: **{cal['interval_p10_p90_coverage_pct']}%** (mean width **{cal['mean_interval_width_min']} min**)
- **Customer Range & Live Updates:** Formatted into 5-min customer windows (e.g., `"{eta['sample_customer_ranges'][0]['customer_range']}"`) and dynamically narrowed mid-route as remaining distance shrinks.

---

## 3. 24-Hour H3 Demand Forecasting (Seasonal Naive vs. LightGBM)

Evaluated across the top {dem['top_k_hexes']} active H3 Resolution-8 hexagons at hourly granularity:

| Regime | Seasonal Naive WAPE | LightGBM WAPE |
| :--- | :---: | :---: |
| **Overall (Holdout Days 38–44 & 53–60)** | {dem['overall']['seasonal_naive_wape_pct']}% | **{dem['overall']['lightgbm_wape_pct']}%** |
| Normal Days | {dem['by_regime'].get('normal', {}).get('seasonal_naive_wape_pct', 'N/A')}% | **{dem['by_regime'].get('normal', {}).get('lightgbm_wape_pct', 'N/A')}%** |
| Ramadan Days | {dem['by_regime'].get('ramadan', {}).get('seasonal_naive_wape_pct', 'N/A')}% | **{dem['by_regime'].get('ramadan', {}).get('lightgbm_wape_pct', 'N/A')}%** |
| Sale Days | {dem['by_regime'].get('sale_day', {}).get('seasonal_naive_wape_pct', 'N/A')}% | **{dem['by_regime'].get('sale_day', {}).get('lightgbm_wape_pct', 'N/A')}%** |
| Rain Days | {dem['by_regime'].get('rain_day', {}).get('seasonal_naive_wape_pct', 'N/A')}% | **{dem['by_regime'].get('rain_day', {}).get('lightgbm_wape_pct', 'N/A')}%** |

![24h Demand Forecast](day2_demand_forecast.png)

---

## 4. COD Failed-Delivery Risk (Imbalanced LightGBM + SHAP + Actions)

- **Class Imbalance:** {cod['positive_rate_pct']}% COD refusal rate (`scale_pos_weight = {cod['scale_pos_weight']}`).
- **Metrics:** **PR-AUC = {cod['pr_auc']}**, **ROC-AUC = {cod['roc_auc']}**, **Recall @ Top 10% = {cod['recall_at_top_10pct']}%** (**{cod['lift_at_top_10pct']}× lift** over random).
- **Top SHAP Drivers:** {', '.join(d['feature'] for d in cod['top_shap_drivers'][:5])}.
- **Risk-Tier Actions:**
  - **LOW (`p < 0.45`):** {cod['action_policy']['LOW (p < 0.45)']}
  - **MEDIUM (`0.45 <= p < 0.65`):** {cod['action_policy']['MEDIUM (0.45 <= p < 0.65)']}
  - **HIGH (`p >= 0.65`):** {cod['action_policy']['HIGH (p >= 0.65)']}

![COD SHAP Summary](day2_cod_shap.png)

---

## 5. Restaurant / Hub Prep-Time Model & Rider Waiting Time Saved

- **Prep-Time MAE:** **{prep['prep_mae_min']} min** (mean true prep: {prep['mean_true_prep_min']} min)
- **Naive `t=0` Dispatch Mean Rider Wait:** **{prep['naive_mean_wait_min']} min/order**
- **ML-Timed Dispatch Mean Rider Wait:** **{prep['ml_timed_mean_wait_min']} min/order**
- **Waiting Time Saved:** **{prep['wait_saved_per_order_min']} min/order** (**{prep['wait_reduction_pct']}% reduction** → **{prep['daily_rider_hours_saved_at_25k']} rider-hours saved/day** at 25,000 orders/day)

![Prep Wait Savings](day2_prep_wait_savings.png)
"""
    (OUTPUTS_DIR / "day2_evaluation_report.md").write_text(md, encoding="utf-8")


def main() -> None:
    print("=== Loading 60-day Lahore dataset ===")
    df = load_orders_for_day2()
    print(f"Loaded {len(df):,} orders.")

    print("\n=== [1-2/5] Training ETA & Quantile Confidence Models ===")
    eta_res = train_and_evaluate_eta(df)
    print(json.dumps(eta_res, indent=2))

    print("\n=== [3/5] Training 24h H3 Demand Forecaster ===")
    dem_res = train_and_evaluate_demand(df)
    print(json.dumps(dem_res, indent=2))

    print("\n=== [4/5] Training COD Failed-Delivery Risk Classifier + SHAP ===")
    cod_res = train_and_evaluate_cod_risk(df)
    print(json.dumps(cod_res, indent=2))

    print("\n=== [5/5] Training Prep-Time Model & Measuring Wait Savings ===")
    prep_res = train_and_evaluate_prep_time(df)
    print(json.dumps(prep_res, indent=2))

    metrics = {
        "eta": eta_res,
        "demand_forecast": dem_res,
        "cod_risk": cod_res,
        "prep_time": prep_res,
    }
    (OUTPUTS_DIR / "day2_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    _write_report(metrics)
    print("\nSaved outputs/day2_metrics.json and outputs/day2_evaluation_report.md")


if __name__ == "__main__":
    main()
