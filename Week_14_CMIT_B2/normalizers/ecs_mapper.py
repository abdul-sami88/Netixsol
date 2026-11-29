"""
Elastic Common Schema (ECS) & OCSF Normalization Mapper
Standardizes PayRah heterogeneous security streams into compliant unified schemas.
"""

from typing import Dict, Any, Optional
from enrichment.enricher import ContextEnricher


MITRE_MAPPINGS = {
    "credential_stuffing": {"id": "T1110.004", "tactic": "Credential Access", "name": "Credential Stuffing"},
    "brute_force_single_ip": {"id": "T1110.001", "tactic": "Credential Access", "name": "Password Guessing"},
    "impossible_travel": {"id": "T1078", "tactic": "Initial Access", "name": "Valid Accounts: Anomalous Geo"},
    "bola_idor": {"id": "T1078.004", "tactic": "Privilege Escalation", "name": "Broken Object Level Auth"},
    "card_testing": {"id": "T1110", "tactic": "Credential Access", "name": "Automated Card Testing"},
    "port_scan": {"id": "T1046", "tactic": "Discovery", "name": "Network Service Discovery"},
    "exfiltration": {"id": "T1041", "tactic": "Exfiltration", "name": "Exfiltration Over C2 Channel"},
    "c2_beacon": {"id": "T1071.001", "tactic": "Command and Control", "name": "Web Protocols C2"},
    "bec_wire_fraud": {"id": "T1566.002", "tactic": "Initial Access", "name": "Spearphishing Link / BEC"},
    "spear_phishing_credential_harvest": {"id": "T1566.002", "tactic": "Initial Access", "name": "Spearphishing Link"},
}


class ECSNormalizer:
    """Normalizes raw and parsed logs to Elastic Common Schema (ECS) format."""

    @staticmethod
    def normalize(event: Dict[str, Any], parsed_info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        stream = event.get("stream", "unknown")
        timestamp = event.get("timestamp")
        is_attack = event.get("is_simulated_attack", False)
        attack_type = event.get("attack_type", "none")

        mitre = MITRE_MAPPINGS.get(attack_type, {"id": "none", "tactic": "none", "name": "none"})

        ecs_record: Dict[str, Any] = {
            "@timestamp": timestamp,
            "ecs.version": "8.11.0",
            "event.dataset": f"payrah.{stream}",
            "event.kind": "alert" if is_attack else "event",
            "is_attack": is_attack,
            "attack_type": attack_type,
            "mitre.technique_id": mitre["id"],
            "mitre.tactic": mitre["tactic"],
            "mitre.technique_name": mitre["name"],
        }

        # Embed Drain3 template if present
        if parsed_info:
            ecs_record["drain3.cluster_id"] = parsed_info.get("template_id")
            ecs_record["drain3.template"] = parsed_info.get("template_str")

        # Stream-specific mappings
        if stream == "flows":
            src_ip = event.get("source_ip")
            dst_ip = event.get("destination_ip")
            src_geo = ContextEnricher.enrich_ip(src_ip)
            dst_asset = ContextEnricher.enrich_asset(dst_ip)

            ecs_record.update({
                "event.category": "network",
                "event.type": "connection",
                "event.action": "network_flow",
                "event.outcome": "success" if event.get("action") == "ACCEPT" else "failure",
                "source.ip": src_ip,
                "source.port": event.get("source_port"),
                "source.geo.country_iso_code": src_geo["country"],
                "source.geo.city_name": src_geo["city"],
                "source.geo.location.lat": src_geo.get("lat"),
                "source.geo.location.lon": src_geo.get("lon"),
                "source.as.organization.name": src_geo["asn"],
                "destination.ip": dst_ip,
                "destination.port": event.get("destination_port"),
                "destination.asset.hostname": dst_asset["hostname"],
                "destination.asset.pci_scope": dst_asset["pci_scope"],
                "network.transport": event.get("protocol", "TCP").lower(),
                "network.bytes": event.get("bytes", 0),
                "network.packets": event.get("packets", 0),
                "user.name": None,
                "http.response.status_code": None,
            })

        elif stream == "logs":
            client_ip = event.get("client_ip")
            src_geo = ContextEnricher.enrich_ip(client_ip)

            ecs_record.update({
                "event.category": "web",
                "event.type": "access",
                "event.action": "http_request",
                "event.outcome": "success" if event.get("status_code", 200) < 400 else "failure",
                "source.ip": client_ip,
                "source.geo.country_iso_code": src_geo["country"],
                "source.geo.city_name": src_geo["city"],
                "source.geo.location.lat": src_geo.get("lat"),
                "source.geo.location.lon": src_geo.get("lon"),
                "source.as.organization.name": src_geo["asn"],
                "destination.ip": "10.100.1.10", # API Gateway Edge
                "destination.port": 443,
                "http.request.method": event.get("http_method"),
                "http.response.status_code": event.get("status_code"),
                "http.response.latency_ms": event.get("response_time_ms"),
                "url.path": event.get("endpoint"),
                "user_agent.original": event.get("user_agent"),
                "transaction.id": event.get("tx_id"),
                "user.name": None,
                "network.bytes": 0,
            })

        elif stream == "logins":
            src_ip = event.get("source_ip")
            username = event.get("username")
            src_geo = ContextEnricher.enrich_ip(src_ip)
            user_meta = ContextEnricher.enrich_user(username)

            ecs_record.update({
                "event.category": "authentication",
                "event.type": "start",
                "event.action": "user_login",
                "event.outcome": "success" if event.get("status") == "SUCCESS" else "failure",
                "source.ip": src_ip,
                "source.geo.country_iso_code": event.get("country_code") or src_geo["country"],
                "source.geo.city_name": src_geo["city"],
                "source.geo.location.lat": src_geo.get("lat"),
                "source.geo.location.lon": src_geo.get("lon"),
                "source.as.organization.name": src_geo["asn"],
                "user.name": username,
                "user.full_name": user_meta["full_name"],
                "user.roles": user_meta["role"],
                "user.department": user_meta["dept"],
                "user.is_privileged": user_meta["privileged"],
                "auth.factor": event.get("auth_factor"),
                "auth.reason": event.get("reason"),
                "http.response.status_code": None,
                "network.bytes": 0,
            })

        elif stream == "emails":
            recipient = event.get("recipient", "")
            username = recipient.split("@")[0] if "@" in recipient else recipient
            user_meta = ContextEnricher.enrich_user(username)

            ecs_record.update({
                "event.category": "email",
                "event.type": "info",
                "event.action": "email_receive",
                "event.outcome": "success" if event.get("verdict") == "CLEAN" else "failure",
                "email.from.address": event.get("sender"),
                "email.to.address": event.get("recipient"),
                "email.subject": event.get("subject"),
                "email.spf": event.get("spf_pass"),
                "email.dkim": event.get("dkim_pass"),
                "email.dmarc": event.get("dmarc_action"),
                "email.verdict": event.get("verdict"),
                "user.name": username,
                "user.department": user_meta["dept"],
                "user.is_privileged": user_meta["privileged"],
                "source.ip": None,
                "source.geo.country_iso_code": "UNKNOWN",
                "http.response.status_code": None,
                "network.bytes": 0,
            })

        return ecs_record
