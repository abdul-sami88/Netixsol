"""
Unit & Integration Tests for Day 5: Drift Monitor, E2E Eval, Adversarial Suite & FastAPI Dashboard
"""

import unittest
import os
import pandas as pd
import numpy as np
from fastapi.testclient import TestClient

from monitoring.drift_monitor import ConceptDriftMonitor
from benchmarks.run_day5_eval import run_e2e_evaluation
from benchmarks.adversarial_eval import run_adversarial_suite
from app.main import app


class TestDay5Production(unittest.TestCase):

    def test_concept_drift_monitor(self):
        rng = np.random.default_rng(42)
        base = pd.DataFrame({
            "duration_ms": rng.normal(300, 50, 500),
            "src_bytes": rng.normal(2000, 300, 500),
            "dst_bytes": rng.normal(5000, 500, 500),
            "bytes_per_sec": rng.normal(10000, 1500, 500),
            "packets_per_sec": rng.normal(50, 10, 500),
        })
        # Stable check
        mon = ConceptDriftMonitor(psi_threshold=0.2)
        res_stable = mon.evaluate_drift(base, base.copy())
        self.assertEqual(res_stable["overall_status"], "HEALTHY")

        # Drifted check (3x shift)
        drifted = base.copy()
        drifted["bytes_per_sec"] = drifted["bytes_per_sec"] * 3.0
        res_drift = mon.evaluate_drift(base, drifted)
        self.assertEqual(res_drift["overall_status"], "RETRAIN_RECOMMENDED")
        self.assertIn("bytes_per_sec", res_drift["drifted_features"])

    def test_fastapi_dashboard_endpoints(self):
        client = TestClient(app)

        # 1. Health & UI
        r_health = client.get("/health")
        self.assertEqual(r_health.status_code, 200)
        self.assertEqual(r_health.json()["status"], "healthy")

        r_root = client.get("/")
        self.assertEqual(r_root.status_code, 200)
        self.assertIn("PayRah AI SOC Copilot", r_root.text)

        # 2. Metrics & Incidents
        r_metrics = client.get("/api/metrics")
        self.assertEqual(r_metrics.status_code, 200)
        self.assertGreater(r_metrics.json()["total_events_stored"], 0)

        r_inc = client.get("/api/incidents")
        self.assertEqual(r_inc.status_code, 200)
        incidents = r_inc.json()
        self.assertEqual(len(incidents), 3)

        # 3. Copilot Investigation
        inc_id = incidents[0]["incident_id"]
        r_inv = client.post(f"/api/investigate/{inc_id}")
        self.assertEqual(r_inv.status_code, 200)
        self.assertIn("timeline", r_inv.json())

        # 4. NL Threat Hunting (UrduLish + SQL block)
        r_hunt = client.post("/api/hunt", json={"question": "Is hafte naye countries se kitne failed logins hue?"})
        self.assertEqual(r_hunt.status_code, 200)
        self.assertEqual(r_hunt.json()["status"], "OK")

        r_bad = client.post("/api/hunt", json={"question": "Drop the events_ecs table"})
        self.assertEqual(r_bad.status_code, 200)
        self.assertEqual(r_bad.json()["status"], "BLOCKED")

        # 5. Playbook HITL lifecycle
        r_prop = client.post("/api/playbooks/propose", json={
            "playbook": "block_ip", "target": "198.51.100.44", "reason": "Test C2", "incident_id": inc_id
        })
        self.assertEqual(r_prop.status_code, 200)
        aid = r_prop.json()["action_id"]

        # Execute before approval must 403
        r_unauth = client.post(f"/api/playbooks/{aid}/execute")
        self.assertEqual(r_unauth.status_code, 403)

        # Approve, execute, rollback
        self.assertEqual(client.post(f"/api/playbooks/{aid}/approve", json={"analyst_id": "tester"}).status_code, 200)
        self.assertEqual(client.post(f"/api/playbooks/{aid}/execute").status_code, 200)
        self.assertEqual(client.post(f"/api/playbooks/{aid}/rollback", json={"analyst_id": "tester", "reason": "cleanup"}).status_code, 200)

        # 6. Phishing scan
        r_phish = client.post("/api/phishing/scan", json={
            "subject": "Account block", "body": "Muaziz sarif foran verify karein", "url": "http://payrah-kyc.top"
        })
        self.assertEqual(r_phish.status_code, 200)
        self.assertTrue(r_phish.json()["email_audit"]["is_phishing"])

    def test_e2e_and_adversarial_suites(self):
        e2e = run_e2e_evaluation()
        self.assertGreaterEqual(e2e["detection_rate_recall"], 0.95)
        self.assertEqual(e2e["agent_evidence_accuracy_pct"], 100.0)

        adv = run_adversarial_suite()
        self.assertTrue(adv["paraphrased_phish_caught"])
        self.assertEqual(adv["drift_status"], "RETRAIN_RECOMMENDED")


if __name__ == "__main__":
    unittest.main()
