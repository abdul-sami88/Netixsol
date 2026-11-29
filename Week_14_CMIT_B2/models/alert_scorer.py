"""
AI SOC Copilot Alert Scorer & Sigma Comparison Engine
Synthesizes multi-model detection signals (Supervised IDS + Unsupervised Anomaly + UEBA Risk)
into a unified 0-100 severity score with plain-language explanations.

Compares against traditional static Sigma detection rules to demonstrate >=70% alert reduction.
"""

from typing import Dict, Any, List, Optional


# Example Traditional Static Sigma Rules for PayRah
SIGMA_RULES = [
    {
        "id": "SIGMA-001",
        "title": "Failed Authentication Attempt",
        "condition": lambda e: e.get("status") == "FAILURE",
        "severity": "MEDIUM",
        "noisy": True # Fires on single user typos
    },
    {
        "id": "SIGMA-002",
        "title": "Unusual High Port Network Connection",
        "condition": lambda e: (e.get("destination_port") or 0) > 1024 and e.get("protocol") == "TCP",
        "severity": "LOW",
        "noisy": True # Fires on all ephemeral ports
    },
    {
        "id": "SIGMA-003",
        "title": "HTTP 4xx Client Error Detected",
        "condition": lambda e: 400 <= (e.get("status_code") or 200) < 500,
        "severity": "LOW",
        "noisy": True # Fires on routine 404s/400s
    },
    {
        "id": "SIGMA-004",
        "title": "Login From Non-US Country",
        "condition": lambda e: e.get("country_code") not in ["US", "CA"] and e.get("country_code") is not None,
        "severity": "HIGH",
        "noisy": True # Fires on traveling employees
    }
]


class AlertScorer:
    """Computes unified severity scores and plain-language alert explanations."""

    @staticmethod
    def calculate_score(
        supervised_prob: float = 0.0,
        unsupervised_anomaly_score: float = 0.0,
        ueba_risk_score: float = 10.0,
        asset_pci_scope: str = "Out-of-Scope",
        user_privileged: bool = False
    ) -> float:
        """
        Calculates composite alert score (0-100):
        Score = 0.35 * (Supervised * 100) + 0.25 * (Unsupervised * 100) + 0.25 * UEBA + 0.15 * AssetWeight
        """
        # Asset Criticality Weight (0 - 100)
        if asset_pci_scope in ["CDE-Tier-1", "PCI-Scope-1"]:
            asset_weight = 90.0
        elif asset_pci_scope == "DMZ":
            asset_weight = 60.0
        else:
            asset_weight = 20.0

        if user_privileged:
            asset_weight = min(100.0, asset_weight + 20.0)

        # Normalized component scores
        s_sup = min(1.0, max(0.0, supervised_prob)) * 100.0
        s_unsup = min(1.0, max(0.0, unsupervised_anomaly_score)) * 100.0
        s_ueba = min(100.0, max(0.0, ueba_risk_score))

        composite = (
            0.35 * s_sup +
            0.25 * s_unsup +
            0.25 * s_ueba +
            0.15 * asset_weight
        )
        return round(composite, 1)

    @classmethod
    def generate_plain_language_reason(
        cls,
        score: float,
        event_category: str,
        top_shap_features: Optional[List[str]] = None,
        ueba_anomalies: Optional[List[str]] = None,
        user: Optional[str] = None,
        pci_scope: Optional[str] = None
    ) -> str:
        """Generates clear, actionable plain-language rationale for SOC analysts."""
        if score >= 80:
            severity_label = "CRITICAL (Immediate Action Required)"
        elif score >= 60:
            severity_label = "HIGH (Escalate to Tier 2)"
        elif score >= 35:
            severity_label = "MEDIUM (Investigate Triage)"
        else:
            severity_label = "LOW (Suppressed / Informational)"

        reasons = []
        if ueba_anomalies:
            reasons.append(f"Behavioral anomalies: {'; '.join(ueba_anomalies)}")

        if top_shap_features:
            reasons.append(f"Model risk drivers: {'; '.join(top_shap_features[:2])}")

        if pci_scope in ["CDE-Tier-1", "PCI-Scope-1"]:
            reasons.append(f"Target is within Cardholder Data Environment ({pci_scope})")

        identity_str = f" for user '{user}'" if user else ""
        details = ". ".join(reasons) if reasons else "Composite statistical anomaly."

        return f"[{severity_label}] Alert Score: {score}/100{identity_str}. {details}"

    @staticmethod
    def evaluate_sigma_rules(event: Dict[str, Any]) -> List[str]:
        """Tests event against traditional static Sigma rules."""
        triggered = []
        for r in SIGMA_RULES:
            try:
                if r["condition"](event):
                    triggered.append(r["id"])
            except Exception:
                pass
        return triggered
