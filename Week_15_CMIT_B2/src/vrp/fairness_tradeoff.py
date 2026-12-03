"""Fairness & operational constraints trade-off analysis + VRP visualization."""

from __future__ import annotations

from typing import List

import folium
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.config import OUTPUTS_DIR
from src.vrp.instance import VRPInstance
from src.vrp.ortools_solver import solve_ortools_vrp

RIDER_COLORS = ["#2563eb", "#16a34a", "#dc2626", "#9333ea", "#ea580c", "#0891b2"]


def run_fairness_tradeoff_sweep(inst: VRPInstance) -> List[dict]:
    """Sweep fairness span coefficient under express priority, prayer/meal break & COD gate."""
    configs = [
        {"label": "Pure Cost (lambda=0)", "span": 0, "break": False, "cod_gate": False, "exp_pen": 50},
        {"label": "Express + Break + COD Gate", "span": 0, "break": True, "cod_gate": True, "exp_pen": 2500},
        {"label": "Balanced (lambda=150)", "span": 150, "break": True, "cod_gate": True, "exp_pen": 2500},
        {"label": "Fair (lambda=400)", "span": 400, "break": True, "cod_gate": True, "exp_pen": 2500},
        {"label": "Strict Fairness (lambda=1000)", "span": 1000, "break": True, "cod_gate": True, "exp_pen": 2500},
    ]

    rows = []
    for cfg in configs:
        _, m = solve_ortools_vrp(
            inst,
            time_limit_s=8,
            fairness_span_coeff=cfg["span"],
            include_break=cfg["break"],
            filter_unconfirmed_cod=cfg["cod_gate"],
            express_penalty_per_min=cfg["exp_pen"],
        )
        rows.append({
            "scenario": cfg["label"],
            "fairness_lambda": cfg["span"],
            "prayer_meal_break": cfg["break"],
            "cod_confirmation_gate": cfg["cod_gate"],
            "total_km": m["total_km"],
            "on_time_pct": m["on_time_pct"],
            "express_on_time_pct": m["express_on_time_pct"],
            "workload_std_stops": m["workload_std_stops"],
            "fairness_index": round(1.0 - m["km_gini"], 4),
            "stops_served": m["stops_served"],
        })

    df = pd.DataFrame(rows)
    fig, ax1 = plt.subplots(figsize=(10, 4.8))
    x = np.arange(len(df))
    ax1.plot(x, df["total_km"], marker="o", color="#2563eb", linewidth=2.2, label="Total Distance (km)")
    ax1.set_ylabel("Total Distance (km)", color="#2563eb")
    ax1.set_xticks(x)
    ax1.set_xticklabels(df["scenario"], rotation=15, ha="right")

    ax2 = ax1.twinx()
    ax2.plot(x, df["on_time_pct"], marker="s", color="#16a34a", linewidth=2.0, linestyle="--", label="On-Time %")
    ax2.plot(x, df["fairness_index"] * 100.0, marker="^", color="#ea580c", linewidth=2.0, linestyle=":", label="Fairness (1 - Gini) %")
    ax2.set_ylabel("On-Time % & Fairness %", color="#16a34a")

    plt.title("Day 3 Trade-Off: Cost (km) vs. On-Time % vs. Rider Workload Fairness")
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="lower left")
    plt.tight_layout()
    plt.savefig(OUTPUTS_DIR / "day3_fairness_tradeoff.png", dpi=150)
    plt.close(fig)

    return rows


def plot_baseline_vs_ortools(comparison_rows: List[dict]) -> None:
    df = pd.DataFrame(comparison_rows)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))

    axes[0].bar(df["method"], df["total_km"], color=["#94a3b8", "#60a5fa", "#3b82f6", "#16a34a"])
    axes[0].set_title("Total Route Distance (km, lower is better)")
    axes[0].set_ylabel("Total km")
    axes[0].tick_params(axis="x", rotation=15)

    axes[1].bar(df["method"], df["on_time_pct"], color=["#94a3b8", "#60a5fa", "#3b82f6", "#16a34a"])
    axes[1].set_title("On-Time Delivery % (higher is better)")
    axes[1].set_ylabel("On-Time %")
    axes[1].tick_params(axis="x", rotation=15)

    plt.tight_layout()
    plt.savefig(OUTPUTS_DIR / "day3_baseline_vs_ortools.png", dpi=150)
    plt.close(fig)


def render_vrp_routes_map(inst: VRPInstance, routes: List[List[int]]) -> str:
    hub_lat, hub_lon = inst.coords[0]
    m = folium.Map(location=[hub_lat, hub_lon], zoom_start=12, tiles="OpenStreetMap")

    folium.Marker(
        location=[hub_lat, hub_lon],
        popup=f"<b>{inst.hub_name}</b>",
        icon=folium.Icon(color="black", icon="home", prefix="fa"),
    ).add_to(m)

    for k, route in enumerate(routes):
        color = RIDER_COLORS[k % len(RIDER_COLORS)]
        pts = [[hub_lat, hub_lon]] + [[inst.coords[n][0], inst.coords[n][1]] for n in route] + [[hub_lat, hub_lon]]
        folium.PolyLine(pts, color=color, weight=3.2, opacity=0.8, tooltip=f"Rider {k+1} ({len(route)} stops)").add_to(m)
        for seq, n in enumerate(route, start=1):
            la, lo = inst.coords[n]
            tag = "EXPRESS <1pm" if inst.is_express[n] else "Standard"
            folium.CircleMarker(
                location=[la, lo],
                radius=4.5,
                color=color,
                fill=True,
                fill_opacity=0.9,
                popup=f"Rider {k+1} Stop #{seq}<br>{inst.order_ids[n]} ({tag})<br>Wt: {inst.weights_kg[n]} kg",
            ).add_to(m)

    out = OUTPUTS_DIR / "map_day3_vrp_routes.html"
    m.save(str(out))
    return str(out)
