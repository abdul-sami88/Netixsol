"""
Employee "Report Phishing" Feedback Loop & Triage Automation
Simulates the real-time SOC incident lifecycle:
1. Employee submits suspicious email via one-click button
2. Automated SOC Copilot triage (Headers + Content + URLs)
3. Immediate empathetic employee notification
4. Autonomous containment (DNS blocklist, firewall IOC append, and retrain queue)
"""

import os
import json
import time
from typing import Dict, Any, List
from models.phishing_detector import LLMZeroShotPhishingClassifier
from models.url_classifier import MaliciousURLClassifier

IOC_STORE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "threat_intel_iocs.json")


class ReportPhishingFeedbackLoop:
    """Manages employee phishing submissions, automated triage, and blocklist synchronization."""

    def __init__(self, ioc_store_path: str = IOC_STORE_PATH):
        self.ioc_store_path = ioc_store_path
        self.url_classifier = MaliciousURLClassifier()
        self.reported_history: List[Dict[str, Any]] = []
        self._init_ioc_store()

    def _init_ioc_store(self):
        os.makedirs(os.path.dirname(self.ioc_store_path), exist_ok=True)
        if not os.path.exists(self.ioc_store_path):
            with open(self.ioc_store_path, "w", encoding="utf-8") as f:
                json.dump({"domains": [], "ips": [], "hashes": [], "blocked_senders": []}, f, indent=2)

    def process_submission(self, submission: Dict[str, Any]) -> Dict[str, Any]:
        """Processes an employee report, executes triage, and updates perimeter defenses."""
        reporter_name = submission.get("reporter_name", "Employee")
        reporter_email = submission.get("reporter_email", "user@payrah.internal")
        email_data = submission.get("email_data", {})
        
        # 1. Automated Triaging
        llm_verdict = LLMZeroShotPhishingClassifier.audit_email(email_data)
        
        # 2. URL Deep Analysis
        url_results = []
        for u in email_data.get("urls", []):
            url_res = self.url_classifier.predict(u)
            url_results.append(url_res)

        any_malicious_url = any(r["is_malicious"] for r in url_results)
        is_confirmed_threat = llm_verdict["is_phishing"] or any_malicious_url

        # 3. Employee Notification Generation
        if is_confirmed_threat:
            employee_feedback = (
                f"Thank you {reporter_name}! Our AI SOC Copilot confirmed that this email was a malicious attack "
                f"attempting credential theft. The malicious links and sender have been blocked across PayRah's network. "
                f"No action is required from you. You did the right thing by reporting it!"
            )
            action_taken = "CONTAINED_AND_BLOCKLISTED"
            # 4. Perimeter IOC Registration
            self._register_iocs(email_data, url_results)
        else:
            employee_feedback = (
                f"Thank you {reporter_name}! We carefully reviewed this email and verified that it is legitimate "
                f"business correspondence. You can safely interact with it. Thank you for staying vigilant!"
            )
            action_taken = "VERIFIED_BENIGN"

        record = {
            "timestamp": time.time(),
            "reporter": reporter_email,
            "subject": email_data.get("subject", ""),
            "verdict": "PHISHING" if is_confirmed_threat else "BENIGN",
            "confidence": llm_verdict["confidence"],
            "action_taken": action_taken,
            "employee_feedback": employee_feedback,
            "url_analysis": url_results,
            "llm_rationale": llm_verdict["chain_of_thought_rationale"]
        }
        self.reported_history.append(record)
        return record

    def _register_iocs(self, email_data: Dict[str, Any], url_results: List[Dict[str, Any]]):
        """Appends extracted malicious indicators to perimeter blocklist."""
        try:
            with open(self.ioc_store_path, "r", encoding="utf-8") as f:
                store = json.load(f)
        except Exception:
            store = {"domains": [], "ips": [], "hashes": [], "blocked_senders": []}

        sender = email_data.get("sender")
        if sender and sender not in store["blocked_senders"]:
            store["blocked_senders"].append(sender)

        for r in url_results:
            if r["is_malicious"]:
                u = r["url"]
                domain = u.split("/")[2] if "://" in u else u.split("/")[0]
                if domain not in store["domains"]:
                    store["domains"].append(domain)

        with open(self.ioc_store_path, "w", encoding="utf-8") as f:
            json.dump(store, f, indent=2)

    def get_blocked_iocs(self) -> Dict[str, List[str]]:
        try:
            with open(self.ioc_store_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"domains": [], "ips": [], "hashes": [], "blocked_senders": []}
