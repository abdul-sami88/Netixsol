"""
PayRah Streaming Pipeline Throughput & Latency Benchmark
Tests end-to-end event production, queue delivery, consumer ingestion,
and computes Events Per Second (EPS), p50, p95, and p99 latency quantiles.
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import time
import numpy as np
from pipeline.streaming_engine import StreamingBroker
from pipeline.producers import ReplayProducer
from pipeline.consumer import SecurityStreamConsumer


def run_throughput_benchmark(total_events: int = 20_000):
    print("=" * 70)
    print("  PAYRAH STREAMING PIPELINE: REAL-TIME THROUGHPUT & LATENCY BENCHMARK")
    print(f"  Target Volume: {total_events:,} events across 4 security topics")
    print("=" * 70)

    broker = StreamingBroker(max_queue_size=200_000)
    producer = ReplayProducer(broker=broker)
    consumer = SecurityStreamConsumer(broker=broker)

    per_stream = total_events // 4
    
    # --- PHASE 1: PRODUCER THROUGHPUT ---
    print("\n[Phase 1] Benchmarking Replay Producers...")
    start_prod = time.perf_counter()
    counts = producer.produce_all(
        flow_count=per_stream,
        log_count=per_stream,
        auth_count=per_stream,
        email_count=per_stream,
    )
    prod_duration = time.perf_counter() - start_prod
    prod_eps = total_events / prod_duration

    print(f"  Produced: {counts['total']:,} events in {prod_duration:.3f}s")
    print(f"  Producer Throughput: {prod_eps:,.1f} Events/Sec (EPS)")
    for topic, c in counts.items():
        if topic != "total":
            print(f"    - {topic}: {c:,} msgs")

    # --- PHASE 2: CONSUMER THROUGHPUT & LATENCY ---
    print("\n[Phase 2] Benchmarking Real-Time Consumer & Transit Latency...")
    latencies_ms = []

    def latency_tracker(msg):
        transit_latency = (time.time() - msg.timestamp) * 1000.0 # ms
        latencies_ms.append(transit_latency)

    consumer.register_handler(latency_tracker)

    start_cons = time.perf_counter()
    consumed_count = consumer.run(max_events=total_events, idle_timeout_sec=0.5)
    cons_duration = time.perf_counter() - start_cons
    cons_eps = consumed_count / cons_duration

    lat_array = np.array(latencies_ms) if latencies_ms else np.array([0.0])
    p50 = float(np.percentile(lat_array, 50))
    p90 = float(np.percentile(lat_array, 90))
    p95 = float(np.percentile(lat_array, 95))
    p99 = float(np.percentile(lat_array, 99))
    max_lat = float(np.max(lat_array))

    print(f"  Consumed: {consumed_count:,} events in {cons_duration:.3f}s")
    print(f"  Consumer Ingestion Rate: {cons_eps:,.1f} Events/Sec (EPS)")
    print(f"  Latency Distribution:")
    print(f"    - p50 (Median):   {p50:.3f} ms")
    print(f"    - p90:            {p90:.3f} ms")
    print(f"    - p95:            {p95:.3f} ms")
    print(f"    - p99:            {p99:.3f} ms")
    print(f"    - Max Latency:    {max_lat:.3f} ms")

    # --- VERDICT ---
    target_payrah_avg_eps = 578.7 # 50M/day
    target_payrah_peak_eps = 5000.0 # Peak burst
    print("\n" + "=" * 70)
    print("  CAPACITY ASSESSMENT FOR PAYRAH (50M Logs/Day):")
    print(f"  PayRah Average Requirement: {target_payrah_avg_eps:.1f} EPS")
    print(f"  PayRah Peak Requirement:    {target_payrah_peak_eps:.1f} EPS")
    print(f"  Pipeline Sustained EPS:     {cons_eps:,.1f} EPS")
    headroom = (cons_eps / target_payrah_peak_eps)
    print(f"  Capacity Headroom Factor:   {headroom:.1f}x over peak load")
    print("=" * 70)

    return {
        "producer_eps": prod_eps,
        "consumer_eps": cons_eps,
        "p50_ms": p50,
        "p95_ms": p95,
        "p99_ms": p99,
        "consumed_count": consumed_count
    }


if __name__ == "__main__":
    run_throughput_benchmark(total_events=20_000)
