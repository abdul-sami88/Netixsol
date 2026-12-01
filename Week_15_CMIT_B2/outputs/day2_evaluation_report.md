# RaftarExpress Lahore — Day 2 Predictive Models Evaluation Report

All models were trained on **Days 1–45** and evaluated on a strict temporal holdout (**Days 46–60**) from PostgreSQL + PostGIS (`raftar_logistics`, 1.72M synthetic orders).

---

## 1. ETA Prediction (OSRM Baseline vs. Linear Regression vs. LightGBM vs. XGBoost)

| Model | MAE (min) | RMSE (min) | % within ±5 min |
| :--- | :---: | :---: | :---: |
| OSRM / Naive Baseline | 13.527 | 15.405 | 8.28% |
| Linear Regression (Ridge) | 6.353 | 8.187 | 47.54% |
| **LightGBM** | **6.176** | **7.91** | **48.38%** |
| **XGBoost** | **6.234** | **7.957** | **47.84%** |

![ETA Comparison](day2_eta_comparison.png)

---

## 2. ETA with Confidence (Quantile Regression P10 / P50 / P90)

- **Calibration Check (Holdout Days 46–60):**
  - Empirical `actual <= P10`: **10.13%** (target 10%)
  - Empirical `actual <= P50`: **50.34%** (target 50%)
  - Empirical `actual <= P90`: **89.07%** (target 90%)
  - `[P10, P90]` 80% Interval Coverage: **78.94%** (mean width **19.13 min**)
- **Customer Range & Live Updates:** Formatted into 5-min customer windows (e.g., `"20–40 min"`) and dynamically narrowed mid-route as remaining distance shrinks.

---

## 3. 24-Hour H3 Demand Forecasting (Seasonal Naive vs. LightGBM)

Evaluated across the top 200 active H3 Resolution-8 hexagons at hourly granularity:

| Regime | Seasonal Naive WAPE | LightGBM WAPE |
| :--- | :---: | :---: |
| **Overall (Holdout Days 38–44 & 53–60)** | 43.11% | **31.13%** |
| Normal Days | 43.12% | **32.16%** |
| Ramadan Days | 43.02% | **30.52%** |
| Sale Days | 42.92% | **27.77%** |
| Rain Days | 41.64% | **31.07%** |

![24h Demand Forecast](day2_demand_forecast.png)

---

## 4. COD Failed-Delivery Risk (Imbalanced LightGBM + SHAP + Actions)

- **Class Imbalance:** 7.54% COD refusal rate (`scale_pos_weight = 12.32`).
- **Metrics:** **PR-AUC = 0.1121**, **ROC-AUC = 0.611**, **Recall @ Top 10% = 17.84%** (**1.78× lift** over random).
- **Top SHAP Drivers:** zone_congestion, zone_hist_refusal, pred_eta_p50, is_rain_day, pred_eta_p90.
- **Risk-Tier Actions:**
  - **LOW (`p < 0.45`):** Standard COD dispatch
  - **MEDIUM (`0.45 <= p < 0.65`):** Send automated WhatsApp / IVR OTP confirmation before rider dispatch
  - **HIGH (`p >= 0.65`):** Require digital prepayment / PKR 500 advance OR offer off-peak delivery slot

![COD SHAP Summary](day2_cod_shap.png)

---

## 5. Restaurant / Hub Prep-Time Model & Rider Waiting Time Saved

- **Prep-Time MAE:** **2.202 min** (mean true prep: 16.42 min)
- **Naive `t=0` Dispatch Mean Rider Wait:** **11.39 min/order**
- **ML-Timed Dispatch Mean Rider Wait:** **1.57 min/order**
- **Waiting Time Saved:** **9.82 min/order** (**86.19% reduction** → **4091.7 rider-hours saved/day** at 25,000 orders/day)

![Prep Wait Savings](day2_prep_wait_savings.png)
