"""
Unsupervised Anomaly Detection for Zero-Day & Unknown Attacks
Models:
1. Isolation Forest (iForest)
2. One-Class SVM (OCSVM)
3. Deep Autoencoder (Neural Reconstruction Error)

Regimen:
- Trained STRICTLY on normal/benign traffic only (0 attack samples in training).
- Tested on held-out unseen attack types (PortScan, BruteForce, DoS, DataExfil).
"""

import os
import numpy as np
import pandas as pd
from typing import Dict, Any, Tuple
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import IsolationForest
from sklearn.svm import OneClassSVM
from sklearn.metrics import roc_auc_score, average_precision_score, precision_score, recall_score, f1_score

FEATURE_COLS = [
    "duration_ms", "src_bytes", "dst_bytes", "packets_count",
    "syn_flag_count", "rst_flag_count", "ack_flag_count", "dst_port",
    "bytes_per_sec", "packets_per_sec", "byte_ratio", "is_well_known_port"
]


class PyTorchAutoencoder:
    """Multi-layer PyTorch Autoencoder with bottleneck compression for anomaly detection."""

    def __init__(self, input_dim: int, hidden_dim: int = 6, bottleneck_dim: int = 3, lr: float = 0.005, epochs: int = 15):
        self.input_dim = input_dim
        self.epochs = epochs
        self.threshold = None
        self.scaler = StandardScaler()
        
        try:
            import torch
            import torch.nn as nn
            self.torch = torch
            self.nn = nn

            class _AutoencoderNet(nn.Module):
                def __init__(self, in_d, h_d, b_d):
                    super().__init__()
                    self.encoder = nn.Sequential(
                        nn.Linear(in_d, h_d),
                        nn.ReLU(),
                        nn.Linear(h_d, b_d),
                        nn.ReLU()
                    )
                    self.decoder = nn.Sequential(
                        nn.Linear(b_d, h_d),
                        nn.ReLU(),
                        nn.Linear(h_d, in_d)
                    )

                def forward(self, x):
                    encoded = self.encoder(x)
                    return self.decoder(encoded)

            self.model = _AutoencoderNet(input_dim, hidden_dim, bottleneck_dim)
            self.optimizer = torch.optim.Adam(self.model.parameters(), lr=lr)
            self.criterion = nn.MSELoss(reduction="none")
            self.use_pytorch = True
        except ImportError:
            # Fallback to MLPRegressor autoencoder
            from sklearn.neural_network import MLPRegressor
            self.use_pytorch = False
            self.model = MLPRegressor(
                hidden_layer_sizes=(hidden_dim, bottleneck_dim, hidden_dim),
                activation="relu",
                max_iter=epochs * 10,
                random_state=42
            )

    def fit(self, X: np.ndarray):
        X_scaled = self.scaler.fit_transform(X)
        if self.use_pytorch:
            X_tensor = self.torch.FloatTensor(X_scaled)
            self.model.train()
            batch_size = 256
            n_samples = len(X_tensor)
            
            for _ in range(self.epochs):
                indices = np.random.permutation(n_samples)
                for start_idx in range(0, n_samples, batch_size):
                    batch_idx = indices[start_idx:start_idx + batch_size]
                    batch = X_tensor[batch_idx]
                    self.optimizer.zero_grad()
                    recon = self.model(batch)
                    loss = self.criterion(recon, batch).mean()
                    loss.backward()
                    self.optimizer.step()

            # Set anomaly threshold at 97th percentile of normal reconstruction error
            self.model.eval()
            with self.torch.no_grad():
                recon_all = self.model(X_tensor)
                errors = self.criterion(recon_all, X_tensor).mean(dim=1).numpy()
                self.threshold = float(np.percentile(errors, 97))
        else:
            self.model.fit(X_scaled, X_scaled)
            recon = self.model.predict(X_scaled)
            errors = np.mean((X_scaled - recon) ** 2, axis=1)
            self.threshold = float(np.percentile(errors, 97))

    def predict_anomaly_score(self, X: np.ndarray) -> np.ndarray:
        X_scaled = self.scaler.transform(X)
        if self.use_pytorch:
            self.model.eval()
            with self.torch.no_grad():
                X_tensor = self.torch.FloatTensor(X_scaled)
                recon = self.model(X_tensor)
                errors = self.criterion(recon, X_tensor).mean(dim=1).numpy()
                return errors
        else:
            recon = self.model.predict(X_scaled)
            return np.mean((X_scaled - recon) ** 2, axis=1)

    def predict(self, X: np.ndarray) -> np.ndarray:
        scores = self.predict_anomaly_score(X)
        return (scores > self.threshold).astype(int)


class UnsupervisedAnomalyDetector:
    """Evaluates Isolation Forest, One-Class SVM, and Autoencoder on unseen zero-day attacks."""

    def __init__(self, contamination: float = 0.03, random_state: int = 42):
        self.contamination = contamination
        self.random_state = random_state
        self.scaler = StandardScaler()
        
        self.iforest = IsolationForest(
            n_estimators=100,
            contamination=contamination,
            random_state=random_state,
            n_jobs=-1
        )
        self.ocsvm = OneClassSVM(
            kernel="rbf",
            gamma="scale",
            nu=contamination
        )
        self.autoencoder = PyTorchAutoencoder(input_dim=len(FEATURE_COLS))

    def train_on_normal(self, df_train_normal: pd.DataFrame):
        """Fits models exclusively on benign/normal network traffic."""
        X_normal = df_train_normal[FEATURE_COLS].values
        X_normal_scaled = self.scaler.fit_transform(X_normal)

        print("  Fitting Isolation Forest on normal traffic...")
        self.iforest.fit(X_normal)

        print("  Fitting One-Class SVM on normal traffic...")
        # Use subsample for OCSVM to maintain sub-second fit time
        ocsvm_sample = X_normal_scaled[np.random.choice(len(X_normal_scaled), min(5000, len(X_normal_scaled)), replace=False)]
        self.ocsvm.fit(ocsvm_sample)

        print("  Fitting Autoencoder on normal traffic...")
        self.autoencoder.fit(X_normal)

    def evaluate_unseen_attacks(self, df_test: pd.DataFrame) -> Dict[str, Any]:
        """Evaluates detection rate on normal holdout vs novel unseen attacks."""
        X_test = df_test[FEATURE_COLS].values
        X_test_scaled = self.scaler.transform(X_test)
        y_true = df_test["label"].values # 0 = Benign, 1 = Attack
        attack_classes = df_test["attack_class"].values

        # 1. Isolation Forest
        if_raw = self.iforest.score_samples(X_test)
        if_scores = -if_raw # Higher score = more anomalous
        if_preds = (self.iforest.predict(X_test) == -1).astype(int)

        # 2. One-Class SVM
        oc_raw = self.ocsvm.score_samples(X_test_scaled)
        oc_scores = -oc_raw
        oc_preds = (self.ocsvm.predict(X_test_scaled) == -1).astype(int)

        # 3. Autoencoder
        ae_scores = self.autoencoder.predict_anomaly_score(X_test)
        ae_preds = self.autoencoder.predict(X_test)

        results = {}
        for name, preds, scores in [
            ("IsolationForest", if_preds, if_scores),
            ("OneClassSVM", oc_preds, oc_scores),
            ("Autoencoder", ae_preds, ae_scores)
        ]:
            rec = recall_score(y_true, preds, zero_division=0)
            prec = precision_score(y_true, preds, zero_division=0)
            f1 = f1_score(y_true, preds, zero_division=0)
            roc_auc = roc_auc_score(y_true, scores)
            pr_auc = average_precision_score(y_true, scores)

            # Per-attack class recall (measuring zero-day catch rate)
            per_class_recall = {}
            for cls in np.unique(attack_classes):
                if cls == "BENIGN":
                    continue
                mask = (attack_classes == cls)
                cls_rec = float(np.mean(preds[mask]))
                per_class_recall[cls] = round(cls_rec, 4)

            results[name] = {
                "precision": round(prec, 4),
                "recall": round(rec, 4),
                "f1_score": round(f1, 4),
                "roc_auc": round(roc_auc, 4),
                "pr_auc": round(pr_auc, 4),
                "per_attack_recall": per_class_recall
            }

        return results
