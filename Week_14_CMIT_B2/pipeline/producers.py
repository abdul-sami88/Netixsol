"""
PayRah Replay Producers
Simulates 4 high-volume security telemetry streams for PayRah payments platform:
1. payrah.network.flows (NetFlow / VPC Flow records)
2. payrah.app.logs (Payment API Gateway access logs)
3. payrah.auth.logins (IAM / SSO authentication events)
4. payrah.email.events (Email Security Gateway events)

Includes realistic benign traffic plus injected attack patterns:
- Distributed Credential Stuffing & Single-IP Brute Force
- BOLA / IDOR Account Statement Scraping
- Impossible Travel Authentication Anomalies
- Lateral Recon Port Scanning
- Phishing & BEC Wire Redirection
"""

import random
import uuid
import time
from datetime import datetime, timezone
from typing import Dict, Any, Generator, List, Optional
from faker import Faker

from pipeline.streaming_engine import StreamingBroker, get_broker

fake = Faker()

# PayRah Asset Directory & IP Space
INTERNAL_PAYMENT_SUBNET = "10.100.4."
INTERNAL_WEB_SUBNET = "10.100.1."
INTERNAL_DB_SUBNET = "10.100.8."
DMZ_GATEWAY_IPS = ["10.100.1.10", "10.100.1.11", "10.100.1.12"]
PAYMENT_CORE_IPS = ["10.100.4.50", "10.100.4.51"]

EMPLOYEES = [
    {"user": "alice.chen", "role": "DevOps Engineer", "dept": "Platform", "privileged": True},
    {"user": "bob.martin", "role": "Treasury Manager", "dept": "Finance", "privileged": True},
    {"user": "carol.white", "role": "Customer Support", "dept": "Operations", "privileged": False},
    {"user": "david.kim", "role": "Senior Backend Dev", "dept": "Engineering", "privileged": True},
    {"user": "eva.rostova", "role": "Compliance Analyst", "dept": "Legal", "privileged": False},
    {"user": "frank.wright", "role": "Merchant Ops", "dept": "Support", "privileged": False},
]

COUNTRIES_BENIGN = ["US", "US", "US", "CA", "GB", "DE", "FR"]
COUNTRIES_SUSPICIOUS = ["RU", "CN", "IR", "KP", "NG", "RO", "BR"]


class SecurityDataGenerators:
    """Generates realistic structured and semi-structured security events."""

    @staticmethod
    def generate_flow_event(attack_prob: float = 0.05) -> Dict[str, Any]:
        """Generates VPC / NetFlow event."""
        now = datetime.now(timezone.utc).isoformat()
        is_attack = random.random() < attack_prob
        
        if is_attack:
            attack_type = random.choice(["port_scan", "exfiltration", "c2_beacon"])
            if attack_type == "port_scan":
                src_ip = fake.ipv4_public()
                dst_ip = random.choice(DMZ_GATEWAY_IPS)
                dst_port = random.choice([22, 23, 80, 443, 1433, 3306, 3389, 5432, 8080, 8443, 9200])
                bytes_sent = random.randint(40, 60)
                packets = 1
                action = "REJECT"
                flags = "SYN"
            elif attack_type == "exfiltration":
                src_ip = random.choice(PAYMENT_CORE_IPS)
                dst_ip = fake.ipv4_public()
                dst_port = random.choice([443, 8443, 53])
                bytes_sent = random.randint(5_000_000, 50_000_000)
                packets = random.randint(3000, 30000)
                action = "ACCEPT"
                flags = "ACK,PSH"
            else: # c2_beacon
                src_ip = f"{INTERNAL_WEB_SUBNET}{random.randint(20, 90)}"
                dst_ip = "198.51.100.44" # Known malicious mock IP
                dst_port = 8443
                bytes_sent = random.randint(128, 512)
                packets = random.randint(2, 6)
                action = "ACCEPT"
                flags = "ACK"
        else:
            attack_type = "benign"
            src_ip = fake.ipv4_public() if random.random() < 0.7 else f"{INTERNAL_WEB_SUBNET}{random.randint(10, 40)}"
            dst_ip = random.choice(DMZ_GATEWAY_IPS)
            dst_port = random.choice([443, 80, 8443])
            bytes_sent = random.randint(800, 65000)
            packets = random.randint(4, 80)
            action = "ACCEPT"
            flags = "ACK"

        return {
            "timestamp": now,
            "stream": "flows",
            "source_ip": src_ip,
            "destination_ip": dst_ip,
            "source_port": random.randint(1024, 65535),
            "destination_port": dst_port,
            "protocol": "TCP",
            "bytes": bytes_sent,
            "packets": packets,
            "action": action,
            "flags": flags,
            "is_simulated_attack": is_attack,
            "attack_type": attack_type if is_attack else "none"
        }

    @staticmethod
    def generate_api_log(attack_prob: float = 0.05) -> Dict[str, Any]:
        """Generates PayRah Payment API Gateway HTTP access log."""
        now = datetime.now(timezone.utc).isoformat()
        is_attack = random.random() < attack_prob
        
        endpoints = [
            ("/api/v1/payments/charge", "POST", 200, 180),
            ("/api/v1/payments/verify", "POST", 200, 90),
            ("/api/v1/wallets/balance", "GET", 200, 45),
            ("/api/v1/merchants/settlement", "GET", 200, 240),
            ("/healthz", "GET", 200, 5),
        ]

        if is_attack:
            attack_type = random.choice(["bola_idor", "card_testing", "sql_injection"])
            if attack_type == "bola_idor":
                victim_account = random.randint(10000, 99999)
                endpoint = f"/api/v1/accounts/{victim_account}/statement"
                method = "GET"
                status_code = random.choice([403, 200]) # 200 if vulnerable
                latency = random.randint(30, 80)
            elif attack_type == "card_testing":
                endpoint = "/api/v1/payments/charge"
                method = "POST"
                status_code = random.choice([400, 402, 422]) # Card declined / invalid CVV
                latency = random.randint(110, 290)
            else: # sql_injection
                endpoint = f"/api/v1/merchants/search?q=' UNION SELECT card_num,cvv FROM cards--"
                method = "GET"
                status_code = random.choice([400, 500])
                latency = random.randint(200, 800)
            src_ip = fake.ipv4_public()
            user_agent = random.choice(["python-requests/2.31.0", "sqlmap/1.7#stable", "PostmanRuntime/7.32.3"])
        else:
            attack_type = "benign"
            ep, method, status_code, base_lat = random.choice(endpoints)
            endpoint = ep
            latency = int(base_lat * random.uniform(0.8, 1.6))
            src_ip = fake.ipv4_public()
            user_agent = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko)"

        tx_id = f"tx_{uuid.uuid4().hex[:16]}"
        raw_msg = f'{src_ip} - - [{now}] "{method} {endpoint} HTTP/1.1" {status_code} {random.randint(120, 4096)} "{user_agent}" tx_id={tx_id} response_time_ms={latency}'

        return {
            "timestamp": now,
            "stream": "logs",
            "raw_log": raw_msg,
            "client_ip": src_ip,
            "http_method": method,
            "endpoint": endpoint,
            "status_code": status_code,
            "response_time_ms": latency,
            "tx_id": tx_id,
            "user_agent": user_agent,
            "is_simulated_attack": is_attack,
            "attack_type": attack_type if is_attack else "none"
        }

    @staticmethod
    def generate_auth_event(attack_prob: float = 0.08) -> Dict[str, Any]:
        """Generates SSO / Identity authentication event."""
        now = datetime.now(timezone.utc).isoformat()
        is_attack = random.random() < attack_prob
        
        emp = random.choice(EMPLOYEES)
        
        if is_attack:
            attack_type = random.choice(["credential_stuffing", "brute_force_single_ip", "impossible_travel"])
            if attack_type == "credential_stuffing":
                username = fake.user_name()
                src_ip = fake.ipv4_public()
                country = random.choice(COUNTRIES_SUSPICIOUS)
                status = "FAILURE"
                reason = "INVALID_CREDENTIALS"
                auth_factor = "PASSWORD"
            elif attack_type == "brute_force_single_ip":
                username = emp["user"] # Targeting specific employee
                src_ip = "185.220.101.5" # Attacker single Tor exit IP
                country = "RU"
                status = "FAILURE"
                reason = "INVALID_PASSWORD_ATTEMPT"
                auth_factor = "PASSWORD"
            else: # impossible_travel
                username = emp["user"]
                src_ip = fake.ipv4_public()
                country = random.choice(["SG", "JP", "AU", "BR"]) # Employee normally in US
                status = "SUCCESS"
                reason = "MFA_BYPASS_TOKEN_REPLAY"
                auth_factor = "OAUTH_REFRESH_TOKEN"
        else:
            attack_type = "none"
            username = emp["user"]
            src_ip = fake.ipv4_public()
            country = random.choice(COUNTRIES_BENIGN)
            # 98% success rate for benign users
            success = random.random() < 0.98
            status = "SUCCESS" if success else "FAILURE"
            reason = "SUCCESSFUL_AUTHENTICATION" if success else "TYPO_RETRY"
            auth_factor = "PASSWORD_AND_TOTP_MFA"

        raw_msg = f"AUTH_EVENT timestamp={now} user={username} src_ip={src_ip} country={country} factor={auth_factor} status={status} reason={reason}"

        return {
            "timestamp": now,
            "stream": "logins",
            "raw_log": raw_msg,
            "username": username,
            "source_ip": src_ip,
            "country_code": country,
            "auth_factor": auth_factor,
            "status": status,
            "reason": reason,
            "is_simulated_attack": is_attack,
            "attack_type": attack_type
        }

    @staticmethod
    def generate_email_event(attack_prob: float = 0.05) -> Dict[str, Any]:
        """Generates Email Security Gateway event."""
        now = datetime.now(timezone.utc).isoformat()
        is_attack = random.random() < attack_prob
        emp = random.choice(EMPLOYEES)
        
        if is_attack:
            attack_type = random.choice(["bec_wire_fraud", "spear_phishing_credential_harvest"])
            if attack_type == "bec_wire_fraud":
                sender = "ceo-urgent-request@payrah-executives-portal.com" # Typosquat
                subject = "URGENT: Revised Wire Details for Vendor Payout #8492"
                spf_pass = False
                dkim_pass = False
                dmarc_action = "QUARANTINE"
                links_count = 0
                has_attachment = True
                verdict = "SUSPICIOUS_PHISH"
            else:
                sender = "support@okta-verification-payrah.net"
                subject = "Action Required: Reset your SSO Credentials immediately"
                spf_pass = False
                dkim_pass = True
                dmarc_action = "REJECT"
                links_count = 2
                has_attachment = False
                verdict = "MALICIOUS_PHISH"
        else:
            attack_type = "none"
            sender = random.choice(["notifications@github.com", "billing@aws.amazon.com", "newsletter@fintechweekly.com"])
            subject = random.choice(["Daily Build Report", "Monthly AWS Invoice Summary", "Fintech Regulatory Digest"])
            spf_pass = True
            dkim_pass = True
            dmarc_action = "PASS"
            links_count = random.randint(1, 4)
            has_attachment = random.random() < 0.2
            verdict = "CLEAN"

        raw_msg = f"EMAIL_GATEWAY msg_id={uuid.uuid4()} sender={sender} recipient={emp['user']}@payrah.internal subject=\"{subject}\" spf={spf_pass} dkim={dkim_pass} dmarc={dmarc_action} verdict={verdict}"

        return {
            "timestamp": now,
            "stream": "emails",
            "raw_log": raw_msg,
            "sender": sender,
            "recipient": f"{emp['user']}@payrah.internal",
            "subject": subject,
            "spf_pass": spf_pass,
            "dkim_pass": dkim_pass,
            "dmarc_action": dmarc_action,
            "links_count": links_count,
            "has_attachment": has_attachment,
            "verdict": verdict,
            "is_simulated_attack": is_attack,
            "attack_type": attack_type
        }


class ReplayProducer:
    """Publishes security streams to the broker with rate control or batch replay."""

    def __init__(self, broker: Optional[StreamingBroker] = None):
        self.broker = broker or get_broker()

    def produce_flow_stream(self, count: int = 1000, target_eps: Optional[int] = None) -> int:
        topic = "payrah.network.flows"
        delay = (1.0 / target_eps) if target_eps and target_eps > 0 else 0
        for _ in range(count):
            event = SecurityDataGenerators.generate_flow_event()
            self.broker.publish(topic, event, key=event["source_ip"])
            if delay > 0:
                time.sleep(delay)
        return count

    def produce_app_logs_stream(self, count: int = 1000, target_eps: Optional[int] = None) -> int:
        topic = "payrah.app.logs"
        delay = (1.0 / target_eps) if target_eps and target_eps > 0 else 0
        for _ in range(count):
            event = SecurityDataGenerators.generate_api_log()
            self.broker.publish(topic, event, key=event["client_ip"])
            if delay > 0:
                time.sleep(delay)
        return count

    def produce_auth_stream(self, count: int = 1000, target_eps: Optional[int] = None) -> int:
        topic = "payrah.auth.logins"
        delay = (1.0 / target_eps) if target_eps and target_eps > 0 else 0
        for _ in range(count):
            event = SecurityDataGenerators.generate_auth_event()
            self.broker.publish(topic, event, key=event["username"])
            if delay > 0:
                time.sleep(delay)
        return count

    def produce_email_stream(self, count: int = 500, target_eps: Optional[int] = None) -> int:
        topic = "payrah.email.events"
        delay = (1.0 / target_eps) if target_eps and target_eps > 0 else 0
        for _ in range(count):
            event = SecurityDataGenerators.generate_email_event()
            self.broker.publish(topic, event, key=event["sender"])
            if delay > 0:
                time.sleep(delay)
        return count

    def produce_all(self, flow_count: int = 2000, log_count: int = 3000, auth_count: int = 2000, email_count: int = 1000) -> Dict[str, int]:
        c1 = self.produce_flow_stream(flow_count)
        c2 = self.produce_app_logs_stream(log_count)
        c3 = self.produce_auth_stream(auth_count)
        c4 = self.produce_email_stream(email_count)
        return {
            "payrah.network.flows": c1,
            "payrah.app.logs": c2,
            "payrah.auth.logins": c3,
            "payrah.email.events": c4,
            "total": c1 + c2 + c3 + c4
        }
