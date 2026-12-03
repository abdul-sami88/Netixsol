# RaftarExpress Lahore — Day 3 Route Optimization (OR-Tools VRP) Report

**Instance:** 90 Lahore orders from `HUB-01` (Gulberg Central Hub), 6 bike riders (25 kg limit), real OSM road distance & travel-time matrix, express `"before 1 pm"` windows, 4 pickup-delivery pairs, and 30-min prayer/meal break.

See mathematical formulation in [vrp_formulation.md](../src/vrp/vrp_formulation.md).

---

## 1. Baselines vs. OR-Tools VRP (**Target: ≥ 15% fewer km**)

| Method | Total km | Total Time (min) | On-Time % | Express (<1pm) On-Time % | Workload Std (stops) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Rider-Chosen | 345.99 | 1124 | 100.0% | 100.0% | 0.0 |
| Nearest Neighbour | 188.39 | 807 | 100.0% | 100.0% | 0.0 |
| 2-Opt | 186.05 | 802 | 100.0% | 100.0% | 0.0 |
| OR-Tools (GLS) | 116.35 | 653 | 100.0% | 100.0% | 6.95 |

- **KM Reduction (OR-Tools vs. Rider-Chosen Baseline):** **66.37% fewer km** (Target ≥ 15% achieved).

![Baseline vs OR-Tools](day3_baseline_vs_ortools.png)

---

## 2. OR-Tools Search Strategy Comparison

| First-Solution + Metaheuristic | Total km | On-Time % |
| :--- | :---: | :---: |
| PATH_CHEAPEST_ARC + GLS | 116.35 | 100.0% |
| LOCAL_CHEAPEST_INSERTION + GLS | 116.13 | 100.0% |
| PARALLEL_INSERTION + TABU | 111.32 | 100.0% |

---

## 3. Directional Batching & Rolling-Horizon Re-Optimization

- **Directional Sector Counts:** `{'sector_0': 12, 'sector_1': 12, 'sector_2': 20, 'sector_3': 46}`
- **Mid-Horizon Events Handled:** 6 cancellations removed, 4 failed deliveries rescheduled.
- **Mean Route Stability (locked active prefixes):** **100.0%** of unlocked stops kept their assigned rider across 15-min re-optimization waves.

---

## 4. Fairness, Express Priority, Breaks & High-Risk COD Trade-Off

| Scenario | Total km | On-Time % | Express On-Time % | Workload Std | Fairness (1 - Gini) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Pure Cost (lambda=0) | 116.35 | 100.0% | 100.0% | 6.95 | 0.7354 |
| Break + COD Gate (lambda=0) | 122.56 | 100.0% | 100.0% | 6.93 | 0.676 |
| Balanced (lambda=100) | 132.89 | 100.0% | 100.0% | 2.38 | 0.9479 |
| Fair (lambda=300) | 132.92 | 100.0% | 100.0% | 2.16 | 0.9359 |
| Strict Fairness (lambda=800) | 139.35 | 100.0% | 100.0% | 2.08 | 0.9363 |

![Fairness Trade-Off](day3_fairness_tradeoff.png)
