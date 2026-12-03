"""Dispatch policies: Greedy vs Hungarian Batch Assignment vs OR-Tools Rolling Re-Optimization."""

from __future__ import annotations

from typing import List, Tuple

import numpy as np
from ortools.constraint_solver import pywrapcp, routing_enums_pb2
from scipy.optimize import linear_sum_assignment

from src.config import HUBS
from src.geo_math import haversine_m
from src.sim.simulator import SimOrder, SimRider, generate_sim_day_orders, run_simpy_day


def assign_batch_hungarian(
    batch: List[SimOrder],
    riders: List[SimRider],
    now_min: float,
) -> List[Tuple[SimOrder, SimRider]]:
    """Optimal bipartite matching (Hungarian algorithm) between batch orders and riders."""
    assignments: List[Tuple[SimOrder, SimRider]] = []
    # Process in chunks of up to len(riders) so every order gets matched
    remaining = list(batch)
    local_busy = {r.rider_id: r.busy_until for r in riders}

    while remaining:
        chunk = remaining[: len(riders)]
        remaining = remaining[len(riders) :]
        cost = np.zeros((len(chunk), len(riders)), dtype=float)
        for i, o in enumerate(chunk):
            hub = HUBS[o.hub_idx]
            for j, r in enumerate(riders):
                wait = max(0.0, local_busy[r.rider_id] - now_min)
                dist_km = haversine_m(r.lat, r.lon, hub["lat"], hub["lon"]) / 1000.0
                cost[i, j] = wait * 0.6 + dist_km
        row_ind, col_ind = linear_sum_assignment(cost)
        for i, j in zip(row_ind, col_ind):
            r = riders[int(j)]
            assignments.append((chunk[int(i)], r))
            local_busy[r.rider_id] = max(now_min, local_busy[r.rider_id]) + 15.0

    return assignments


def assign_batch_ortools(
    batch: List[SimOrder],
    riders: List[SimRider],
    now_min: float,
) -> List[Tuple[SimRider, List[SimOrder]]]:
    """Multi-stop OR-Tools VRP batching grouped by hub for orders in a rolling window."""
    by_hub: dict[int, List[SimOrder]] = {}
    for o in batch:
        by_hub.setdefault(o.hub_idx, []).append(o)

    all_out: List[Tuple[SimRider, List[SimOrder]]] = []
    used_rider_ids: set[int] = set()

    for hub_idx, h_orders in by_hub.items():
        avail = [r for r in riders if r.rider_id not in used_rider_ids]
        if not avail:
            avail = riders
        if len(h_orders) <= 2:
            pairs = assign_batch_hungarian(h_orders, avail, now_min)
            for o, r in pairs:
                all_out.append((r, [o]))
                used_rider_ids.add(r.rider_id)
            continue

        k_riders = min(len(avail), max(1, (len(h_orders) + 2) // 3))
        pool = sorted(avail, key=lambda r: max(0.0, r.busy_until - now_min))[:k_riders]

        hub = HUBS[hub_idx]
        coords = [(hub["lat"], hub["lon"])] + [(o.lat, o.lon) for o in h_orders]
        n = len(coords)
        dist_m = np.zeros((n, n), dtype=int)
        for i in range(n):
            for j in range(i + 1, n):
                d = int(haversine_m(coords[i][0], coords[i][1], coords[j][0], coords[j][1]) * 1.529)
                dist_m[i, j] = d
                dist_m[j, i] = d

        manager = pywrapcp.RoutingIndexManager(n, k_riders, 0)
        routing = pywrapcp.RoutingModel(manager)

        def dist_cb(u_idx: int, v_idx: int) -> int:
            return int(dist_m[manager.IndexToNode(u_idx), manager.IndexToNode(v_idx)])

        cb_idx = routing.RegisterTransitCallback(dist_cb)
        routing.SetArcCostEvaluatorOfAllVehicles(cb_idx)
        routing.AddDimension(cb_idx, 0, 120_000, True, "Distance")
        routing.GetDimensionOrDie("Distance").SetGlobalSpanCostCoefficient(50)

        params = pywrapcp.DefaultRoutingSearchParameters()
        params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
        params.time_limit.FromSeconds(1)

        sol = routing.SolveWithParameters(params)
        if sol is None:
            pairs = assign_batch_hungarian(h_orders, avail, now_min)
            for o, r in pairs:
                all_out.append((r, [o]))
                used_rider_ids.add(r.rider_id)
            continue

        for v in range(k_riders):
            r_orders: List[SimOrder] = []
            idx = routing.Start(v)
            while not routing.IsEnd(idx):
                node = manager.IndexToNode(idx)
                if node != 0:
                    r_orders.append(h_orders[node - 1])
                idx = sol.Value(routing.NextVar(idx))
            if r_orders:
                all_out.append((pool[v], r_orders))
                used_rider_ids.add(pool[v].rider_id)
    return all_out


def compare_policies_10_days(n_days: int = 10, n_orders_per_day: int = 1000) -> dict:
    """Run Greedy, Hungarian, and OR-Tools on the exact same 10 simulated days."""
    day_configs = [
        {"is_rain": d in {2, 7}, "is_sale": d in {4, 9}, "is_ramadan": d in {5, 6}, "seed": 100 + d}
        for d in range(n_days)
    ]

    results = {"greedy": [], "hungarian": [], "ortools": []}
    for cfg in day_configs:
        orders = generate_sim_day_orders(
            n_orders=n_orders_per_day,
            is_rain=cfg["is_rain"],
            is_sale=cfg["is_sale"],
            is_ramadan=cfg["is_ramadan"],
            seed=cfg["seed"],
        )
        for pol, b_int in [("greedy", 4.0), ("hungarian", 4.0), ("ortools", 4.0)]:
            res = run_simpy_day(orders, n_riders=40, is_rain=cfg["is_rain"], policy=pol, batch_interval_min=b_int, seed=cfg["seed"])
            results[pol].append(res)

    summary = {}
    for pol, rows in results.items():
        summary[pol] = {
            "on_time_pct": round(float(np.mean([r["on_time_pct"] for r in rows])), 2),
            "mean_delivery_min": round(float(np.mean([r["mean_delivery_min"] for r in rows])), 2),
            "km_per_order": round(float(np.mean([r["km_per_order"] for r in rows])), 3),
            "utilisation_pct": round(float(np.mean([r["utilisation_pct"] for r in rows])), 2),
            "cost_per_order_pkr": round(float(np.mean([r["cost_per_order_pkr"] for r in rows])), 2),
        }
    return {"per_day": results, "summary_10_days": summary}
