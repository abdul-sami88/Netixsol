-- ============================================================================
-- PayRah AI SOC Copilot: ClickHouse Production Schema
-- Engine: MergeTree with Monthly Partitioning & Bloom Filter Inverted Indices
-- ============================================================================

CREATE DATABASE IF NOT EXISTS payrah_soc;

USE payrah_soc;

-- Main Unified Security Events Table (ECS 8.x Aligned)
CREATE TABLE IF NOT EXISTS payrah_soc.events_ecs (
    timestamp DateTime64(3, 'UTC') CODEC(DoubleDelta, ZSTD(1)),
    dataset LowCardinality(String),
    event_category LowCardinality(String),
    event_type LowCardinality(String),
    event_action LowCardinality(String),
    event_outcome LowCardinality(String),
    
    -- Attack & Threat Intelligence
    is_attack UInt8,
    attack_type LowCardinality(String),
    mitre_technique_id LowCardinality(String),
    mitre_tactic LowCardinality(String),
    
    -- Network & Asset Dimensions
    source_ip String,
    source_port Nullable(UInt32),
    source_country LowCardinality(String),
    source_city String,
    source_asn String,
    destination_ip Nullable(String),
    destination_port Nullable(UInt32),
    destination_pci_scope LowCardinality(String),
    network_bytes UInt64,
    network_packets UInt32,
    
    -- HTTP / API Dimensions
    http_method Nullable(String),
    http_status Nullable(UInt16),
    http_latency_ms Nullable(UInt32),
    url_path Nullable(String),
    user_agent Nullable(String),
    transaction_id Nullable(String),
    
    -- Identity & Auth Dimensions
    username Nullable(String),
    user_dept Nullable(String),
    user_privileged Nullable(UInt8),
    auth_factor Nullable(String),
    auth_reason Nullable(String),
    
    -- Drain3 Clustering
    drain3_cluster_id Nullable(UInt32),
    drain3_template Nullable(String),
    
    -- Indices for Fast SOC Filtering
    INDEX idx_src_ip source_ip TYPE bloom_filter(0.01) GRANULARITY 1,
    INDEX idx_user username TYPE bloom_filter(0.01) GRANULARITY 1,
    INDEX idx_attack is_attack TYPE minmax GRANULARITY 1
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
PRIMARY KEY (event_category, event_type, timestamp)
ORDER BY (event_category, event_type, timestamp, is_attack)
SETTINGS index_granularity = 8192;

-- Real-Time Materialized View: Hourly Attack Aggregations
CREATE MATERIALIZED VIEW IF NOT EXISTS payrah_soc.mv_hourly_attack_summary
ENGINE = SummingMergeTree()
PRIMARY KEY (hourly_bucket, attack_type, source_country)
ORDER BY (hourly_bucket, attack_type, source_country)
AS SELECT
    toStartOfHour(timestamp) AS hourly_bucket,
    attack_type,
    source_country,
    count() AS event_count,
    sum(is_attack) AS attack_count
FROM payrah_soc.events_ecs
GROUP BY hourly_bucket, attack_type, source_country;
