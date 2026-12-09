import difflib
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Bill, Product, Sale, SaleItem
from app.security import AuthContext, get_current_auth, require_roles
from app.services.document_ai import extract_bill_from_image

router = APIRouter(prefix="/api/v1", tags=["bookkeeping"])


class BillLineItemIn(BaseModel):
    name: str
    qty: int
    unit_cost: float
    line_total: float


class ConfirmBillRequest(BaseModel):
    supplier: str | None = None
    items: list[BillLineItemIn] | None = None
    grand_total: float | None = None
    create_missing_products: bool = True


@router.post("/bills/extract")
async def extract_supplier_bill(
    file: UploadFile = File(...),
    use_llm: bool = Form(default=False),
    auth: AuthContext = Depends(require_roles("owner", "manager")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    image_bytes = await file.read()
    extracted = extract_bill_from_image(image_bytes, use_llm=use_llm)

    try:
        due_dt = datetime.fromisoformat(extracted["bill_date"]).replace(tzinfo=timezone.utc)
    except ValueError:
        due_dt = datetime.now(timezone.utc)

    bill = Bill(
        org_id=auth.org_id,
        vendor_name=extracted["supplier"],
        category="Inventory",
        amount=extracted["grand_total"],
        status="pending_review",
        items_json=json.dumps(extracted["items"]),
        due_date=due_dt,
    )
    db.add(bill)
    db.commit()
    db.refresh(bill)

    return {
        "bill_id": bill.id,
        "status": bill.status,
        "provider": extracted["provider"],
        "supplier": bill.vendor_name,
        "bill_date": extracted["bill_date"],
        "items": extracted["items"],
        "computed_total": extracted["computed_total"],
        "grand_total": bill.amount,
        "math_valid": extracted["math_valid"],
        "math_diff": extracted["math_diff"],
        "warnings": extracted["warnings"],
    }


@router.post("/bills/{bill_id}/confirm")
async def confirm_supplier_bill(
    bill_id: str,
    payload: ConfirmBillRequest | None = None,
    auth: AuthContext = Depends(require_roles("owner", "manager")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bill = db.query(Bill).filter(Bill.id == bill_id, Bill.org_id == auth.org_id).first()
    if bill is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bill not found")

    if bill.status == "confirmed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bill is already confirmed and stock was updated",
        )

    if payload and payload.supplier:
        bill.vendor_name = payload.supplier
    if payload and payload.items is not None:
        items = [it.model_dump() for it in payload.items]
        bill.items_json = json.dumps(items)
    else:
        items = json.loads(bill.items_json) if bill.items_json else []

    if payload and payload.grand_total is not None:
        bill.amount = round(payload.grand_total, 2)

    existing_products = db.query(Product).filter(Product.org_id == auth.org_id).all()
    by_name = {p.name.strip().lower(): p for p in existing_products}
    existing_names = list(by_name.keys())

    stock_updated = 0
    products_created = 0
    create_missing = payload.create_missing_products if payload else True

    for it in items:
        item_name = str(it.get("name", "")).strip()
        qty = max(0, int(it.get("qty", 0)))
        unit_cost = max(0.0, float(it.get("unit_cost", 0.0)))
        if not item_name or qty <= 0:
            continue

        low = item_name.lower()
        target = by_name.get(low)
        if target is None and existing_names:
            close = difflib.get_close_matches(low, existing_names, n=1, cutoff=0.82)
            if close:
                target = by_name[close[0]]

        if target is not None:
            target.stock_qty += qty
            if unit_cost > 0:
                target.cost = round(unit_cost, 2)
            stock_updated += 1
        elif create_missing:
            new_prod = Product(
                org_id=auth.org_id,
                sku=f"BILL-{len(existing_products) + products_created + 1:04d}",
                name=item_name,
                category="Inventory",
                price=round(unit_cost * 1.35 if unit_cost > 0 else 10.0, 2),
                cost=round(unit_cost, 2),
                stock_qty=qty,
            )
            db.add(new_prod)
            by_name[low] = new_prod
            existing_names.append(low)
            products_created += 1

    bill.status = "confirmed"
    db.commit()

    return {
        "bill_id": bill.id,
        "status": bill.status,
        "supplier": bill.vendor_name,
        "amount": bill.amount,
        "stock_updated_products": stock_updated,
        "products_created": products_created,
    }


@router.get("/analytics/pnl")
async def get_simple_pnl(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    total_revenue = float(
        db.query(func.coalesce(func.sum(Sale.total_amount), 0.0))
        .filter(Sale.org_id == auth.org_id)
        .scalar()
        or 0.0
    )

    cogs_rows = (
        db.query(SaleItem.quantity, Product.cost)
        .join(Product, Product.id == SaleItem.product_id)
        .filter(SaleItem.org_id == auth.org_id)
        .all()
    )
    estimated_cogs = sum(float(qty) * float(cost) for qty, cost in cogs_rows)

    confirmed_bills = float(
        db.query(func.coalesce(func.sum(Bill.amount), 0.0))
        .filter(Bill.org_id == auth.org_id, Bill.status.in_(["paid", "confirmed"]))
        .scalar()
        or 0.0
    )
    pending_bills = float(
        db.query(func.coalesce(func.sum(Bill.amount), 0.0))
        .filter(Bill.org_id == auth.org_id, Bill.status.in_(["pending", "pending_review"]))
        .scalar()
        or 0.0
    )

    gross_profit = total_revenue - estimated_cogs
    net_profit = gross_profit - confirmed_bills
    net_margin_pct = (net_profit / total_revenue * 100.0) if total_revenue > 0 else 0.0

    return {
        "org_id": auth.org_id,
        "total_revenue": round(total_revenue, 2),
        "estimated_cogs": round(estimated_cogs, 2),
        "gross_profit": round(gross_profit, 2),
        "confirmed_bills_expense": round(confirmed_bills, 2),
        "pending_bills_amount": round(pending_bills, 2),
        "net_profit": round(net_profit, 2),
        "net_margin_pct": round(net_margin_pct, 2),
    }
