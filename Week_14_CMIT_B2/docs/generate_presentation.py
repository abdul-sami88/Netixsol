"""
Generates CISO-Ready PowerPoint Presentation:
docs/PayRah_SOC_Copilot_Presentation.pptx
10 slides covering Days 1-5 of the PayRah AI SOC Copilot Capstone.
"""

import os
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor

OUT_PATH = os.path.join(os.path.dirname(__file__), "PayRah_SOC_Copilot_Presentation.pptx")


def add_slide(prs, title: str, bullets: list, subtitle: str = ""):
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    # Dark navy background
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = RGBColor(11, 17, 32)

    title_shape = slide.shapes.title
    title_shape.text = title
    for p in title_shape.text_frame.paragraphs:
        p.font.size = Pt(28)
        p.font.bold = True
        p.font.color.rgb = RGBColor(56, 189, 248)

    body = slide.placeholders[1]
    tf = body.text_frame
    tf.word_wrap = True
    tf.clear()

    if subtitle:
        p0 = tf.paragraphs[0]
        p0.text = subtitle
        p0.font.size = Pt(16)
        p0.font.italic = True
        p0.font.color.rgb = RGBColor(148, 163, 184)
        p0.space_after = Pt(10)
        first = False
    else:
        first = True

    for b in bullets:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.text = f"• {b}"
        p.font.size = Pt(16)
        p.font.color.rgb = RGBColor(241, 245, 249)
        p.space_after = Pt(8)


def build_presentation():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # Slide 1: Title
    s0 = prs.slides.add_slide(prs.slide_layouts[0])
    bg = s0.background
    fill0 = bg.fill
    fill0.solid()
    fill0.fore_color.rgb = RGBColor(11, 17, 32)
    s0.shapes.title.text = "PayRah AI SOC Copilot"
    for p in s0.shapes.title.text_frame.paragraphs:
        p.font.size = Pt(44)
        p.font.bold = True
        p.font.color.rgb = RGBColor(56, 189, 248)
    sub = s0.placeholders[1]
    sub.text = (
        "Autonomous Security Data Pipeline, ML Detection, Correlation & LangGraph Response\n"
        "CISO Capstone Handover & Executive Briefing | November 2026"
    )
    for p in sub.text_frame.paragraphs:
        p.font.size = Pt(20)
        p.font.color.rgb = RGBColor(203, 213, 225)

    # Slide 2: The Problem
    add_slide(
        prs,
        "1. The PayRah SOC Challenge",
        [
            "Scale: 50,000,000 raw log lines/day (~580 EPS avg, 5,000+ EPS peak bursts).",
            "Alert Fatigue: 2,000 alerts/day with 95% (1,900) false positives.",
            "Human Cost: ~400 analyst-hours/day required just for Tier-1 triage.",
            "Blindspots: Static Sigma rules miss zero-day anomalies, slow-and-low brute force, and multi-stage attacks.",
            "Mission: Cut low-value alerts by >70%, slash MTTD/MTTR, and automate 2:00 AM investigations."
        ],
        subtitle="Why rule-based SIEMs fail at fintech scale"
    )

    # Slide 3: End-to-End Architecture
    add_slide(
        prs,
        "2. End-to-End AI SOC Architecture",
        [
            "Layer 1 (Ingest & Parse): Multi-topic Redpanda/Kafka stream + Drain3 template mining + Regex PAN masking.",
            "Layer 2 (Normalize & Enrich): Elastic Common Schema (ECS) + GeoIP, CMDB PCI-DSS Scope, HR Directory -> DuckDB / ClickHouse.",
            "Layer 3 (ML & UEBA): LightGBM/XGBoost (SHAP), Autoencoder/iForest, DeepLog LSTM, and Haversine UEBA.",
            "Layer 4 (Correlate & Intel): NetworkX Alert Correlation Graph + MITRE ATT&CK RAG + UrduLish Phishing Guard.",
            "Layer 5 (Copilot & SOAR): LangGraph 5-tool Investigation Agent, NL Threat Hunting, HITL Playbooks & FastAPI UI."
        ]
    )

    # Slide 4: Day 1 Pipeline
    add_slide(
        prs,
        "3. Day 1: Real-Time Streaming & Normalization",
        [
            "4 Telemetry Streams: Network Flows, Payment API Logs, IAM/SSO Logins, and Email Security Gateway.",
            "Throughput Benchmark: 30,831 EPS producer / 598,551 EPS consumer (119.7x headroom over 5,000 EPS peak).",
            "Hybrid Parsing: Drain3 + Regex achieved 99.55% field extraction accuracy at 13,788 logs/sec.",
            "PCI-DSS Privacy: Automated regex masking of 16-digit credit card PANs upstream of storage.",
            "Security EDA: Identified /healthz pings (45%) and typo retries (30%) as top false-positive drivers."
        ]
    )

    # Slide 5: Day 2 ML, Anomaly & UEBA
    add_slide(
        prs,
        "4. Day 2: Supervised IDS, Zero-Day & UEBA",
        [
            "Supervised IDS (50M/day scale): LightGBM achieved 0.9933 Recall, 0.9989 PR-AUC, and 0.9803 F1 with SHAP explanations.",
            "Unsupervised Zero-Day Detection (Normal-Only Training): 100% recall on unseen PortScan, DoS, and DataExfil.",
            "Log Anomaly Detection: DeepLog LSTM caught 57 out-of-order workflow tampering transitions missed by count bags.",
            "UEBA Engine: Detected 31,288 km/h Impossible Travel (US -> RU in 15m) and 4-hour half-life exponential risk decay.",
            "Alert Reduction: Cut low-value alerts by 85.01% vs static Sigma rules (beating the 70% target)."
        ]
    )

    # Slide 6: Day 3 Phishing, Threat Intel & Correlation
    add_slide(
        prs,
        "5. Day 3: Phishing, MITRE RAG & Alert Correlation",
        [
            "Phishing Detection (English & UrduLish): 100% accuracy across TF-IDF+LR, DistilBERT, and LLM Zero-Shot.",
            "Employee Empowerment: Plain-language URL explanations + 1-click 'Report Phishing' feedback loop updating IOC blocklists.",
            "MITRE ATT&CK RAG & IOC Extractor: 100% Precision/Recall/F1 on IPs, domains, hashes, CVEs, and emails.",
            "Graph Correlation: NetworkX links shared users, IPs, and hosts within Δt <= 1h into kill-chain ordered Incidents.",
            "3 Attack Scenarios Verified: Phishing->Exfil, SSH->Rogue Admin, and Insider Threat each collapsed into EXACTLY 1 Incident."
        ]
    )

    # Slide 7: Day 4 LangGraph Copilot & Agent Security
    add_slide(
        prs,
        "6. Day 4: LangGraph Copilot, NL Hunting & Security",
        [
            "LangGraph Investigation Agent: 5 least-privilege tools; 100% of timeline claims backed by explicit event IDs.",
            "NL Threat Hunting (English & UrduLish): 93.33% accuracy on 30-question benchmark; 100% block rate on destructive SQL.",
            "HITL Response Playbooks: block_ip, disable_account, isolate_host, quarantine_email — mandatory analyst approval + rollback.",
            "Agent Security: Neutralizes prompt injections inside logs, enforces read-only SQL, redacts PANs/keys (DLP), and logs 100% to JSONL.",
            "Automated Reporting: Exports Technical, Executive, and 72-Hour Regulatory drafts to PDF and Word (.docx)."
        ]
    )

    # Slide 8: Day 5 End-to-End Evaluation & Adversarial Hardening
    add_slide(
        prs,
        "7. Day 5: E2E Evaluation & Adversarial Hardening",
        [
            "MTTD Improvement: Slashed from 180 minutes (3 hrs) down to 1.2 minutes (99.3% faster detection).",
            "MTTR Improvement: Reduced from 240 minutes (4 hrs) down to 8.5 minutes via Copilot + HITL playbooks.",
            "Adversarial Test 1 (Low-and-Slow Brute Force): Caught by UEBA cumulative decaying risk even below 3-min thresholds.",
            "Adversarial Test 2 (Perturbed Flow Features +25% jitter): Supervised + Autoencoder ensemble maintains high recall.",
            "Adversarial Test 3 & 4 (Paraphrased Phish & Concept Drift): Caught by SPF/DMARC+URL checks and PSI/KS Drift Monitor."
        ]
    )

    # Slide 9: Live FastAPI Dashboard & Cloud Deployment
    add_slide(
        prs,
        "8. Deployment: FastAPI Dashboard, Render & CI/CD",
        [
            "FastAPI + HTML/CSS/JS Analyst Dashboard: Interactive UI for Incidents, LangGraph Copilot, NL Hunting, Playbooks, and Phishing.",
            "Free Cloud Hosting on Render: Blueprint render.yaml + lightweight requirements.txt + /health endpoint.",
            "Enterprise Stack: Docker Compose (Redpanda, ClickHouse, OpenSearch, Copilot API, Grafana).",
            "Observability & CI: Grafana dashboard JSON + GitHub Actions CI running all Day 1–5 unit tests on every push."
        ]
    )

    # Slide 10: ROI & Handover Roadmap
    add_slide(
        prs,
        "9. Business Impact & Handover Roadmap",
        [
            "85%+ Reduction in Low-Value Alerts: Saves >340 Tier-1 analyst-hours daily across PayRah SOC.",
            "PCI-DSS v4.0 & Regulatory Readiness: Upstream PAN masking, immutable audit logs, and 72-hour notification drafts.",
            "Zero-Day & Insider Resilience: Normal-only anomaly models + Haversine UEBA + DeepLog workflow checks.",
            "Next Steps: Connect live Redpanda production topics, configure Grafana alert webhooks, and schedule monthly PSI retraining."
        ]
    )

    prs.save(OUT_PATH)
    print(f"Presentation saved to: {OUT_PATH}")


if __name__ == "__main__":
    build_presentation()
