"""
High-Speed Regex Entity Parser & Masker
Extracts key structured security entities from raw unstructured logs and masks PII/PANs.
"""

import re
from typing import Dict, Any, Optional

# Pre-compiled high-performance regular expressions
RE_IPV4 = re.compile(r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b")
RE_HTTP_LOG = re.compile(
    r'^(?P<client_ip>\S+) - - \[(?P<timestamp>[^\]]+)\] "(?P<method>[A-Z]+) (?P<endpoint>\S+) HTTP/[0-9\.]+" (?P<status>[0-9]{3}) (?P<bytes>[0-9]+) "(?P<user_agent>[^"]*)"(?: tx_id=(?P<tx_id>\S+))?(?: response_time_ms=(?P<latency_ms>[0-9]+))?'
)
RE_AUTH_LOG = re.compile(
    r'^AUTH_EVENT timestamp=(?P<timestamp>\S+) user=(?P<user>\S+) src_ip=(?P<src_ip>\S+) country=(?P<country>\S+) factor=(?P<factor>\S+) status=(?P<status>\S+) reason=(?P<reason>\S+)'
)
RE_EMAIL_LOG = re.compile(
    r'^EMAIL_GATEWAY msg_id=(?P<msg_id>\S+) sender=(?P<sender>\S+) recipient=(?P<recipient>\S+) subject="(?P<subject>[^"]*)" spf=(?P<spf>\S+) dkim=(?P<dkim>\S+) dmarc=(?P<dmarc>\S+) verdict=(?P<verdict>\S+)'
)
RE_CREDIT_CARD = re.compile(r"\b(?:\d{4}[ -]?){3}(\d{4})\b")


class RegexSecurityParser:
    """Fast-path regex parser for common security event formats."""

    @staticmethod
    def mask_credit_card(text: str) -> str:
        """Masks credit card Primary Account Numbers (PAN) to meet PCI-DSS compliance."""
        return RE_CREDIT_CARD.sub(r"XXXX-XXXX-XXXX-\1", text)

    @classmethod
    def parse_http_access_log(cls, raw: str) -> Optional[Dict[str, Any]]:
        m = RE_HTTP_LOG.match(raw.strip())
        if not m:
            return None
        d = m.groupdict()
        return {
            "client_ip": d["client_ip"],
            "timestamp": d["timestamp"],
            "http_method": d["method"],
            "endpoint": d["endpoint"],
            "status_code": int(d["status"]),
            "bytes_sent": int(d["bytes"]),
            "user_agent": d["user_agent"],
            "tx_id": d.get("tx_id"),
            "latency_ms": int(d["latency_ms"]) if d.get("latency_ms") else None,
        }

    @classmethod
    def parse_auth_log(cls, raw: str) -> Optional[Dict[str, Any]]:
        m = RE_AUTH_LOG.match(raw.strip())
        if not m:
            return None
        d = m.groupdict()
        return {
            "timestamp": d["timestamp"],
            "username": d["user"],
            "source_ip": d["src_ip"],
            "country_code": d["country"],
            "auth_factor": d["factor"],
            "status": d["status"],
            "reason": d["reason"],
        }

    @classmethod
    def parse_email_log(cls, raw: str) -> Optional[Dict[str, Any]]:
        m = RE_EMAIL_LOG.match(raw.strip())
        if not m:
            return None
        d = m.groupdict()
        return {
            "msg_id": d["msg_id"],
            "sender": d["sender"],
            "recipient": d["recipient"],
            "subject": d["subject"],
            "spf_pass": d["spf"].lower() == "true",
            "dkim_pass": d["dkim"].lower() == "true",
            "dmarc_action": d["dmarc"],
            "verdict": d["verdict"],
        }

    @classmethod
    def parse_generic(cls, raw: str) -> Dict[str, Any]:
        """Generic fallback extractor for IPs and masked tokens."""
        masked = cls.mask_credit_card(raw)
        ips = RE_IPV4.findall(raw)
        return {
            "masked_log": masked,
            "extracted_ips": ips,
            "source_ip": ips[0] if ips else None,
            "destination_ip": ips[1] if len(ips) > 1 else None,
        }
