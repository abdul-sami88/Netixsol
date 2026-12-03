"""Google OR-Tools VRP solver with CVRP, VRPTW, PDP, shifts, breaks, and fairness."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from src.vrp.baselines import evaluate_routes
from src.vrp.instance import VRPInstance

FIRST_SOLUTION_MAP = {
    "PATH_CHEAPEST_ARC": routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC,
    "AUTOMATIC": routing_enums_pb2.FirstSolutionStrategy.AUTOMATIC,
    "LOCAL_CHEAPEST_INSERTION": routing_enums_pb2.FirstSolutionStrategy.LOCAL_CHEAPEST_INSERTION,
    "PARALLEL_CHEAPEST_INSERTION": routing_enums_pb2.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION,
}

METAHEURISTIC_MAP = {
    "GUIDED_LOCAL_SEARCH": routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH,
    "TABU_SEARCH": routing_enums_pb2.LocalSearchMetaheuristic.TABU_SEARCH,
    "SIMULATED_ANNEALING": routing_enums_pb2.LocalSearchMetaheuristic.SIMULATED_ANNEALING,
}


def solve_ortools_vrp(
    inst: VRPInstance,
    first_solution: str = "PATH_CHEAPEST_ARC",
    metaheuristic: str = "GUIDED_LOCAL_SEARCH",
    time_limit_s: int = 8,
    fairness_span_coeff: int = 0,
    include_break: bool = False,
    filter_unconfirmed_cod: bool = False,
    express_penalty_per_min: int = 1200,
    sticky_assignment: Optional[Dict[int, int]] = None,
    switch_penalty_m: int = 1800,
    starts: Optional[List[int]] = None,
    ends: Optional[List[int]] = None,
) -> Tuple[List[List[int]], dict]:
    """Solve Lahore CVRP+VRPTW+PDP(+MDVRP) with OR-Tools and return (routes, metrics)."""
    active_nodes = [
        n for n in range(1, len(inst.coords))
        if (not filter_unconfirmed_cod or inst.cod_confirmed[n])
    ]
    n_depots = 1 if starts is None else len(set(starts))
    # Depot nodes are 0..n_depots-1; customer nodes are sub_to_orig[n_depots..]
    depot_orig = list(range(n_depots))
    sub_to_orig = depot_orig + [n for n in active_nodes if n >= n_depots]
    orig_to_sub = {orig: sub for sub, orig in enumerate(sub_to_orig)}
    n_sub = len(sub_to_orig)

    if starts is not None and ends is not None:
        manager = pywrapcp.RoutingIndexManager(n_sub, inst.num_vehicles, starts, ends)
    else:
        manager = pywrapcp.RoutingIndexManager(n_sub, inst.num_vehicles, 0)
    routing = pywrapcp.RoutingModel(manager)

    # 1. Distance callback & dimension (with optional soft rider-switch penalty for rolling stability)
    def distance_cb(from_index: int, to_index: int) -> int:
        u = sub_to_orig[manager.IndexToNode(from_index)]
        v = sub_to_orig[manager.IndexToNode(to_index)]
        return int(inst.distance_m[u, v])

    dist_cb_idx = routing.RegisterTransitCallback(distance_cb)
    if sticky_assignment:
        for k in range(inst.num_vehicles):
            def _make_veh_cb(veh_k: int):
                def _cb(from_index: int, to_index: int) -> int:
                    u = sub_to_orig[manager.IndexToNode(from_index)]
                    v = sub_to_orig[manager.IndexToNode(to_index)]
                    cost = int(inst.distance_m[u, v])
                    if v in sticky_assignment and sticky_assignment[v] != veh_k:
                        cost += int(switch_penalty_m)
                    return cost
                return _cb
            v_cb = routing.RegisterTransitCallback(_make_veh_cb(k))
            routing.SetArcCostEvaluatorOfVehicle(v_cb, k)
    else:
        routing.SetArcCostEvaluatorOfAllVehicles(dist_cb_idx)

    routing.AddDimension(dist_cb_idx, 0, 250_000, True, "Distance")
    dist_dim = routing.GetDimensionOrDie("Distance")
    if fairness_span_coeff > 0:
        dist_dim.SetGlobalSpanCostCoefficient(int(fairness_span_coeff))

    # 2. Capacity dimension (25 kg bike limit)
    def demand_cb(from_index: int) -> int:
        u = sub_to_orig[manager.IndexToNode(from_index)]
        return int(inst.weights_kg[u])

    demand_cb_idx = routing.RegisterUnaryTransitCallback(demand_cb)
    routing.AddDimensionWithVehicleCapacity(
        demand_cb_idx,
        0,
        [int(inst.vehicle_capacity_kg)] * inst.num_vehicles,
        True,
        "Capacity",
    )

    # 3. Time dimension (road travel time + service time + shift & time windows + breaks)
    def time_cb(from_index: int, to_index: int) -> int:
        u = sub_to_orig[manager.IndexToNode(from_index)]
        v = sub_to_orig[manager.IndexToNode(to_index)]
        return int(inst.duration_min[u, v]) + int(inst.service_min[u])

    time_cb_idx = routing.RegisterTransitCallback(time_cb)
    horizon = int(inst.shift_end_min + 120)
    routing.AddDimension(time_cb_idx, 60, horizon, False, "Time")
    time_dim = routing.GetDimensionOrDie("Time")

    for sub_idx in range(n_depots, n_sub):
        orig = sub_to_orig[sub_idx]
        idx = manager.NodeToIndex(sub_idx)
        time_dim.CumulVar(idx).SetRange(int(inst.tw_start_min[orig]), horizon)
        penalty = express_penalty_per_min if inst.is_express[orig] else 120
        time_dim.SetCumulVarSoftUpperBound(idx, int(inst.tw_end_min[orig]), penalty)

    for v in range(inst.num_vehicles):
        start_idx = routing.Start(v)
        end_idx = routing.End(v)
        time_dim.CumulVar(start_idx).SetRange(0, 30)
        time_dim.CumulVar(end_idx).SetRange(0, int(inst.shift_end_min + 60))
        if include_break:
            b_start, b_end = inst.break_window
            break_iv = routing.solver().FixedDurationIntervalVar(
                b_start, b_end - (b_end - b_start), b_end - b_start, False, f"Break_{v}"
            )
            time_dim.SetBreakIntervalsOfVehicle([break_iv], v, [0] * routing.Size())

    # 4. Pickup & Delivery pairs
    for p_orig, d_orig in inst.pickup_delivery_pairs:
        if p_orig in orig_to_sub and d_orig in orig_to_sub:
            p_idx = manager.NodeToIndex(orig_to_sub[p_orig])
            d_idx = manager.NodeToIndex(orig_to_sub[d_orig])
            routing.AddPickupAndDelivery(p_idx, d_idx)
            routing.solver().Add(routing.VehicleVar(p_idx) == routing.VehicleVar(d_idx))
            routing.solver().Add(time_dim.CumulVar(p_idx) <= time_dim.CumulVar(d_idx))

    # Search parameters
    params = pywrapcp.DefaultRoutingSearchParameters()
    params.first_solution_strategy = FIRST_SOLUTION_MAP.get(
        first_solution, routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    )
    params.local_search_metaheuristic = METAHEURISTIC_MAP.get(
        metaheuristic, routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    )
    params.time_limit.FromSeconds(int(time_limit_s))

    sol = routing.SolveWithParameters(params)
    if sol is None:
        return [[] for _ in range(inst.num_vehicles)], {"status": "INFEASIBLE"}

    routes: List[List[int]] = []
    for v in range(inst.num_vehicles):
        r: List[int] = []
        idx = routing.Start(v)
        while not routing.IsEnd(idx):
            node_sub = manager.IndexToNode(idx)
            if node_sub >= n_depots:
                r.append(sub_to_orig[node_sub])
            idx = sol.Value(routing.NextVar(idx))
        routes.append(r)

    metrics = evaluate_routes(inst, routes, include_break=include_break)
    metrics["status"] = "OPTIMAL_OR_FEASIBLE"
    metrics["strategy"] = f"{first_solution}+{metaheuristic}"
    return routes, metrics
