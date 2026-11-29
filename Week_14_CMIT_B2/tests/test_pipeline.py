"""
Automated Unit and Integration Tests for PayRah AI SOC Pipeline
"""

import unittest
import os
import shutil
import tempfile
from pipeline.streaming_engine import StreamingBroker
from pipeline.producers import SecurityDataGenerators, ReplayProducer
from parsers.drain_parser import DrainLogParser
from parsers.regex_parser import RegexSecurityParser
from parsers.hybrid_parser import HybridLogParser
from normalizers.ecs_mapper import ECSNormalizer
from storage.duckdb_sink import DuckDBSecuritySink


class TestPayRahPipeline(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, "test_soc.duckdb")
        self.broker = StreamingBroker()
        self.producer = ReplayProducer(broker=self.broker)
        self.parser = HybridLogParser()
        self.sink = DuckDBSecuritySink(db_path=self.db_path)

    def tearDown(self):
        self.sink.close()
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_producers_and_broker(self):
        # Test publishing flow, log, login, email
        counts = self.producer.produce_all(flow_count=10, log_count=10, auth_count=10, email_count=10)
        self.assertEqual(counts["total"], 40)
        stats = self.broker.get_stats()
        self.assertEqual(stats["published_total"], 40)

    def test_regex_parser(self):
        raw_http = '192.168.1.50 - - [2026-11-24T12:00:00Z] "POST /api/v1/payments/charge HTTP/1.1" 200 1024 "Mozilla/5.0" tx_id=tx_12345 response_time_ms=120'
        parsed = RegexSecurityParser.parse_http_access_log(raw_http)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["client_ip"], "192.168.1.50")
        self.assertEqual(parsed["http_method"], "POST")
        self.assertEqual(parsed["status_code"], 200)

        # Test Credit Card Masking
        sensitive = "User entered card 4111 2222 3333 4444 in error"
        masked = RegexSecurityParser.mask_credit_card(sensitive)
        self.assertIn("XXXX-XXXX-XXXX-4444", masked)

    def test_drain3_template_miner(self):
        log1 = "Failed login for user alice from 10.0.0.1 port 5001"
        log2 = "Failed login for user bob from 10.0.0.2 port 5002"
        res1 = self.parser.parse(log1)
        res2 = self.parser.parse(log2)
        # Both should cluster into identical template
        self.assertEqual(res1["template_id"], res2["template_id"])

    def test_ecs_normalizer_and_duckdb_sink(self):
        auth_data = SecurityDataGenerators.generate_auth_event()
        parsed = self.parser.parse(auth_data["raw_log"], stream_hint="logins")
        ecs_record = ECSNormalizer.normalize(auth_data, parsed_info=parsed)
        
        self.assertEqual(ecs_record["event.category"], "authentication")
        self.assertIn("source.geo.country_iso_code", ecs_record)
        self.assertIn("drain3.cluster_id", ecs_record)

        inserted = self.sink.insert_batch([ecs_record])
        self.assertEqual(inserted, 1)
        self.assertEqual(self.sink.get_total_events(), 1)


if __name__ == "__main__":
    unittest.main()
