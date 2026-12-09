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
    assert res.status_code == 201, res.text
    return res.json()


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_business_a_cannot_see_or_mutate_business_b_data(client):
    biz_a = _signup(client, "owner.a@example.com", "Aura Boutique", "boutique")
    biz_b = _signup(client, "owner.b@example.com", "TechPulse Mobile", "mobile_shop")

    headers_a = _headers(biz_a["access_token"])
    headers_b = _headers(biz_b["access_token"])

    # Business B creates private product, customer, sale, and bill
    prod_b = client.post(
        "/api/v1/products",
        headers=headers_b,
        json={
            "sku": "MOB-PRIV-1",
            "name": "Secret Flagship Phone",
            "category": "Smartphones",
            "price": 999.0,
            "cost": 750.0,
            "stock_qty": 15,
        },
    )
    assert prod_b.status_code == 201
    prod_b_id = prod_b.json()["id"]

    cust_b = client.post(
        "/api/v1/customers",
        headers=headers_b,
        json={
            "name": "VIP Customer B",
            "phone": "+92-300-9999999",
            "email": "vip.b@example.com",
        },
    )
    assert cust_b.status_code == 201
    cust_b_id = cust_b.json()["id"]

    sale_b = client.post(
        "/api/v1/sales",
        headers=headers_b,
        json={"customer_id": cust_b_id, "product_id": prod_b_id, "quantity": 1},
    )
    assert sale_b.status_code == 201

    bill_b = client.post(
        "/api/v1/bills",
        headers=headers_b,
        json={
            "vendor_name": "Confidential Distributor",
            "category": "Inventory",
            "amount": 5000.0,
            "status": "pending",
        },
    )
    assert bill_b.status_code == 201

    # Business A lists all endpoints -> must see ZERO of Business B's records
    assert client.get("/api/v1/products", headers=headers_a).json() == []
    assert client.get("/api/v1/customers", headers=headers_a).json() == []
    assert client.get("/api/v1/sales", headers=headers_a).json() == []
    assert client.get("/api/v1/bills", headers=headers_a).json() == []

    # Business A tries direct ID lookups & deletes against Business B's IDs -> 404
    assert client.get(f"/api/v1/products/{prod_b_id}", headers=headers_a).status_code == 404
    assert client.delete(f"/api/v1/products/{prod_b_id}", headers=headers_a).status_code == 404
    assert client.get(f"/api/v1/customers/{cust_b_id}", headers=headers_a).status_code == 404

    # Business A cannot create a sale referencing Business B's product
    cross_sale = client.post(
        "/api/v1/sales",
        headers=headers_a,
        json={"product_id": prod_b_id, "quantity": 1},
    )
    assert cross_sale.status_code == 404

    # Business A dashboard summary remains isolated at 0
    summary_a = client.get("/api/v1/dashboard/summary", headers=headers_a).json()
    assert summary_a["org_id"] == biz_a["org_id"]
    assert summary_a["products_count"] == 0
    assert summary_a["customers_count"] == 0
    assert summary_a["sales_count"] == 0
    assert summary_a["bills_count"] == 0

    # Business B still owns its intact data
    assert len(client.get("/api/v1/products", headers=headers_b).json()) == 1
    assert len(client.get("/api/v1/customers", headers=headers_b).json()) == 1


def test_rbac_staff_restrictions_and_org_isolation(client):
    owner = _signup(client, "owner.bakery@example.com", "Golden Crumb", "bakery_grocery")
    owner_headers = _headers(owner["access_token"])

    # Owner invites a staff member
    add_res = client.post(
        "/api/v1/org/members",
        headers=owner_headers,
        json={
            "email": "cashier.bakery@example.com",
            "full_name": "Shift Cashier",
            "password": "CashierPass123!",
            "role": "staff",
        },
    )
    assert add_res.status_code == 201

    staff_login = client.post(
        "/api/v1/auth/login",
        json={"email": "cashier.bakery@example.com", "password": "CashierPass123!"},
    )
    assert staff_login.status_code == 200
    staff_data = staff_login.json()
    assert staff_data["role"] == "staff"
    assert staff_data["org_id"] == owner["org_id"]

    staff_headers = _headers(staff_data["access_token"])

    # Staff cannot create products, bills, or invite members
    assert (
        client.post(
            "/api/v1/products",
            headers=staff_headers,
            json={
                "sku": "BKR-1",
                "name": "Sourdough",
                "category": "Bread",
                "price": 5.0,
                "cost": 2.0,
                "stock_qty": 10,
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/bills",
            headers=staff_headers,
            json={"vendor_name": "Flour Mill", "category": "Inventory", "amount": 200.0},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/org/members",
            headers=staff_headers,
            json={
                "email": "rogue.bakery@example.com",
                "full_name": "Rogue",
                "password": "Password123!",
                "role": "manager",
            },
        ).status_code
        == 403
    )
