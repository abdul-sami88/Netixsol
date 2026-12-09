import io

from PIL import Image, ImageDraw

from app.seed import seed_vertical_for_org


def _signup(client, email: str, org_name: str, vertical: str = "boutique") -> dict:
    res = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "full_name": "Owner User",
            "password": "StrongPassword123!",
            "organization_name": org_name,
            "vertical": vertical,
            "currency": "USD",
        },
    )
    assert res.status_code == 201
    return res.json()


def _make_text_image(lines: list[str]) -> bytes:
    img = Image.new("RGB", (850, 60 + len(lines) * 34), color="white")
    draw = ImageDraw.Draw(img)
    y = 20
    for ln in lines:
        draw.text((20, y), ln, fill="black")
        y += 34
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_csv_import_mapping_dedup_and_commit(client):
    biz = _signup(client, "import.owner@example.com", "Import Boutique")
    headers = {"Authorization": f"Bearer {biz['access_token']}"}

    # Create one existing product to test duplicate detection
    client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "sku": "BTQ-001",
            "name": "Silk Tunic",
            "category": "Dresses",
            "price": 50.0,
            "cost": 30.0,
            "stock_qty": 10,
        },
    )

    csv_body = (
        "Item Code,Product Name,Department,MRP,Wholesale Cost,Qty On Hand\n"
        "BTQ-001,Silk Tunic,Dresses,55.00,32.00,5\n"
        "BTQ-002,Linen Scarf,Accessories,25.00,15.00,20\n"
        "BTQ-003,Invalid Item,Accessories,-5.00,2.00,10\n"
    )
    up_res = client.post(
        "/api/v1/catalog/import/spreadsheet",
        headers=headers,
        files={"file": ("catalog.csv", csv_body.encode("utf-8"), "text/csv")},
        data={"use_llm": "false"},
    )
    assert up_res.status_code == 200, up_res.text
    data = up_res.json()
    assert data["total_rows"] == 3
    assert data["duplicates_detected"] == 1
    assert data["invalid_rows"] == 1

    commit_res = client.post(
        "/api/v1/catalog/import/commit",
        headers=headers,
        json={"rows": data["rows"]},
    )
    assert commit_res.status_code == 200
    assert commit_res.json() == {"created": 1, "updated": 1, "skipped": 1}

    prods = client.get("/api/v1/products", headers=headers).json()
    silk = next(p for p in prods if p["sku"] == "BTQ-001")
    assert silk["stock_qty"] == 15
    assert silk["price"] == 55.0


def test_bill_extraction_confirm_updates_stock_and_isolated_from_other_tenant(client):
    biz_a = _signup(client, "bill.a@example.com", "Shop A")
    biz_b = _signup(client, "bill.b@example.com", "Shop B")
    headers_a = {"Authorization": f"Bearer {biz_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {biz_b['access_token']}"}

    bill_img = _make_text_image(
        [
            "Supplier: Metro Packaging",
            "Date: 2026-12-01",
            "Cotton Box   10   5.00   50.00",
            "Grand Total: 50.00",
        ]
    )
    ext = client.post(
        "/api/v1/bills/extract",
        headers=headers_b,
        files={"file": ("bill.png", bill_img, "image/png")},
        data={"use_llm": "false"},
    )
    assert ext.status_code == 200, ext.text
    bill_id = ext.json()["bill_id"]
    assert ext.json()["status"] == "pending_review"

    # Business A cannot confirm Business B's bill
    cross_confirm = client.post(f"/api/v1/bills/{bill_id}/confirm", headers=headers_a)
    assert cross_confirm.status_code == 404

    # Business B confirms its own bill -> stock updated/created & P&L reflects expense
    confirm = client.post(f"/api/v1/bills/{bill_id}/confirm", headers=headers_b)
    assert confirm.status_code == 200
    assert confirm.json()["status"] == "confirmed"

    pnl_b = client.get("/api/v1/analytics/pnl", headers=headers_b).json()
    assert pnl_b["confirmed_bills_expense"] >= 50.0
    pnl_a = client.get("/api/v1/analytics/pnl", headers=headers_a).json()
    assert pnl_a["confirmed_bills_expense"] == 0.0


def test_forecasting_rfm_and_recommendations_endpoints(client, db_session):
    biz = _signup(client, "intel.owner@example.com", "Intel Bakery", "bakery_grocery")
    headers = {"Authorization": f"Bearer {biz['access_token']}"}
    seed_vertical_for_org(db_session, org_id=biz["org_id"], vertical="bakery_grocery")

    fc = client.get("/api/v1/forecasts", headers=headers)
    assert fc.status_code == 200
    fc_data = fc.json()
    assert "seasonal_naive_wape" in fc_data["evaluation"]
    assert "ml_wape" in fc_data["evaluation"]
    assert len(fc_data["top_products"]) > 0

    seg = client.get("/api/v1/customers/segments", headers=headers)
    assert seg.status_code == 200
    assert seg.json()["total_customers"] >= 500

    rec = client.get("/api/v1/recommendations", headers=headers)
    assert rec.status_code == 200
    assert "precision_at_k_personalized" in rec.json()["evaluation"]
