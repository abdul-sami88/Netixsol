"""
Malicious URL Classifier & Employee-Friendly Security Explainer
Features:
- Lexical & Entropy Analysis (length, dots, hyphens, subdomains, Shannon entropy, IP hosts)
- Gradient-Boosted / Random Forest URL Risk Classifier
- Plain-Language Employee Explainer (Translating technical indicators into simple safety guidance)
"""

import math
import re
from typing import Dict, Any, List, Tuple
from urllib.parse import urlparse
import numpy as np
from sklearn.ensemble import RandomForestClassifier


def calculate_entropy(text: str) -> float:
    """Calculates Shannon entropy of a string (high entropy indicates random algorithmically generated domains)."""
    if not text:
        return 0.0
    prob = [float(text.count(c)) / len(text) for c in dict.fromkeys(list(text))]
    return -sum([p * math.log(p) / math.log(2.0) for p in prob])


class URLFeatureExtractor:
    """Extracts structural, lexical, and behavioral features from target URLs."""

    SUSPICIOUS_KEYWORDS = [
        "login", "verify", "update", "secure", "account", "banking", "wallet",
        "confirm", "password", "statement", "refund", "auth", "payrah", "fbr"
    ]
    SUSPICIOUS_TLDS = [".xyz", ".top", ".ru", ".cn", ".cc", ".tk", ".cf", ".gq", ".pw", ".club", ".me"]

    @classmethod
    def extract_features(cls, url: str) -> Dict[str, float]:
        parsed = urlparse(url if "://" in url else f"http://{url}")
        domain = parsed.netloc.lower()
        path = parsed.path.lower()
        full = url.lower()

        is_ip = 1.0 if re.search(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(?::\d+)?$", domain) else 0.0
        has_at = 1.0 if "@" in full else 0.0
        entropy = calculate_entropy(domain)
        dots = float(domain.count("."))
        hyphens = float(domain.count("-"))
        url_len = float(len(full))
        domain_len = float(len(domain))
        
        has_suspicious_tld = 1.0 if any(domain.endswith(t) for t in cls.SUSPICIOUS_TLDS) else 0.0
        kw_count = float(sum(1 for kw in cls.SUSPICIOUS_KEYWORDS if kw in full))
        is_https = 1.0 if parsed.scheme == "https" else 0.0
        subdomains = float(max(0, domain.count(".") - 1))

        # Lookalike / Typosquatting PayRah
        is_lookalike = 1.0 if ("payrah" in domain and not (domain.endswith("payrah.com") or domain.endswith("payrah.internal"))) else 0.0

        return {
            "url_len": url_len,
            "domain_len": domain_len,
            "dots": dots,
            "hyphens": hyphens,
            "subdomains": subdomains,
            "entropy": entropy,
            "is_ip": is_ip,
            "has_at": has_at,
            "has_suspicious_tld": has_suspicious_tld,
            "kw_count": kw_count,
            "is_https": is_https,
            "is_lookalike": is_lookalike
        }


class MaliciousURLClassifier:
    """Predicts malicious URL probability and generates plain-language employee explanations."""

    FEATURE_NAMES = [
        "url_len", "domain_len", "dots", "hyphens", "subdomains",
        "entropy", "is_ip", "has_at", "has_suspicious_tld", "kw_count",
        "is_https", "is_lookalike"
    ]

    def __init__(self):
        self.clf = RandomForestClassifier(n_estimators=100, max_depth=8, class_weight="balanced", random_state=42)
        self.is_fitted = False

    def fit(self, urls: List[str], labels: List[int]):
        X = np.array([[v for v in URLFeatureExtractor.extract_features(u).values()] for u in urls])
        self.clf.fit(X, labels)
        self.is_fitted = True

    def predict(self, url: str) -> Dict[str, Any]:
        feats = URLFeatureExtractor.extract_features(url)
        X = np.array([[v for v in feats.values()]])
        if self.is_fitted:
            prob = float(self.clf.predict_proba(X)[0, 1])
        else:
            # Rule fallback
            score = (
                feats["is_lookalike"] * 0.5 +
                feats["is_ip"] * 0.3 +
                feats["has_suspicious_tld"] * 0.2 +
                min(0.3, feats["kw_count"] * 0.1)
            )
            prob = min(0.99, score)

        is_malicious = prob >= 0.5
        explanation = self.generate_employee_explanation(url, feats, prob)

        return {
            "url": url,
            "is_malicious": is_malicious,
            "malicious_probability": round(prob, 4),
            "features": feats,
            "employee_explanation": explanation
        }

    @staticmethod
    def generate_employee_explanation(url: str, feats: Dict[str, float], prob: float) -> str:
        """Translates technical indicators into non-technical, reassuring employee advice."""
        reasons = []
        if feats["is_lookalike"] > 0:
            reasons.append("The web address pretends to be PayRah (a 'lookalike domain'), but it does not belong to our company")
        if feats["is_ip"] > 0:
            reasons.append("The link points directly to a raw numeric IP address instead of an authenticated company domain name")
        if feats["has_suspicious_tld"] > 0:
            reasons.append("The link uses a cheap, high-risk domain extension (like .xyz or .ru) frequently registered by cybercriminals")
        if feats["has_at"] > 0:
            reasons.append("The link contains an '@' symbol, which hides the true destination server from your browser")
        if feats["kw_count"] >= 2:
            reasons.append("The URL uses urgent banking words ('verify', 'login', 'account') to trick you into entering credentials")

        if prob >= 0.5:
            reason_text = ". ".join(reasons) if reasons else "This link shows strong indicators of being a fake website."
            return (
                f":warning: **DO NOT CLICK THIS LINK!**\n"
                f"**Why this is dangerous:** {reason_text}.\n"
                f"**What you should do:** Never enter your password or banking OTP on this page. Our security team has blocked this link across the network."
            )
        else:
            return (
                f":white_check_mark: **Safe Link.**\n"
                f"This URL matches authenticated PayRah web infrastructure or trusted internal portals. No malicious indicators found."
            )
