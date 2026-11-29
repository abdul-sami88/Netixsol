"""
PayRah Incident Report Exporter (PDF & Word .docx)
Generates three structured views for every investigated incident:
1. Technical Forensics Report (Timeline, MITRE ATT&CK, IOCs, Evidence Links, Playbooks)
2. Executive Summary (Business Impact, PCI-DSS Exposure, Containment Status)
3. Regulatory-Style Notification Draft (72-Hour GDPR / PCI-DSS / Financial Regulator Format)

Exports to PDF (ReportLab) and Word .docx (python-docx), with DLP redaction enforced.
"""

import os
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

from docx import Document
from docx.shared import Pt, Inches, RGBColor
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors

from copilot.agent_security import AgentSecurityGuard

REPORTS_DIR = os.path.join(os.path.dirname(__file__), "..", "docs", "reports")


class IncidentReportExporter:
    """Builds and exports Technical, Executive, and Regulatory incident reports to PDF and Word."""

    def __init__(self, output_dir: Optional[str] = None, guard: Optional[AgentSecurityGuard] = None):
        self.output_dir = output_dir or REPORTS_DIR
        self.guard = guard or AgentSecurityGuard()
        os.makedirs(self.output_dir, exist_ok=True)

    def build_sections(
        self,
        investigation: Dict[str, Any],
        playbook_actions: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """Constructs Technical, Executive, and Regulatory report sections with DLP redaction."""
        inc = investigation["incident"]
        inc_id = inc.get("incident_id", "INC-001")
        priority = inc.get("priority_level", "HIGH")
        score = inc.get("priority_score", 80.0)
        users = ", ".join(inc.get("users", [])) or "N/A"
        hosts = ", ".join(inc.get("hosts", [])) or "N/A"
        stages = " -> ".join(inc.get("kill_chain_stages", []))
        now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        # Check PCI scope exposure
        assets = investigation.get("entity_context", {}).get("assets", {})
        pci_exposed = any(a.get("pci_scope") == "CDE-Tier-1" for a in assets.values())
        pci_status = "CONFIRMED CDE-Tier-1 EXPOSURE (Cardholder Data Environment)" if pci_exposed else "No CDE-Tier-1 assets directly impacted"

        # Playbook summary
        pb_list = playbook_actions or []
        pb_summary_lines = [
            f"{p['action_id']} | {p['playbook']}({p['target']}) -> {p['status']} (Approved by: {p.get('approved_by', 'N/A')})"
            for p in pb_list
        ]

        # 1. Executive Summary
        exec_summary = (
            f"PayRah's AI SOC Copilot detected and triaged {inc_id} ({priority}, Priority Score {score}/100) "
            f"involving user(s) [{users}] across host(s) [{hosts}]. "
            f"The campaign progressed through [{stages}] and was automatically correlated from {inc.get('alert_count', 0)} raw alerts. "
            f"PCI-DSS Assessment: {pci_status}. "
            f"Containment actions executed: {len([p for p in pb_list if p['status'] == 'EXECUTED'])}."
        )

        # 2. Regulatory-Style Draft (72-hour / PCI-DSS / Financial Regulator format)
        regulatory_draft = (
            f"PRELIMINARY SECURITY INCIDENT NOTIFICATION DRAFT (72-HOUR REGULATORY TEMPLATE)\n"
            f"Reporting Entity: PayRah Payment Solutions Inc.\n"
            f"Incident Reference: {inc_id} | Report Generated: {now_utc}\n"
            f"1. Nature of Incident: Multi-stage cybersecurity event spanning [{stages}].\n"
            f"2. Discovery & Triage: Automated detection via PayRah AI SOC Copilot at {now_utc}.\n"
            f"3. Potentially Affected Assets & Scope: {hosts}. {pci_status}.\n"
            f"4. Immediate Containment Measures: {'; '.join(pb_summary_lines) if pb_summary_lines else 'Pending analyst playbook execution.'}\n"
            f"5. Next Regulatory Update: Scheduled within 24 hours pending full forensic log preservation."
        )

        # Apply DLP redaction across text fields
        clean_summary, _ = self.guard.redact_sensitive_data(investigation.get("summary", ""))
        clean_exec, _ = self.guard.redact_sensitive_data(exec_summary)
        clean_reg, _ = self.guard.redact_sensitive_data(regulatory_draft)

        return {
            "incident_id": inc_id,
            "generated_at": now_utc,
            "priority": priority,
            "score": score,
            "technical_summary": clean_summary,
            "executive_summary": clean_exec,
            "regulatory_draft": clean_reg,
            "timeline": investigation.get("timeline", []),
            "mitre_mappings": investigation.get("mitre_mappings", []),
            "ioc_hits": investigation.get("ioc_hits", []),
            "recommendations": investigation.get("recommendations", []),
            "playbooks": pb_list,
        }

    def export_docx(self, sections: Dict[str, Any], filename: Optional[str] = None) -> str:
        """Exports the structured incident report to a Word (.docx) document."""
        inc_id = sections["incident_id"]
        fname = filename or f"{inc_id}_Incident_Report.docx"
        out_path = os.path.join(self.output_dir, fname)

        doc = Document()
        doc.add_heading(f"PayRah AI SOC Copilot — Incident Report ({inc_id})", level=0)
        doc.add_paragraph(
            f"Generated: {sections['generated_at']} | Severity: {sections['priority']} | Score: {sections['score']}/100"
        )

        # Section 1: Executive Summary
        doc.add_heading("1. Executive Summary", level=1)
        doc.add_paragraph(sections["executive_summary"])

        # Section 2: Technical Forensics Report
        doc.add_heading("2. Technical Investigation & Evidence-Backed Timeline", level=1)
        doc.add_paragraph(sections["technical_summary"])

        doc.add_heading("2.1 Reconstructed Attack Timeline", level=2)
        if sections["timeline"]:
            tbl = doc.add_table(rows=1, cols=5)
            tbl.style = "Table Grid"
            hdr = tbl.rows[0].cells
            hdr[0].text, hdr[1].text, hdr[2].text, hdr[3].text, hdr[4].text = (
                "Event ID", "Stage", "Action", "MITRE ID", "Entity / Host"
            )
            for item in sections["timeline"]:
                row = tbl.add_row().cells
                row[0].text = str(item.get("event_id", ""))
                row[1].text = str(item.get("stage", ""))
                row[2].text = str(item.get("action", ""))
                row[3].text = str(item.get("mitre_id", ""))
                row[4].text = f"{item.get('user') or '-'} @ {item.get('host') or '-'}"

        doc.add_heading("2.2 MITRE ATT&CK Mapping", level=2)
        for m in sections["mitre_mappings"]:
            doc.add_paragraph(
                f"• [{m['technique_id']}] {m['technique_name']} ({m['tactic']}) — Backed by {m['backing_event_id']}",
                style="List Bullet"
            )

        doc.add_heading("2.3 Response Playbooks & Containment", level=2)
        if sections["playbooks"]:
            for pb in sections["playbooks"]:
                doc.add_paragraph(
                    f"• {pb['action_id']}: {pb['playbook']}({pb['target']}) — Status: {pb['status']} (Approved by: {pb.get('approved_by')})",
                    style="List Bullet"
                )
        else:
            for rec in sections["recommendations"]:
                doc.add_paragraph(
                    f"• Recommended: {rec['playbook']}({rec['target']}) — {rec['reason']}",
                    style="List Bullet"
                )

        # Section 3: Regulatory-Style Draft
        doc.add_heading("3. Regulatory Notification Draft (72-Hour Template)", level=1)
        doc.add_paragraph(sections["regulatory_draft"])

        doc.save(out_path)
        self.guard.log_audit("report_exporter", "investigator_ro", "export_docx", "SUCCESS", {"path": out_path})
        return out_path

    def export_pdf(self, sections: Dict[str, Any], filename: Optional[str] = None) -> str:
        """Exports the structured incident report to a formatted PDF document."""
        inc_id = sections["incident_id"]
        fname = filename or f"{inc_id}_Incident_Report.pdf"
        out_path = os.path.join(self.output_dir, fname)

        doc = SimpleDocTemplate(out_path, pagesize=LETTER, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
        styles = getSampleStyleSheet()
        h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=14, spaceAfter=6, textColor=colors.HexColor("#1a365d"))
        h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11, spaceAfter=4, textColor=colors.HexColor("#2c5282"))
        body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9.5, leading=13, spaceAfter=6)

        story = []
        story.append(Paragraph(f"PayRah AI SOC Copilot — Incident Report ({inc_id})", styles["Title"]))
        story.append(Paragraph(
            f"<b>Generated:</b> {sections['generated_at']} | <b>Severity:</b> {sections['priority']} | <b>Score:</b> {sections['score']}/100",
            body
        ))
        story.append(Spacer(1, 8))

        # 1. Executive Summary
        story.append(Paragraph("1. Executive Summary", h1))
        story.append(Paragraph(sections["executive_summary"], body))
        story.append(Spacer(1, 6))

        # 2. Technical Forensics Report
        story.append(Paragraph("2. Technical Investigation & Evidence-Backed Timeline", h1))
        story.append(Paragraph(sections["technical_summary"], body))

        if sections["timeline"]:
            story.append(Paragraph("2.1 Reconstructed Attack Timeline", h2))
            table_data = [["Event ID", "Stage", "Action", "MITRE", "Host / User"]]
            for item in sections["timeline"]:
                table_data.append([
                    str(item.get("event_id", "")),
                    str(item.get("stage", ""))[:18],
                    str(item.get("action", ""))[:32],
                    str(item.get("mitre_id", "")),
                    f"{item.get('user') or '-'} / {item.get('host') or '-'}"[:24]
                ])
            t = Table(table_data, colWidths=[70, 95, 165, 60, 130])
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a365d")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]))
            story.append(t)
            story.append(Spacer(1, 8))

        story.append(Paragraph("2.2 MITRE ATT&CK Mapping", h2))
        for m in sections["mitre_mappings"]:
            story.append(Paragraph(
                f"• <b>[{m['technique_id']}]</b> {m['technique_name']} ({m['tactic']}) — <i>Backed by {m['backing_event_id']}</i>",
                body
            ))

        story.append(Paragraph("2.3 Containment & Playbooks", h2))
        for pb in sections["playbooks"]:
            story.append(Paragraph(
                f"• <b>{pb['action_id']}</b>: {pb['playbook']}({pb['target']}) — Status: <b>{pb['status']}</b> (Analyst: {pb.get('approved_by')})",
                body
            ))

        # 3. Regulatory Draft
        story.append(Spacer(1, 6))
        story.append(Paragraph("3. Regulatory Notification Draft (72-Hour Template)", h1))
        for line in sections["regulatory_draft"].split("\n"):
            story.append(Paragraph(line, body))

        doc.build(story)
        self.guard.log_audit("report_exporter", "investigator_ro", "export_pdf", "SUCCESS", {"path": out_path})
        return out_path
