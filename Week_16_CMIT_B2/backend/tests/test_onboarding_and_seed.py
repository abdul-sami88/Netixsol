from datetime import timezone

import pytest

from app.models import Sale


@pytest.mark.parametrize(
    ("vertical", "org_name"),
    [
        ("boutique", "Aura & Thread Boutique"),
        ("mobile_shop", "TechPulse Mobile & Accessories"),
        ("bakery_grocery", "Golden Crumb Bakery & Mart"),
    ],
)
def test_onboarding_wizard_and_synthetic_data_volumes(client, db_session, vertical, org_name):
    email = f"owner.{vertical}@example.com"
    signup = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "full_name": "Demo Owner",
            "password": "DemoPassword123!",
            "organization_name": org_name,
            "vertical": vertical,
            "currency": "USD",
        },
    )
    assert signup.status_code == 201
    token = signup.json()["access_token"]
    org_id = signup.json()["org_id"]
    headers = {"Authorization": f"Bearer {token}"}

    # Step 1: Start onboarding timer
    start_res = client.post(
        "/api/v1/onboarding/start", headers=headers, json={"vertical": vertical}
    )
    assert start_res.status_code == 200
    assert start_res.json()["status"] == "in_progress"
    assert start_res.json()["started_at"] is not None

    # Step 2: Confirm business profile
    prof_res = client.post(
        "/api/v1/onboarding/profile",
        headers=headers,
        json={"organization_name": org_name, "vertical": vertical, "currency": "USD"},
    )
    assert prof_res.status_code == 200
    assert prof_res.json()["current_step"] == 2

    # Step 3: Seed synthetic data
    seed_res = client.post("/api/v1/onboarding/seed", headers=headers)
    assert seed_res.status_code == 200
    counts = seed_res.json()
    assert counts["products_created"] >= 100
    assert counts["customers_created"] >= 500
    assert counts["sales_created"] >= 500
    assert counts["bills_created"] >= 30

    # Step 4: Complete onboarding and verify measured duration
    complete_res = client.post("/api/v1/onboarding/complete", headers=headers)
    assert complete_res.status_code == 200
    done = complete_res.json()
    assert done["status"] == "completed"
    assert done["duration_seconds"] is not None
    assert 0.0 <= done["duration_seconds"] < 30.0

    # Verify 6-month span of sales in DB
    sales = db_session.query(Sale).filter(Sale.org_id == org_id).all()
    dates = [
        s.sold_at.replace(tzinfo=timezone.utc) if s.sold_at.tzinfo is None else s.sold_at
        for s in sales
    ]
    span_days = (max(dates) - min(dates)).days
    assert span_days >= 170

    # Verify dashboard summary matches seeded data
    summary = client.get("/api/v1/dashboard/summary", headers=headers).json()
    assert summary["products_count"] >= 100
    assert summary["customers_count"] >= 500
    assert summary["bills_count"] >= 30
    assert summary["total_revenue"] > 0
