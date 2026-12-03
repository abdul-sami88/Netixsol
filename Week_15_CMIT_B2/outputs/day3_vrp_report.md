# RaftarExpress Lahore — Day 3 Route Optimization (OR-Tools VRP) Report

**Instance:** 90 Lahore orders from `HUB-01` (Gulberg Central Hub), 6 bike riders (25 kg limit), real OSM road distance & travel-time matrix, tight time windows, 4 pickup-delivery pairs, and real Day 2 COD risk gate (1 unconfirmed high-risk orders).

See mathematical formulation in [vrp_formulation.md](../src/vrp/vrp_formulation.md).

---

## 1. Baselines vs. OR-Tools VRP (**Target: ≥ 15% fewer km**)

| Method | Total km | Total Time (min) | On-Time % | Express On-Time % | Workload Std (stops) | KM Gini |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Rider-Chosen | 345.99 | 1124 | 97.78% | 89.47% | 0.0 | 0.0476 |
| Nearest Neighbour | 188.39 | 807 | 100.0% | 100.0% | 0.0 | 0.0761 |
| 2-Opt | 186.05 | 802 | 100.0% | 100.0% | 0.0 | 0.086 |
| OR-Tools (Pure) | 114.55 | 654 | 100.0% | 100.0% | 7.12 | 0.3132 |
| OR-Tools (Balanced) | 128.29 | 683 | 100.0% | 100.0% | 0.82 | 0.0133 |

- **KM Reduction (OR-Tools Balanced vs. Rider-Chosen):** **62.92% fewer km** (Target ≥ 15% achieved, even with workload balanced!).

![Baseline vs OR-Tools](day3_baseline_vs_ortools.png)

---

## 2. Multi-Depot (All 7 Lahore Hubs) & 800-Rider Scaling

- **7-Hub MDVRP (70 orders, 14 riders):** **306.69 km**, **100.0%** on-time, solved in **5.0s**.
- **800-Rider Scaling:** `7 hubs x ~19 directional/H3 clusters = 133 sub-problems (6 riders, ~90 orders each)` → **~49.9s** total wall-clock on 8 workers for 25,000 daily orders.

---

## 3. OR-Tools Search Strategy Comparison

| First-Solution + Metaheuristic | Total km | On-Time % |
| :--- | :---: | :---: |
| PATH_CHEAPEST_ARC + GLS | 114.55 | 100.0% |
| LOCAL_CHEAPEST_INSERTION + GLS | 119.31 | 100.0% |
| PARALLEL_INSERTION + TABU | 117.17 | 100.0% |

---

## 4. Directional Batching & 5-Min Rolling-Horizon Re-Optimization

- **Directional Batching vs. Global Unbatched:** Sector-batched OR-Tools = **116.12 km** vs. Global Unbatched = **116.09 km**.
- **Rolling Horizon (8 waves, every 5 min, soft switch penalty = 1.8 km, active PDP pairs):**
  - Handled **3** cancellations and **3** failed deliveries.
  - **Measured Natural Route Stability:** **94.44%** across 5-min waves.

---

## 5. Fairness, Express Priority, Breaks & High-Risk COD Trade-Off

| Scenario | Total km | On-Time % | Express On-Time % | Workload Std | Fairness (1 - Gini) | Stops Served |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Pure Cost (lambda=0) | 116.03 | 100.0% | 100.0% | 6.93 | 0.7283 | 90 |
| Express + Break + COD Gate | 120.89 | 100.0% | 100.0% | 7.1 | 0.6638 | 89 |
| Balanced (lambda=150) | 136.3 | 100.0% | 100.0% | 3.18 | 0.9123 | 89 |
| Fair (lambda=400) | 132.73 | 100.0% | 100.0% | 1.86 | 0.908 | 89 |
| Strict Fairness (lambda=1000) | 141.75 | 100.0% | 100.0% | 1.86 | 0.9622 | 89 |

![Fairness Trade-Off](day3_fairness_tradeoff.png)
