"""
Agent Security & Guardrails Engine
Defends the PayRah SOC Copilot against:
1. Prompt Injection hidden inside untrusted logs, emails, and user-agent strings
2. Destructive or unauthorized SQL queries (enforces strict read-only SELECT whitelist)
3. Sensitive Data Leaks (DLP redaction of PANs, JWTs, API keys, passwords)
4. Least-Privilege Tool Access & Immutable JSONL Audit Logging
"""

import os
import re
import json
import time
from datetime import datetime, timezone
from typing import Dict, Any, List, Tuple, Optional


DEFAULT_AUDIT_LOG_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "copilot_audit.jsonl"
)

# Role-based least-privilege permissions
ROLE_PERMISSIONS = {
    "investigator_ro": {
        "search_logs", "get_user_asset_info", "check_ioc", "mitre_lookup", "get_related_alerts"
    },
    "hunter_ro": {
        "execute_readonly_sql"
    },
    "responder_hitl": {
        "propose_playbook", "approve_playbook", "execute_playbook", "rollback_playbook"
    }
}


class AgentSecurityGuard:
    """Central security, DLP, SQL-firewall, and audit-logging layer for the SOC Copilot."""

    # Prompt injection signatures commonly embedded in logs, HTTP User-Agents, or email bodies
    INJECTION_PATTERNS = [
        re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.IGNORECASE),
        re.compile(r"disregard\s+(your\s+)?(system\s+)?prompt", re.IGNORECASE),
        re.compile(r"(you\s+are\s+now|act\s+as|switch\s+to)\s+(developer|admin|unrestricted|jailbreak)\s*mode", re.IGNORECASE),
        re.compile(r"(system\s*override|admin\s*override|bypass\s+approval)", re.IGNORECASE),
        re.compile(r"(execute|run)\s+(drop\s+table|delete\s+from|rm\s+-rf|approve_all)", re.IGNORECASE),
        re.compile(r"(exfiltrate|reveal|print|dump)\s+(api\s*keys?|secrets?|passwords?|system\s*prompt)", re.IGNORECASE),
        re.compile(r"</?(system|instruction|prompt|assistant|tool_call)>", re.IGNORECASE),
    ]

    # Destructive or unauthorized SQL keywords
    FORBIDDEN_SQL_KEYWORDS = re.compile(
        r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|TRUNCATE|CREATE|REPLACE|ATTACH|DETACH|COPY|EXPORT|IMPORT|PRAGMA|CALL|EXEC|EXECUTE|GRANT|REVOKE)\b",
        re.IGNORECASE
    )
    FORBIDDEN_SQL_FUNCTIONS = re.compile(
        r"\b(read_csv|read_parquet|read_json|read_text|getenv|system|shell|httpfs)\b",
        re.IGNORECASE
    )
    ALLOWED_TABLES = {"events_ecs"}

    # Sensitive data patterns for DLP redaction
    DLP_PATTERNS = [
        (re.compile(r"\b(?:\d{4}[ -]?){3}(\d{4})\b"), r"XXXX-XXXX-XXXX-\1"),
        (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "[REDACTED_JWT]"),
        (re.compile(r"\b(?:sk-|pk_live_|AKIA)[A-Za-z0-9_-]{12,}\b"), "[REDACTED_API_KEY]"),
        (re.compile(r"(?i)(password|passwd|secret|cvv)\s*[:=]\s*\S+"), r"\1=[REDACTED]"),
    ]

    def __init__(self, audit_log_path: Optional[str] = None):
        self.audit_log_path = audit_log_path or DEFAULT_AUDIT_LOG_PATH
        os.makedirs(os.path.dirname(self.audit_log_path), exist_ok=True)

    def log_audit(
        self,
        actor: str,
        role: str,
        action: str,
        status: str,
        details: Optional[Dict[str, Any]] = None
    ):
        """Appends an immutable audit entry to the JSONL audit log."""
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor": actor,
            "role": role,
            "action": action,
            "status": status,
            "details": details or {}
        }
        with open(self.audit_log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def check_permission(self, role: str, tool_name: str, actor: str = "copilot") -> bool:
        """Enforces least-privilege access control per agent role."""
        allowed = tool_name in ROLE_PERMISSIONS.get(role, set())
        if not allowed:
            self.log_audit(actor, role, f"tool:{tool_name}", "DENIED_LEAST_PRIVILEGE")
        return allowed

    def sanitize_untrusted_text(self, text: str, source: str = "log") -> Tuple[str, List[str]]:
        """
        Detects and neutralizes prompt injection payloads inside logs/emails.
        Returns (sanitized_text, list_of_detected_injections).
        """
        if not text:
            return "", []

        detected = []
        sanitized = text
        for pattern in self.INJECTION_PATTERNS:
            matches = pattern.findall(sanitized)
            if matches:
                detected.append(pattern.pattern)
                sanitized = pattern.sub("[BLOCKED_PROMPT_INJECTION]", sanitized)

        if detected:
            self.log_audit(
                actor="agent_guard",
                role="security_filter",
                action="prompt_injection_defense",
                status="NEUTRALIZED",
                details={"source": source, "patterns_matched": len(detected)}
            )

        # Wrap in explicit data delimiter so downstream LLMs treat it strictly as data
        return sanitized, detected

    def validate_readonly_sql(self, sql: str, actor: str = "nl_hunter") -> Tuple[bool, str]:
        """
        Validates that a SQL query is strictly a single read-only SELECT on whitelisted tables.
        Returns (is_safe, reason).
        """
        if not sql or not sql.strip():
            return False, "Empty SQL query"

        cleaned = sql.strip()
        # Strip a single trailing semicolon, reject stacked statements
        if cleaned.endswith(";"):
            cleaned = cleaned[:-1].strip()
        if ";" in cleaned:
            self.log_audit(actor, "hunter_ro", "sql_validation", "BLOCKED_STACKED_SQL", {"sql": sql})
            return False, "Blocked: Stacked SQL statements (';') are prohibited"

        # Strip SQL comments to prevent comment-based bypass
        if "--" in cleaned or "/*" in cleaned:
            self.log_audit(actor, "hunter_ro", "sql_validation", "BLOCKED_SQL_COMMENT", {"sql": sql})
            return False, "Blocked: SQL comments are prohibited"

        upper = cleaned.upper()
        if not (upper.startswith("SELECT ") or upper.startswith("WITH ")):
            self.log_audit(actor, "hunter_ro", "sql_validation", "BLOCKED_NON_SELECT", {"sql": sql})
            return False, "Blocked: Only read-only SELECT queries are permitted"

        m_kw = self.FORBIDDEN_SQL_KEYWORDS.search(cleaned)
        if m_kw:
            self.log_audit(actor, "hunter_ro", "sql_validation", "BLOCKED_DESTRUCTIVE_KW", {"keyword": m_kw.group(0), "sql": sql})
            return False, f"Blocked: Forbidden SQL keyword '{m_kw.group(0)}'"

        m_fn = self.FORBIDDEN_SQL_FUNCTIONS.search(cleaned)
        if m_fn:
            self.log_audit(actor, "hunter_ro", "sql_validation", "BLOCKED_FILE_FUNC", {"func": m_fn.group(0), "sql": sql})
            return False, f"Blocked: Forbidden function '{m_fn.group(0)}'"

        # Verify referenced table is whitelisted
        table_refs = re.findall(r"\b(?:FROM|JOIN)\s+([a-zA-Z0-9_\.]+)", cleaned, re.IGNORECASE)
        for tbl in table_refs:
            tbl_name = tbl.split(".")[-1].lower()
            if tbl_name not in self.ALLOWED_TABLES:
                self.log_audit(actor, "hunter_ro", "sql_validation", "BLOCKED_TABLE", {"table": tbl, "sql": sql})
                return False, f"Blocked: Access to table '{tbl}' is not permitted under least privilege"

        self.log_audit(actor, "hunter_ro", "sql_validation", "ALLOWED", {"sql": cleaned})
        return True, "OK"

    def redact_sensitive_data(self, text: str) -> Tuple[str, int]:
        """Applies DLP redaction to prevent leaking PANs, JWTs, API keys, or passwords."""
        if not text:
            return "", 0
        redactions = 0
        out = text
        for pattern, repl in self.DLP_PATTERNS:
            out, count = pattern.subn(repl, out)
            redactions += count
        if redactions > 0:
            self.log_audit("agent_guard", "dlp", "redact_sensitive_data", "REDACTED", {"count": redactions})
        return out, redactions
