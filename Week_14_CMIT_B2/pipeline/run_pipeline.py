"""
PayRah End-to-End Streaming & Storage Pipeline Runner
Executes the full pipeline:
1. Replay Producers emit events across 4 topics.
2. Stream Consumer polls micro-batches.
3. Hybrid Parser extracts Drain3 templates & regex fields.
4. ECS Normalizer standardizes schema and applies GeoIP/Asset/User enrichment.
5. DuckDB Sink batch-inserts structured events for EDA and dashboards.
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import time
from pipeline.streaming_engine import StreamingBroker
from pipeline.producers import ReplayProducer
from pipeline.consumer import SecurityStreamConsumer
from parsers.hybrid_parser import HybridLogParser
from normalizers.ecs_mapper import ECSNormalizer
from storage.duckdb_sink import DuckDBSecuritySink


def execute_full_pipeline(total_events: int = 25_000, db_path: str = None):
    print("=" * 70)
    print("  PAYRAH END-TO-END STREAMING, PARSING & ENRICHMENT PIPELINE")
    print(f"  Target Volume: {total_events:,} events across flows, logs, logins, emails")
    print("=" * 70)

    # 1. Initialize components
    broker = StreamingBroker(max_queue_size=200_000)
    producer = ReplayProducer(broker=broker)
    consumer = SecurityStreamConsumer(broker=broker)
    parser = HybridLogParser()
    sink = DuckDBSecuritySink(db_path=db_path)

    # Clean existing data if present
    sink.conn.execute("DELETE FROM events_ecs;")

    # 2. Produce all streams
    print("\n[Step 1/3] Generating and streaming realistic security events...")
    per_stream = total_events // 4
    counts = producer.produce_all(
        flow_count=per_stream,
        log_count=per_stream,
        auth_count=per_stream,
        email_count=per_stream,
    )
    print(f"  Published {counts['total']:,} messages to broker.")

    # 3. Micro-batch processor: Consume -> Parse -> Normalize -> Enrich -> Store
    print("\n[Step 2/3] Processing real-time stream (Parse -> Normalize -> Enrich -> Store)...")
    start_time = time.perf_counter()
    batch_buffer = []
    total_processed = 0

    def process_message(msg):
        nonlocal total_processed
        event_dict = msg.value
        raw_log = event_dict.get("raw_log")

        # Parse with Drain3 + Regex
        parsed_info = None
        if raw_log:
            stream_hint = event_dict.get("stream")
            parsed_info = parser.parse(raw_log, stream_hint=stream_hint)

        # Normalize to ECS & Enrich (GeoIP, Asset, User)
        ecs_record = ECSNormalizer.normalize(event_dict, parsed_info=parsed_info)
        batch_buffer.append(ecs_record)
        total_processed += 1

        # Flush buffer to DuckDB in batches of 1,000
        if len(batch_buffer) >= 1000:
            sink.insert_batch(batch_buffer)
            batch_buffer.clear()

    consumer.register_handler(process_message)
    consumer.run(max_events=total_events, idle_timeout_sec=0.5)

    # Flush remaining
    if batch_buffer:
        sink.insert_batch(batch_buffer)
        batch_buffer.clear()

    duration = time.perf_counter() - start_time
    pipeline_eps = total_processed / max(0.001, duration)

    # 4. Verification & Summary
    total_stored = sink.get_total_events()
    print("\n[Step 3/3] Pipeline Execution Completed Successfully!")
    print(f"  Total Events Ingested & Stored: {total_stored:,}")
    print(f"  Total Pipeline Processing Time: {duration:.3f} seconds")
    print(f"  End-to-End Pipeline Rate:       {pipeline_eps:,.1f} Events/Sec (EPS)")
    print(f"  Unique Drain3 Log Templates:    {parser.drain.get_total_clusters()}")
    print(f"  Storage Location:               {sink.db_path}")

    # Check database counts by category
    summary_df = sink.query_df("""
        SELECT event_category, count(*) as count, sum(case when is_attack then 1 else 0 end) as attacks
        FROM events_ecs
        GROUP BY event_category
        ORDER BY count DESC
    """)
    print("\n--- STORED EVENT BREAKDOWN ---")
    print(summary_df.to_string(index=False))
    print("=" * 70)

    sink.close()
    return total_stored


if __name__ == "__main__":
    execute_full_pipeline(total_events=25_000)
