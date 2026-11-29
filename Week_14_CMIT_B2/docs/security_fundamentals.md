# PayRah AI SOC Copilot - Security Fundamentals Report
**Organization**: PayRah Payment Solutions Inc.  
**Classification**: Internal Security Operations (SecOps)  
**Author**: Lead Cyber Defense Engineer / SOC Architect  
**Scope**: Day 1 Foundation Architecture & Threat Model

---

## 1. SOC Operational Workflow & The False-Positive Crisis

### 1.1 The Classical Multi-Tier SOC Lifecycle
A contemporary Security Operations Center (SOC) operates on a tiered triage, investigation, and escalation model:

```
+----------------------------------------------------------------------------------------------------+
|                                      PAYRAH SOC WORKFLOW                                           |
+----------------------------------------------------------------------------------------------------+
  [ 50,000,000 Raw Logs/Day ] (Payment APIs, VPC Flows, SSO/IAM Logins, Email Gateway)
               |
               v
  [ Streaming Detection Pipeline ] ---> [ 2,000 Raw Alerts/Day ]
                                                  |
       +------------------------------------------+------------------------------------------+
       |                                                                                     |
       v                                                                                     v
  [ Tier 1: Alert Triage ]                                                   [ 95% False Positives (1,900/day) ]
  - Verify Alert Context & Integrity                                         - Benign test accounts & QA automation
  - Discard Known Benign Positives                                           - Misconfigured batch job retries
  - SLA: 10-15 Minutes / Alert                                               - External vulnerability scanner hits
  - Outcome: Escalate or Close Ticket                                        - RESULT: Severe Analyst Burnout & Fatigue
       |
       v (True Positives ~100/day)
  [ Tier 2: Deep-Dive Investigation ]
  - Reconstruct full kill chain across logs (API + Flow + Auth)
  - Pivot on IOCs (IP, User ID, Token, Device Fingerprint)
  - Scope blast radius and validate compromised accounts
       |
       v (Confirmed Incidents)
  [ Tier 3 & Incident Response (IR) ]
  - Tier 3: Proactive Threat Hunting & Detection Rule Optimization
  - IR Team: Execute Containment Playbooks (Revoke API keys, block CIDRs, quarantine host)
  - Post-Incident: Eradication, recovery, regulatory disclosure (PCI-DSS, GDPR, FinCEN)
```

### 1.2 Mathematical Reality of PayRah's Alert Crisis
PayRah's daily intake metrics:
* **Log Ingestion**: $50,000,000\text{ lines/day} \approx 578.7\text{ Events Per Second (EPS)}$ average; peak loads hit $4,000 - 8,000\text{ EPS}$.
* **Daily Alerts**: $2,000\text{ alerts/day}$.
* **False Positive Rate**: $95\% = 1,900\text{ false alerts/day}$.
* **Human Cost**:
  $$\text{Analyst Hours Required} = \frac{2,000 \text{ alerts} \times 12 \text{ mins/triage}}{60 \text{ mins/hr}} = 400 \text{ analyst-hours/day}$$
  To triage this manually requires a team of **50 Tier-1 analysts working 8-hour shifts without stopping**. In practice, SOCs under this load experience:
  1. **Alert Fatigue**: Analysts systematically click "Close/Benign" without thorough investigation.
  2. **Dwell Time Inflation**: True malicious activities (e.g., slow-and-low credential stuffing, BOLA data extraction) go unnoticed for months.
  3. **High Turnover**: Tier-1 analysts burn out within 6 to 9 months.

---

## 2. Common Fintech & Payment Threat Landscape

As a payment processor handling sensitive financial transactions (PCI-DSS Cardholder Data Environment), PayRah faces threat actors ranging from automated cybercrime cartels to targeted advanced persistent threats:

| Attack Vector | Mechanism & Attack Surface | Business & Compliance Impact |
| :--- | :--- | :--- |
| **Credential Stuffing & ATO (Account Takeover)** | Automated bots test stolen credentials (from external dumps) against `/api/v1/auth/login` and `/oauth/token`. Attacker bypasses single-IP blocks by cycling 10,000+ residential proxies. | Unauthorized money transfers, merchant payout diversion, severe brand reputation damage. |
| **API Abuse & BOLA / IDOR (Broken Object Level Auth)** | Attacker authenticates as legitimate User A, then modifies parameters (e.g., `GET /api/v1/accounts/84920/transactions`) to exfiltrate User B's financial history or trigger fraudulent transfers. | Direct violation of PCI-DSS Requirement 6.5; mass exfiltration of PII and banking data. |
| **Payment Gateway Fraud & Card Testing** | Fraud rings use automated scripts on merchant checkout endpoints to test stolen credit card numbers in micro-authorizations ($0.50–$1.00) to verify active cards. | Chargeback fees, gateway fines from Visa/Mastercard, risk of acquiring processor suspension. |
| **Business Email Compromise (BEC) & Spear Phishing** | Target finance and treasury employees with spoofed executive emails demanding urgent vendor wire updates or routing changes. | Direct wire fraud capital loss without needing malware or vulnerability exploitation. |
| **Volumetric & Application DDoS** | Layer 7 HTTP flood targeting high-compute endpoints (e.g., crypto signature validation, PDF receipt generation) or Layer 4 SYN/UDP flood on transaction endpoints. | Transaction downtime during peak retail shopping hours, breach of merchant SLAs. |

---

## 3. MITRE ATT&CK Framework Mapping for Fintech

PayRah's telemetry must map to specific MITRE ATT&CK techniques across the primary data sources:

```
+----------------------------------------------------------------------------------------------------+
|                                  MITRE ATT&CK MATRIX FOR PAYRAH                                     |
+----------------------------------------------------------------------------------------------------+
| TACTIC               | TECHNIQUE ID | NAME                         | TELEMETRY SOURCE              |
+----------------------+--------------+------------------------------+-------------------------------+
| Initial Access       | T1078        | Valid Accounts               | SSO, Auth0, IAM Logs          |
| Initial Access       | T1566.001    | Spearphishing Attachment     | Email Security Gateway        |
| Credential Access    | T1110.001    | Password Guessing            | Web Login Logs (/auth)        |
| Credential Access    | T1110.003    | Password Spraying            | LDAP / Active Directory       |
| Credential Access    | T1110.004    | Credential Stuffing          | Edge WAF, API Gateway Logs    |
| Discovery            | T1046        | Network Service Scanning     | VPC Flow Logs, Suricata IDS   |
| Lateral Movement     | T1021.002    | SMB/Windows Admin Shares     | Endpoint EDR, NetFlow         |
| Persistence          | T1098        | Account Manipulation         | CloudTrail, IAM Audit Logs    |
| Defense Evasion      | T1070.004    | File Deletion / Log Wiping   | Linux Syslog, Auditd          |
| Exfiltration         | T1041        | Exfiltration Over C2 Channel | DNS / Flow logs, Proxy Logs   |
| Impact               | T1499.003    | Application Exhaustion DDoS  | CDN / Nginx / Envoy Metrics   |
+----------------------+--------------+------------------------------+-------------------------------+
```

---

## 4. Architectural Comparison: SIEM vs. SOAR vs. UEBA

Modern security architectures combine three complementary pillars to handle high-velocity data:

```
           +-------------------------------------------------------------+
           |                Raw Telemetry Streams (50M/Day)              |
           +-------------------------------------------------------------+
                                          |
                                          v
+---------------------------------------------------------------------------------------+
|  SIEM (Security Information & Event Management)                                       |
|  - Role: Centralized Ingestion, Normalization (ECS/OCSF), Indexing & Retention        |
|  - Detection: Deterministic rules (e.g. >5 failed logins in 1 min -> Alert)           |
|  - Limitation: Rule explosion, zero behavioral context, high false-positive rate      |
+---------------------------------------------------------------------------------------+
           |                                                      ^
           | Normalized Events                                    | Baseline Risk Scores
           v                                                      |
+----------------------------------------------------+            |
|  UEBA (User & Entity Behavior Analytics)           |------------+
|  - Role: Unsupervised ML & Dynamic Baselining      |
|  - Detection: "Impossible travel", anomalous hours |
|  - Context: Peer-group comparisons, risk scoring   |
+----------------------------------------------------+
           |
           v Verified High-Fidelity Detections
+---------------------------------------------------------------------------------------+
|  SOAR (Security Orchestration, Automation & Response)                                 |
|  - Role: Automated Case Management, Playbook Execution & Incident Remediation         |
|  - Actions: Block attacker IP at AWS WAF, isolate EC2 instance, revoke compromised   |
|    OAuth token, prompt user for step-up MFA via Slack/SMS                             |
+---------------------------------------------------------------------------------------+
```

| Dimension | SIEM (e.g., Splunk, OpenSearch) | SOAR (e.g., Cortex XSOAR, Tines) | UEBA (e.g., Exabeam, Securonix) |
| :--- | :--- | :--- | :--- |
| **Primary Input** | Raw and normalized logs across all nodes. | Structured alerts and enrichment metadata. | Enriched user, account, and asset events. |
| **Core Method** | Correlation rules, threshold triggers, regex. | Orchestrated playbooks, API integrations. | Statistical profiling, clustering, ML anomaly detection. |
| **Output** | Security alerts, forensic search indices. | Automated remediation, closed tickets. | Risk scores (0–100) appended to identities. |
| **Primary Value** | Audit trail & historical compliance (PCI-DSS). | Radically cuts MTTR through automated triage. | Cuts False Positives by context-aware scoring. |

---

## 5. Security Performance Metrics: MTTD and MTTR

### 5.1 Mathematical Formulations
1. **Mean Time to Detect (MTTD)**:
   Measures the delay between the adversary's initial compromise ($T_{\text{compromise}}$) and the moment the security team or automated monitoring flags the threat ($T_{\text{detect}}$):
   $$\text{MTTD} = \frac{1}{N} \sum_{i=1}^{N} \left( T_{\text{detect}}^{(i)} - T_{\text{compromise}}^{(i)} \right)$$

2. **Mean Time to Respond / Remediate (MTTR)**:
   Measures the operational duration from alert generation ($T_{\text{detect}}$) to full threat neutralisation and system restoration ($T_{\text{remediate}}$):
   $$\text{MTTR} = \frac{1}{N} \sum_{i=1}^{N} \left( T_{\text{remediate}}^{(i)} - T_{\text{detect}}^{(i)} \right)$$

3. **Dwell Time**:
   Total exposure window before containment: $\text{Dwell Time} = \text{MTTD} + \text{MTTR}$.

### 5.2 How PayRah's 95% False Positive Rate Destroys MTTD & MTTR
* **Queue Congestion**: When 1,900 noisy alerts are queued in the SIEM daily, genuine breach signals wait in the backlog. Average triage latency rises from minutes to **days**.
* **Analyst Desensitization**: When 19 out of 20 alerts are false alarms, human analysts instinctively bias toward classifying alerts as benign without verifying secondary evidence.
* **The Solution**: Today's pipeline replaces static threshold alerts with structured normalization, Drain3 template extraction, dynamic enrichment (GeoIP, Asset, User), and analytical baselines—enabling the AI SOC Copilot to filter noise upstream and reduce false alerts by over 80%.
