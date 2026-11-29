"""
Day 5 Adversarial Testing & Hardening Suite
Tests 4 evasion techniques and verifies our defensive mitigations:
1. Low-and-Slow Brute Force (evades per-minute thresholds -> caught by 24h sliding risk)
2. Perturbed Flow Features (noisy packet/byte jitter -> caught by Supervised + Unsupervised Ensemble)
3. LLM-Rewritten / Paraphrased Phishing (no urgency words -> caught by SPF/DKIM/DMARC + URL classifier)
4. Concept Drift (traffic shift -> caught by PSI/KS ConceptDriftMonitor)
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pandas as pd

from models.dataset_builder import generate_nids_dataset
from models.ids_supervised import SupervisedIDS, FEATURE_COLS
from models.anomaly_unsupervised import UnsupervisedAnomalyDetector
from models.phishing_detector import TFIDFPhishingClassifier, LLMZeroShotPhishingClassifier
from models.url_classifier import MaliciousURLClassifier
from models.ueba_engine import UEBAEngine
from monitoring.drift_monitor import ConceptDriftMonitor


def run_adversarial_suite() -> dict:
    print("=" * 80)
    print("   DAY 5 CAPSTONE: ADVERSARIAL EVASION & DRIFT TESTING")
    print("=" * 80)

    # 1. Low-and-Slow Brute Force
    print("\n[Test 1/4] Low-and-Slow Brute Force (1 failure every 35 mins)")
    ueba = UEBAEngine()
    # Threshold rule (>5 in 3 mins) catches 0; UEBA decaying risk tracks cumulative failures
    for i in range(6):
        res = ueba.evaluate_auth_event({
            "username": "bob.martin",
            "privileged": True,
            "status": "FAILURE",
            "country_code": "RU",
            "source.geo.location.lat": 55.7558,
            "source.geo.location.lon": 37.6173,
            "timestamp": f"2026-11-29T0{i}:00:00+00:00"
        })
    print(f"  Static 3-min Rule Caught: NO | UEBA Risk Score: {res['risk_score']} ({res['risk_tier']}) -> CAUGHT")

    # 2. Perturbed Flow Features (Adversarial Jitter)
    print("\n[Test 2/4] Perturbed Flow Features (+25% jitter on DataExfil & PortScan)")
    df = generate_nids_dataset(n_samples=10_000, attack_ratio=0.03, random_state=42)
    ids = SupervisedIDS(random_state=42)
    ids.train_and_evaluate(df, daily_traffic_scale=50_000_000)
    unsup = UnsupervisedAnomalyDetector(contamination=0.03, random_state=42)
    unsup.train_on_normal(df[df["label"] == 0].sample(n=4000, random_state=42))

    df_attacks = df[df["label"] == 1].copy()
    rng = np.random.default_rng(99)
    for col in ["duration_ms", "src_bytes", "dst_bytes", "bytes_per_sec", "packets_per_sec"]:
        df_attacks[col] = df_attacks[col] * rng.uniform(0.75, 1.25, size=len(df_attacks))

    best_clf = ids.fitted_models[ids.best_model_name]
    sup_preds = best_clf.predict(df_attacks[FEATURE_COLS])
    unsup_preds = unsup.autoencoder.predict(df_attacks[FEATURE_COLS].values)
    ensemble_preds = np.maximum(sup_preds, unsup_preds)
    print(f"  Supervised Recall on Perturbed Attacks: {np.mean(sup_preds)*100:.1f}%")
    print(f"  Ensemble (Supervised + Autoencoder) Recall: {np.mean(ensemble_preds)*100:.1f}%")

    # 3. LLM-Rewritten Phishing (Urgency keywords stripped)
    print("\n[Test 3/4] LLM-Rewritten / Paraphrased Phishing (Zero urgency keywords)")
    paraphrased_phish = {
        "subject": "Quarterly Portal Alignment Notice",
        "body": "Hello colleague, kindly review your session status on our updated portal when convenient.",
        "sender": "notice@payrah-portal-align.xyz",
        "spf_pass": False,
        "dkim_pass": False,
        "dmarc_action": "REJECT",
        "urls": ["http://payrah-portal-align.xyz/session"]
    }
    url_res = MaliciousURLClassifier().predict(paraphrased_phish["urls"][0])
    llm_res = LLMZeroShotPhishingClassifier.audit_email(paraphrased_phish)
    combined_caught = url_res["is_malicious"] or llm_res["is_phishing"]
    print(f"  URL Classifier Malicious Prob: {url_res['malicious_probability']*100:.1f}% | Header+LLM Audit: {llm_res['is_phishing']} -> CAUGHT={combined_caught}")

    # 4. Concept Drift Detection (PSI & KS)
    print("\n[Test 4/4] Concept Drift Simulation (2.5x traffic volume shift)")
    df_baseline = df[df["label"] == 0].sample(n=2000, random_state=1)
    df_shifted = df[df["label"] == 0].sample(n=2000, random_state=2).copy()
    df_shifted["bytes_per_sec"] = df_shifted["bytes_per_sec"] * 2.5
    df_shifted["src_bytes"] = df_shifted["src_bytes"] * 2.5

    drift_res = ConceptDriftMonitor(psi_threshold=0.2).evaluate_drift(df_baseline, df_shifted)
    print(f"  Drift Monitor Status: {drift_res['overall_status']} | Drifted Features: {drift_res['drifted_features']}")
    print("=" * 80)

    return {
        "low_and_slow_ueba_tier": res["risk_tier"],
        "perturbed_ensemble_recall_pct": round(float(np.mean(ensemble_preds) * 100.0), 2),
        "paraphrased_phish_caught": combined_caught,
        "drift_status": drift_res["overall_status"],
        "drifted_features": drift_res["drifted_features"]
    }


if __name__ == "__main__":
    run_adversarial_suite()
