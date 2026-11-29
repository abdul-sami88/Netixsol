"""
PayRah Real-Time Context Enrichment Engine
Enriches parsed security telemetry with:
1. GeoIP Intelligence (Country, City, ASN, Coordinates, Risk Rating)
2. Internal Asset Inventory (Hostname, PCI-DSS Tier, Subnet role)
3. Corporate User / IAM Directory (Role, Department, Privileged Access flag)
"""

import hashlib
from typing import Dict, Any, Optional

# Offline GeoIP mapping table & deterministic IP hash geolocator
KNOWN_GEO_PROFILES = {
    "185.220.101.5": {"country": "RU", "city": "Moscow", "asn": "AS44050", "lat": 55.7558, "lon": 37.6173, "is_vpn_tor": True},
    "198.51.100.44": {"country": "CN", "city": "Beijing", "asn": "AS4134", "lat": 39.9042, "lon": 116.4074, "is_vpn_tor": True},
}

GEO_POOLS = [
    {"country": "US", "city": "Ashburn", "asn": "AS14618 (Amazon.com)", "lat": 39.0438, "lon": -77.4874, "is_vpn_tor": False},
    {"country": "US", "city": "San Jose", "asn": "AS7922 (Comcast)", "lat": 37.3382, "lon": -121.8863, "is_vpn_tor": False},
    {"country": "CA", "city": "Toronto", "asn": "AS812 (Rogers)", "lat": 43.6532, "lon": -79.3832, "is_vpn_tor": False},
    {"country": "GB", "city": "London", "asn": "AS5089 (Virgin Media)", "lat": 51.5074, "lon": -0.1278, "is_vpn_tor": False},
    {"country": "DE", "city": "Frankfurt", "asn": "AS3320 (Deutsche Telekom)", "lat": 50.1109, "lon": 8.6821, "is_vpn_tor": False},
    {"country": "FR", "city": "Paris", "asn": "AS3215 (Orange)", "lat": 48.8566, "lon": 2.3522, "is_vpn_tor": False},
    {"country": "SG", "city": "Singapore", "asn": "AS4657 (StarHub)", "lat": 1.3521, "lon": 103.8198, "is_vpn_tor": False},
    {"country": "RU", "city": "St Petersburg", "asn": "AS12389 (Rostelecom)", "lat": 59.9343, "lon": 30.3351, "is_vpn_tor": True},
    {"country": "CN", "city": "Shanghai", "asn": "AS4812 (China Telecom)", "lat": 31.2304, "lon": 121.4737, "is_vpn_tor": False},
    {"country": "NG", "city": "Lagos", "asn": "AS37107 (Cobanet)", "lat": 6.5244, "lon": 3.3792, "is_vpn_tor": False},
]

# Internal Asset CMDB for PayRah
ASSET_CATALOG = {
    "10.100.1.10": {"hostname": "api-gateway-edge-01", "pci_scope": "DMZ", "criticality": "HIGH", "owner": "Platform Team"},
    "10.100.1.11": {"hostname": "api-gateway-edge-02", "pci_scope": "DMZ", "criticality": "HIGH", "owner": "Platform Team"},
    "10.100.1.12": {"hostname": "auth-sso-proxy-01", "pci_scope": "DMZ", "criticality": "HIGH", "owner": "Security Eng"},
    "10.100.4.50": {"hostname": "pci-core-processor-01", "pci_scope": "CDE-Tier-1", "criticality": "CRITICAL", "owner": "FinTech Core"},
    "10.100.4.51": {"hostname": "pci-vault-hsm-01", "pci_scope": "CDE-Tier-1", "criticality": "CRITICAL", "owner": "FinTech Core"},
    "10.100.8.20": {"hostname": "db-aurora-cluster-primary", "pci_scope": "CDE-Tier-1", "criticality": "CRITICAL", "owner": "DBA Team"},
}

# HR User Directory
USER_DIRECTORY = {
    "alice.chen": {"full_name": "Alice Chen", "role": "DevOps Engineer", "dept": "Platform Eng", "privileged": True, "risk_baseline": 15},
    "bob.martin": {"full_name": "Bob Martin", "role": "Treasury Manager", "dept": "Finance", "privileged": True, "risk_baseline": 20},
    "carol.white": {"full_name": "Carol White", "role": "Support Agent", "dept": "Customer Ops", "privileged": False, "risk_baseline": 5},
    "david.kim": {"full_name": "David Kim", "role": "Senior Backend Dev", "dept": "Core Engineering", "privileged": True, "risk_baseline": 10},
    "eva.rostova": {"full_name": "Eva Rostova", "role": "Compliance Analyst", "dept": "Legal & Risk", "privileged": False, "risk_baseline": 5},
    "frank.wright": {"full_name": "Frank Wright", "role": "Merchant Ops", "dept": "Merchant Services", "privileged": False, "risk_baseline": 5},
}


class ContextEnricher:
    """Enriches event payloads with GeoIP, Asset, and User dimensions."""

    @staticmethod
    def enrich_ip(ip: Optional[str]) -> Dict[str, Any]:
        """Looks up GeoIP or internal subnet classification for an IP."""
        if not ip:
            return {"country": "UNKNOWN", "city": "UNKNOWN", "asn": "UNKNOWN", "is_internal": False, "is_vpn_tor": False}

        # Check internal IP space (RFC 1918)
        if ip.startswith("10.") or ip.startswith("192.168.") or ip.startswith("172.16."):
            return {
                "country": "INTERNAL",
                "city": "PayRah VPC",
                "asn": "AS-INTERNAL-VPC",
                "lat": 38.8951,
                "lon": -77.0364,
                "is_internal": True,
                "is_vpn_tor": False
            }

        # Known profile lookup
        if ip in KNOWN_GEO_PROFILES:
            profile = KNOWN_GEO_PROFILES[ip].copy()
            profile["is_internal"] = False
            return profile

        # Deterministic hashing to stable GeoIP profile
        h = int(hashlib.md5(ip.encode()).hexdigest(), 16)
        profile = GEO_POOLS[h % len(GEO_POOLS)].copy()
        profile["is_internal"] = False
        return profile

    @staticmethod
    def enrich_asset(ip: Optional[str]) -> Dict[str, Any]:
        """Looks up asset metadata from internal CMDB."""
        if not ip or ip not in ASSET_CATALOG:
            return {
                "hostname": "external-or-unregistered",
                "pci_scope": "Out-of-Scope" if not (ip and ip.startswith("10.")) else "Internal-Subnet",
                "criticality": "LOW",
                "owner": "Unknown"
            }
        return ASSET_CATALOG[ip].copy()

    @staticmethod
    def enrich_user(username: Optional[str]) -> Dict[str, Any]:
        """Looks up employee profile in HR Directory."""
        if not username or username not in USER_DIRECTORY:
            return {
                "full_name": "External / Customer Identity",
                "role": "Customer / Unknown",
                "dept": "External",
                "privileged": False,
                "risk_baseline": 10
            }
        return USER_DIRECTORY[username].copy()
