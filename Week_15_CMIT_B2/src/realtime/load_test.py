"""Load test: 25,000 orders/day & 800 riders pinging every 10 seconds."""

from __future__ import annotations

import json
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from src.config import HUBS, OUTPUTS_DIR
from src.realtime.tracker import RealtimeTracker


def run_realtime_load_test(n_riders: int = 800, sim_seconds: int = 100) -> dict:
    """Simulate 800 riders pinging every 10s (8,000 pings) + peak order dispatches."""
    tracker = RealtimeTracker()
    rng = np.random.default_rng(42)

    # 800 riders * (100s / 10s) = 8,000 GPS pings
    n_pings = n_riders * (sim_seconds // 10)
    ping_latencies_ms = []
    geofence_hits = 0

    t0_all = time.perf_counter()
    for i in range(n_pings):
        r_idx = i % n_riders
        hub = HUBS[r_idx % len(HUBS)]
        lat = hub["lat"] + float(rng.normal(0, 0.012))
        lon = hub["lon"] + float(rng.normal(0, 0.014))
        dest_lat = hub["lat"] + float(rng.normal(0, 0.002))
        dest_lon = hub["lon"] + float(rng.normal(0, 0.002))

        t0 = time.perf_counter()
        res = tracker.ingest_ping(
            rider_id=f"RDR-{r_idx+1:04d}",
            lat=lat,
            lon=lon,
            order_id=f"ORD-{(i % 25000) + 1:07d}",
            dest_lat=dest_lat,
            dest_lon=dest_lon,
        )
        ping_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        if res["geofence"]["inside_geofence"]:
            geofence_hits += 1

    total_s = time.perf_counter() - t0_all
    arr = np.array(ping_latencies_ms)
    achieved_pps = n_pings / max(total_s, 1e-6)
    required_pps = n_riders / 10.0  # 80 pings/sec steady-state

    # Plot latency distribution
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.hist(arr, bins=40, color="#2563eb", alpha=0.8)
    ax.axvline(float(np.percentile(arr, 95)), color="#ea580c", linestyle="--", label=f"P95 = {np.percentile(arr, 95):.3f} ms")
    ax.axvline(float(np.percentile(arr, 99)), color="#dc2626", linestyle=":", label=f"P99 = {np.percentile(arr, 99):.3f} ms")
    ax.set_title(f"Real-Time GPS Tracking Load Test ({n_pings:,} Pings, 800 Riders / 10s)")
    ax.set_xlabel("Ping Ingest + Geofence + Live ETA Latency (ms)")
    ax.set_ylabel("Count")
    ax.legend()
    plt.tight_layout()
    plt.savefig(OUTPUTS_DIR / "day5_load_test.png", dpi=150)
    plt.close(fig)

    summary = {
        "backend": tracker.backend_name,
        "riders_simulated": n_riders,
        "ping_interval_s": 10,
        "required_steady_state_pings_per_sec": required_pps,
        "total_pings_tested": n_pings,
        "total_elapsed_s": round(total_s, 3),
        "achieved_throughput_pings_per_sec": round(achieved_pps, 1),
        "capacity_headroom_x": round(achieved_pps / required_pps, 1),
        "p50_latency_ms": round(float(np.percentile(arr, 50)), 4),
        "p95_latency_ms": round(float(np.percentile(arr, 95)), 4),
        "p99_latency_ms": round(float(np.percentile(arr, 99)), 4),
        "geofence_arrivals_detected": geofence_hits,
    }
    (OUTPUTS_DIR / "day5_load_test.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
