"""
Executes the Security EDA analytics on data/payrah_soc.duckdb
Generates high-resolution visualization plots and saves them to docs/images/
"""

import os
import duckdb
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns

sns.set_theme(style="darkgrid")
plt.rcParams.update({"font.size": 11, "figure.autolayout": True})

IMG_DIR = os.path.join(os.path.dirname(__file__), "..", "docs", "images")
os.makedirs(IMG_DIR, exist_ok=True)
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "payrah_soc.duckdb")


def run_eda_visualizations():
    print("=" * 70)
    print("  EXECUTING PAYRAH SECURITY EDA VISUALIZATIONS & REPORT GENERATION")
    print("=" * 70)

    conn = duckdb.connect(DB_PATH, read_only=True)

    # 1. Stream Volumetrics
    print("\n[EDA 1/5] Analyzing Stream Volumetrics...")
    df_streams = conn.execute("""
        SELECT 
            event_category,
            count(*) as total_events,
            sum(case when is_attack then 1 else 0 end) as attack_events,
            round(sum(case when is_attack then 1 else 0 end) * 100.0 / count(*), 2) as attack_pct
        FROM events_ecs
        GROUP BY event_category
        ORDER BY total_events DESC
    """).fetchdf()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    sns.barplot(data=df_streams, x="event_category", y="total_events", ax=ax1, palette="Blues_r")
    ax1.set_title("PayRah Ingestion Volume by Security Category")
    ax1.set_ylabel("Total Event Count")
    ax1.set_xlabel("Event Category")

    sns.barplot(data=df_streams, x="event_category", y="attack_pct", ax=ax2, palette="Reds_r")
    ax2.set_title("Attack Density by Category (%)")
    ax2.set_ylabel("Attack Percentage (%)")
    ax2.set_xlabel("Event Category")
    plt.savefig(os.path.join(IMG_DIR, "01_stream_volumetrics.png"), dpi=200)
    plt.close()
    print("  Saved: docs/images/01_stream_volumetrics.png")

    # 2. Threat Vector Distribution
    print("\n[EDA 2/5] Analyzing Threat Vector Distribution & Imbalance...")
    df_attacks = conn.execute("""
        SELECT 
            attack_type,
            mitre_technique_id,
            mitre_tactic,
            count(*) as count,
            round(count(*) * 100.0 / (SELECT count(*) FROM events_ecs WHERE is_attack), 2) as pct_of_attacks
        FROM events_ecs
        WHERE is_attack = true
        GROUP BY attack_type, mitre_technique_id, mitre_tactic
        ORDER BY count DESC
    """).fetchdf()

    plt.figure(figsize=(12, 6))
    bar_plot = sns.barplot(data=df_attacks, x="count", y="attack_type", palette="mako")
    plt.title("PayRah Attack Vector Distribution (MITRE ATT&CK Mapped)")
    plt.xlabel("Simulated Threat Count")
    plt.ylabel("Attack Type")
    for idx, val in enumerate(df_attacks["count"]):
        bar_plot.text(val + 5, idx, f"{val:,} ({df_attacks.loc[idx, 'pct_of_attacks']}%)", va="center")
    plt.savefig(os.path.join(IMG_DIR, "02_attack_distribution.png"), dpi=200)
    plt.close()
    print("  Saved: docs/images/02_attack_distribution.png")

    # 3. Top Failed Logins (Brute Force vs Credential Stuffing)
    print("\n[EDA 3/5] Profiling Failed Logins & Attacking IPs...")
    df_failed = conn.execute("""
        SELECT 
            source_ip,
            source_country,
            count(distinct username) as targeted_users,
            count(*) as total_failures
        FROM events_ecs
        WHERE event_category = 'authentication' AND event_outcome = 'failure'
        GROUP BY source_ip, source_country
        ORDER BY total_failures DESC
        LIMIT 10
    """).fetchdf()

    plt.figure(figsize=(12, 5))
    sns.barplot(data=df_failed, x="total_failures", y="source_ip", hue="source_country", dodge=False, palette="Spectral")
    plt.title("Top Attacking IPs by Failed Authentication Attempts")
    plt.xlabel("Failed Authentication Count")
    plt.ylabel("Source IP Address")
    plt.legend(title="Country", loc="lower right")
    plt.savefig(os.path.join(IMG_DIR, "03_top_failed_logins.png"), dpi=200)
    plt.close()
    print("  Saved: docs/images/03_top_failed_logins.png")

    # 4. Geolocation & Impossible Travel
    print("\n[EDA 4/5] Analyzing Geographic Authentication Anomalies...")
    df_geo = conn.execute("""
        SELECT 
            source_country,
            sum(case when event_outcome = 'success' then 1 else 0 end) as successful_logins,
            sum(case when event_outcome = 'failure' then 1 else 0 end) as failed_logins
        FROM events_ecs
        WHERE event_category = 'authentication'
        GROUP BY source_country
        ORDER BY (successful_logins + failed_logins) DESC
        LIMIT 10
    """).fetchdf()

    df_melt = df_geo.melt(id_vars="source_country", value_vars=["successful_logins", "failed_logins"], var_name="Outcome", value_name="Count")
    plt.figure(figsize=(12, 5))
    sns.barplot(data=df_melt, x="source_country", y="Count", hue="Outcome", palette={"successful_logins": "#27ae60", "failed_logins": "#c0392b"})
    plt.title("Authentication Outcome by Source Country")
    plt.xlabel("Country Code")
    plt.ylabel("Login Count")
    plt.savefig(os.path.join(IMG_DIR, "04_geo_auth_distribution.png"), dpi=200)
    plt.close()
    print("  Saved: docs/images/04_geo_auth_distribution.png")

    # 5. Drain3 Template Mining
    print("\n[EDA 5/5] Analyzing Drain3 Templates for False Positive Reduction...")
    df_templates = conn.execute("""
        SELECT 
            drain3_cluster_id,
            drain3_template,
            count(*) as count
        FROM events_ecs
        WHERE drain3_template IS NOT NULL
        GROUP BY drain3_cluster_id, drain3_template
        ORDER BY count DESC
        LIMIT 8
    """).fetchdf()

    plt.figure(figsize=(14, 6))
    sns.barplot(data=df_templates, x="count", y="drain3_template", palette="Blues_r")
    plt.title("Top Drain3 Log Templates Mined (Upstream False-Positive Filter Candidates)")
    plt.xlabel("Log Frequency")
    plt.ylabel("Template Pattern")
    plt.savefig(os.path.join(IMG_DIR, "05_drain3_templates.png"), dpi=200)
    plt.close()
    print("  Saved: docs/images/05_drain3_templates.png")

    conn.close()
    print("\n" + "=" * 70)
    print("  ALL 5 EDA VISUALIZATIONS GENERATED & SAVED IN docs/images/")
    print("=" * 70)


if __name__ == "__main__":
    run_eda_visualizations()
