"""
Alert Correlation Graph Engine
Constructs a graph of security alerts linked by shared entities (user, host, IP)
and temporal proximity. Collapses hundreds of noisy alerts into unified, prioritized Incidents
ordered by MITRE Cyber Kill Chain progression.
"""

import time
import networkx as nx
from typing import Dict, Any, List, Set, Tuple, Optional


KILL_CHAIN_ORDER = {
    "Reconnaissance": 1,
    "Initial Access": 2,
    "Execution": 3,
    "Persistence": 4,
    "Privilege Escalation": 5,
    "Defense Evasion": 6,
    "Credential Access": 7,
    "Lateral Movement": 8,
    "Collection": 9,
    "Command and Control": 10,
    "Exfiltration": 11,
    "Impact": 12,
    "Unknown": 99
}


class AlertCorrelationEngine:
    """Graph-based correlation engine turning raw security alerts into prioritized incidents."""

    def __init__(self, time_window_seconds: float = 3600.0):
        self.time_window = time_window_seconds
        self.graph = nx.Graph()
        self.alerts_store: Dict[str, Dict[str, Any]] = {}

    def add_alert(self, alert: Dict[str, Any]):
        """Adds an alert node and computes entity/temporal edges to existing alerts."""
        aid = alert["alert_id"]
        ts = alert.get("timestamp", time.time())
        self.alerts_store[aid] = alert
        self.graph.add_node(aid, **alert)

        # Connect to existing alerts sharing entities within time window
        for other_id, other_alert in self.alerts_store.items():
            if other_id == aid:
                continue
            other_ts = other_alert.get("timestamp", time.time())
            dt = abs(ts - other_ts)
            if dt > self.time_window:
                continue

            shared_reasons = []
            # 1. Shared User
            u1, u2 = alert.get("user"), other_alert.get("user")
            if u1 and u2 and u1.lower() == u2.lower() and u1.lower() not in ["anonymous", "unknown", "none"]:
                shared_reasons.append(f"shared_user:{u1}")

            # 2. Shared Source IP
            s1, s2 = alert.get("source_ip"), other_alert.get("source_ip")
            if s1 and s2 and s1 == s2 and not (s1.startswith("127.") or s1 == "0.0.0.0"):
                shared_reasons.append(f"shared_source_ip:{s1}")

            # 3. Shared Destination IP / Host / Asset
            h1, h2 = alert.get("host") or alert.get("destination_ip"), other_alert.get("host") or other_alert.get("destination_ip")
            if h1 and h2 and h1 == h2:
                shared_reasons.append(f"shared_host:{h1}")

            if shared_reasons:
                self.graph.add_edge(aid, other_id, reasons=shared_reasons, time_delta=round(dt, 1))

    def add_alerts_batch(self, alerts: List[Dict[str, Any]]):
        for a in alerts:
            self.add_alert(a)

    def correlate_incidents(self) -> List[Dict[str, Any]]:
        """Finds connected components in the alert graph, orders them by kill chain, and scores priority."""
        incidents = []
        components = list(nx.connected_components(self.graph))

        for idx, comp in enumerate(components, 1):
            alert_ids = list(comp)
            alerts_in_incident = [self.alerts_store[aid] for aid in alert_ids]

            # 1. Order alerts chronologically and by kill chain phase
            sorted_alerts = sorted(
                alerts_in_incident,
                key=lambda a: (
                    KILL_CHAIN_ORDER.get(a.get("kill_chain_phase", "Unknown"), 99),
                    a.get("timestamp", 0)
                )
            )

            # 2. Extract Pivot Entities
            users = sorted(list(set(a.get("user") for a in alerts_in_incident if a.get("user"))))
            hosts = sorted(list(set(a.get("host") for a in alerts_in_incident if a.get("host"))))
            ips = sorted(list(set(a.get("source_ip") for a in alerts_in_incident if a.get("source_ip"))))
            techniques = sorted(list(set(a.get("mitre_technique") for a in alerts_in_incident if a.get("mitre_technique"))))
            stages_seen = sorted(list(set(a.get("kill_chain_phase") for a in alerts_in_incident if a.get("kill_chain_phase"))),
                                key=lambda s: KILL_CHAIN_ORDER.get(s, 99))

            # 3. Calculate Incident Priority Score (0 - 100)
            max_alert_score = max((a.get("severity_score", 40.0) for a in alerts_in_incident), default=40.0)
            num_kill_chain_stages = len(stages_seen)
            has_pci_asset = any(a.get("is_pci_asset", False) for a in alerts_in_incident)
            has_privileged_user = any(a.get("is_privileged_user", False) for a in alerts_in_incident)

            asset_bonus = 15.0 if has_pci_asset else 0.0
            priv_bonus = 10.0 if has_privileged_user else 0.0
            progression_bonus = min(30.0, num_kill_chain_stages * 7.5) # Reaching multi-stage attacks elevates score

            priority_score = min(100.0, round(
                0.40 * max_alert_score +
                0.25 * progression_bonus +
                0.20 * (asset_bonus + priv_bonus) +
                0.15 * min(100.0, len(alerts_in_incident) * 10.0),
                1
            ))

            if priority_score >= 80:
                p_level = "CRITICAL (P1)"
            elif priority_score >= 60:
                p_level = "HIGH (P2)"
            elif priority_score >= 40:
                p_level = "MEDIUM (P3)"
            else:
                p_level = "LOW (P4)"

            # Title summary
            primary_user = users[0] if users else "System"
            primary_stage = stages_seen[-1] if stages_seen else "Detection"
            title = f"Multi-Stage Incident ({primary_stage}): {primary_user} on {len(hosts)} host(s) across {len(alerts_in_incident)} alert(s)"

            incident = {
                "incident_id": f"INC-{idx:03d}",
                "title": title,
                "priority_level": p_level,
                "priority_score": priority_score,
                "alert_count": len(alerts_in_incident),
                "kill_chain_stages": stages_seen,
                "mitre_techniques": techniques,
                "users": users,
                "hosts": hosts,
                "source_ips": ips,
                "start_time": min(a.get("timestamp", 0) for a in alerts_in_incident),
                "end_time": max(a.get("timestamp", 0) for a in alerts_in_incident),
                "ordered_alerts": sorted_alerts
            }
            incidents.append(incident)

        # Sort incidents by priority score descending
        return sorted(incidents, key=lambda inc: inc["priority_score"], reverse=True)
