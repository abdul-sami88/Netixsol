"""
PayRah Simulated SOAR Response Playbooks
Supports 4 containment playbooks:
1. block_ip
2. disable_account
3. isolate_host
4. quarantine_email

Security Controls:
- Mandatory Human-in-the-Loop (HITL) analyst approval before execution
- Least-privilege role verification ('responder_hitl')
- Full immutable audit logging
- Reversible state with one-click rollback
"""

import os
import json
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

from copilot.agent_security import AgentSecurityGuard

DEFAULT_STATE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "playbook_state.json")


class ResponsePlaybookManager:
    """Manages proposal, analyst approval, execution, and rollback of containment playbooks."""

    SUPPORTED_PLAYBOOKS = {"block_ip", "disable_account", "isolate_host", "quarantine_email"}

    def __init__(self, state_path: Optional[str] = None, guard: Optional[AgentSecurityGuard] = None):
        self.state_path = state_path or DEFAULT_STATE_PATH
        self.guard = guard or AgentSecurityGuard()
        self.role = "responder_hitl"
        self.actions: Dict[str, Dict[str, Any]] = {}
        self.infrastructure_state: Dict[str, List[str]] = {
            "blocked_ips": [],
            "disabled_accounts": [],
            "isolated_hosts": [],
            "quarantined_emails": [],
        }
        os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
        self._save_state()

    def _save_state(self):
        with open(self.state_path, "w", encoding="utf-8") as f:
            json.dump({
                "infrastructure_state": self.infrastructure_state,
                "actions": self.actions
            }, f, indent=2)

    def propose_action(
        self,
        playbook: str,
        target: str,
        reason: str,
        incident_id: str = "INC-001",
        proposed_by: str = "soc_copilot"
    ) -> Dict[str, Any]:
        """Proposes a containment action in PENDING_APPROVAL state."""
        if playbook not in self.SUPPORTED_PLAYBOOKS:
            raise ValueError(f"Unsupported playbook '{playbook}'. Supported: {self.SUPPORTED_PLAYBOOKS}")

        self.guard.check_permission(self.role, "propose_playbook", proposed_by)
        action_id = f"PB-{uuid.uuid4().hex[:8].upper()}"
        record = {
            "action_id": action_id,
            "playbook": playbook,
            "target": target,
            "reason": reason,
            "incident_id": incident_id,
            "status": "PENDING_APPROVAL",
            "proposed_by": proposed_by,
            "proposed_at": datetime.now(timezone.utc).isoformat(),
            "approved_by": None,
            "approved_at": None,
            "executed_at": None,
            "rolled_back_by": None,
            "rolled_back_at": None,
            "rollback_reason": None,
        }
        self.actions[action_id] = record
        self._save_state()
        self.guard.log_audit(proposed_by, self.role, f"playbook_propose:{playbook}", "PENDING_APPROVAL", {
            "action_id": action_id, "target": target, "incident_id": incident_id
        })
        return record

    def approve_action(self, action_id: str, analyst_id: str) -> Dict[str, Any]:
        """Grants mandatory Human-in-the-Loop analyst approval."""
        if action_id not in self.actions:
            raise KeyError(f"Action '{action_id}' not found")
        if not analyst_id or analyst_id == "soc_copilot":
            raise PermissionError("Self-approval by Copilot is forbidden; human analyst ID required.")

        self.guard.check_permission(self.role, "approve_playbook", analyst_id)
        rec = self.actions[action_id]
        if rec["status"] != "PENDING_APPROVAL":
            raise ValueError(f"Cannot approve action in state '{rec['status']}'")

        rec["status"] = "APPROVED"
        rec["approved_by"] = analyst_id
        rec["approved_at"] = datetime.now(timezone.utc).isoformat()
        self._save_state()
        self.guard.log_audit(analyst_id, self.role, f"playbook_approve:{rec['playbook']}", "APPROVED", {
            "action_id": action_id, "target": rec["target"]
        })
        return rec

    def execute_action(self, action_id: str) -> Dict[str, Any]:
        """Executes an approved containment playbook against simulated infrastructure."""
        if action_id not in self.actions:
            raise KeyError(f"Action '{action_id}' not found")

        rec = self.actions[action_id]
        if rec["status"] != "APPROVED" or not rec["approved_by"]:
            self.guard.log_audit("soc_copilot", self.role, f"playbook_execute:{rec['playbook']}", "BLOCKED_NO_APPROVAL", {
                "action_id": action_id
            })
            raise PermissionError(f"Playbook '{action_id}' requires human analyst approval before execution.")

        self.guard.check_permission(self.role, "execute_playbook", rec["approved_by"])
        pb = rec["playbook"]
        target = rec["target"]

        if pb == "block_ip" and target not in self.infrastructure_state["blocked_ips"]:
            self.infrastructure_state["blocked_ips"].append(target)
        elif pb == "disable_account" and target not in self.infrastructure_state["disabled_accounts"]:
            self.infrastructure_state["disabled_accounts"].append(target)
        elif pb == "isolate_host" and target not in self.infrastructure_state["isolated_hosts"]:
            self.infrastructure_state["isolated_hosts"].append(target)
        elif pb == "quarantine_email" and target not in self.infrastructure_state["quarantined_emails"]:
            self.infrastructure_state["quarantined_emails"].append(target)

        rec["status"] = "EXECUTED"
        rec["executed_at"] = datetime.now(timezone.utc).isoformat()
        self._save_state()
        self.guard.log_audit(rec["approved_by"], self.role, f"playbook_execute:{pb}", "EXECUTED", {
            "action_id": action_id, "target": target
        })
        return rec

    def rollback_action(self, action_id: str, analyst_id: str, reason: str = "False positive / remediation complete") -> Dict[str, Any]:
        """Reverses an executed containment playbook and restores previous infrastructure state."""
        if action_id not in self.actions:
            raise KeyError(f"Action '{action_id}' not found")

        rec = self.actions[action_id]
        if rec["status"] != "EXECUTED":
            raise ValueError(f"Only EXECUTED actions can be rolled back (current state: '{rec['status']}')")

        self.guard.check_permission(self.role, "rollback_playbook", analyst_id)
        pb = rec["playbook"]
        target = rec["target"]

        if pb == "block_ip" and target in self.infrastructure_state["blocked_ips"]:
            self.infrastructure_state["blocked_ips"].remove(target)
        elif pb == "disable_account" and target in self.infrastructure_state["disabled_accounts"]:
            self.infrastructure_state["disabled_accounts"].remove(target)
        elif pb == "isolate_host" and target in self.infrastructure_state["isolated_hosts"]:
            self.infrastructure_state["isolated_hosts"].remove(target)
        elif pb == "quarantine_email" and target in self.infrastructure_state["quarantined_emails"]:
            self.infrastructure_state["quarantined_emails"].remove(target)

        rec["status"] = "ROLLED_BACK"
        rec["rolled_back_by"] = analyst_id
        rec["rolled_back_at"] = datetime.now(timezone.utc).isoformat()
        rec["rollback_reason"] = reason
        self._save_state()
        self.guard.log_audit(analyst_id, self.role, f"playbook_rollback:{pb}", "ROLLED_BACK", {
            "action_id": action_id, "target": target, "reason": reason
        })
        return rec
