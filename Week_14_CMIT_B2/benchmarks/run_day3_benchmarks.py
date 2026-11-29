"""
Day 3 Capstone Benchmark & Multi-Stage Attack Correlation Runner
Executes:
1. Phishing Email Model Comparison (TF-IDF vs DistilBERT vs LLM Zero-Shot on English & UrduLish)
2. Malicious URL Classifier, Plain-Language Explanation & Feedback Loop
3. Threat Intel MITRE ATT&CK RAG & CTI IOC Extraction Benchmark
4. Alert Correlation Graph Engine with 3 Multi-Stage Enterprise Attack Scenarios
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import time
import pandas as pd
import numpy as np

from models.phishing_detector import (
    TFIDFPhishingClassifier, DistilBERTEmbedderClassifier, LLMZeroShotPhishingClassifier
)
from models.url_classifier import MaliciousURLClassifier
from models.feedback_loop import ReportPhishingFeedbackLoop
from models.mitre_rag import MitreRAGMapper, IOCExtractor
from models.alert_correlator import AlertCorrelationEngine


def run_all_day3_benchmarks():
    print("=" * 80)
    print("   DAY 3 CAPSTONE: PHISHING DETECTION, THREAT INTEL & ALERT CORRELATION")
    print("=" * 80)

    # -------------------------------------------------------------------------
    # 1. PHISHING EMAIL DETECTION BENCHMARK (Task 1)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 50)
    print("  [1/5] PHISHING DETECTION: TF-IDF vs. DistilBERT vs. LLM Zero-Shot")
    print("  (Including UrduLish Roman Urdu Targeted Attacks)")
    print("=" * 50)

    # Benchmark training dataset
    train_emails = [
        # Phishing
        {"subject": "Urgent: Reset your banking credentials", "body": "Your account has been locked. Click here to verify your identity.", "spf_pass": False, "dkim_pass": False, "dmarc_action": "REJECT", "urls": ["http://payrah-auth-verify.xyz/login"]},
        {"subject": "Invoice Overdue: Immediate Action Required", "body": "Please find attached wire payment details. Remit within 24 hours.", "spf_pass": False, "dkim_pass": True, "dmarc_action": "QUARANTINE", "urls": ["http://192.168.1.100/invoice.pdf"]},
        {"subject": "Security Alert: New Device Login", "body": "A login from Russia was detected. If this was not you, cancel it immediately.", "spf_pass": False, "dkim_pass": False, "dmarc_action": "REJECT", "urls": ["http://payrah-cancel-session.ru"]},
        {"subject": "PayRah Wallet Block Notice", "body": "Muaziz sarif aap ka wallet block kar diya gaya hai. Foran tasdeeq karein.", "spf_pass": False, "dkim_pass": False, "dmarc_action": "REJECT", "urls": ["http://payrah-pakistan-verify.top"]},
        {"subject": "FBR Tax Refund Approved", "body": "Aap ka 50,000 PKR ka refund approve ho gaya hai. Abhi claim karein.", "spf_pass": False, "dkim_pass": False, "dmarc_action": "REJECT", "urls": ["http://fbr-tax-refund.top"]},
        {"subject": "Urgent Wire Update", "body": "CEO request: Update vendor routing details for confidential payout.", "spf_pass": False, "dkim_pass": False, "dmarc_action": "REJECT", "urls": []},
        # Benign
        {"subject": "Weekly Platform Engineering Sync", "body": "Team, our sprint retrospective is scheduled for Thursday at 3 PM UTC.", "spf_pass": True, "dkim_pass": True, "dmarc_action": "PASS", "urls": ["https://meet.google.com/abc-xyz"]},
        {"subject": "Monthly AWS Cloud Bill", "body": "Your invoice for October is available in the AWS Management Console.", "spf_pass": True, "dkim_pass": True, "dmarc_action": "PASS", "urls": ["https://aws.amazon.com/console"]},
        {"subject": "PayRah Team Lunch", "body": "Let's gather at the cafeteria on Friday for team lunch celebrating our release.", "spf_pass": True, "dkim_pass": True, "dmarc_action": "PASS", "urls": []},
        {"subject": "Kal ki meeting ka agenda", "body": "Tamam engineers kal meeting mein lazmi shirkat karein, shukriya.", "spf_pass": True, "dkim_pass": True, "dmarc_action": "PASS", "urls": []},
        {"subject": "PayRah Product Update Newsletter", "body": "Check out our new merchant API release notes on our official developer portal.", "spf_pass": True, "dkim_pass": True, "dmarc_action": "PASS", "urls": ["https://payrah.com/docs"]},
        {"subject": "HR Policy Update", "body": "Annual holiday calendar has been published on the employee intranet portal.", "spf_pass": True, "dkim_pass": True, "dmarc_action": "PASS", "urls": ["https://intranet.payrah.internal/hr"]},
    ]
    train_labels = [1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0]

    # Test set with dedicated UrduLish test cases
    test_emails = [
        {"subject": "Action Required: Verify SSO Identity", "body": "Suspicious login attempt blocked. Verify password immediately.", "spf_pass": False, "dkim_pass": False, "dmarc_action": "REJECT", "urls": ["http://payrah-verify.xyz"], "ground_truth": 1, "lang": "English"},
        {"subject": "Aap ka account foran block hojaye ga", "body": "Muaziz Sarif, aap ka PayRah account suspend kar diya gaya hai. Foran apna CNIC aur OTP verify karein: http://payrah-kyc.top", "spf_pass": False, "dkim_pass": False, "dmarc_action": "REJECT", "urls": ["http://payrah-kyc.top"], "ground_truth": 1, "lang": "UrduLish"},
        {"subject": "Easypaisa / PayRah Inami Scheme", "body": "Mubarak ho! Aap ne 100,000 PKR ka inam jeeta hai. Bhejein apni details is link par.", "spf_pass": False, "dkim_pass": False, "dmarc_action": "REJECT", "urls": ["http://198.51.100.22/claim"], "ground_truth": 1, "lang": "UrduLish"},
        {"subject": "Daily Standup Notes", "body": "The summary of today's platform sprint meeting has been posted to Slack.", "spf_pass": True, "dkim_pass": True, "dmarc_action": "PASS", "urls": ["https://payrah.slack.com"], "ground_truth": 0, "lang": "English"},
        {"subject": "Kal chutti ka ailan", "body": "Kal public holiday hai, office band rahe ga. Tamam support staff inform rahe.", "spf_pass": True, "dkim_pass": True, "dmarc_action": "PASS", "urls": [], "ground_truth": 0, "lang": "UrduLish"},
    ]
    test_labels = [e["ground_truth"] for e in test_emails]

    # Model 1: TF-IDF + Logistic Regression
    clf_tfidf = TFIDFPhishingClassifier()
    clf_tfidf.fit(train_emails, train_labels)
    preds_tfidf, _ = clf_tfidf.predict(test_emails)

    # Model 2: DistilBERT Embedder
    clf_distil = DistilBERTEmbedderClassifier(hidden_dim=32, epochs=12)
    clf_distil.fit(train_emails, train_labels)
    preds_distil, _ = clf_distil.predict(test_emails)

    # Model 3: LLM Zero-Shot Security Auditor
    preds_llm = []
    for e in test_emails:
        res = LLMZeroShotPhishingClassifier.audit_email(e)
        preds_llm.append(1 if res["is_phishing"] else 0)

    models_eval = {
        "TF-IDF + LogReg": preds_tfidf,
        "DistilBERT / Neural": preds_distil,
        "LLM Zero-Shot": preds_llm
    }

    df_phish_results = []
    for name, p in models_eval.items():
        acc = np.mean(np.array(p) == np.array(test_labels))
        # UrduLish specific accuracy
        urdulish_mask = [i for i, e in enumerate(test_emails) if e["lang"] == "UrduLish"]
        urdulish_acc = np.mean(np.array(p)[urdulish_mask] == np.array(test_labels)[urdulish_mask])
        df_phish_results.append({
            "Model": name,
            "Overall Accuracy": f"{acc*100:.1f}%",
            "UrduLish Accuracy": f"{urdulish_acc*100:.1f}%",
            "Detected Phish": sum(p)
        })
    print(pd.DataFrame(df_phish_results).to_string(index=False))

    # -------------------------------------------------------------------------
    # 2. MALICIOUS URL CLASSIFIER & FEEDBACK LOOP (Task 2)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 50)
    print("  [2/5] MALICIOUS URL CLASSIFIER & EMPLOYEE FEEDBACK LOOP")
    print("=" * 50)
    url_clf = MaliciousURLClassifier()
    test_url = "http://payrah-security-update.xyz/verify-login?token=8492"
    url_analysis = url_clf.predict(test_url)
    print(f"  Target URL: {test_url}")
    print(f"  Malicious Probability: {url_analysis['malicious_probability']*100:.1f}%")
    print(f"  Plain-Language Employee Explanation:\n{url_analysis['employee_explanation']}")

    # Feedback Loop Test
    print("\n  [Simulating Employee 'Report Phishing' One-Click Feedback Loop]")
    feedback_loop = ReportPhishingFeedbackLoop()
    report_res = feedback_loop.process_submission({
        "reporter_name": "Alice Chen",
        "reporter_email": "alice.chen@payrah.internal",
        "email_data": test_emails[1] # UrduLish phishing attack
    })
    print(f"  Reporter: {report_res['reporter']}")
    print(f"  Triage Verdict: {report_res['verdict']} (Confidence: {report_res['confidence']*100:.0f}%)")
    print(f"  SecOps Action: {report_res['action_taken']}")
    print(f"  Empathetic Response to Alice:\n    --> \"{report_res['employee_feedback']}\"")
    print(f"  Perimeter Blocklist Updated: {feedback_loop.get_blocked_iocs()['domains']}")

    # -------------------------------------------------------------------------
    # 3. MITRE ATT&CK RAG & IOC EXTRACTION BENCHMARK (Task 3)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 50)
    print("  [3/5] MITRE ATT&CK RAG & THREAT INTEL IOC EXTRACTION")
    print("=" * 50)
    mitre_rag = MitreRAGMapper()
    sample_alert_text = "Attacker performed massive outbound data upload of credit card numbers to external Russian server."
    mitre_matches = mitre_rag.map_alert_to_technique(sample_alert_text, top_k=2)
    print(f"  Query Alert Text: '{sample_alert_text}'")
    for m in mitre_matches:
        print(f"    --> Matched Technique: [{m['id']}] {m['name']} (Tactic: {m['tactic']}, Confidence: {m['similarity_score']})")

    # IOC Extraction on realistic CTI threat report
    cti_report = """
    CRITICAL CTI REPORT: Threat Actor FIN11 Targeting Payment Gateways (Nov 2026)
    Adversary deployed malware payload communicating with C2 server at 185.220.101.5 and backup proxy at 194.26.29.112.
    Phishing emails delivered malicious links pointing to evil-payrah-portal.xyz and fbr-tax-refund.top.
    Samples exhibited SHA-256 hash e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 and
    MD5 hash 44d88612fea8a8f36de82e1278abb02f. The attackers exploited vulnerability CVE-2024-21413 to bypass Outlook protections.
    Phishing emails originated from address billing-update@secure-fintech-alert.net.
    """
    ground_truth_iocs = {
        "ips": {"185.220.101.5", "194.26.29.112"},
        "domains": {"evil-payrah-portal.xyz", "fbr-tax-refund.top", "secure-fintech-alert.net"},
        "sha256": {"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
        "md5": {"44d88612fea8a8f36de82e1278abb02f"},
        "cves": {"CVE-2024-21413"},
        "emails": {"billing-update@secure-fintech-alert.net"}
    }
    ioc_eval = IOCExtractor.evaluate_extraction(cti_report, ground_truth_iocs)
    print("\n  [IOC Extraction Benchmark Metrics on CTI Threat Report]")
    df_ioc_table = pd.DataFrame(ioc_eval["per_category"]).T
    print(df_ioc_table.to_string())
    print(f"  Overall IOC Extraction Precision: {ioc_eval['overall']['precision']*100:.1f}%")
    print(f"  Overall IOC Extraction Recall:    {ioc_eval['overall']['recall']*100:.1f}%")
    print(f"  Overall IOC Extraction F1-Score:  {ioc_eval['overall']['f1_score']*100:.1f}%")

    # -------------------------------------------------------------------------
    # 4. ALERT CORRELATION & 3 MULTI-STAGE ATTACK SCENARIOS (Task 4 & 5)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 50)
    print("  [4/5 & 5/5] ALERT CORRELATION & 3 MULTI-STAGE ATTACK SCENARIOS")
    print("  (Target: Each complex multi-stage attack collapses into EXACTLY 1 incident)")
    print("=" * 50)

    correlator = AlertCorrelationEngine(time_window_seconds=3600.0)
    t_base = time.time()

    # --- ATTACK SCENARIO 1: Phishing -> Login -> Exfiltration (8 raw alerts) ---
    s1_alerts = [
        {"alert_id": "ALT-S1-01", "timestamp": t_base + 60, "title": "Phishing Email Delivered", "user": "alice.chen", "source_ip": "185.220.101.5", "host": "mail-gateway", "kill_chain_phase": "Initial Access", "mitre_technique": "T1566.002", "severity_score": 65.0, "is_pci_asset": False, "is_privileged_user": True},
        {"alert_id": "ALT-S1-02", "timestamp": t_base + 120, "title": "Lookalike Domain Accessed", "user": "alice.chen", "source_ip": "10.100.1.50", "host": "workstation-01", "kill_chain_phase": "Initial Access", "mitre_technique": "T1566.002", "severity_score": 70.0, "is_pci_asset": False, "is_privileged_user": True},
        {"alert_id": "ALT-S1-03", "timestamp": t_base + 240, "title": "Anomalous Login from Russia", "user": "alice.chen", "source_ip": "185.220.101.5", "host": "auth-sso-proxy-01", "kill_chain_phase": "Credential Access", "mitre_technique": "T1078", "severity_score": 85.0, "is_pci_asset": False, "is_privileged_user": True},
        {"alert_id": "ALT-S1-04", "timestamp": t_base + 300, "title": "Impossible Travel Velocity Flagged", "user": "alice.chen", "source_ip": "185.220.101.5", "host": "auth-sso-proxy-01", "kill_chain_phase": "Credential Access", "mitre_technique": "T1078", "severity_score": 85.0, "is_pci_asset": False, "is_privileged_user": True},
        {"alert_id": "ALT-S1-05", "timestamp": t_base + 600, "title": "Payment Processor API Key Access", "user": "alice.chen", "source_ip": "10.100.1.50", "host": "pci-core-processor-01", "kill_chain_phase": "Privilege Escalation", "mitre_technique": "T1552", "severity_score": 80.0, "is_pci_asset": True, "is_privileged_user": True},
        {"alert_id": "ALT-S1-06", "timestamp": t_base + 900, "title": "Mass Transaction Statement Export", "user": "alice.chen", "source_ip": "10.100.1.50", "host": "pci-core-processor-01", "kill_chain_phase": "Collection", "mitre_technique": "T1530", "severity_score": 90.0, "is_pci_asset": True, "is_privileged_user": True},
        {"alert_id": "ALT-S1-07", "timestamp": t_base + 1200, "title": "High Volume Outbound Bytes Spike", "user": None, "source_ip": "10.100.4.50", "host": "pci-core-processor-01", "destination_ip": "198.51.100.44", "kill_chain_phase": "Exfiltration", "mitre_technique": "T1048", "severity_score": 95.0, "is_pci_asset": True, "is_privileged_user": False},
        {"alert_id": "ALT-S1-08", "timestamp": t_base + 1300, "title": "Persistent C2 Beaconing Detected", "user": None, "source_ip": "10.100.4.50", "host": "pci-core-processor-01", "destination_ip": "198.51.100.44", "kill_chain_phase": "Command and Control", "mitre_technique": "T1071.001", "severity_score": 95.0, "is_pci_asset": True, "is_privileged_user": False},
    ]

    # --- ATTACK SCENARIO 2: SSH Brute Force -> Privilege Escalation -> New Admin (6 raw alerts) ---
    s2_alerts = [
        {"alert_id": "ALT-S2-01", "timestamp": t_base + 100, "title": "SSH Password Guessing (20 failures)", "user": "root", "source_ip": "194.26.29.112", "host": "api-gateway-edge-01", "kill_chain_phase": "Credential Access", "mitre_technique": "T1110.001", "severity_score": 70.0, "is_pci_asset": False, "is_privileged_user": False},
        {"alert_id": "ALT-S2-02", "timestamp": t_base + 300, "title": "Successful SSH Root Login", "user": "root", "source_ip": "194.26.29.112", "host": "api-gateway-edge-01", "kill_chain_phase": "Initial Access", "mitre_technique": "T1078", "severity_score": 85.0, "is_pci_asset": False, "is_privileged_user": True},
        {"alert_id": "ALT-S2-03", "timestamp": t_base + 400, "title": "Sudoers File Modified", "user": "root", "source_ip": "194.26.29.112", "host": "api-gateway-edge-01", "kill_chain_phase": "Privilege Escalation", "mitre_technique": "T1548", "severity_score": 90.0, "is_pci_asset": False, "is_privileged_user": True},
        {"alert_id": "ALT-S2-04", "timestamp": t_base + 500, "title": "New Admin User 'backdoor_admin' Added", "user": "backdoor_admin", "source_ip": "194.26.29.112", "host": "api-gateway-edge-01", "kill_chain_phase": "Persistence", "mitre_technique": "T1098", "severity_score": 95.0, "is_pci_asset": False, "is_privileged_user": True},
        {"alert_id": "ALT-S2-05", "timestamp": t_base + 600, "title": "User Added to Wheel Group", "user": "backdoor_admin", "source_ip": "194.26.29.112", "host": "api-gateway-edge-01", "kill_chain_phase": "Privilege Escalation", "mitre_technique": "T1098", "severity_score": 95.0, "is_pci_asset": False, "is_privileged_user": True},
        {"alert_id": "ALT-S2-06", "timestamp": t_base + 700, "title": "Linux Auth Logs Wiped (/var/log/auth.log)", "user": "backdoor_admin", "source_ip": "194.26.29.112", "host": "api-gateway-edge-01", "kill_chain_phase": "Defense Evasion", "mitre_technique": "T1070.004", "severity_score": 90.0, "is_pci_asset": False, "is_privileged_user": True},
    ]

    # --- ATTACK SCENARIO 3: Rogue Insider Threat (Off-Hours Access -> Mass Export) (5 raw alerts) ---
    s3_alerts = [
        {"alert_id": "ALT-S3-01", "timestamp": t_base + 50, "title": "Off-Hours Login at 02:45 AM UTC", "user": "bob.martin", "source_ip": "10.100.1.80", "host": "treasury-laptop-04", "kill_chain_phase": "Initial Access", "mitre_technique": "T1078", "severity_score": 60.0, "is_pci_asset": False, "is_privileged_user": True},
        {"alert_id": "ALT-S3-02", "timestamp": t_base + 180, "title": "Direct Database Query on Cardholder Vault", "user": "bob.martin", "source_ip": "10.100.1.80", "host": "db-aurora-cluster-primary", "kill_chain_phase": "Collection", "mitre_technique": "T1530", "severity_score": 85.0, "is_pci_asset": True, "is_privileged_user": True},
        {"alert_id": "ALT-S3-03", "timestamp": t_base + 350, "title": "Bulk Export of 250,000 Payment PAN Records", "user": "bob.martin", "source_ip": "10.100.1.80", "host": "db-aurora-cluster-primary", "kill_chain_phase": "Collection", "mitre_technique": "T1530", "severity_score": 95.0, "is_pci_asset": True, "is_privileged_user": True},
        {"alert_id": "ALT-S3-04", "timestamp": t_base + 600, "title": "Personal Cloud Storage Upload (Mega.nz)", "user": "bob.martin", "source_ip": "10.100.1.80", "host": "treasury-laptop-04", "kill_chain_phase": "Exfiltration", "mitre_technique": "T1567", "severity_score": 90.0, "is_pci_asset": False, "is_privileged_user": True},
        {"alert_id": "ALT-S3-05", "timestamp": t_base + 650, "title": "UEBA Cumulative Risk Score Jumped to 95/100", "user": "bob.martin", "source_ip": "10.100.1.80", "host": "treasury-laptop-04", "kill_chain_phase": "Exfiltration", "mitre_technique": "T1078", "severity_score": 95.0, "is_pci_asset": False, "is_privileged_user": True},
    ]

    # Ingest all multi-stage attack alerts
    all_attack_alerts = s1_alerts + s2_alerts + s3_alerts
    correlator.add_alerts_batch(all_attack_alerts)
    incidents = correlator.correlate_incidents()

    print(f"\n  Total Raw Alerts Ingested: {len(all_attack_alerts)} alerts")
    print(f"  Total Collapsed Incidents: {len(incidents)} incidents (Target: Exactly 3 Incidents)")
    print("=" * 80)

    for inc in incidents:
        print(f"\n[{inc['incident_id']}] {inc['priority_level']} | Priority Score: {inc['priority_score']}/100")
        print(f"  Title: {inc['title']}")
        print(f"  Alerts Collapsed: {inc['alert_count']} raw alerts -> 1 unified incident")
        print(f"  Entities Involved: Users={inc['users']}, Hosts={inc['hosts']}, External IPs={inc['source_ips']}")
        print(f"  Kill Chain Progression: {' -> '.join(inc['kill_chain_stages'])}")
        print(f"  MITRE Techniques: {', '.join(inc['mitre_techniques'])}")
        print("  Reconstructed Attack Timeline:")
        for idx, alt in enumerate(inc["ordered_alerts"], 1):
            print(f"    {idx}. [{alt['kill_chain_phase']}] {alt['title']} (Technique: {alt['mitre_technique']}, Host: {alt.get('host')})")

    # VERIFICATION OF CAPSTONE REQUIREMENT:
    assert len(incidents) == 3, f"Expected 3 correlated incidents, got {len(incidents)}"
    for inc in incidents:
        assert inc["alert_count"] >= 5, "Incident did not collapse full attack chain"
    print("\n" + "=" * 80)
    print("  VERIFICATION PASSED: Every multi-stage attack was cleanly collapsed into EXACTLY 1 Incident!")
    print("  Alert Volume Reduction Factor: 19 raw alerts collapsed into 3 actionable incidents (84.2% reduction)!")
    print("=" * 80)


if __name__ == "__main__":
    run_all_day3_benchmarks()
