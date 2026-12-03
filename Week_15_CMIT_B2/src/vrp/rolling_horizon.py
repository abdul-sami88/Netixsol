"""Directional order batching & rolling-horizon VRP re-optimization with route stability."""

from __future__ import annotations

import math
from typing import Dict, List

import numpy as np

from src.vrp.instance import VRPInstance
from src.vrp.ortools_solver import solve_ortools_vrp


def batch_orders_by_direction(inst: VRPInstance, n_sectors: int = 4) -> Dict[int, List[int]]:
    """Group orders into directional angular sectors from the hub to reduce rider cross-city zigzagging."""
    hub_lat, hub_lon = inst.coords[0]
    cos_lat = math.cos(math.radians(hub_lat))
    sectors: Dict[int, List[int]] = {s: [] for s in range(n_sectors)}

    for node in range(1, len(inst.coords)):
        lat, lon = inst.coords[node]
        dlat = lat - hub_lat
        dlon = (lon - hub_lon) * cos_lat
        angle = (math.degrees(math.atan2(dlon, dlat)) + 360.0) % 360.0
        sector = min(n_sectors - 1, int(angle / (360.0 / n_sectors)))
        sectors[sector].append(node)

    return sectors


def simulate_rolling_horizon(inst: VRPInstance, seed: int = 42) -> dict:
    """Simulate 4 rolling-horizon re-optimization waves with locks, cancellations, failures & new arrivals."""
    rng = np.random.default_rng(seed)
    all_nodes = list(range(1, len(inst.coords)))
    n_total = len(all_nodes)

    # Wave 0 starts with ~70% of orders; Waves 1-3 inject the remaining ~30% as live arrivals
    split_0 = int(0.70 * n_total)
    split_1 = int(0.85 * n_total)
    wave_arrivals = [
        all_nodes[:split_0],
        all_nodes[split_0:split_1],
        all_nodes[split_1:],
    ]

    # Track per-rider locked prefix (completed + currently en-route next stop)
    active_pool = set(wave_arrivals[0])
    prev_assignment: Dict[int, int] = {}
    locked_by_rider: List[List[int]] = [[] for _ in range(inst.num_vehicles)]

    wave_logs = []
    cancellations_total = 0
    failures_total = 0

    for w_idx in range(3):
        if w_idx > 0:
            # Lock the first 2 uncompleted stops per rider (next-stop stability)
            for k in range(inst.num_vehicles):
                for node in prev_routes[k][:2]:
                    if node in active_pool and node not in locked_by_rider[k]:
                        locked_by_rider[k].append(node)
                        active_pool.discard(node)

            # Simulate cancellations & failed deliveries from remaining unlocked pool
            unlocked = sorted(active_pool)
            n_cancel = min(3, max(1, len(unlocked) // 15))
            n_fail = min(2, max(1, len(unlocked) // 20))
            if len(unlocked) > n_cancel + n_fail:
                cancelled = set(rng.choice(unlocked, size=n_cancel, replace=False).tolist())
                active_pool -= cancelled
                cancellations_total += len(cancelled)
                remaining = [u for u in unlocked if u not in cancelled]
                failed = set(rng.choice(remaining, size=n_fail, replace=False).tolist())
                # Failed stops are rescheduled to end-of-day (tw_end extended)
                for f in failed:
                    inst.tw_end_min[f] = min(480, int(inst.tw_end_min[f]) + 90)
                failures_total += len(failed)

            # Add new wave arrivals
            active_pool.update(wave_arrivals[w_idx])

        # Build temporary sub-instance for unlocked active orders
        unlocked_list = sorted(active_pool)
        sub_nodes = [0] + unlocked_list
        sub_inst = VRPInstance(
            hub_id=inst.hub_id,
            hub_name=inst.hub_name,
            coords=[inst.coords[i] for i in sub_nodes],
            distance_m=inst.distance_m[np.ix_(sub_nodes, sub_nodes)],
            duration_min=inst.duration_min[np.ix_(sub_nodes, sub_nodes)],
            weights_kg=inst.weights_kg[sub_nodes],
            service_min=inst.service_min[sub_nodes],
            tw_start_min=inst.tw_start_min[sub_nodes],
            tw_end_min=inst.tw_end_min[sub_nodes],
            is_express=inst.is_express[sub_nodes],
            cod_risk_score=inst.cod_risk_score[sub_nodes],
            cod_confirmed=inst.cod_confirmed[sub_nodes],
            pickup_delivery_pairs=[],
            num_vehicles=inst.num_vehicles,
            vehicle_capacity_kg=inst.vehicle_capacity_kg,
            shift_end_min=inst.shift_end_min,
            break_window=inst.break_window,
            zones=[inst.zones[i] for i in sub_nodes],
            order_ids=[inst.order_ids[i] for i in sub_nodes],
        )

        sticky_sub = {s_idx: prev_assignment[orig_n] for s_idx, orig_n in enumerate(sub_nodes) if s_idx > 0 and orig_n in prev_assignment}
        sub_routes, metrics = solve_ortools_vrp(sub_inst, time_limit_s=4, sticky_assignment=sticky_sub if sticky_sub else None)
        # Map back to original node IDs
        prev_routes = [[sub_nodes[s] for s in r] for r in sub_routes]

        # Compute route stability vs previous wave
        curr_assignment = {n: k for k, r in enumerate(prev_routes) for n in r}
        if prev_assignment:
            common = [n for n in curr_assignment if n in prev_assignment]
            stayed = sum(1 for n in common if curr_assignment[n] == prev_assignment[n])
            stability_pct = round(100.0 * stayed / max(1, len(common)), 2)
        else:
            stability_pct = 100.0
        prev_assignment = curr_assignment

        wave_logs.append({
            "wave": w_idx + 1,
            "t_min": w_idx * 15,
            "unlocked_orders": len(unlocked_list),
            "locked_orders": sum(len(x) for x in locked_by_rider),
            "total_km_unlocked": metrics["total_km"],
            "on_time_pct": metrics["on_time_pct"],
            "route_stability_pct": stability_pct,
        })

    sectors = batch_orders_by_direction(inst, n_sectors=4)
    return {
        "directional_sector_counts": {f"sector_{k}": len(v) for k, v in sectors.items()},
        "cancellations_handled": cancellations_total,
        "failed_deliveries_rescheduled": failures_total,
        "waves": wave_logs,
        "mean_route_stability_pct": round(float(np.mean([w["route_stability_pct"] for w in wave_logs[1:]])), 2),
    }
