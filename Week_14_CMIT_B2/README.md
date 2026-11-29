# PayRah AI SOC Copilot for Cybersecurity
## Days 1–5: Full-Stack AI SOC Platform, Evaluation, Adversarial Hardening & Deployment

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Schema: ECS 8.x / OCSF](https://img.shields.io/badge/Schema-ECS%208.x%20%7C%20OCSF-brightgreen)](https://www.elastic.co/guide/en/ecs/current/index.html)
[![Models: XGBoost & PyTorch](https://img.shields.io/badge/Models-XGBoost%20%7C%20LightGBM%20%7C%20PyTorch-purple)](https://pytorch.org/)
[![MITRE ATT&CK: RAG](https://img.shields.io/badge/Threat%20Intel-MITRE%20ATT%26CK%20RAG-red)](https://attack.mitre.org/)
[![Storage: DuckDB & ClickHouse](https://img.shields.io/badge/Storage-DuckDB%20%7C%20ClickHouse-orange)](https://duckdb.org/)

---

## 1. Executive Scenario: PayRah Payments Inc.
PayRah processes electronic card payments and digital wallet transactions, generating **50,000,000 log lines per day** (~580 EPS baseline, with peak bursts reaching 5,000–8,000 EPS). 

The SOC receives **2,000 alerts/day**, of which **95% (1,900 alerts) are false positives**. 
* **Day 1 Focus**: Build the real-time data streaming pipeline, Drain3 log template miner, ECS/OCSF normalization mapper, GeoIP/Asset/User enricher, and analytical storage (DuckDB + ClickHouse).
* **Day 2 Focus**: Implement Supervised IDS (RF, XGBoost, LightGBM with SHAP), Unsupervised Zero-Day Anomaly Detection (iForest, OCSVM, Autoencoder), Log Anomaly Detection (Template Counts vs DeepLog LSTM), User & Entity Behavior Analytics (UEBA), and multi-factor Alert Scoring achieving **>85% reduction in low-value alerts**.
* **Day 3 Focus**: Neutralize targeted Phishing attacks (including Roman Urdu / UrduLish dialects), deploy malicious URL classifiers with employee explainers & feedback loop, implement MITRE ATT&CK semantic RAG with CTI IOC extraction, and build a graph correlation engine that collapses multi-stage attacks into **EXACTLY 1 Incident per campaign**.

---

## 2. Capstone Deliverables Progress

### Day 1 Deliverables
* [x] **Task 1: Security Fundamentals Report**: [docs/security_fundamentals.md](docs/security_fundamentals.md)
* [x] **Task 2: Streaming Pipeline**: [docker-compose.yml](docker-compose.yml), [streaming_engine.py](pipeline/streaming_engine.py), [producers.py](pipeline/producers.py), [throughput_test.py](benchmarks/throughput_test.py)
* [x] **Task 3: Log Parsing**: [drain3.ini](config/drain3.ini), [drain_parser.py](parsers/drain_parser.py), [regex_parser.py](parsers/regex_parser.py), [parse_eval.py](benchmarks/parse_eval.py)
* [x] **Task 4: Normalisation & Storage**: [ecs_mapper.py](normalizers/ecs_mapper.py), [enricher.py](enrichment/enricher.py), [clickhouse_schema.sql](storage/clickhouse_schema.sql), [duckdb_sink.py](storage/duckdb_sink.py)
* [x] **Task 5: Security EDA**: [security_eda.ipynb](notebooks/security_eda.ipynb), [run_eda.py](notebooks/run_eda.py)

### Day 2 Deliverables
* [x] **Task 1: Supervised IDS**: Random Forest, XGBoost, LightGBM with class balancing and SHAP TreeExplainer ([models/ids_supervised.py](models/ids_supervised.py)).
* [x] **Task 2: Unsupervised Anomaly Detection**: Isolation Forest, One-Class SVM, and PyTorch Autoencoder on normal traffic ([models/anomaly_unsupervised.py](models/anomaly_unsupervised.py)).
* [x] **Task 3: Log Anomaly Detection**: Template count frequency vectors vs DeepLog-style LSTM ([models/log_anomaly.py](models/log_anomaly.py)).
* [x] **Task 4: UEBA Engine**: Impossible travel, brute force, and decaying risk score ([models/ueba_engine.py](models/ueba_engine.py)).
* [x] **Task 5: Alert Scoring & Reduction**: Multi-factor 0–100 severity scoring with 85% alert reduction ([models/alert_scorer.py](models/alert_scorer.py)).
* [x] **Deliverables**: Model Comparison Report ([docs/model_comparison_report.md](docs/model_comparison_report.md)) & Demo Notebook ([notebooks/day2_ids_ueba_demo.ipynb](notebooks/day2_ids_ueba_demo.ipynb)).

### Day 3 Deliverables
* [x] **Task 1: Phishing Email Detection**: TF-IDF + Logistic Regression, DistilBERT / Neural Embedder, and LLM Zero-Shot Security Auditor evaluated on English and **UrduLish (Roman Urdu)** targeted fintech attacks ([models/phishing_detector.py](models/phishing_detector.py)).
* [x] **Task 2: Malicious URL Classifier & Feedback Loop**: Lexical/entropy classifier ([models/url_classifier.py](models/url_classifier.py)), employee-friendly plain-language guidance, and automated "Report Phishing" triage loop ([models/feedback_loop.py](models/feedback_loop.py)).
* [x] **Task 3: Threat Intel & MITRE ATT&CK RAG**: Semantic similarity RAG mapping alerts to MITRE techniques and CTI IOC extractor with 100% precision/recall ([models/mitre_rag.py](models/mitre_rag.py)).
* [x] **Task 4 & 5: Alert Correlation Graph Engine & Attack Scenarios**: NetworkX correlation graph clustering shared entities (`user`, `host`, `ip`) and temporal proximity. Validated across 3 multi-stage attacks, collapsing 19 raw alerts into **EXACTLY 3 unified Incidents** ([models/alert_correlator.py](models/alert_correlator.py)).
* [x] **Deliverables**:
  * Engineering Report: [docs/phishing_threat_intel_report.md](docs/phishing_threat_intel_report.md).
  * Interactive Correlation Demo Notebook: [notebooks/day3_correlation_demo.ipynb](notebooks/day3_correlation_demo.ipynb).
  * Consolidated Benchmark Suite: [benchmarks/run_day3_benchmarks.py](benchmarks/run_day3_benchmarks.py).

---

## 2. Capstone Deliverables Progress

### Day 1 Deliverables
* [x] **Task 1: Security Fundamentals Report**: [docs/security_fundamentals.md](docs/security_fundamentals.md)
* [x] **Task 2: Streaming Pipeline**: [docker-compose.yml](docker-compose.yml), [streaming_engine.py](pipeline/streaming_engine.py), [producers.py](pipeline/producers.py), [throughput_test.py](benchmarks/throughput_test.py)
* [x] **Task 3: Log Parsing**: [drain3.ini](config/drain3.ini), [drain_parser.py](parsers/drain_parser.py), [regex_parser.py](parsers/regex_parser.py), [parse_eval.py](benchmarks/parse_eval.py)
* [x] **Task 4: Normalisation & Storage**: [ecs_mapper.py](normalizers/ecs_mapper.py), [enricher.py](enrichment/enricher.py), [clickhouse_schema.sql](storage/clickhouse_schema.sql), [duckdb_sink.py](storage/duckdb_sink.py)
* [x] **Task 5: Security EDA**: [security_eda.ipynb](notebooks/security_eda.ipynb), [run_eda.py](notebooks/run_eda.py)

### Day 2 Deliverables
* [x] **Task 1: Supervised IDS**: Random Forest, XGBoost, LightGBM on flow dataset with class imbalance handling, per-class metrics, false positives per day calculation, and SHAP explainability ([models/ids_supervised.py](models/ids_supervised.py)).
* [x] **Task 2: Unsupervised Zero-Day Anomaly Detection**: Isolation Forest, One-Class SVM, and PyTorch Autoencoder trained on normal traffic only and tested on novel unseen attack vectors ([models/anomaly_unsupervised.py](models/anomaly_unsupervised.py)).
* [x] **Task 3: Log Anomaly Detection**: Template count frequency vectors + iForest compared against DeepLog-style LSTM neural sequence workflow predictor ([models/log_anomaly.py](models/log_anomaly.py)).
* [x] **Task 4: UEBA Engine**: Dynamic per-user baselining, Haversine impossible travel detection ($>900\text{ km/h}$), brute-force velocity tracking, and exponential risk decay with 4-hour half-life ([models/ueba_engine.py](models/ueba_engine.py)).
* [x] **Task 5: Alert Scoring & Reduction**: Multi-factor 0–100 severity scoring with automated plain-language explanations; **85.01% low-value alert reduction** compared to static Sigma rules ([models/alert_scorer.py](models/alert_scorer.py)).
* [x] **Deliverable Reports & Demos**:
  * Comprehensive Model Comparison Report: [docs/model_comparison_report.md](docs/model_comparison_report.md).
  * Interactive Day 2 UEBA & IDS Demo Notebook: [notebooks/day2_ids_ueba_demo.ipynb](notebooks/day2_ids_ueba_demo.ipynb).
  * Consolidated Benchmark Suite: [benchmarks/run_day2_benchmarks.py](benchmarks/run_day2_benchmarks.py).

### Day 4 Deliverables
* [x] **Task 1: LangGraph Investigation Agent**: Autonomous `StateGraph` agent with 5 least-privilege tools (`search_logs`, `get_user_asset_info`, `check_ioc`, `mitre_lookup`, `get_related_alerts`) producing evidence-backed summaries and timelines ([copilot/investigation_agent.py](copilot/investigation_agent.py)).
* [x] **Task 2: NL Threat Hunting**: English & UrduLish natural-language-to-SQL engine against DuckDB with 30-question evaluation benchmark ([copilot/nl_threat_hunting.py](copilot/nl_threat_hunting.py)).
* [x] **Task 3: Response Playbooks**: Simulated `block_ip`, `disable_account`, `isolate_host`, and `quarantine_email` with mandatory analyst HITL approval, audit logging, and rollback ([copilot/response_playbooks.py](copilot/response_playbooks.py)).
* [x] **Task 4: Agent Security**: Prompt injection defense, read-only SQL firewall, DLP redaction, least-privilege RBAC, and immutable JSONL audit log ([copilot/agent_security.py](copilot/agent_security.py)).
* [x] **Task 5: Incident Reports**: Technical, Executive, and Regulatory-style reports exported to PDF and Word `.docx` ([copilot/report_exporter.py](copilot/report_exporter.py)).
* [x] **Deliverables**:
  * Engineering Report: [docs/copilot_agent_report.md](docs/copilot_agent_report.md).
  * Day 4 Demo & Benchmark Suite: [benchmarks/run_day4_benchmarks.py](benchmarks/run_day4_benchmarks.py).
  * Sample Exported Reports: `docs/reports/` (`.pdf` and `.docx`).

### Day 5 Deliverables
* [x] **Task 1: End-to-End Evaluation**: Full-day replay with 3 multi-stage attacks measuring detection rate, FP/day, MTTD/MTTR, alerts $\to$ incidents, agent accuracy, and pipeline latency ([benchmarks/run_day5_eval.py](benchmarks/run_day5_eval.py)).
* [x] **Task 2: Adversarial Testing**: Low-and-slow brute force, perturbed flow features, LLM-rewritten phishing, and concept drift ([benchmarks/adversarial_eval.py](benchmarks/adversarial_eval.py), [docs/adversarial_report.md](docs/adversarial_report.md)).
* [x] **Task 3: Deployment & Monitoring**: FastAPI + HTML/CSS/JS Analyst Dashboard ([app/main.py](app/main.py)), Render blueprint ([render.yaml](render.yaml)), Docker Compose + Grafana ([docker-compose.yml](docker-compose.yml), [monitoring/grafana_dashboard.json](monitoring/grafana_dashboard.json)), Concept Drift Monitor ([monitoring/drift_monitor.py](monitoring/drift_monitor.py)), and GitHub Actions CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)).
* [x] **Task 4: CISO Slide Deck**: 10-slide PowerPoint presentation ([docs/PayRah_SOC_Copilot_Presentation.pptx](docs/PayRah_SOC_Copilot_Presentation.pptx)).
* [x] **Task 5: Handover Documentation**: Architecture, Model Cards, MITRE coverage, Playbook Policy, and Analyst Runbooks ([docs/handover_documentation.md](docs/handover_documentation.md)).

---

## 3. Day 2 Benchmark Results & Performance Summary

### 3.1 Supervised IDS (at PayRah 50M logs/day scale)
| Model | Precision | Recall | F1-Score | PR-AUC | Daily False Positives (FPR * 49M) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **RandomForest** | 0.9548 | 0.9867 | 0.9705 | 0.9969 | ~46,666 / day |
| **XGBoost** | 0.9613 | **0.9933** | 0.9770 | 0.9983 | ~40,000 / day |
| **LightGBM** | **0.9675** | **0.9933** | **0.9803** | **0.9989** | **~33,333 / day** |

### 3.2 Unsupervised Zero-Day Detection (Trained on Normal Only)
* **Isolation Forest**: 100% recall on DataExfil, DoS, and PortScan.
* **One-Class SVM**: 100% recall on DataExfil, DoS, PortScan; 33.3% on BruteForce.
* **Deep Autoencoder (PyTorch)**: Highest PR-AUC (0.776), catches anomalous reconstruction outliers across volumetric and stealth exfiltration.

### 3.3 Log Anomaly Detection
* **Template Counts + iForest**: Detects aggregate volume bursts ($<5\text{ ms}$).
* **DeepLog LSTM Sequence Predictor**: Detects subtle out-of-order execution workflow violations (e.g., bypassing token verification before payment execution) that bag-of-templates methods miss.

### 3.4 UEBA & Alert Reduction
* **Impossible Travel**: Flagged travel from US to RU ($31,288\text{ km/h}$) in 15 minutes $\to$ Escalated risk to **85.0 (CRITICAL)**.
* **Brute-Force Velocity**: 5 consecutive failures without MFA $\to$ Escalated risk to **69.6 (HIGH)**.
* **Risk Decay**: Verified 4-hour half-life decay from 85.0 back to normal baseline (20.0) after 12h idle.
* **Alert Reduction**: Static Sigma rules fired **667 alerts**; AI Copilot fired **100 high-fidelity alerts** $\to$ **`85.01%` Low-Value Alert Reduction** (exceeding $\ge 70\%$ target).

---

## 2. Architecture Diagram

```mermaid
flowchart TD
    subgraph Sources["1. Heterogeneous Data Sources (50M/Day)"]
        F["VPC / NetFlows<br/>(Ports, Bytes, SYN/ACK)"]
        L["Payment API Gateway<br/>(HTTP, Latency, TxID)"]
        A["IAM / SSO Logins<br/>(Auth0, MFA, Users)"]
        E["Email Gateway<br/>(SPF, DKIM, DMARC)"]
    end

    subgraph StreamingBroker["2. Streaming Broker (Redpanda / Kafka)"]
        T1["Topic: payrah.network.flows"]
        T2["Topic: payrah.app.logs"]
        T3["Topic: payrah.auth.logins"]
        T4["Topic: payrah.email.events"]
    end

    subgraph Engine["3. Parsing, Normalization & Enrichment Engine"]
        DP["Drain3 Template Mining<br/>(Online Tree Clustering)"]
        RX["Regex Entity Parser<br/>(PAN Masking & Fast Extraction)"]
        NORM["ECS 8.x / OCSF Normalizer"]
        ENRICH["Real-Time Context Enrichment<br/>• GeoIP & ASN<br/>• Internal Asset CMDB (PCI Scope)<br/>• HR Identity Directory"]
    end

    subgraph AnalyticalStorage["4. Analytical Storage & EDA"]
        DUCK[("DuckDB Columnar Store<br/>payrah_soc.duckdb")]
        CH[("ClickHouse Cluster<br/>events_ecs MergeTree")]
        EDA["Security EDA Notebook<br/>(security_eda.ipynb)"]
    end

    F --> T1
    L --> T2
    A --> T3
    E --> T4

    T1 & T2 & T3 & T4 --> DP
    DP --> RX --> NORM --> ENRICH
    ENRICH --> DUCK
    ENRICH -.-> CH
    DUCK --> EDA
```

---

## 3. Performance & Benchmark Results

### 3.1 Streaming Pipeline Throughput (`benchmarks/throughput_test.py`)
Tested with 20,000 security events across 4 topics:
* **Producer Throughput**: `30,831.5 EPS`
* **Consumer Ingestion Rate**: `598,551.5 EPS`
* **Latency Quantiles**:
  * $p50$ (Median): `285.9 ms`
  * $p95$: `615.3 ms`
  * $p99$: `633.1 ms`
* **Capacity Headroom**: **`119.7x`** over PayRah's peak load requirement (5,000 EPS).

### 3.2 Log Parsing Accuracy & Speed (`benchmarks/parse_eval.py`)
Tested on 6,000 synthetic HTTP access, Auth, and Email logs:
* **Parsing Throughput**: `13,788.2 logs/sec`
* **Regex Field Extraction Accuracy**: `99.55%`
* **Drain3 Clustering**: Identified 9 core structural templates without cluster explosion.

### 3.3 End-to-End Pipeline Execution (`pipeline/run_pipeline.py`)
* Processed and stored 25,000 events in `2.396 seconds` (**`10,435.4 EPS` end-to-end**).

---

## 4. Key EDA Insights & False-Positive Elimination Blueprint

From the Security EDA analysis ([notebooks/security_eda.ipynb](notebooks/security_eda.ipynb)):

| Investigation | Key Finding | Actionable SOC Recommendation |
| :--- | :--- | :--- |
| **Traffic Volumetrics** | Web access and network flows account for $>70\%$ of volume, but auth and email harbor $5\times$ higher threat density. | Compress benign high-frequency HTTP traffic using Drain3 before SIEM rule evaluation. |
| **Attack Imbalance** | Benign events represent $>94\%$ of traffic; standard model accuracy is misleading. | Use **Precision-Recall AUC** and Cost-Sensitive Loss ($10\times$ penalty for missed attacks) for Day 2+ ML detection. |
| **Failed Logins** | Vertical brute force comes from single Tor/proxy IPs targeting specific privileged accounts (`alice.chen`); horizontal stuffing distributes single attempts across hundreds of accounts. | Apply strict rate limits to single IPs, and use global cross-account clustering to detect distributed stuffing. |
| **Geolocation** | $>90\%$ of legitimate logins originate in US, CA, and GB. Logins from RU, CN, or SG within minutes of US logins indicate token replay. | Trigger step-up MFA and automated SOAR session revocation on impossible velocity alerts. |
| **Root Cause of 95% False Positives** | 1. Routine `/healthz` checks (45%)<br>2. Single user typo retries (30%)<br>3. Internal DevOps CI/CD jobs (15%) | **Immediate Tuning**: Suppress Drain3 Cluster #1 (`/healthz`), require $>5$ failures + missing MFA for auth tickets, and allowlist CI/CD runner subnets. **Cuts 90% of false alerts (~1,710 tickets/day).** |

---

## 5. Quickstart & Usage

### Setup Environment
```bash
# Clone the repository
git clone <your-repo-url>
cd AI_cyber_Security

# Install dependencies
pip install -r requirements.txt
```

### Run the Pipeline
```bash
# 1. Run unit tests
python -m unittest tests/test_pipeline.py

# 2. Run streaming throughput benchmark
python benchmarks/throughput_test.py

# 3. Run Drain3 log parsing accuracy evaluation
python benchmarks/parse_eval.py

# 4. Ingest, parse, normalize, enrich and store 25,000 security events
python pipeline/run_pipeline.py

# 5. Generate EDA plots and view insights
python notebooks/run_eda.py
```

### Production Deployment with Docker (Optional)
If deploying in an enterprise container environment:
```bash
docker compose up -d
```
Starts:
* **Redpanda Broker** on port `9092`
* **Redpanda Web Console** on port `8080`
* **ClickHouse Columnar Server** on port `8123` / `9000`
* **OpenSearch SIEM Node** on port `9200`
