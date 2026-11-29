"""
Supervised Intrusion Detection System (IDS)
Implements and benchmarks Random Forest, XGBoost, and LightGBM on network intrusion flow data.
Features:
- Handles extreme class imbalance (98.5% Benign, 1.5% Attacks)
- Evaluates per-class metrics and calculates False Positives Per Day at PayRah's 50M scale
- SHAP TreeExplainer for global feature importance and per-alert explainability
"""

import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import shap

from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier
from lightgbm import LGBMClassifier
from sklearn.metrics import (
    precision_score, recall_score, f1_score, roc_auc_score,
    average_precision_score, confusion_matrix, classification_report
)

FEATURE_COLS = [
    "duration_ms", "src_bytes", "dst_bytes", "packets_count",
    "syn_flag_count", "rst_flag_count", "ack_flag_count", "dst_port",
    "bytes_per_sec", "packets_per_sec", "byte_ratio", "is_well_known_port"
]

IMG_DIR = os.path.join(os.path.dirname(__file__), "..", "docs", "images")
os.makedirs(IMG_DIR, exist_ok=True)


class SupervisedIDS:
    """Supervised intrusion detection with RF, XGBoost, and LightGBM."""

    def __init__(self, random_state: int = 42):
        self.random_state = random_state
        self.models = {
            "RandomForest": RandomForestClassifier(
                n_estimators=100,
                max_depth=12,
                class_weight="balanced",
                random_state=random_state,
                n_jobs=-1
            ),
            "XGBoost": XGBClassifier(
                n_estimators=100,
                max_depth=6,
                learning_rate=0.1,
                scale_pos_weight=50.0, # Counteract 98.5:1.5 imbalance
                eval_metric="logloss",
                random_state=random_state,
                n_jobs=-1
            ),
            "LightGBM": LGBMClassifier(
                n_estimators=100,
                max_depth=6,
                learning_rate=0.1,
                class_weight="balanced",
                random_state=random_state,
                n_jobs=-1,
                verbose=-1
            )
        }
        self.fitted_models = {}
        self.eval_results = {}
        self.best_model_name = None
        self.explainer = None

    def train_and_evaluate(
        self,
        df: pd.DataFrame,
        daily_traffic_scale: int = 50_000_000
    ) -> Dict[str, Any]:
        """Trains models, evaluates metrics, and computes daily false positives at PayRah scale."""
        X = df[FEATURE_COLS]
        y = df["label"]
        attack_classes = df["attack_class"]

        X_train, X_test, y_train, y_test, cls_train, cls_test = train_test_split(
            X, y, attack_classes, test_size=0.25, random_state=self.random_state, stratify=y
        )

        results = {}
        best_f1 = -1.0

        for name, model in self.models.items():
            print(f"  Training {name}...")
            model.fit(X_train, y_train)
            self.fitted_models[name] = model

            # Predictions
            y_pred = model.predict(X_test)
            y_prob = model.predict_proba(X_test)[:, 1] if hasattr(model, "predict_proba") else y_pred

            # Metrics
            prec = precision_score(y_test, y_pred, zero_division=0)
            rec = recall_score(y_test, y_pred, zero_division=0)
            f1 = f1_score(y_test, y_pred, zero_division=0)
            roc_auc = roc_auc_score(y_test, y_prob)
            pr_auc = average_precision_score(y_test, y_prob)

            # Confusion matrix & False Positive Rate
            tn, fp, fn, tp = confusion_matrix(y_test, y_pred).ravel()
            fpr = fp / max(1, (fp + tn))
            
            # PayRah Scale: 50M logs/day (assuming 98% benign = 49M benign logs)
            daily_benign = daily_traffic_scale * 0.98
            est_daily_fp = int(fpr * daily_benign)

            results[name] = {
                "precision": round(prec, 4),
                "recall": round(rec, 4),
                "f1_score": round(f1, 4),
                "roc_auc": round(roc_auc, 4),
                "pr_auc": round(pr_auc, 4),
                "fpr": round(fpr, 6),
                "est_daily_false_positives": est_daily_fp,
                "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)
            }

            if f1 > best_f1:
                best_f1 = f1
                self.best_model_name = name

        self.eval_results = results
        self.X_test = X_test
        self.y_test = y_test
        self.cls_test = cls_test

        # --- SHAP EXPLAINABILITY ON BEST MODEL ---
        print(f"\n  Generating SHAP Explanations using Best Model ({self.best_model_name})...")
        best_model = self.fitted_models[self.best_model_name]
        
        # Use background sample for TreeExplainer
        bg_sample = X_train.sample(n=min(200, len(X_train)), random_state=self.random_state)
        self.explainer = shap.TreeExplainer(best_model, bg_sample)
        
        # Explain test sample
        test_sample = X_test.sample(n=min(500, len(X_test)), random_state=self.random_state)
        shap_values = self.explainer(test_sample)

        # Plot summary
        plt.figure(figsize=(10, 6))
        shap.summary_plot(shap_values.values, test_sample, feature_names=FEATURE_COLS, show=False)
        shap_img_path = os.path.join(IMG_DIR, "06_shap_summary.png")
        plt.title(f"SHAP Feature Importance ({self.best_model_name})", fontsize=13)
        plt.tight_layout()
        plt.savefig(shap_img_path, dpi=200, bbox_inches="tight")
        plt.close()
        print(f"  SHAP summary plot saved to {shap_img_path}")

        return results

    def explain_single_alert(self, sample_series: pd.Series) -> Dict[str, Any]:
        """Provides a plain-language explanation for a single flagged flow."""
        if self.explainer is None or self.best_model_name is None:
            return {"explanation": "Explainer not initialized"}

        df_single = pd.DataFrame([sample_series])[FEATURE_COLS]
        best_model = self.fitted_models[self.best_model_name]
        prob = float(best_model.predict_proba(df_single)[0, 1])

        # Compute SHAP values for single instance
        sv = self.explainer(df_single).values[0]
        if isinstance(sv, np.ndarray) and sv.ndim > 1:
            sv = sv[:, 1] # Positive class for binary classifier trees
        
        feature_impacts = sorted(
            zip(FEATURE_COLS, [float(v) for v in sv], df_single.values[0]),
            key=lambda x: abs(float(x[1])),
            reverse=True
        )

        top_contributors = []
        for feat, shap_val, raw_val in feature_impacts[:3]:
            direction = "elevating risk" if shap_val > 0 else "reducing risk"
            top_contributors.append(f"{feat}={raw_val:.1f} ({direction}, impact={shap_val:+.2f})")

        return {
            "model": self.best_model_name,
            "attack_probability": round(prob, 4),
            "top_features": feature_impacts[:3],
            "reason": "; ".join(top_contributors)
        }
