"""
PayRah Real-Time Streaming Consumer
Consumes raw security events from topics, dispatches to parsing,
normalization, enrichment, and analytical storage sinks.
"""

import time
from typing import Dict, List, Any, Optional, Callable
from pipeline.streaming_engine import StreamingBroker, Message, get_broker


class SecurityStreamConsumer:
    """Consumes from PayRah security topics and processes in micro-batches."""

    def __init__(self, broker: Optional[StreamingBroker] = None, topics: Optional[List[str]] = None):
        self.broker = broker or get_broker()
        self.topics = topics or [
            "payrah.network.flows",
            "payrah.app.logs",
            "payrah.auth.logins",
            "payrah.email.events",
        ]
        self._handlers: List[Callable[[Message], None]] = []
        self._batch_handlers: List[Callable[[List[Message]], None]] = []
        self.processed_count = 0
        self.start_time = time.time()

    def register_handler(self, handler: Callable[[Message], None]):
        """Register per-message callback."""
        self._handlers.append(handler)

    def register_batch_handler(self, handler: Callable[[List[Message]], None]):
        """Register micro-batch callback."""
        self._batch_handlers.append(handler)

    def poll_batch(self, max_batch_size: int = 500, timeout: float = 0.05) -> List[Message]:
        """Polls across subscribed topics in a round-robin micro-batch fashion."""
        collected: List[Message] = []
        per_topic_budget = max(1, max_batch_size // len(self.topics))

        for topic in self.topics:
            msgs = self.broker.consume_batch(topic, max_batch_size=per_topic_budget, timeout=timeout)
            collected.extend(msgs)
            if len(collected) >= max_batch_size:
                break

        if collected:
            self.processed_count += len(collected)
            # Dispatch to per-message handlers
            if self._handlers:
                for msg in collected:
                    for h in self._handlers:
                        h(msg)
            # Dispatch to batch handlers
            if self._batch_handlers:
                for bh in self._batch_handlers:
                    bh(collected)

        return collected

    def run(self, max_events: Optional[int] = None, idle_timeout_sec: float = 2.0) -> int:
        """Runs the consumer loop until max_events reached or idle timeout expires."""
        total = 0
        last_seen = time.time()

        while True:
            batch = self.poll_batch(max_batch_size=1000, timeout=0.02)
            if batch:
                total += len(batch)
                last_seen = time.time()
                if max_events and total >= max_events:
                    break
            else:
                if (time.time() - last_seen) > idle_timeout_sec:
                    # Queue drained
                    break
                time.sleep(0.01)

        return total

    def get_metrics(self) -> Dict[str, Any]:
        elapsed = max(0.001, time.time() - self.start_time)
        return {
            "processed_count": self.processed_count,
            "elapsed_seconds": round(elapsed, 3),
            "events_per_second": round(self.processed_count / elapsed, 1),
        }
