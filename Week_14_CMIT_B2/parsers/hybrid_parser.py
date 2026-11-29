"""
Hybrid Security Log Parser
Combines Drain3 template mining with regex entity extraction for complete parsing coverage.
"""

from typing import Dict, Any, Optional
from parsers.drain_parser import DrainLogParser
from parsers.regex_parser import RegexSecurityParser


class HybridLogParser:
    """Combines Drain3 template clustering and regex parsing into a unified pipeline."""

    def __init__(self, config_path: Optional[str] = None):
        self.drain = DrainLogParser(config_path=config_path)
        self.regex = RegexSecurityParser()

    def parse(self, raw_log: str, stream_hint: Optional[str] = None) -> Dict[str, Any]:
        """Parses a log line using regex extraction and Drain3 template mining."""
        # 1. Drain3 Template Mining
        drain_result = self.drain.parse(raw_log)

        # 2. Regex Extraction
        extracted_fields: Dict[str, Any] = {}
        if stream_hint == "logs" or "HTTP/" in raw_log:
            parsed = self.regex.parse_http_access_log(raw_log)
            if parsed:
                extracted_fields = parsed
        elif stream_hint == "logins" or "AUTH_EVENT" in raw_log:
            parsed = self.regex.parse_auth_log(raw_log)
            if parsed:
                extracted_fields = parsed
        elif stream_hint == "emails" or "EMAIL_GATEWAY" in raw_log:
            parsed = self.regex.parse_email_log(raw_log)
            if parsed:
                extracted_fields = parsed

        if not extracted_fields:
            extracted_fields = self.regex.parse_generic(raw_log)

        return {
            "template_id": drain_result["cluster_id"],
            "template_str": drain_result["template"],
            "cluster_size": drain_result["cluster_size"],
            "extracted": extracted_fields,
            "raw_log": self.regex.mask_credit_card(raw_log),
        }
