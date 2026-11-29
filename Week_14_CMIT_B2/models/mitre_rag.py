"""
MITRE ATT&CK RAG Knowledge Base & CTI IOC Extractor
Features:
- Semantic RAG lookup mapping raw security alerts/descriptions to MITRE techniques
- Precision/Recall measured IOC Extractor (IPs, Domains, Hashes, CVEs, URLs, Emails) from threat reports
"""

import re
from typing import Dict, Any, List, Set, Tuple
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


MITRE_ENTERPRISE_KNOWLEDGE_BASE = [
    {
        "id": "T1566.002",
        "name": "Spearphishing Link",
        "tactic": "Initial Access",
        "description": "Adversaries send targeted emails containing malicious links to lure employees into visiting fraudulent websites, downloading malware, or entering credentials on phishing portals.",
        "keywords": ["phishing", "email", "link", "url", "click", "credential harvesting", "urdulish", "fake login", "spoof"]
    },
    {
        "id": "T1566.001",
        "name": "Spearphishing Attachment",
        "tactic": "Initial Access",
        "description": "Adversaries send emails with attached malicious documents, PDFs, or executables that trigger payload execution upon opening.",
        "keywords": ["attachment", "invoice", "pdf", "docx", "malware", "macro", "zip"]
    },
    {
        "id": "T1078",
        "name": "Valid Accounts",
        "tactic": "Initial Access, Defense Evasion, Persistence",
        "description": "Adversaries obtain and abuse credentials of existing legitimate accounts to gain access, move laterally, or bypass security boundaries without triggering malware alerts.",
        "keywords": ["valid account", "stolen credentials", "login", "sso", "iam", "compromised user", "token replay"]
    },
    {
        "id": "T1110.001",
        "name": "Password Guessing / Brute Force",
        "tactic": "Credential Access",
        "description": "Adversaries attempt systematic password guessing against authentication interfaces for a specific targeted user account.",
        "keywords": ["brute force", "password guessing", "failed login", "ssh attempt", "authentication failure", "dictionary attack"]
    },
    {
        "id": "T1110.004",
        "name": "Credential Stuffing",
        "tactic": "Credential Access",
        "description": "Adversaries automate large-scale credential testing using leaked username/password pairs across web and payment login endpoints.",
        "keywords": ["credential stuffing", "stolen combo list", "automated login", "rotating proxies", "mass auth failure"]
    },
    {
        "id": "T1046",
        "name": "Network Service Discovery",
        "tactic": "Discovery",
        "description": "Adversaries scan network ports and services across VPC subnets and DMZ gateways to discover exploitable services and live hosts.",
        "keywords": ["port scan", "syn scan", "reconnaissance", "nmap", "service sweep", "closed ports", "rst packets"]
    },
    {
        "id": "T1098",
        "name": "Account Manipulation (Privilege Escalation / Persistence)",
        "tactic": "Persistence, Privilege Escalation",
        "description": "Adversaries manipulate account permissions, grant administrator privileges, or create new unauthorized admin users to maintain persistent access.",
        "keywords": ["new admin", "add user to wheel", "privilege escalation", "sudoers", "iam policy update", "grant role"]
    },
    {
        "id": "T1048",
        "name": "Exfiltration Over Alternative Protocol",
        "tactic": "Exfiltration",
        "description": "Adversaries steal sensitive customer cardholder data or trade secrets by routing mass data streams through unmonitored ports, DNS, or HTTPS.",
        "keywords": ["exfiltration", "data theft", "cardholder data", "pci leak", "outbound spike", "massive bytes", "upload"]
    },
    {
        "id": "T1071.001",
        "name": "Web Protocols C2",
        "tactic": "Command and Control",
        "description": "Adversaries communicate with compromised internal hosts using standard HTTP/HTTPS channels to blend in with normal web traffic.",
        "keywords": ["c2", "command and control", "beacon", "beaconing", "reverse shell", "periodic connection"]
    },
    {
        "id": "T1530",
        "name": "Data from Cloud Storage",
        "tactic": "Collection",
        "description": "Adversaries access and bulk download data objects stored in cloud repositories, S3 buckets, or internal databases.",
        "keywords": ["database dump", "s3 download", "bulk export", "customer pii", "sql select", "insider query"]
    }
]


class MitreRAGMapper:
    """Retrieval-Augmented Generation (RAG) semantic matcher for MITRE ATT&CK techniques."""

    def __init__(self):
        self.techniques = MITRE_ENTERPRISE_KNOWLEDGE_BASE
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        
        # Build index from description + keywords
        self.corpus = [
            f"{t['name']} {t['tactic']} {t['description']} {' '.join(t['keywords'])}"
            for t in self.techniques
        ]
        self.doc_vectors = self.vectorizer.fit_transform(self.corpus)

    def map_alert_to_technique(self, alert_text: str, top_k: int = 1) -> List[Dict[str, Any]]:
        """Maps an unstructured alert or threat description to the most relevant MITRE technique."""
        query_vec = self.vectorizer.transform([alert_text])
        similarities = cosine_similarity(query_vec, self.doc_vectors)[0]
        
        ranked_indices = similarities.argsort()[::-1][:top_k]
        matches = []
        for idx in ranked_indices:
            tech = self.techniques[idx].copy()
            tech["similarity_score"] = round(float(similarities[idx]), 4)
            matches.append(tech)
        return matches


class IOCExtractor:
    """High-precision regex and token extractor for Indicators of Compromise (IOCs)."""

    RE_IPV4 = re.compile(r"\b(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\b")
    RE_DOMAIN = re.compile(r"\b(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}\b")
    RE_SHA256 = re.compile(r"\b[a-fA-F0-9]{64}\b")
    RE_MD5 = re.compile(r"\b[a-fA-F0-9]{32}\b")
    RE_CVE = re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.IGNORECASE)
    RE_URL = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
    RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b")

    # Common false positive domains to ignore
    EXCLUDED_DOMAINS = {"mitre.org", "github.com", "microsoft.com", "google.com", "example.com", "payrah.com"}

    @classmethod
    def extract_iocs(cls, text: str) -> Dict[str, List[str]]:
        """Extracts structured IOCs from raw CTI threat reports."""
        ips = sorted(list(set(cls.RE_IPV4.findall(text))))
        # Filter private IPs from external CTI
        public_ips = [ip for ip in ips if not (ip.startswith("10.") or ip.startswith("192.168.") or ip.startswith("127."))]

        raw_domains = set(cls.RE_DOMAIN.findall(text))
        domains = sorted([d.lower() for d in raw_domains if d.lower() not in cls.EXCLUDED_DOMAINS and not d.endswith(".exe") and not d.endswith(".dll")])

        sha256 = sorted(list(set(cls.RE_SHA256.findall(text))))
        md5 = sorted(list(set(cls.RE_MD5.findall(text))))
        cves = sorted(list(set(cls.RE_CVE.findall(text))))
        urls = sorted(list(set(cls.RE_URL.findall(text))))
        emails = sorted(list(set(cls.RE_EMAIL.findall(text))))

        return {
            "ips": public_ips,
            "domains": domains,
            "sha256": sha256,
            "md5": md5,
            "cves": cves,
            "urls": urls,
            "emails": emails
        }

    @classmethod
    def evaluate_extraction(cls, text: str, ground_truth: Dict[str, Set[str]]) -> Dict[str, Any]:
        """Measures Precision, Recall, and F1 across all IOC entity classes."""
        extracted = cls.extract_iocs(text)
        metrics = {}
        total_tp, total_fp, total_fn = 0, 0, 0

        for category, gt_set in ground_truth.items():
            ext_set = set(extracted.get(category, []))
            tp = len(ext_set.intersection(gt_set))
            fp = len(ext_set - gt_set)
            fn = len(gt_set - ext_set)

            prec = tp / max(1, (tp + fp))
            rec = tp / max(1, (tp + fn))
            f1 = (2 * prec * rec) / max(0.0001, (prec + rec))

            metrics[category] = {"precision": round(prec, 3), "recall": round(rec, 3), "f1": round(f1, 3)}
            total_tp += tp
            total_fp += fp
            total_fn += fn

        overall_prec = total_tp / max(1, (total_tp + total_fp))
        overall_rec = total_tp / max(1, (total_tp + total_fn))
        overall_f1 = (2 * overall_prec * overall_rec) / max(0.0001, (overall_prec + overall_rec))

        return {
            "per_category": metrics,
            "overall": {
                "precision": round(overall_prec, 4),
                "recall": round(overall_rec, 4),
                "f1_score": round(overall_f1, 4),
                "extracted_counts": {k: len(v) for k, v in extracted.items()}
            }
        }
