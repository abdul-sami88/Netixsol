"""Generate Executive PowerPoint (.pptx) for RaftarExpress Lahore Capstone."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import OUTPUTS_DIR

NAVY = RGBColor(15, 23, 42)
BLUE = RGBColor(37, 99, 235)
SLATE = RGBColor(71, 85, 105)
LIGHT_BG = RGBColor(248, 250, 252)
WHITE = RGBColor(255, 255, 255)


def _add_header(slide, title: str, subtitle: str = "") -> None:
    tb = slide.shapes.add_textbox(Inches(0.6), Inches(0.35), Inches(12.1), Inches(0.9))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title
    p.font.size = Pt(28)
    p.font.bold = True
    p.font.color.rgb = NAVY
    if subtitle:
        p2 = tf.add_paragraph()
        p2.text = subtitle
        p2.font.size = Pt(14)
        p2.font.color.rgb = SLATE


def _add_bullets(slide, left: float, top: float, width: float, height: float, items: list[str], font_size: int = 16) -> None:
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    for idx, text in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.text = f"• {text}"
        p.font.size = Pt(font_size)
        p.font.color.rgb = NAVY
        p.space_after = Pt(10)


def build_presentation() -> str:
    day2 = json.loads((OUTPUTS_DIR / "day2_metrics.json").read_text(encoding="utf-8"))
    day3 = json.loads((OUTPUTS_DIR / "day3_metrics.json").read_text(encoding="utf-8"))
    day4 = json.loads((OUTPUTS_DIR / "day4_metrics.json").read_text(encoding="utf-8"))
    day5_imp = json.loads((OUTPUTS_DIR / "day5_impact.json").read_text(encoding="utf-8"))
    day5_load = json.loads((OUTPUTS_DIR / "day5_load_test.json").read_text(encoding="utf-8"))
    addr = json.loads((OUTPUTS_DIR / "address_eval_summary.json").read_text(encoding="utf-8"))

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # Slide 1: Title
    s1 = prs.slides.add_slide(blank)
    bg = s1.background.fill
    bg.solid()
    bg.fore_color.rgb = NAVY
    tb = s1.shapes.add_textbox(Inches(1.0), Inches(2.0), Inches(11.3), Inches(3.2))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "RaftarExpress Lahore — AI Last-Mile Logistics Platform"
    p.font.size = Pt(40)
    p.font.bold = True
    p.font.color.rgb = WHITE
    p2 = tf.add_paragraph()
    p2.text = "End-to-End Geospatial Routing, Predictive ML, OR-Tools VRP, Digital Twin & Real-Time Dispatch"
    p2.font.size = Pt(20)
    p2.font.color.rgb = RGBColor(147, 197, 253)
    p2.space_before = Pt(16)
    p3 = tf.add_paragraph()
    p3.text = f"25,000 Orders/Day | 800 Riders | 7 Lahore Hubs | Estimated Savings: PKR {day5_imp['monthly_savings_pkr']['total_monthly_savings_pkr']/1e6:.2f}M / Month"
    p3.font.size = Pt(16)
    p3.font.color.rgb = RGBColor(203, 213, 225)
    p3.space_before = Pt(24)

    # Slide 2: Business Problem & Solution Architecture
    s2 = prs.slides.add_slide(blank)
    _add_header(s2, "1. The Lahore Last-Mile Challenge & AI Architecture", "Solving long routes, inaccurate ETAs, messy addresses, and COD refusals")
    _add_bullets(s2, 0.7, 1.5, 5.8, 5.2, [
        "Scale: 25,000 orders/day & 800 riders across 7 Lahore hubs.",
        "Pain Points: Flat-line ETA errors (13.5 min MAE), 1.53x road circuity, messy Roman-Urdu addresses, and 7.5% COD refusal.",
        "Day 1 Foundation: Real Lahore OSM road network (333k nodes), H3 Res 8/9 indexing, PostGIS (1.72M orders), Gemini + Nominatim geocoder.",
        "Day 2–3 Intelligence: LightGBM ETA + P50/P90 quantiles, 24h H3 demand, SHAP COD risk, prep-time hold, OR-Tools VRP.",
        "Day 4–5 Execution: SimPy Digital Twin, PPO RL repositioning, UrduLish Agent, Ops Copilot, WebSocket/Redis tracking.",
    ])
    if (OUTPUTS_DIR / "chart_delivery_time_by_area.png").exists():
        s2.shapes.add_picture(str(OUTPUTS_DIR / "chart_delivery_time_by_area.png"), Inches(6.7), Inches(1.5), width=Inches(6.0))

    # Slide 3: Day 1 Geospatial & Address Intelligence
    s3 = prs.slides.add_slide(blank)
    _add_header(s3, "2. Geospatial Foundation & Address Intelligence (Day 1)", "Real OpenStreetMap Lahore network + non-circular 200-POI address benchmark")
    _add_bullets(s3, 0.7, 1.5, 5.8, 5.2, [
        "Real OSM Road Graph: 333,016 nodes, 719,875 edges from Lahore_spatial_data.osm.pbf.",
        "Straight-Line vs. Road: 11.25 km straight vs. 16.36 km road (1.529x circuity).",
        "H3 Resolution 8 (~0.74 km²): 728 active hexagons for dispatch; Res 9 for micro-hotspots.",
        f"Address Intelligence (200 unseen OSM POIs): {addr['pct_within_100m']}% within 100 m (median error {addr['median_error_m']} m).",
        "60-Day Digital Store: 1,718,813 synthetic orders & 800 riders loaded into PostgreSQL + PostGIS.",
    ])
    if (OUTPUTS_DIR / "chart_supply_vs_demand_peaks.png").exists():
        s3.shapes.add_picture(str(OUTPUTS_DIR / "chart_supply_vs_demand_peaks.png"), Inches(6.7), Inches(1.5), width=Inches(6.0))

    # Slide 4: Day 2 Predictive ML (ETA & Demand)
    s4 = prs.slides.add_slide(blank)
    _add_header(s4, "3. Predictive ETA & 24h H3 Demand Forecasting (Day 2)", "Strict temporal holdout (Days 46–60 & Ramadan Days 38–44)")
    _add_bullets(s4, 0.7, 1.5, 5.8, 5.2, [
        f"ETA MAE: Naive {day2['eta']['model_comparison']['osrm_baseline']['mae_min']} min -> LightGBM {day2['eta']['model_comparison']['lightgbm']['mae_min']} min (-54.3% error).",
        f"ETA Accuracy (±5 min): 8.28% -> {day2['eta']['model_comparison']['lightgbm']['pct_within_5min']}%.",
        f"Quantile Calibration: P50={day2['eta']['quantile_calibration']['empirical_le_p50_pct']}%, P90={day2['eta']['quantile_calibration']['empirical_le_p90_pct']}%.",
        f"24h H3 Demand WAPE: Seasonal Naive {day2['demand_forecast']['overall']['seasonal_naive_wape_pct']}% -> LightGBM {day2['demand_forecast']['overall']['lightgbm_wape_pct']}%.",
        f"Ramadan WAPE: {day2['demand_forecast']['by_regime']['ramadan']['lightgbm_wape_pct']}% | Sale Day WAPE: {day2['demand_forecast']['by_regime']['sale_day']['lightgbm_wape_pct']}%.",
    ])
    if (OUTPUTS_DIR / "day2_eta_comparison.png").exists():
        s4.shapes.add_picture(str(OUTPUTS_DIR / "day2_eta_comparison.png"), Inches(6.7), Inches(1.5), width=Inches(6.0))

    # Slide 5: Day 2 COD Risk & Prep-Time Savings
    s5 = prs.slides.add_slide(blank)
    _add_header(s5, "4. COD Failed-Delivery Risk & Prep-Time Dispatch (Day 2)", "Preventing wasted trips with SHAP explainability & ML-timed rider holds")
    _add_bullets(s5, 0.7, 1.5, 5.8, 5.2, [
        f"COD Refusal Risk: PR-AUC {day2['cod_risk']['pr_auc']}, Recall @ Top 10% = {day2['cod_risk']['recall_at_top_10pct']}% ({day2['cod_risk']['lift_at_top_10pct']}x lift).",
        "Top SHAP Drivers: Zone congestion, historical refusal, predicted ETA P50, rain, order value.",
        "Action Policy: Low (COD) -> Medium (WhatsApp/IVR OTP) -> High (Prepay / off-peak slot).",
        f"Prep-Time Model (2.20 min MAE): Cuts rider curb wait from {day2['prep_time']['naive_mean_wait_min']} -> {day2['prep_time']['ml_timed_mean_wait_min']} min/order.",
        f"Wait Saved: {day2['prep_time']['wait_saved_per_order_min']} min/order ({day2['prep_time']['daily_rider_hours_saved_at_25k']} rider-hours/day).",
    ])
    if (OUTPUTS_DIR / "day2_cod_shap.png").exists():
        s5.shapes.add_picture(str(OUTPUTS_DIR / "day2_cod_shap.png"), Inches(6.7), Inches(1.5), width=Inches(6.0))

    # Slide 6: Day 3 OR-Tools Route Optimization
    s6 = prs.slides.add_slide(blank)
    _add_header(s6, "5. OR-Tools Route Optimization & Fairness Trade-Off (Day 3)", f"Achieved {day3['km_reduction_vs_rider_pct']}% fewer km than Rider-Chosen baseline (Target >= 15%)")
    _add_bullets(s6, 0.7, 1.5, 5.8, 5.2, [
        f"Rider-Chosen: 345.99 km | 2-Opt: 186.05 km | OR-Tools Balanced: {day3['baseline_comparison'][-1]['total_km']} km.",
        f"Fairness Balanced: Workload Std = {day3['baseline_comparison'][-1]['workload_std_stops']} stops (KM Gini = {day3['baseline_comparison'][-1]['km_gini']}).",
        f"7-Hub Multi-Depot VRP: {day3['multidepot_and_scaling']['multidepot_7_hubs']['total_km']} km across 70 orders / 14 riders in 5.0s.",
        f"800-Rider Scaling: 133 H3/directional sub-problems solved in ~{day3['multidepot_and_scaling']['scaling_to_800_riders']['parallel_8_workers_total_s']}s on 8 workers.",
        f"5-Min Rolling Horizon: {day3['rolling_horizon']['mean_route_stability_pct']}% natural route stability with soft switch penalty.",
    ])
    if (OUTPUTS_DIR / "day3_fairness_tradeoff.png").exists():
        s6.shapes.add_picture(str(OUTPUTS_DIR / "day3_fairness_tradeoff.png"), Inches(6.7), Inches(1.5), width=Inches(6.0))

    # Slide 7: Day 4 Digital Twin, PPO RL & UrduLish Agents
    s7 = prs.slides.add_slide(blank)
    _add_header(s7, "6. SimPy Digital Twin, PPO RL & AI Agents (Day 4)", "10-day policy benchmarks, honest RL assessment & grounded UrduLish agents")
    _add_bullets(s7, 0.7, 1.5, 5.8, 5.2, [
        f"10-Day Policies: Hungarian Batch achieves {day4['policy_comparison_10_days']['hungarian']['on_time_pct']}% on-time ({day4['policy_comparison_10_days']['hungarian']['mean_delivery_min']} min).",
        f"PPO RL Repositioning: Reward {day4['rl_repositioning']['policies']['ppo_rl']['mean_episode_reward']} vs Static {day4['rl_repositioning']['policies']['static_baseline']['mean_episode_reward']} (-25.4% late backlog).",
        "Honest RL Note: Queue threshold heuristic still beats 20k-step PPO on off-peak hours.",
        "UrduLish Delivery Agent: 5 grounded tools (status/ETA, reschedule, address, COD confirm, complaint) — never invents ETAs.",
        "Operations Copilot: Answers hub/zone questions directly from PostGIS SQL + generates daily summary.",
    ])
    if (OUTPUTS_DIR / "day4_rl_training.png").exists():
        s7.shapes.add_picture(str(OUTPUTS_DIR / "day4_rl_training.png"), Inches(6.7), Inches(1.5), width=Inches(6.0))

    # Slide 8: Day 5 Real-Time Tracking & Load Test
    s8 = prs.slides.add_slide(blank)
    _add_header(s8, "7. Real-Time Tracking, Geofencing & 800-Rider Load Test (Day 5)", "WebSockets, Redis state, live ETA push & 4 Dedicated Dashboards")
    _add_bullets(s8, 0.7, 1.5, 5.8, 5.2, [
        f"Load Test: {day5_load['total_pings_tested']:,} GPS pings (800 riders / 10s = 80 pings/s required).",
        f"Achieved Throughput: {day5_load['achieved_throughput_pings_per_sec']:,.1f} pings/sec ({day5_load['capacity_headroom_x']}x headroom).",
        f"Latency: P50 = {day5_load['p50_latency_ms']} ms | P95 = {day5_load['p95_latency_ms']} ms | P99 = {day5_load['p99_latency_ms']} ms.",
        "4 Live Apps: Management Dashboard (/), Ops Control Tower (/ops), Rider App (/rider), Customer Tracking (/track).",
        "CI & Deployment: Docker Compose (PostGIS, OSRM, Redis, FastAPI), /metrics monitoring & GitHub Actions CI.",
    ])
    if (OUTPUTS_DIR / "day5_load_test.png").exists():
        s8.shapes.add_picture(str(OUTPUTS_DIR / "day5_load_test.png"), Inches(6.7), Inches(1.5), width=Inches(6.0))

    # Slide 9: Monthly PKR Savings & Impact Evaluation
    s9 = prs.slides.add_slide(blank)
    _add_header(s9, "8. Business Impact: Estimated Monthly Savings in PKR", "Conservative 32% network-wide km savings + COD & fleet capacity gains (750,000 orders/mo)")
    s_pkr = day5_imp["monthly_savings_pkr"]
    _add_bullets(s9, 0.7, 1.5, 5.8, 5.2, [
        f"Fuel & Routing (OR-Tools): PKR {s_pkr['fuel_and_routing_savings_pkr']/1e6:.2f}M / month (3.85 -> 2.62 km/order).",
        f"Fleet Capacity (Prep Hold + RL): PKR {s_pkr['fleet_capacity_savings_pkr']/1e6:.2f}M / month (800 -> 670 riders needed).",
        f"Failed COD Avoided (SHAP Gate): PKR {s_pkr['failed_cod_savings_pkr']/1e6:.2f}M / month ({s_pkr['avoided_failed_cod_orders_month']:,} trips saved).",
        f"Total Monthly Savings: PKR {s_pkr['total_monthly_savings_pkr']/1e6:.2f}M / month.",
        f"Projected Annual Impact: PKR {s_pkr['total_annual_savings_pkr']/1e6:.2f}M / year.",
    ])
    if (OUTPUTS_DIR / "day5_impact_savings.png").exists():
        s9.shapes.add_picture(str(OUTPUTS_DIR / "day5_impact_savings.png"), Inches(6.7), Inches(1.5), width=Inches(6.0))

    # Slide 10: A/B Test Rollout & Next Steps
    s10 = prs.slides.add_slide(blank)
    _add_header(s10, "9. Switchback A/B Test Rollout & Roadmap", "De-risking production launch across all 7 Lahore hubs")
    _add_bullets(s10, 0.7, 1.5, 11.8, 5.2, [
        "Switchback Design: Randomize by (Hub x 4-Hour Block) across 7 hubs x 14 days (392 blocks) to eliminate rider-pool spillover.",
        "Primary Success Metrics: >= 15% reduction in km/order and >= +4.0 pp On-Time % at 80% statistical power (alpha=0.05).",
        "Guardrails: COD refusal rate must not increase; customer complaint rate < 1.5%; rider hourly earnings >= Control.",
        "Immediate Next Steps: Spin up OSRM + Redis containers in production, connect live rider mobile GPS stream, and launch 14-day pilot in Gulberg & DHA.",
    ], font_size=18)

    out_path = OUTPUTS_DIR / "RaftarExpress_Capstone_Presentation.pptx"
    prs.save(str(out_path))
    return str(out_path)


if __name__ == "__main__":
    p = build_presentation()
    print("Saved presentation:", p)
