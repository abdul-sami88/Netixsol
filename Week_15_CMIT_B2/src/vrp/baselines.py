"""VRP baselines: Rider-chosen order, Nearest Neighbour, and 2-Opt local search."""

from __future__ import annotations

from typing import Dict, List

import numpy as np

from src.vrp.instance import VRPInstance


def _gini(values: List[float]) -> float:
    arr = np.sort(np.array(values, dtype=float))
    if len(arr) == 0 or arr.sum() == 0:
        return 0.0
    n = len(arr)
    idx = np.arange(1, n + 1)
    return float((2.0 * np.sum(idx * arr) / (n * np.sum(arr))) - (n + 1.0) / n)


def evaluate_routes(
    inst: VRPInstance,
    routes: List[List[int]],
    include_break: bool = False,
) -> dict:
    """Evaluate total km, total time, on-time %, express on-time %, and workload fairness."""
    total_m = 0
    total_time = 0
    on_time = 0
    total_stops = 0
    express_on_time = 0
    express_total = 0
    rider_kms: List[float] = []
    rider_stops: List[int] = []

    b_start, b_end = inst.break_window

    for route in routes:
        if not route:
            rider_kms.append(0.0)
            rider_stops.append(0)
            continue
        prev = 0
        t = 0
        r_m = 0
        took_break = False

        for node in route:
            travel = int(inst.duration_min[prev, node])
            d_m = int(inst.distance_m[prev, node])
            t += travel
            r_m += d_m

            if include_break and not took_break and t >= b_start:
                t = max(t, b_end)
                took_break = True

            total_stops += 1
            if t <= int(inst.tw_end_min[node]):
                on_time += 1
            if inst.is_express[node]:
                express_total += 1
                if t <= int(inst.tw_end_min[node]):
                    express_on_time += 1

            t += int(inst.service_min[node])
            prev = node

        # Return to depot
        r_m += int(inst.distance_m[prev, 0])
        t += int(inst.duration_min[prev, 0])
        total_m += r_m
        total_time += t
        rider_kms.append(r_m / 1000.0)
        rider_stops.append(len(route))

    return {
        "total_km": round(total_m / 1000.0, 2),
        "total_time_min": int(total_time),
        "stops_served": int(total_stops),
        "on_time_pct": round(100.0 * on_time / max(1, total_stops), 2),
        "express_on_time_pct": round(100.0 * express_on_time / max(1, express_total), 2),
        "workload_std_stops": round(float(np.std(rider_stops)), 2),
        "km_gini": round(_gini(rider_kms), 4),
        "rider_kms": [round(x, 2) for x in rider_kms],
        "rider_stops": rider_stops,
    }


def _active_nodes(inst: VRPInstance, filter_unconfirmed_cod: bool = False) -> List[int]:
    nodes = list(range(1, len(inst.coords)))
    if filter_unconfirmed_cod:
        nodes = [n for n in nodes if inst.cod_confirmed[n]]
    return nodes


def rider_chosen_baseline(inst: VRPInstance, filter_unconfirmed_cod: bool = False) -> Tuple_ret:
    """Simulate rider-chosen order: riders grab FIFO/zone-grouped parcels up to 25 kg capacity."""
    nodes = _active_nodes(inst, filter_unconfirmed_cod)
    # Sort by zone name (typical human mental grouping) rather than optimal road order
    nodes_sorted = sorted(nodes, key=lambda n: (inst.zones[n], n))
    routes: List[List[int]] = [[] for _ in range(inst.num_vehicles)]
    loads = [0] * inst.num_vehicles

    r_idx = 0
    for node in nodes_sorted:
        w = int(inst.weights_kg[node])
        # Find next rider with capacity
        placed = False
        for offset in range(inst.num_vehicles):
            cand = (r_idx + offset) % inst.num_vehicles
            if loads[cand] + w <= inst.vehicle_capacity_kg:
                routes[cand].append(node)
                loads[cand] += w
                r_idx = (cand + 1) % inst.num_vehicles
                placed = True
                break
        if not placed:
            # Overflow onto lightest rider
            cand = int(np.argmin(loads))
            routes[cand].append(node)
            loads[cand] += w

    return routes, evaluate_routes(inst, routes)


def nearest_neighbour_baseline(inst: VRPInstance, filter_unconfirmed_cod: bool = False) -> tuple:
    """Greedy Nearest Neighbour construction respecting 25 kg bike capacity."""
    unvisited = set(_active_nodes(inst, filter_unconfirmed_cod))
    routes: List[List[int]] = [[] for _ in range(inst.num_vehicles)]
    loads = [0] * inst.num_vehicles
    curr = [0] * inst.num_vehicles

    # Round-robin greedy nearest feasible node
    while unvisited:
        progressed = False
        for k in range(inst.num_vehicles):
            feasible = [n for n in unvisited if loads[k] + int(inst.weights_kg[n]) <= inst.vehicle_capacity_kg]
            if not feasible:
                continue
            nxt = min(feasible, key=lambda n: int(inst.distance_m[curr[k], n]))
            routes[k].append(nxt)
            loads[k] += int(inst.weights_kg[nxt])
            curr[k] = nxt
            unvisited.remove(nxt)
            progressed = True
        if not progressed:
            break

    return routes, evaluate_routes(inst, routes)


def _route_dist(inst: VRPInstance, route: List[int]) -> int:
    if not route:
        return 0
    d = int(inst.distance_m[0, route[0]]) + int(inst.distance_m[route[-1], 0])
    for a, b in zip(route[:-1], route[1:]):
        d += int(inst.distance_m[a, b])
    return d


def two_opt_baseline(inst: VRPInstance, filter_unconfirmed_cod: bool = False) -> tuple:
    """Apply 2-opt local search on top of Nearest Neighbour routes."""
    routes, _ = nearest_neighbour_baseline(inst, filter_unconfirmed_cod)
    improved_routes: List[List[int]] = []

    for route in routes:
        best = list(route)
        if len(best) >= 4:
            improved = True
            while improved:
                improved = False
                best_d = _route_dist(inst, best)
                for i in range(len(best) - 1):
                    for j in range(i + 2, len(best)):
                        cand = best[:i] + best[i:j + 1][::-1] + best[j + 1:]
                        cand_d = _route_dist(inst, cand)
                        if cand_d < best_d:
                            best = cand
                            best_d = cand_d
                            improved = True
                            break
                    if improved:
                        break
        improved_routes.append(best)

    return improved_routes, evaluate_routes(inst, improved_routes)
