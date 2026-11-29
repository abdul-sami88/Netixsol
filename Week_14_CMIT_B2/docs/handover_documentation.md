# PayRah AI SOC Copilot — Production Handover & Runbook
**Version**: 1.0.0 | **Audience**: CISO, SOC Managers, Tier-1/Tier-2 Analysts, MLOps

---

## 1. System Architecture Summary
1. **Ingestion & Parsing (Day 1)**: Multi-topic streaming (`flows`, `logs`, `logins`, `emails`) $\to$ Drain3 + Regex PAN masking $\to$ ECS 8.x normalization $\to$ GeoIP/CMDB/HR enrichment $\to$ DuckDB / ClickHouse.
2. **Detection & UEBA (Day 2)**: LightGBM/XGBoost (with SHAP), Isolation Forest / PyTorch Autoencoder (normal-only zero-day), DeepLog LSTM, and Haversine UEBA with 4h decaying risk.
3. **Phishing, Threat Intel & Correlation (Day 3)**: TF-IDF/DistilBERT/LLM Zero-Shot (English + UrduLish), URL Classifier + Feedback Loop, MITRE ATT&CK RAG, and NetworkX Alert Correlation Graph.
4. **Copilot Agent & SOAR (Day 4)**: LangGraph 5-tool Investigation Agent, NL Threat Hunting (English + UrduLish), HITL Response Playbooks, Agent Security Guardrails, and PDF/Word Reporting.
5. **Deployment & Monitoring (Day 5)**: FastAPI + HTML/CSS/JS Analyst Dashboard (`app/main.py`), Render (`render.yaml`), Docker Compose (`docker-compose.yml`), Grafana (`monitoring/grafana_dashboard.json`), PSI Drift Monitor (`monitoring/drift_monitor.py`), and GitHub Actions CI.

---

## 2. Model Cards

### 2.1 Supervised IDS (`LightGBM` / `XGBoost`)
* **Task**: Binary & multi-class flow intrusion detection (`BENIGN`, `PortScan`, `BruteForce`, `DoS`, `DataExfil`).
* **Training Data**: 30,000 CIC-IDS2017/UNSW-NB15-aligned flows ($98\%$ Benign / $2\%$ Attack).
* **Imbalance Handling**: `class_weight='balanced'` / `scale_pos_weight=50.0`.
* **Explainability**: `shap.TreeExplainer` top contributors attached to every alert.
* **Limitations**: Requires periodic retraining when Concept Drift Monitor (`PSI >= 0.2`) triggers.

### 2.2 Unsupervised Zero-Day (`Isolation Forest`, `One-Class SVM`, `Autoencoder`)
* **Task**: Catch unseen/zero-day network anomalies without attack labels.
* **Training Data**: Strictly benign traffic only ($0$ attack rows).
* **Limitations**: Higher false-positive rate if used alone; deployed in ensemble with Supervised IDS + UEBA.

### 2.3 Phishing & URL Classifiers (`TF-IDF+LR`, `DistilBERT`, `LLM Zero-Shot`, `URL RF`)
* **Task**: Detect English and Roman Urdu (**UrduLish**) phishing emails and lookalike URLs.
* **Controls**: Enforces SPF/DKIM/DMARC verification + Shannon entropy + lookalike `payrah` matching.

---

## 3. MITRE ATT&CK Coverage Map

| Tactic | Technique ID | Technique Name | Primary Sensor / Module |
| :--- | :--- | :--- | :--- |
| Initial Access | `T1566.001 / .002` | Spearphishing Attachment / Link | Phishing Detector & URL Classifier |
| Initial Access | `T1078` | Valid Accounts (Impossible Travel) | UEBA Engine (Haversine Velocity) |
| Credential Access | `T1110.001 / .004` | Brute Force / Credential Stuffing | UEBA & LightGBM IDS |
| Discovery | `T1046` | Network Service Scanning | Unsupervised Autoencoder / iForest |
| Persistence / PrivEsc | `T1098` / `T1548` | Account Manipulation / Sudo Abuse | Alert Correlator & DeepLog |
| Defense Evasion | `T1070.004` | Log Wiping / Truncation | Alert Correlator & Auditd |
| Collection | `T1530` | Data from Cloud / DB Storage | DeepLog & Insider UEBA |
| Exfiltration | `T1048` / `T1567` | Exfiltration Over Alt Protocol / Cloud | Supervised IDS & Network Flows |
| Command & Control | `T1071.001` | Web Protocols C2 | Flow Anomaly & Check IOC |

---

## 4. Playbook Governance & Policy
1. **Least Privilege**: `investigator_ro` and `hunter_ro` roles have zero write/containment permissions.
2. **Mandatory HITL Approval**: `block_ip`, `disable_account`, `isolate_host`, and `quarantine_email` enter `PENDING_APPROVAL`. Self-approval by `soc_copilot` is blocked (`PermissionError`).
3. **Immutable Audit & Rollback**: Every proposal, approval, execution, and rollback is logged to `data/copilot_audit.jsonl`. False positives can be reversed in 1 click via `rollback_action()`.

---

## 5. SOC Analyst Runbooks

### Runbook A: 2:00 AM Critical Incident Triage
1. Open the FastAPI Dashboard (`/`) $\to$ **Incidents & Copilot** tab.
2. Click **Investigate with Copilot** on the highest-priority `P1/P2` incident.
3. Verify the **Evidence-Backed Timeline** (confirming `event_id`s and `Prompt Injections Neutralized` count).
4. Review **Recommended Response Playbooks** $\to$ switch to **Response Playbooks** tab $\to$ **Approve** and **Execute** containment.
5. Click **Export PDF** or **Export Word** to share the Technical, Executive, and 72-Hour Regulatory draft with leadership.

### Runbook B: NL Threat Hunting & Drift Check
1. Use the **NL Threat Hunting** tab to query DuckDB in English or UrduLish.
2. Run `python monitoring/drift_monitor.py` (or `benchmarks/adversarial_eval.py`) weekly; if `RETRAIN_RECOMMENDED` (`PSI >= 0.2`), retrain Supervised IDS on recent verified benign flows.
