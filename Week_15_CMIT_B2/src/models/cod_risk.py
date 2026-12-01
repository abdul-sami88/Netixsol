"""COD failed-delivery risk classifier with imbalance handling, PR-AUC, Recall@10%, SHAP & actions."""

from __future__ import annotations

import joblib
import lightgbm as lgb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
from sklearn.metrics import average_precision_score, roc_auc_score

from src.config import OUTPUTS_DIR, ROOT_DIR
from src.models.inference_utils import assign_cod_risk_action

MODELS_DIR = ROOT_DIR / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)

COD_FEATURES = [
    "order_value_pkr",
    "zone_congestion",
    "zone_hist_refusal",
    "road_distance_km",
    "hour",
    "day_of_week",
    "is_weekend",
    "is_rain_day",
    "is_sale_day",
    "is_ramadan",
    "prep_time_min",
    "eta_min",
    "pred_eta_p50",
    "pred_eta_p90",
    "stops_before",
]


def assign_cod_risk_action(prob: float) -> dict:
    """Map predicted COD refusal score (imbalanced-model probability) to operational action."""
    if prob >= 0.65:
        return {
            "risk_tier": "HIGH",
            "action": "Require digital prepayment / PKR 500 advance OR offer off-peak delivery slot",
        }
    if prob >= 0.45:
        return {
            "risk_tier": "MEDIUM",
            "action": "Send automated WhatsApp / IVR OTP confirmation before rider dispatch",
        }
    return {
        "risk_tier": "LOW",
        "action": "Standard COD dispatch",
    }


def train_and_evaluate_cod_risk(df: pd.DataFrame) -> dict:
    cod = df[df["is_cod"].astype(bool)].copy()

    train_df = cod[cod["sim_day"] <= 45].copy()
    test_df = cod[cod["sim_day"] > 45].copy()

    # Leakage-free zone historical refusal rate computed strictly on train_df
    zone_ref = train_df.groupby("zone")["is_cod_refused"].mean().to_dict()
    train_df["zone_hist_refusal"] = train_df["zone"].map(zone_ref).fillna(0.07)
    test_df["zone_hist_refusal"] = test_df["zone"].map(zone_ref).fillna(0.07)

    if len(train_df) > 250_000:
        train_df = train_df.sample(250_000, random_state=42)
    if len(test_df) > 80_000:
        test_df = test_df.sample(80_000, random_state=42)

    # Enrich with Day 2 ETA P50/P90 predictions (predicted lateness risk at dispatch)
    eta_bundle_path = MODELS_DIR / "eta_models.joblib"
    if eta_bundle_path.exists():
        eta_bundle = joblib.load(eta_bundle_path)
        eta_feats = eta_bundle["features"]
        train_df["pred_eta_p50"] = eta_bundle["q_models"]["p50"].predict(train_df[eta_feats].astype(float))
        train_df["pred_eta_p90"] = eta_bundle["q_models"]["p90"].predict(train_df[eta_feats].astype(float))
        test_df["pred_eta_p50"] = eta_bundle["q_models"]["p50"].predict(test_df[eta_feats].astype(float))
        test_df["pred_eta_p90"] = eta_bundle["q_models"]["p90"].predict(test_df[eta_feats].astype(float))
    else:
        train_df["pred_eta_p50"] = train_df["eta_min"]
        train_df["pred_eta_p90"] = train_df["eta_min"] * 1.35
        test_df["pred_eta_p50"] = test_df["eta_min"]
        test_df["pred_eta_p90"] = test_df["eta_min"] * 1.35

    X_train = train_df[COD_FEATURES].astype(float)
    y_train = train_df["is_cod_refused"].astype(int).to_numpy()
    X_test = test_df[COD_FEATURES].astype(float)
    y_test = test_df["is_cod_refused"].astype(int).to_numpy()

    pos_rate = float(y_train.mean())
    scale_pos_weight = (1.0 - pos_rate) / max(pos_rate, 1e-6)

    clf = lgb.LGBMClassifier(
        n_estimators=220,
        learning_rate=0.05,
        num_leaves=40,
        scale_pos_weight=scale_pos_weight,
        subsample=0.85,
        colsample_bytree=0.85,
        random_state=42,
        verbose=-1,
    )
    clf.fit(X_train, y_train)
    probs = clf.predict_proba(X_test)[:, 1]

    pr_auc = float(average_precision_score(y_test, probs))
    roc_auc = float(roc_auc_score(y_test, probs))

    # Recall at Top 10% highest-risk orders
    k10 = max(1, int(0.10 * len(y_test)))
    top10_idx = np.argsort(probs)[::-1][:k10]
    recall_top10 = float(y_test[top10_idx].sum() / max(1, y_test.sum()) * 100.0)
    precision_top10 = float(y_test[top10_idx].mean() * 100.0)
    lift_top10 = float(y_test[top10_idx].mean() / max(y_test.mean(), 1e-6))

    # SHAP feature importance
    shap_sample = X_test.iloc[:3000]
    explainer = shap.TreeExplainer(clf)
    shap_vals = explainer.shap_values(shap_sample)
    if isinstance(shap_vals, list):
        shap_vals = shap_vals[1]

    mean_abs_shap = np.abs(shap_vals).mean(axis=0)
    top_drivers = sorted(
        [{"feature": f, "mean_abs_shap": round(float(v), 4)} for f, v in zip(COD_FEATURES, mean_abs_shap)],
        key=lambda x: x["mean_abs_shap"],
        reverse=True,
    )

    plt.figure(figsize=(9, 5))
    shap.summary_plot(shap_vals, shap_sample, show=False, max_display=10)
    plt.title("COD Refusal Risk — Top SHAP Feature Impacts")
    plt.tight_layout()
    plt.savefig(OUTPUTS_DIR / "day2_cod_shap.png", dpi=150, bbox_inches="tight")
    plt.close()

    tier_counts = pd.Series([assign_cod_risk_action(p)["risk_tier"] for p in probs]).value_counts().to_dict()

    joblib.dump(
        {"model": clf, "features": COD_FEATURES, "zone_hist_refusal": zone_ref},
        MODELS_DIR / "cod_risk_model.joblib",
    )

    return {
        "positive_rate_pct": round(float(y_test.mean() * 100.0), 2),
        "scale_pos_weight": round(scale_pos_weight, 2),
        "pr_auc": round(pr_auc, 4),
        "roc_auc": round(roc_auc, 4),
        "recall_at_top_10pct": round(recall_top10, 2),
        "precision_at_top_10pct": round(precision_top10, 2),
        "lift_at_top_10pct": round(lift_top10, 2),
        "risk_tier_distribution_test": tier_counts,
        "top_shap_drivers": top_drivers[:6],
        "action_policy": {
            "LOW (p < 0.45)": assign_cod_risk_action(0.20)["action"],
            "MEDIUM (0.45 <= p < 0.65)": assign_cod_risk_action(0.55)["action"],
            "HIGH (p >= 0.65)": assign_cod_risk_action(0.80)["action"],
        },
    }
