import base64
import difflib
import io
import json
import os
import re
from typing import Any

import httpx
import pytesseract
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from app.config import settings

if os.path.exists(settings.tesseract_cmd):
    pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd

CANONICAL_PRODUCT_FIELDS = ("sku", "name", "category", "price", "cost", "stock_qty")

COLUMN_ALIASES: dict[str, list[str]] = {
    "sku": ["sku", "code", "item_code", "product_code", "barcode", "id", "item no"],
    "name": ["name", "product", "product_name", "item", "item_name", "title", "description"],
    "category": ["category", "cat", "dept", "department", "group", "type"],
    "price": ["price", "mrp", "retail_price", "selling_price", "sell_price", "rate", "unit_price"],
    "cost": ["cost", "cost_price", "wholesale", "purchase_price", "buy_price", "unit_cost"],
    "stock_qty": ["stock", "stock_qty", "qty", "quantity", "on_hand", "inventory", "units"],
}


def preprocess_image_for_ocr(image_bytes: bytes) -> Image.Image:
    """Enhance blurry/low-contrast shop photos for Tesseract OCR."""
    img = Image.open(io.BytesIO(image_bytes)).convert("L")
    w, h = img.size
    if w < 1000:
        scale = 2
        img = img.resize((w * scale, h * scale), Image.Resampling.BICUBIC)
    img = ImageOps.autocontrast(img, cutoff=1)
    img = img.filter(ImageFilter.SHARPEN)
    img = ImageEnhance.Contrast(img).enhance(1.6)
    return img


def run_local_ocr(image_bytes: bytes) -> str:
    """Run Tesseract OCR on preprocessed image bytes."""
    img = preprocess_image_for_ocr(image_bytes)
    return pytesseract.image_to_string(img, config="--psm 6")


def _call_groq_json(prompt: str, timeout: float = 15.0) -> dict[str, Any] | None:
    if not settings.groq_api_key:
        return None
    try:
        resp = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            json={
                "model": "llama-3.1-8b-instant",
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
                "temperature": 0.0,
            },
            timeout=timeout,
        )
        if resp.status_code == 200:
            content = resp.json()["choices"][0]["message"]["content"]
            return json.loads(content)
    except Exception:
        return None
    return None


def _call_gemini_vision_json(
    image_bytes: bytes, prompt: str, mime_type: str = "image/png", timeout: float = 20.0
) -> dict[str, Any] | None:
    if not settings.gemini_api_key:
        return None
    try:
        b64 = base64.b64encode(image_bytes).decode("ascii")
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.0-flash:generateContent?key={settings.gemini_api_key}"
        )
        resp = httpx.post(
            url,
            json={
                "contents": [
                    {
                        "parts": [
                            {"text": prompt},
                            {"inline_data": {"mime_type": mime_type, "data": b64}},
                        ]
                    }
                ],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.0},
            },
            timeout=timeout,
        )
        if resp.status_code == 200:
            text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)
    except Exception:
        return None
    return None


def map_columns(headers: list[str], use_llm: bool = False) -> dict[str, str]:
    """Map arbitrary CSV/Excel headers -> canonical product fields."""
    if use_llm and settings.groq_api_key:
        prompt = (
            "Map these spreadsheet headers to canonical keys "
            f"{list(CANONICAL_PRODUCT_FIELDS)}. "
            "Return JSON object {original_header: canonical_key} only for matching columns.\n"
            f"Headers: {headers}"
        )
        llm_map = _call_groq_json(prompt)
        if isinstance(llm_map, dict):
            cleaned = {
                k: v for k, v in llm_map.items() if k in headers and v in CANONICAL_PRODUCT_FIELDS
            }
            if cleaned:
                return cleaned

    mapping: dict[str, str] = {}
    used_targets: set[str] = set()
    for h in headers:
        norm = re.sub(r"[^a-z0-9]+", "_", h.strip().lower()).strip("_")
        matched: str | None = None
        for target, aliases in COLUMN_ALIASES.items():
            if target in used_targets:
                continue
            if norm in aliases or any(alias == norm for alias in aliases):
                matched = target
                break
        if matched is None:
            all_aliases = {
                alias: target
                for target, aliases in COLUMN_ALIASES.items()
                if target not in used_targets
                for alias in aliases
            }
            close = difflib.get_close_matches(norm, list(all_aliases.keys()), n=1, cutoff=0.72)
            if close:
                matched = all_aliases[close[0]]
        if matched:
            mapping[h] = matched
            used_targets.add(matched)
    return mapping


def parse_price_list_text(raw_text: str) -> list[dict[str, Any]]:
    """Parse OCR text of a shop price list into structured product candidates."""
    items: list[dict[str, Any]] = []
    idx = 1
    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line or len(line) < 4:
            continue
        low = line.lower()
        if any(hdr in low for hdr in ("price list", "item", "product", "sku", "rate", "---")):
            if not re.search(r"\d+\.\d{2}|\$\d+", line):
                continue

        # Extract trailing numeric columns (price [cost] [stock]) from end of line
        cleaned = re.sub(r"[|,;]+", "  ", line)
        tail_m = re.search(
            r"^(.*?)\s+\$?(\d+\.\d{1,2})(?:\s+\$?(\d+(?:\.\d{1,2})?))?(?:\s+(\d+))?$",
            cleaned,
        )
        if not tail_m:
            continue
        left = tail_m.group(1).strip()
        if len(left) < 2:
            continue

        sku_match = re.match(r"^([A-Z]{2,5}[- ]\d{2,6})\s+(.+)$", left)
        if sku_match:
            sku = sku_match.group(1).replace(" ", "-")
            name = sku_match.group(2).strip()
        else:
            sku = f"OCR-{idx:04d}"
            name = left

        price = float(tail_m.group(2))
        col2 = float(tail_m.group(3)) if tail_m.group(3) else None
        col3 = int(float(tail_m.group(4))) if tail_m.group(4) else None
        if col2 is not None and col2 <= price:
            cost = col2
            stock = col3 if col3 is not None else 10
        elif col2 is not None:
            cost = round(price * 0.7, 2)
            stock = int(col2)
        else:
            cost = round(price * 0.7, 2)
            stock = 10

        items.append(
            {
                "sku": sku,
                "name": name,
                "category": "General",
                "price": round(price, 2),
                "cost": round(cost, 2),
                "stock_qty": max(0, stock),
            }
        )
        idx += 1
    return items


def extract_price_list_from_image(image_bytes: bytes, use_llm: bool = False) -> dict[str, Any]:
    """Extract products from a price-list image via Tesseract OCR (+ optional Vision/LLM)."""
    if use_llm and settings.gemini_api_key:
        gem = _call_gemini_vision_json(
            image_bytes,
            "Extract all products from this price list image as JSON: "
            '{"items": [{"sku": str, "name": str, "category": str, '
            '"price": float, "cost": float, "stock_qty": int}]}',
        )
        if gem and isinstance(gem.get("items"), list) and gem["items"]:
            return {"provider": "gemini_vision", "raw_text": "", "items": gem["items"]}

    raw_text = run_local_ocr(image_bytes)
    if use_llm and settings.groq_api_key and raw_text.strip():
        groq_res = _call_groq_json(
            "Parse this OCR text from a shop price list into JSON "
            '{"items": [{"sku": str, "name": str, "category": str, '
            '"price": float, "cost": float, "stock_qty": int}]}.\n'
            f"OCR:\n{raw_text}"
        )
        if groq_res and isinstance(groq_res.get("items"), list) and groq_res["items"]:
            return {"provider": "tesseract+groq", "raw_text": raw_text, "items": groq_res["items"]}

    items = parse_price_list_text(raw_text)
    return {"provider": "tesseract_local", "raw_text": raw_text, "items": items}


def parse_bill_text(raw_text: str) -> dict[str, Any]:
    """Parse OCR text of a supplier bill into supplier, date, items, and validated total."""
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    supplier = "Unknown Supplier"
    bill_date = "2026-12-01"
    grand_total: float | None = None
    items: list[dict[str, Any]] = []

    for ln in lines:
        sup_m = re.search(r"(?:supplier|vendor|from)\s*[:\-]\s*(.+)", ln, re.IGNORECASE)
        if sup_m:
            supplier = sup_m.group(1).strip()
            continue

        date_m = re.search(r"(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})", ln)
        if date_m and "date" in ln.lower():
            raw_d = date_m.group(1)
            if "/" in raw_d:
                dd, mm, yyyy = raw_d.split("/")
                bill_date = f"{yyyy}-{mm}-{dd}"
            else:
                bill_date = raw_d
            continue

        tot_m = re.search(
            r"(?:grand\s*total|total\s*amount|total)\s*[:\-]?\s*\$?(\d+(?:\.\d{1,2})?)",
            ln,
            re.IGNORECASE,
        )
        if tot_m:
            grand_total = float(tot_m.group(1))
            continue

        # Line item pattern: "Product Name   qty   unit_cost   line_total"
        # Or "Product Name x 10 @ 12.50 = 125.00"
        item_m = re.match(
            r"^([A-Za-z][A-Za-z0-9\s\-/&]{1,50}?)\s+(\d+)\s+\$?(\d+(?:\.\d{1,2})?)\s+\$?(\d+(?:\.\d{1,2})?)$",
            ln,
        )
        if item_m:
            name = item_m.group(1).strip()
            qty = int(item_m.group(2))
            unit_cost = float(item_m.group(3))
            line_total = float(item_m.group(4))
            items.append(
                {
                    "name": name,
                    "qty": qty,
                    "unit_cost": round(unit_cost, 2),
                    "line_total": round(line_total, 2),
                }
            )

    if supplier == "Unknown Supplier" and lines:
        supplier = re.sub(r"^(INVOICE|BILL)\s*[:\-]?\s*", "", lines[0], flags=re.IGNORECASE).strip()

    computed_total = round(sum(it["qty"] * it["unit_cost"] for it in items), 2)
    if grand_total is None:
        grand_total = computed_total

    math_diff = round(abs(computed_total - grand_total), 2)
    math_valid = math_diff <= 0.50 and len(items) > 0
    warnings: list[str] = []
    if not items:
        warnings.append("No line items detected; manual review required.")
    if not math_valid and items:
        warnings.append(
            f"Total mismatch: computed {computed_total:.2f} vs bill total {grand_total:.2f}"
        )

    return {
        "supplier": supplier,
        "bill_date": bill_date,
        "items": items,
        "computed_total": computed_total,
        "grand_total": round(grand_total, 2),
        "math_valid": math_valid,
        "math_diff": math_diff,
        "warnings": warnings,
    }


def extract_bill_from_image(image_bytes: bytes, use_llm: bool = False) -> dict[str, Any]:
    """Extract supplier bill fields from image via Tesseract OCR (+ optional Vision/LLM)."""
    if use_llm and settings.gemini_api_key:
        gem = _call_gemini_vision_json(
            image_bytes,
            "Extract supplier bill as JSON: "
            '{"supplier": str, "bill_date": "YYYY-MM-DD", '
            '"items": [{"name": str, "qty": int, "unit_cost": float, "line_total": float}], '
            '"grand_total": float}',
        )
        if gem and isinstance(gem.get("items"), list) and gem["items"]:
            computed = round(sum(i["qty"] * i["unit_cost"] for i in gem["items"]), 2)
            gt = float(gem.get("grand_total", computed))
            diff = round(abs(computed - gt), 2)
            return {
                "provider": "gemini_vision",
                "raw_text": "",
                "supplier": gem.get("supplier", "Unknown Supplier"),
                "bill_date": gem.get("bill_date", "2026-12-01"),
                "items": gem["items"],
                "computed_total": computed,
                "grand_total": round(gt, 2),
                "math_valid": diff <= 0.50,
                "math_diff": diff,
                "warnings": [] if diff <= 0.50 else [f"Total mismatch: {computed:.2f} vs {gt:.2f}"],
            }

    raw_text = run_local_ocr(image_bytes)
    parsed = parse_bill_text(raw_text)
    return {"provider": "tesseract_local", "raw_text": raw_text, **parsed}
