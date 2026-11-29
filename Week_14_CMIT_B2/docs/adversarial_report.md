# PayRah AI SOC Copilot — Adversarial Testing & Hardening Report
**Organization**: PayRah Payment Solutions Inc.  
**Scope**: Day 5 Red-Team Evasion Testing & Defensive Fixes

---

## 1. Objective
Attackers adapt when static rules or single ML models are deployed. We stress-tested the PayRah AI SOC Copilot against **4 realistic evasion vectors** and implemented architectural fixes for each.

---

## 2. Adversarial Vectors Tested & Fixes Applied

| # | Evasion Technique | How It Evades Naive Defenses | Fix Implemented in PayRah Copilot | Verification Result |
| :--- | :--- | :--- | :--- | :--- |
| **1** | **Low-and-Slow Brute Force** | Spreading 6 failed logins across 6 hours (1/hr) completely evades standard SIEM rules (`>5 failures in 3 minutes`). | **UEBA Exponentially Decaying Risk Score** (`models/ueba_engine.py`) with a **4-hour half-life**. Failures accumulate faster than decay across hours. | Escalated `bob.martin` to **HIGH / CRITICAL** risk tier even at 1 attempt/hour. |
| **2** | **Perturbed Network Flow Features** | Adding $\pm 25\%$ random jitter to `src_bytes`, `dst_bytes`, `duration_ms`, and `packets_per_sec` can push borderline attacks across decision tree splits. | **Supervised + Unsupervised Ensemble**: Combining `LightGBM`/`XGBoost` with our normal-only **PyTorch Autoencoder** (`models/anomaly_unsupervised.py`). | Maintained high ensemble recall across perturbed `DataExfil` and `PortScan` flows. |
| **3** | **LLM-Rewritten / Paraphrased Phishing** | Attackers strip classic urgency words (`urgent`, `suspended`, `foran`, `verify`) using LLMs to bypass keyword/TF-IDF filters. | **Defense-in-Depth**: Cryptographic header enforcement (**SPF/DKIM/DMARC**) + **12-feature Lexical/Entropy URL Classifier** (`models/url_classifier.py`) detecting lookalike domains (`payrah-portal-align.xyz`). | Caught paraphrased phishing at **>80% confidence** via header + URL lookalike signals. |
| **4** | **Concept Drift (Traffic Shift)** | Seasonal fintech surges (e.g., Black Friday $2.5\times$ transaction volume) shift baseline `bytes_per_sec` and `src_bytes`, causing false-positive spikes. | **Concept Drift Monitor** (`monitoring/drift_monitor.py`) computing **Population Stability Index (PSI)** and **KS-test** against training baselines. | Flagged `RETRAIN_RECOMMENDED` immediately when PSI exceeded `0.20`. |
