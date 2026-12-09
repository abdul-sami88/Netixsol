import csv
import difflib
import io
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from openpyxl import load_workbook
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Product
from app.security import AuthContext, require_roles
from app.services.document_ai import extract_price_list_from_image, map_columns

router = APIRouter(prefix="/api/v1/catalog/import", tags=["catalog-import"])


class StagedProductRow(BaseModel):
    sku: str
    name: str
    category: str = "General"
    price: float
    cost: float = 0.0
    stock_qty: int = 0
    action: str = "create"  # create | update | skip
    duplicate_of_id: str | None = None
    validation_errors: list[str] = Field(default_factory=list)


class CommitImportRequest(BaseModel):
    rows: list[StagedProductRow]


def _validate_and_detect_duplicates(
    db: Session, org_id: str, raw_rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    existing = db.query(Product).filter(Product.org_id == org_id).all()
    by_sku = {p.sku.strip().lower(): p for p in existing}
    by_name = {p.name.strip().lower(): p for p in existing}
    existing_names = list(by_name.keys())

    staged: list[dict[str, Any]] = []
    seen_skus: set[str] = set()

    for idx, row in enumerate(raw_rows, start=1):
        sku = str(row.get("sku") or f"IMP-{idx:04d}").strip()
        name = str(row.get("name") or "").strip()
        category = str(row.get("category") or "General").strip() or "General"
        errors: list[str] = []

        try:
            price = float(row.get("price", 0))
        except (TypeError, ValueError):
            price = -1.0
            errors.append("Invalid price")
        try:
            cost = float(row.get("cost", round(max(price, 0) * 0.7, 2)))
        except (TypeError, ValueError):
            cost = 0.0
        try:
            stock_qty = int(float(row.get("stock_qty", 0)))
        except (TypeError, ValueError):
            stock_qty = -1
            errors.append("Invalid stock_qty")

        if not name:
            errors.append("Missing product name")
        if price <= 0:
            errors.append("Price must be > 0")
        if cost < 0:
            errors.append("Cost must be >= 0")
        if stock_qty < 0:
            errors.append("Stock quantity must be >= 0")

        dup_id: str | None = None
        action = "create"
        sku_low = sku.lower()
        name_low = name.lower()

        if sku_low in by_sku:
            dup_id = by_sku[sku_low].id
            action = "update"
        elif name_low in by_name:
            dup_id = by_name[name_low].id
            action = "update"
        elif name_low and existing_names:
            close = difflib.get_close_matches(name_low, existing_names, n=1, cutoff=0.88)
            if close:
                dup_id = by_name[close[0]].id
                action = "update"

        if sku_low in seen_skus:
            errors.append(f"Duplicate SKU '{sku}' in upload batch")
        seen_skus.add(sku_low)

        if errors:
            action = "skip"

        staged.append(
            {
                "sku": sku,
                "name": name,
                "category": category,
                "price": round(max(price, 0.0), 2),
                "cost": round(max(cost, 0.0), 2),
                "stock_qty": max(stock_qty, 0),
                "action": action,
                "duplicate_of_id": dup_id,
                "validation_errors": errors,
            }
        )
    return staged


@router.post("/spreadsheet")
async def import_spreadsheet(
    file: UploadFile = File(...),
    use_llm: bool = Form(default=False),
    auth: AuthContext = Depends(require_roles("owner", "manager")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    content = await file.read()
    filename = (file.filename or "").lower()

    if filename.endswith(".csv"):
        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        headers = list(reader.fieldnames or [])
        raw_records = list(reader)
    elif filename.endswith(".xlsx"):
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        headers = [str(c or "").strip() for c in next(rows_iter, [])]
        raw_records = [
            {headers[i]: row[i] for i in range(min(len(headers), len(row)))}
            for row in rows_iter
            if any(cell is not None for cell in row)
        ]
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Upload .csv or .xlsx",
        )

    mapping = map_columns(headers, use_llm=use_llm)
    normalized: list[dict[str, Any]] = []
    for rec in raw_records:
        item = {target: rec.get(orig) for orig, target in mapping.items()}
        normalized.append(item)

    staged = _validate_and_detect_duplicates(db, auth.org_id, normalized)
    return {
        "column_mapping": mapping,
        "total_rows": len(staged),
        "duplicates_detected": sum(1 for r in staged if r["duplicate_of_id"]),
        "invalid_rows": sum(1 for r in staged if r["validation_errors"]),
        "rows": staged,
    }


@router.post("/image")
async def import_price_list_image(
    file: UploadFile = File(...),
    use_llm: bool = Form(default=False),
    auth: AuthContext = Depends(require_roles("owner", "manager")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    image_bytes = await file.read()
    extracted = extract_price_list_from_image(image_bytes, use_llm=use_llm)
    staged = _validate_and_detect_duplicates(db, auth.org_id, extracted["items"])
    return {
        "provider": extracted["provider"],
        "raw_text": extracted["raw_text"],
        "total_rows": len(staged),
        "duplicates_detected": sum(1 for r in staged if r["duplicate_of_id"]),
        "rows": staged,
    }


@router.post("/commit")
async def commit_catalog_import(
    payload: CommitImportRequest,
    auth: AuthContext = Depends(require_roles("owner", "manager")),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    created = 0
    updated = 0
    skipped = 0

    for row in payload.rows:
        if row.action == "skip" or row.validation_errors or row.price <= 0 or not row.name.strip():
            skipped += 1
            continue

        if row.action == "update" and row.duplicate_of_id:
            existing = (
                db.query(Product)
                .filter(Product.id == row.duplicate_of_id, Product.org_id == auth.org_id)
                .first()
            )
            if existing:
                existing.name = row.name.strip()
                existing.category = row.category.strip() or existing.category
                existing.price = round(row.price, 2)
                existing.cost = round(row.cost, 2)
                existing.stock_qty += max(0, row.stock_qty)
                updated += 1
                continue

        db.add(
            Product(
                org_id=auth.org_id,
                sku=row.sku.strip(),
                name=row.name.strip(),
                category=row.category.strip() or "General",
                price=round(row.price, 2),
                cost=round(row.cost, 2),
                stock_qty=max(0, row.stock_qty),
            )
        )
        created += 1

    db.commit()
    return {"created": created, "updated": updated, "skipped": skipped}
