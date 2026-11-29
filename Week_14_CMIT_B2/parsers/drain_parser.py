"""
Drain3 Online Log Template Extraction
Wraps Drain3 TemplateMiner with PayRah masking config, cluster lookup,
and template extraction for streaming logs.
"""

import os
from typing import Dict, Any, Optional
from drain3 import TemplateMiner
from drain3.template_miner_config import TemplateMinerConfig


class DrainLogParser:
    """Online log template parser powered by Drain3 tree clustering."""

    def __init__(self, config_path: Optional[str] = None):
        config = TemplateMinerConfig()
        if config_path and os.path.exists(config_path):
            config.load(config_path)
        else:
            default_cfg = os.path.join(os.path.dirname(__file__), "..", "config", "drain3.ini")
            if os.path.exists(default_cfg):
                config.load(default_cfg)
        
        self.miner = TemplateMiner(config=config)

    def parse(self, log_line: str) -> Dict[str, Any]:
        """Parses a raw log line, updates clusters, and returns template metadata."""
        clean_line = log_line.strip()
        result = self.miner.add_log_message(clean_line)
        
        cluster_id = result.get("cluster_id")
        template = result.get("template_mined")
        cluster_size = result.get("cluster_size", 1)
        change_type = result.get("change_type", "none")

        cluster = self.miner.drain.id_to_cluster.get(cluster_id)
        if cluster:
            template = cluster.get_template()
            cluster_size = cluster.size

        return {
            "cluster_id": cluster_id,
            "template": template,
            "cluster_size": cluster_size,
            "change_type": change_type,
            "total_clusters": len(self.miner.drain.id_to_cluster)
        }

    def get_total_clusters(self) -> int:
        return len(self.miner.drain.id_to_cluster)

    def get_clusters_summary(self) -> Dict[int, Dict[str, Any]]:
        summary = {}
        for cid, cluster in self.miner.drain.id_to_cluster.items():
            summary[cid] = {
                "template": cluster.get_template(),
                "size": cluster.size
            }
        return summary
