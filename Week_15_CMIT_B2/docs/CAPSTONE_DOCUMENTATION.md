# RaftarExpress Lahore — Capstone Technical Documentation

## 1. System Architecture
```mermaid
flowchart LR
  OSM["Lahore OSM PBF / OSRM"] --> Routing["RoutingEngine (OSRM / OSMnx)"]
  Orders["1.72M Synthetic Orders + 800 Riders"] --> PostGIS["PostgreSQL + PostGIS (GIST + H3 Res 8/9)"]
  PostGIS --> Models["Day 2 ML: ETA (LGBM+Quantiles), Demand (24h H3), COD Risk (SHAP), Prep Time"]
  Routing --> VRP["Day 3 OR-Tools CVRP+VRPTW+PDP+MDVRP"]
  Models --> VRP
  VRP --> Sim["Day 4 SimPy Digital Twin + PPO RL Repositioning"]
  Models --> Agents["UrduLish Delivery Agent & SQL Ops Copilot"]
  PostGIS --> Agents
  GPS["800 Riders GPS / 10s WebSocket"] --> Redis["Redis State + Geofencing + Live ETA"]
  Redis --> API["FastAPI (/, /ops, /rider, /track, /metrics)"]
  Agents --> API
  VRP --> API
```

## 2. Model Cards (Day 2)
- **ETA Point & Quantile Models (`models/eta_models.joblib`):** LightGBM Regressor & Quantile (`P10`, `P50`, `P90`). Trained on Days 1–45, evaluated on Days 46–60. **MAE = 6.18 min** (vs. `13.53 min` naive baseline), **48.38%** within ±5 min, `78.94%` `[P10, P90]` coverage.
- **24h H3 Demand Forecaster (`models/demand_model.joblib`):** LightGBM over top 200 H3 Res-8 hexagons using `>=24h` lags + Ramadan/Sale/Rain flags. **WAPE = 31.13%** (vs. `43.11%` Seasonal Naive).
- **COD Failed-Delivery Risk (`models/cod_risk_model.joblib`):** Imbalanced LightGBM (`scale_pos_weight = 12.32`). **PR-AUC = 0.1121**, **Recall @ Top 10% = 17.84%** (`1.78×` lift). Top SHAP drivers: `zone_congestion`, `zone_hist_refusal`, `pred_eta_p50`, `is_rain_day`, `order_value_pkr`.
- **Prep-Time Model (`models/prep_time_model.joblib`):** LightGBM (`2.20 min MAE`), saving **9.82 min/order** rider curb wait (**4,091.7 rider-hours/day**).

## 3. Optimization Formulation & Digital Twin (Days 3 & 4)
- See [vrp_formulation.md](../src/vrp/vrp_formulation.md) for full MILP variables, constraints (CVRP, VRPTW, PDP, MDVRP, 30-min breaks), and NP-hardness proof.
- **OR-Tools Balanced:** **62.92% fewer km** than Rider-Chosen baseline (`0.0133` KM Gini), **94.44%** natural route stability across 5-min rolling waves.
- **SimPy + PPO RL:** PPO repositioning cuts late backlog by **25.4%** vs. Static Hubs (`584.78` vs. `448.89` reward).

## 4. API Reference & User Guides
- `/` — Management KPIs, Live AI Playground (Address, ETA, COD, Prep, Agent, Copilot, Live VRP)
- `/ops` — Operations Live Control Tower (7 Lahore hubs + H3 heatmap)
- `/rider` — Rider App View (25 kg load, express `<1pm` badge, break window, GPS ping)
- `/track` — Customer Live Tracking & UrduLish Support
- `/ws/tracking/{order_id}` — WebSocket live ETA & geofence push
- `/metrics` — Service uptime, request count, tracker backend & active rider count

## 5. Future Enhancements
1. Deploy dedicated OSRM Docker container (`docker compose up -d osrm`) on a 4+ GB RAM host.
2. Stream real Kafka topics into Redis Streams for multi-worker horizontal scaling.
3. Run the 14-day Switchback Hub-Day A/B test (`outputs/day5_ab_test_design.md`).
