"""
Unit and Integration Tests for Day 2 ML & UEBA Modules
"""

import unittest
import numpy as np
import pandas as pd

from models.dataset_builder import generate_nids_dataset
from models.ids_supervised import SupervisedIDS
from models.anomaly_unsupervised import UnsupervisedAnomalyDetector
from models.log_anomaly import TemplateCountAnomalyDetector, DeepLogLSTMDetector
from models.ueba_engine import UEBAEngine, haversine_distance_km
from models.alert_scorer import AlertScorer


class TestDay2Models(unittest.TestCase):

    def test_nids_dataset_builder(self):
        df = generate_nids_dataset(n_samples=500, attack_ratio=0.05, random_state=42)
        self.assertEqual(len(df), 500)
        self.assertIn("label", df.columns)
        self.assertIn("attack_class", df.columns)
        self.assertTrue((df["label"] == 1).sum() > 0)

    def test_supervised_ids(self):
        df = generate_nids_dataset(n_samples=600, attack_ratio=0.1, random_state=42)
        ids = SupervisedIDS(random_state=42)
        results = ids.train_and_evaluate(df, daily_traffic_scale=100_000)
        self.assertIn("XGBoost", results)
        self.assertIn("RandomForest", results)
        self.assertIn("LightGBM", results)
        self.assertGreater(results["XGBoost"]["f1_score"], 0.80)

        # Test single alert explanation
        sample = df[df["label"] == 1].iloc[0]
        exp = ids.explain_single_alert(sample)
        self.assertIn("attack_probability", exp)
        self.assertIn("reason", exp)

    def test_unsupervised_anomaly(self):
        df = generate_nids_dataset(n_samples=800, attack_ratio=0.05, random_state=42)
        df_normal = df[df["label"] == 0].iloc[:400]
        detector = UnsupervisedAnomalyDetector(contamination=0.05, random_state=42)
        detector.train_on_normal(df_normal)
        results = detector.evaluate_unseen_attacks(df.iloc[400:])
        self.assertIn("IsolationForest", results)
        self.assertIn("OneClassSVM", results)
        self.assertIn("Autoencoder", results)

    def test_ueba_engine(self):
        engine = UEBAEngine()
        # DC to Moscow in 15 mins should trigger impossible travel
        res1 = engine.evaluate_auth_event({
            "username": "alice", "privileged": True, "status": "SUCCESS",
            "country_code": "US", "source.geo.location.lat": 38.8951, "source.geo.location.lon": -77.0364,
            "timestamp": "2026-11-24T12:00:00+00:00"
        })
        self.assertEqual(res1["risk_tier"], "LOW")

        res2 = engine.evaluate_auth_event({
            "username": "alice", "privileged": True, "status": "SUCCESS",
            "country_code": "RU", "source.geo.location.lat": 55.7558, "source.geo.location.lon": 37.6173,
            "timestamp": "2026-11-24T12:15:00+00:00"
        })
        self.assertIn(res2["risk_tier"], ["HIGH", "CRITICAL"])
        anom_types = [a["type"] for a in res2["anomalies_detected"]]
        self.assertIn("IMPOSSIBLE_TRAVEL", anom_types)

    def test_alert_scorer(self):
        score = AlertScorer.calculate_score(
            supervised_prob=0.9,
            unsupervised_anomaly_score=0.8,
            ueba_risk_score=75.0,
            asset_pci_scope="CDE-Tier-1",
            user_privileged=True
        )
        self.assertGreaterEqual(score, 70.0)
        reason = AlertScorer.generate_plain_language_reason(
            score=score,
            event_category="authentication",
            ueba_anomalies=["Impossible Travel to Moscow"],
            user="alice"
        )
        self.assertIn("Alert Score", reason)
        self.assertIn("alice", reason)


if __name__ == "__main__":
    unittest.main()
