"""
PayRah Embedded Columnar Storage Sink (DuckDB)
High-performance analytical storage sink providing sub-second SQL analytics,
batch appends, and direct integration with Pandas and EDA notebooks.
"""

import os
import duckdb
import pandas as pd
from typing import List, Dict, Any, Optional


class DuckDBSecuritySink:
    """Manages DuckDB analytical database for PayRah security events."""

    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            data_dir = os.path.join(os.path.dirname(__file__), "..", "data")
            os.makedirs(data_dir, exist_ok=True)
            db_path = os.path.join(data_dir, "payrah_soc.duckdb")

        self.db_path = db_path
        self.conn = duckdb.connect(db_path)
        self._init_schema()

    def _init_schema(self):
        """Initializes the ECS-aligned analytical table."""
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS events_ecs (
                timestamp TIMESTAMP,
                dataset VARCHAR,
                event_category VARCHAR,
                event_type VARCHAR,
                event_action VARCHAR,
                event_outcome VARCHAR,
                is_attack BOOLEAN,
                attack_type VARCHAR,
                mitre_technique_id VARCHAR,
                mitre_tactic VARCHAR,
                source_ip VARCHAR,
                source_port INTEGER,
                source_country VARCHAR,
                source_city VARCHAR,
                source_asn VARCHAR,
                destination_ip VARCHAR,
                destination_port INTEGER,
                destination_pci_scope VARCHAR,
                network_bytes BIGINT,
                network_packets INTEGER,
                http_method VARCHAR,
                http_status INTEGER,
                http_latency_ms INTEGER,
                url_path VARCHAR,
                user_agent VARCHAR,
                transaction_id VARCHAR,
                username VARCHAR,
                user_dept VARCHAR,
                user_privileged BOOLEAN,
                auth_factor VARCHAR,
                auth_reason VARCHAR,
                drain3_cluster_id INTEGER,
                drain3_template VARCHAR
            );
        """)

    def insert_batch(self, records: List[Dict[str, Any]]) -> int:
        """Batch inserts normalized ECS records using vectorized Pandas dataframe."""
        if not records:
            return 0

        # Flatten records to match table columns
        rows = []
        for r in records:
            rows.append({
                "timestamp": r.get("@timestamp"),
                "dataset": r.get("event.dataset"),
                "event_category": r.get("event.category"),
                "event_type": r.get("event.type"),
                "event_action": r.get("event.action"),
                "event_outcome": r.get("event.outcome"),
                "is_attack": bool(r.get("is_attack", False)),
                "attack_type": r.get("attack_type", "none"),
                "mitre_technique_id": r.get("mitre.technique_id"),
                "mitre_tactic": r.get("mitre.tactic"),
                "source_ip": r.get("source.ip"),
                "source_port": r.get("source.port"),
                "source_country": r.get("source.geo.country_iso_code"),
                "source_city": r.get("source.geo.city_name"),
                "source_asn": r.get("source.as.organization.name"),
                "destination_ip": r.get("destination.ip"),
                "destination_port": r.get("destination.port"),
                "destination_pci_scope": r.get("destination.asset.pci_scope"),
                "network_bytes": r.get("network.bytes", 0) or 0,
                "network_packets": r.get("network.packets", 0) or 0,
                "http_method": r.get("http.request.method"),
                "http_status": r.get("http.response.status_code"),
                "http_latency_ms": r.get("http.response.latency_ms"),
                "url_path": r.get("url.path"),
                "user_agent": r.get("user_agent.original"),
                "transaction_id": r.get("transaction.id"),
                "username": r.get("user.name"),
                "user_dept": r.get("user.department"),
                "user_privileged": r.get("user.is_privileged"),
                "auth_factor": r.get("auth.factor"),
                "auth_reason": r.get("auth.reason"),
                "drain3_cluster_id": r.get("drain3.cluster_id"),
                "drain3_template": r.get("drain3.template"),
            })

        df = pd.DataFrame(rows)
        # Register and append to DuckDB
        self.conn.register("df_batch", df)
        self.conn.execute("INSERT INTO events_ecs SELECT * FROM df_batch")
        self.conn.unregister("df_batch")
        return len(rows)

    def query_df(self, query: str) -> pd.DataFrame:
        """Executes analytical SQL and returns a Pandas DataFrame."""
        return self.conn.execute(query).fetchdf()

    def get_total_events(self) -> int:
        res = self.conn.execute("SELECT count(*) FROM events_ecs").fetchone()
        return res[0] if res else 0

    def close(self):
        self.conn.close()
