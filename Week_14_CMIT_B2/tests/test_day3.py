"""
Unit and Integration Tests for Day 3 Phishing, Threat Intel & Correlation Modules
"""

import unittest
import os
import shutil
import tempfile

from models.phishing_detector import (
    TFIDFPhishingClassifier, DistilBERTEmbedderClassifier, LLMZeroShotPhishingClassifier
)
from models.url_classifier import MaliciousURLClassifier
from models.feedback_loop import ReportPhishingFeedbackLoop
from models.mitre_rag import MitreRAGMapper, IOCExtractor
from models.alert_correlator import AlertCorrelationEngine


class TestDay3Modules(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.ioc_store = os.path.join(self.test_dir, "test_iocs.json")

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_phishing_classifiers_and_urdulish(self):
        train_emails = [
            {"subject": "Urgent password reset", "body": "Click to verify", "spf_pass": False, "dkim_pass": False, "urls": ["http://bad.xyz"]},
            {"subject": "Muaziz Sarif account block", "body": "Foran verify karein", "spf_pass": False, "dkim_pass": False, "urls": ["http://payrah-kyc.top"]},
            {"subject": "Team meeting notes", "body": "Meeting at 3pm", "spf_pass": True, "dkim_pass": True, "urls": []},
            {"subject": "Chutti ka ailan", "body": "Kal chutti hai", "spf_pass": True, "dkim_pass": True, "urls": []}
        ]
        labels = [1, 1, 0, 0]

        # TF-IDF
        clf1 = TFIDFPhishingClassifier()
        clf1.fit(train_emails, labels)
        preds1, _ = clf1.predict(train_emails)
        self.assertEqual(len(preds1), 4)

        # DistilBERT
        clf2 = DistilBERTEmbedderClassifier(hidden_dim=16, epochs=5)
        clf2.fit(train_emails, labels)
        preds2, _ = clf2.predict(train_emails)
        self.assertEqual(len(preds2), 4)

        # LLM Zero-Shot on UrduLish
        urdulish_email = {
            "subject": "Muaziz Sarif account suspend",
            "body": "Foran apna CNIC aur OTP verify karein: http://payrah-fake.xyz",
            "spf_pass": False, "dkim_pass": False, "dmarc_action": "REJECT",
            "urls": ["http://payrah-fake.xyz"]
        }
        res_llm = LLMZeroShotPhishingClassifier.audit_email(urdulish_email)
        self.assertTrue(res_llm["is_phishing"])
        self.assertTrue(res_llm["is_urdulish"])

    def test_url_classifier_and_feedback_loop(self):
        url_clf = MaliciousURLClassifier()
        analysis = url_clf.predict("http://payrah-update-account.xyz/login")
        self.assertTrue(analysis["is_malicious"])
        self.assertIn("DO NOT CLICK", analysis["employee_explanation"])

        # Feedback loop
        loop = ReportPhishingFeedbackLoop(ioc_store_path=self.ioc_store)
        res = loop.process_submission({
            "reporter_name": "Bob",
            "reporter_email": "bob@payrah.internal",
            "email_data": {
                "sender": "attacker@evil.ru",
                "subject": "Urgent block",
                "urls": ["http://evil-payrah.xyz/auth"],
                "spf_pass": False, "dkim_pass": False, "dmarc_action": "REJECT"
            }
        })
        self.assertEqual(res["verdict"], "PHISHING")
        self.assertEqual(res["action_taken"], "CONTAINED_AND_BLOCKLISTED")
        iocs = loop.get_blocked_iocs()
        self.assertIn("evil-payrah.xyz", iocs["domains"])
        self.assertIn("attacker@evil.ru", iocs["blocked_senders"])

    def test_mitre_rag_and_ioc_extractor(self):
        rag = MitreRAGMapper()
        matched = rag.map_alert_to_technique("Exfiltration of card data over DNS", top_k=1)
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0]["id"], "T1048")

        # IOC Extractor
        text = "Report on C2 185.220.101.5 and domain evil-payrah.xyz with hash 44d88612fea8a8f36de82e1278abb02f"
        iocs = IOCExtractor.extract_iocs(text)
        self.assertIn("185.220.101.5", iocs["ips"])
        self.assertIn("evil-payrah.xyz", iocs["domains"])
        self.assertIn("44d88612fea8a8f36de82e1278abb02f", iocs["md5"])

    def test_alert_correlator_multi_stage_scenarios(self):
        correlator = AlertCorrelationEngine(time_window_seconds=1800.0)
        t0 = 1000.0

        # Scenario 1 (Phishing -> Exfil)
        s1 = [
            {"alert_id": "A1", "timestamp": t0 + 10, "user": "alice", "source_ip": "1.1.1.1", "host": "h1", "kill_chain_phase": "Initial Access"},
            {"alert_id": "A2", "timestamp": t0 + 50, "user": "alice", "source_ip": "1.1.1.1", "host": "h2", "kill_chain_phase": "Credential Access"},
            {"alert_id": "A3", "timestamp": t0 + 100, "user": "alice", "source_ip": "2.2.2.2", "host": "h2", "kill_chain_phase": "Exfiltration"}
        ]
        # Scenario 2 (SSH Brute Force)
        s2 = [
            {"alert_id": "B1", "timestamp": t0 + 20, "user": "root", "source_ip": "9.9.9.9", "host": "srv1", "kill_chain_phase": "Credential Access"},
            {"alert_id": "B2", "timestamp": t0 + 40, "user": "root", "source_ip": "9.9.9.9", "host": "srv1", "kill_chain_phase": "Persistence"}
        ]

        correlator.add_alerts_batch(s1 + s2)
        incidents = correlator.correlate_incidents()
        self.assertEqual(len(incidents), 2)
        self.assertEqual(incidents[0]["alert_count"] + incidents[1]["alert_count"], 5)


if __name__ == "__main__":
    unittest.main()
