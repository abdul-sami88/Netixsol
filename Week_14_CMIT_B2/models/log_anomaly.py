"""
Log Anomaly Detection Engine
Implements two complementary paradigms:
1. Frequency-Based: Drain3 Template Count Vectors + Isolation Forest
2. Sequence-Based: DeepLog-Style LSTM Neural Workflow Predictor

Compares execution speed, zero-day workflow anomaly detection, and false positive rates.
"""

import numpy as np
import pandas as pd
from typing import List, Dict, Any, Tuple
from sklearn.ensemble import IsolationForest
from collections import Counter


class TemplateCountAnomalyDetector:
    """Detects frequency anomalies across sliding windows of Drain3 log templates."""

    def __init__(self, num_templates: int = 20, window_size: int = 50, step_size: int = 10, contamination: float = 0.05):
        self.num_templates = num_templates
        self.window_size = window_size
        self.step_size = step_size
        self.iforest = IsolationForest(n_estimators=100, contamination=contamination, random_state=42)

    def extract_count_vectors(self, template_sequence: List[int]) -> np.ndarray:
        """Converts a sequence of template IDs into sliding window frequency vectors."""
        vectors = []
        for i in range(0, len(template_sequence) - self.window_size + 1, self.step_size):
            window = template_sequence[i:i + self.window_size]
            counts = Counter(window)
            vec = [counts.get(tid, 0) for tid in range(self.num_templates)]
            vectors.append(vec)
        return np.array(vectors) if vectors else np.zeros((1, self.num_templates))

    def fit(self, normal_sequence: List[int]):
        X_train = self.extract_count_vectors(normal_sequence)
        self.iforest.fit(X_train)

    def predict(self, test_sequence: List[int]) -> Tuple[np.ndarray, np.ndarray]:
        X_test = self.extract_count_vectors(test_sequence)
        preds = (self.iforest.predict(X_test) == -1).astype(int)
        scores = -self.iforest.score_samples(X_test) # Anomaly score
        return preds, scores


class DeepLogLSTMDetector:
    """DeepLog sequence predictor: models execution path workflows as language models over template IDs."""

    def __init__(self, vocab_size: int = 20, window_len: int = 5, top_g: int = 3, hidden_dim: int = 32, epochs: int = 10):
        self.vocab_size = vocab_size
        self.window_len = window_len
        self.top_g = top_g
        self.hidden_dim = hidden_dim
        self.epochs = epochs

        try:
            import torch
            import torch.nn as nn
            self.torch = torch
            self.nn = nn

            class _DeepLogNet(nn.Module):
                def __init__(self, v_size, h_dim):
                    super().__init__()
                    self.embedding = nn.Embedding(v_size, h_dim)
                    self.lstm = nn.LSTM(h_dim, h_dim, batch_first=True)
                    self.fc = nn.Linear(h_dim, v_size)

                def forward(self, x):
                    embed = self.embedding(x)
                    out, _ = self.lstm(embed)
                    logits = self.fc(out[:, -1, :])
                    return logits

            self.model = _DeepLogNet(vocab_size, hidden_dim)
            self.optimizer = torch.optim.Adam(self.model.parameters(), lr=0.01)
            self.criterion = nn.CrossEntropyLoss()
            self.use_pytorch = True
        except ImportError:
            # Fallback to Markov transition matrix if torch is unavailable
            self.use_pytorch = False
            self.transitions = np.ones((vocab_size, vocab_size)) / vocab_size

    def _prepare_sequences(self, template_sequence: List[int]) -> Tuple[np.ndarray, np.ndarray]:
        X, y = [], []
        for i in range(len(template_sequence) - self.window_len):
            X.append(template_sequence[i:i + self.window_len])
            y.append(template_sequence[i + self.window_len])
        return np.array(X), np.array(y)

    def fit(self, normal_sequence: List[int]):
        X, y = self._prepare_sequences(normal_sequence)
        if len(X) == 0:
            return

        if self.use_pytorch:
            X_tensor = self.torch.LongTensor(X)
            y_tensor = self.torch.LongTensor(y)
            self.model.train()
            batch_size = 128
            n_samples = len(X)

            for _ in range(self.epochs):
                indices = np.random.permutation(n_samples)
                for start_idx in range(0, n_samples, batch_size):
                    batch_idx = indices[start_idx:start_idx + batch_size]
                    bx = X_tensor[batch_idx]
                    by = y_tensor[batch_idx]
                    self.optimizer.zero_grad()
                    logits = self.model(bx)
                    loss = self.criterion(logits, by)
                    loss.backward()
                    self.optimizer.step()
        else:
            # Count Markov transitions
            for i in range(len(normal_sequence) - 1):
                s1, s2 = normal_sequence[i] % self.vocab_size, normal_sequence[i + 1] % self.vocab_size
                self.transitions[s1, s2] += 1
            # Normalize
            self.transitions = self.transitions / self.transitions.sum(axis=1, keepdims=True)

    def predict_anomaly(self, test_sequence: List[int]) -> Tuple[List[int], List[float]]:
        """Predicts whether each event in test_sequence violates expected workflow order."""
        X, y = self._prepare_sequences(test_sequence)
        if len(X) == 0:
            return [], []

        anomalies = []
        anomaly_scores = []

        if self.use_pytorch:
            self.model.eval()
            with self.torch.no_grad():
                X_tensor = self.torch.LongTensor(X)
                logits = self.model(X_tensor)
                probs = self.torch.softmax(logits, dim=1).numpy()

            for actual, prob_dist in zip(y, probs):
                top_candidates = np.argsort(prob_dist)[::-1][:self.top_g]
                is_anom = int(actual not in top_candidates)
                anom_score = float(1.0 - prob_dist[actual])
                anomalies.append(is_anom)
                anomaly_scores.append(anom_score)
        else:
            for seq, actual in zip(X, y):
                last_state = seq[-1] % self.vocab_size
                target = actual % self.vocab_size
                top_candidates = np.argsort(self.transitions[last_state])[::-1][:self.top_g]
                is_anom = int(target not in top_candidates)
                anom_score = float(1.0 - self.transitions[last_state, target])
                anomalies.append(is_anom)
                anomaly_scores.append(anom_score)

        return anomalies, anomaly_scores
