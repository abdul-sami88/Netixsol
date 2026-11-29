"""
PayRah Network Intrusion Dataset Builder
Generates high-fidelity flow feature vectors aligned with CIC-IDS2017 & UNSW-NB15 benchmarks.
Simulates real-world class imbalance (98.5% Benign, 1.5% Attacks) across multiple attack classes.
"""

import numpy as np
import pandas as pd
from typing import Tuple, Dict, Any


def generate_nids_dataset(
    n_samples: int = 40_000,
    attack_ratio: float = 0.02,
    random_state: int = 42
) -> pd.DataFrame:
    """Generates synthetic CIC-IDS2017 / UNSW-NB15 feature vectors with extreme imbalance."""
    np.random.seed(random_state)
    n_attacks = int(n_samples * attack_ratio)
    n_benign = n_samples - n_attacks

    # --- 1. BENIGN TRAFFIC (Web, API transactions, DNS, TLS) ---
    # Normal HTTPS / API traffic: normal packet lengths, balanced SYN/ACK, standard ports
    benign_duration = np.random.exponential(scale=350, size=n_benign) + 10 # ms
    benign_src_bytes = np.random.lognormal(mean=7.5, sigma=1.2, size=n_benign).astype(int) + 200
    benign_dst_bytes = np.random.lognormal(mean=9.2, sigma=1.4, size=n_benign).astype(int) + 500
    benign_packets = np.clip((benign_src_bytes + benign_dst_bytes) // 800 + np.random.poisson(lam=6, size=n_benign), 2, 2000)
    
    benign_ports = np.random.choice([443, 80, 8443, 53, 8080], size=n_benign, p=[0.70, 0.15, 0.08, 0.05, 0.02])
    benign_syn = np.random.choice([1, 2], size=n_benign, p=[0.92, 0.08])
    benign_rst = np.random.choice([0, 1], size=n_benign, p=[0.98, 0.02])
    benign_ack = benign_packets - benign_syn

    df_benign = pd.DataFrame({
        "duration_ms": benign_duration,
        "src_bytes": benign_src_bytes,
        "dst_bytes": benign_dst_bytes,
        "packets_count": benign_packets,
        "syn_flag_count": benign_syn,
        "rst_flag_count": benign_rst,
        "ack_flag_count": benign_ack,
        "dst_port": benign_ports,
        "attack_class": "BENIGN",
        "label": 0
    })

    # --- 2. ATTACK TRAFFIC (PortScan, BruteForce, DoS, Exfiltration) ---
    attack_types = ["PortScan", "BruteForce", "DoS", "DataExfil"]
    sub_count = n_attacks // len(attack_types)
    attack_dfs = []

    # A. PortScan (High packet rate, low bytes, high RST or SYN, random destination ports)
    ps_duration = np.random.uniform(5, 50, size=sub_count)
    ps_src_bytes = np.random.uniform(40, 80, size=sub_count).astype(int)
    ps_dst_bytes = np.zeros(sub_count, dtype=int)
    ps_packets = np.random.randint(1, 3, size=sub_count)
    ps_ports = np.random.randint(20, 65535, size=sub_count)
    ps_syn = ps_packets
    ps_rst = np.random.choice([0, 1], size=sub_count, p=[0.4, 0.6])
    ps_ack = np.zeros(sub_count, dtype=int)
    attack_dfs.append(pd.DataFrame({
        "duration_ms": ps_duration, "src_bytes": ps_src_bytes, "dst_bytes": ps_dst_bytes,
        "packets_count": ps_packets, "syn_flag_count": ps_syn, "rst_flag_count": ps_rst,
        "ack_flag_count": ps_ack, "dst_port": ps_ports, "attack_class": "PortScan", "label": 1
    }))

    # B. BruteForce (SSH/RDP/API repetitive attempts: port 22/3389/443, fixed small byte count)
    bf_duration = np.random.uniform(100, 600, size=sub_count)
    bf_src_bytes = np.random.normal(loc=1200, scale=150, size=sub_count).astype(int)
    bf_dst_bytes = np.random.normal(loc=800, scale=100, size=sub_count).astype(int)
    bf_packets = np.random.randint(10, 25, size=sub_count)
    bf_ports = np.random.choice([22, 3389, 443, 8080], size=sub_count, p=[0.4, 0.2, 0.3, 0.1])
    bf_syn = np.ones(sub_count, dtype=int)
    bf_rst = np.random.choice([0, 1], size=sub_count, p=[0.3, 0.7])
    bf_ack = bf_packets - bf_syn
    attack_dfs.append(pd.DataFrame({
        "duration_ms": bf_duration, "src_bytes": bf_src_bytes, "dst_bytes": bf_dst_bytes,
        "packets_count": bf_packets, "syn_flag_count": bf_syn, "rst_flag_count": bf_rst,
        "ack_flag_count": bf_ack, "dst_port": bf_ports, "attack_class": "BruteForce", "label": 1
    }))

    # C. DoS (SYN Flood / HTTP Flood: extremely high packet rate, small bytes, single port)
    dos_duration = np.random.uniform(500, 5000, size=sub_count)
    dos_src_bytes = np.random.uniform(10000, 150000, size=sub_count).astype(int)
    dos_dst_bytes = np.random.uniform(0, 500, size=sub_count).astype(int)
    dos_packets = np.random.randint(200, 2000, size=sub_count)
    dos_ports = np.random.choice([80, 443], size=sub_count)
    dos_syn = np.random.randint(150, 1500, size=sub_count)
    dos_rst = np.random.randint(0, 20, size=sub_count)
    dos_ack = np.random.randint(0, 50, size=sub_count)
    attack_dfs.append(pd.DataFrame({
        "duration_ms": dos_duration, "src_bytes": dos_src_bytes, "dst_bytes": dos_dst_bytes,
        "packets_count": dos_packets, "syn_flag_count": dos_syn, "rst_flag_count": dos_rst,
        "ack_flag_count": dos_ack, "dst_port": dos_ports, "attack_class": "DoS", "label": 1
    }))

    # D. DataExfil (Massive outbound data over ports 443 or 53, long duration)
    ex_duration = np.random.uniform(2000, 15000, size=sub_count)
    ex_src_bytes = np.random.uniform(2_000_000, 25_000_000, size=sub_count).astype(int)
    ex_dst_bytes = np.random.uniform(1000, 10000, size=sub_count).astype(int)
    ex_packets = np.random.randint(1500, 18000, size=sub_count)
    ex_ports = np.random.choice([443, 8443, 53], size=sub_count, p=[0.7, 0.2, 0.1])
    ex_syn = np.ones(sub_count, dtype=int)
    ex_rst = np.zeros(sub_count, dtype=int)
    ex_ack = ex_packets - ex_syn
    attack_dfs.append(pd.DataFrame({
        "duration_ms": ex_duration, "src_bytes": ex_src_bytes, "dst_bytes": ex_dst_bytes,
        "packets_count": ex_packets, "syn_flag_count": ex_syn, "rst_flag_count": ex_rst,
        "ack_flag_count": ex_ack, "dst_port": ex_ports, "attack_class": "DataExfil", "label": 1
    }))

    df_all = pd.concat([df_benign] + attack_dfs, ignore_index=True)
    if len(df_all) < n_samples:
        diff = n_samples - len(df_all)
        df_all = pd.concat([df_all, df_benign.iloc[:diff]], ignore_index=True)
    elif len(df_all) > n_samples:
        df_all = df_all.iloc[:n_samples]

    # Derived Rate Features (standard in CIC-IDS)
    duration_sec = np.maximum(df_all["duration_ms"] / 1000.0, 0.001)
    df_all["bytes_per_sec"] = (df_all["src_bytes"] + df_all["dst_bytes"]) / duration_sec
    df_all["packets_per_sec"] = df_all["packets_count"] / duration_sec
    df_all["byte_ratio"] = df_all["src_bytes"] / np.maximum(df_all["dst_bytes"], 1.0)
    df_all["is_well_known_port"] = (df_all["dst_port"] < 1024).astype(int)

    # Shuffle
    df_all = df_all.sample(frac=1.0, random_state=random_state).reset_index(drop=True)
    return df_all
