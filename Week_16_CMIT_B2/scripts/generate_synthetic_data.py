"""CLI utility to seed all 3 synthetic retail businesses and measure onboarding time."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.database import Base, SessionLocal, engine, set_postgres_tenant_context
from app.models import Membership, OnboardingSession, Organization, User
from app.security import hash_password
from app.seed import seed_vertical_for_org

BUSINESSES = [
    ("owner@auraboutique.demo", "Zara Malik", "Aura & Thread Boutique", "boutique"),
    ("owner@techpulse.demo", "Hamza Tariq", "TechPulse Mobile & Accessories", "mobile_shop"),
    ("owner@goldencrumb.demo", "Nadia Hussain", "Golden Crumb Bakery & Mart", "bakery_grocery"),
]


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for email, full_name, org_name, vertical in BUSINESSES:
            existing = db.query(User).filter(User.email == email).first()
            if existing:
                print(f"[SKIP] {org_name} ({email}) already exists")
                continue

            t0 = time.perf_counter()
            user = User(email=email, full_name=full_name, password_hash=hash_password("DemoPass123!"))
            org = Organization(name=org_name, vertical=vertical, currency="USD")
            db.add_all([user, org])
            db.flush()
            set_postgres_tenant_context(db, org.id)

            db.add(Membership(org_id=org.id, user_id=user.id, role="owner"))
            session = OnboardingSession(
                org_id=org.id,
                status="in_progress",
                current_step=1,
                vertical_selected=vertical,
            )
            db.add(session)
            db.commit()

            counts = seed_vertical_for_org(db, org_id=org.id, vertical=vertical)
            elapsed = round(time.perf_counter() - t0, 3)
            set_postgres_tenant_context(db, org.id)
            session.status = "completed"
            session.current_step = 4
            session.duration_seconds = elapsed
            db.commit()
            print(f"[SEEDED] {org_name} ({vertical}): {counts} in {elapsed}s")
    finally:
        db.close()


if __name__ == "__main__":
    main()
