"""Day 2 Accuracy & Model Evaluation Benchmark.

Measures:
1. Price-list photo extraction accuracy across 10 synthetic images (Tesseract OCR).
2. Supplier bill extraction field accuracy across 30 synthetic documents (Tesseract OCR).
3. Demand forecasting WAPE (Seasonal Naive vs. HistGradientBoostingRegressor).
4. Recommendation Precision@5 (Personalized co-purchase vs. Popularity baseline).
"""

import io
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.seed import seed_vertical_for_org
from app.services.document_ai import extract_bill_from_image, extract_price_list_from_image
from app.services.forecasting import compute_demand_forecasts
from app.services.recommendations import compute_recommendations_and_eval


def _load_font(size: int = 22) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    for candidate in (
        r"C:\Windows\Fonts\consola.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ):
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def _render_lines_image(lines: list[str], blur: float = 0.0) -> bytes:
    font = _load_font(22)
    img = Image.new("RGB", (920, 80 + len(lines) * 38), color="white")
    draw = ImageDraw.Draw(img)
    y = 30
    for ln in lines:
        draw.text((30, y), ln, fill="black", font=font)
        y += 38
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def benchmark_price_lists(n: int = 10) -> dict[str, float]:
    rng = random.Random(101)
    total_items = 0
    matched_items = 0
    price_matches = 0

    for i in range(n):
        expected = []
        lines = ["PRICE LIST"]
        for j in range(1, 5):
            name = f"Item {i + 1}-{j}"
            price = round(rng.uniform(10.0, 95.0), 2)
            cost = round(price * 0.7, 2)
            stock = rng.randint(5, 40)
            sku = f"TST-{i + 1:02d}{j:02d}"
            expected.append((sku, name, price))
            lines.append(f"{sku}  {name}  {price:.2f}  {cost:.2f}  {stock}")

        blur = 0.7 if i % 3 == 0 else 0.0
        img_bytes = _render_lines_image(lines, blur=blur)
        res = extract_price_list_from_image(img_bytes, use_llm=False)
        extracted = res["items"]

        total_items += len(expected)
        for sku, name, price in expected:
            hit = next(
                (it for it in extracted if it["sku"] == sku or name.lower() in it["name"].lower()),
                None,
            )
            if hit:
                matched_items += 1
                if abs(float(hit["price"]) - price) <= 0.05:
                    price_matches += 1

    return {
        "photos_tested": n,
        "total_items": total_items,
        "item_recall_pct": round(matched_items / total_items * 100, 2),
        "price_accuracy_pct": round(price_matches / total_items * 100, 2),
    }


def benchmark_supplier_bills(n: int = 30) -> dict[str, float]:
    rng = random.Random(202)
    supplier_hits = 0
    date_hits = 0
    total_hits = 0
    math_valid_hits = 0
    total_items = 0
    item_hits = 0

    vendors = ["Lahore Silk Mills", "Apex Mobile Supply", "Golden Flour Mills", "Metro Packaging"]
    for i in range(n):
        vendor = vendors[i % len(vendors)]
        bill_date = f"2026-11-{(i % 28) + 1:02d}"
        items = []
        for j in range(1, 4):
            name = f"SupplyItem {j}"
            qty = rng.randint(2, 12)
            unit_cost = round(rng.uniform(8.0, 45.0), 2)
            line_total = round(qty * unit_cost, 2)
            items.append((name, qty, unit_cost, line_total))

        grand_total = round(sum(x[3] for x in items), 2)
        lines = [
            f"Supplier: {vendor}",
            f"Date: {bill_date}",
            *[f"{nm}   {q}   {uc:.2f}   {lt:.2f}" for nm, q, uc, lt in items],
            f"Grand Total: {grand_total:.2f}",
        ]
        blur = 0.6 if i % 4 == 0 else 0.0
        img_bytes = _render_lines_image(lines, blur=blur)
        res = extract_bill_from_image(img_bytes, use_llm=False)

        if vendor.lower() in res["supplier"].lower():
            supplier_hits += 1
        if res["bill_date"] == bill_date:
            date_hits += 1
        if abs(float(res["grand_total"]) - grand_total) <= 0.10:
            total_hits += 1
        if res["math_valid"]:
            math_valid_hits += 1

        total_items += len(items)
        for nm, q, _, _ in items:
            if any(nm.lower() in it["name"].lower() and it["qty"] == q for it in res["items"]):
                item_hits += 1

    return {
        "bills_tested": n,
        "supplier_accuracy_pct": round(supplier_hits / n * 100, 2),
        "date_accuracy_pct": round(date_hits / n * 100, 2),
        "grand_total_accuracy_pct": round(total_hits / n * 100, 2),
        "math_validation_pass_pct": round(math_valid_hits / n * 100, 2),
        "line_item_accuracy_pct": round(item_hits / total_items * 100, 2),
    }


def benchmark_ml_models() -> dict[str, dict]:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        seed_vertical_for_org(db, org_id="eval-org-1", vertical="boutique")
        fc = compute_demand_forecasts(db, org_id="eval-org-1")
        rec = compute_recommendations_and_eval(db, org_id="eval-org-1", k=5)
        return {"forecasting": fc["evaluation"], "recommendations": rec["evaluation"]}
    finally:
        db.close()


def main() -> None:
    pl = benchmark_price_lists(10)
    bills = benchmark_supplier_bills(30)
    ml = benchmark_ml_models()

    report = f"""# Day 2 Accuracy & Model Evaluation Report

## 1. Price-List Photo Extraction (10 Photos — Tesseract v5.4.0 OCR)
- **Photos Tested:** {pl['photos_tested']}
- **Total Line Items:** {pl['total_items']}
- **Item Detection Recall:** {pl['item_recall_pct']}%
- **Price Field Accuracy:** {pl['price_accuracy_pct']}%

## 2. Supplier Bill Extraction (30 Documents — Tesseract v5.4.0 OCR)
- **Documents Tested:** {bills['bills_tested']}
- **Supplier Accuracy:** {bills['supplier_accuracy_pct']}%
- **Date Accuracy:** {bills['date_accuracy_pct']}%
- **Grand Total Accuracy:** {bills['grand_total_accuracy_pct']}%
- **Math Validation Pass Rate:** {bills['math_validation_pass_pct']}%
- **Line-Item (Name + Qty) Accuracy:** {bills['line_item_accuracy_pct']}%

## 3. Demand Forecasting (Seasonal Naive vs. HistGradientBoostingRegressor)
- **Seasonal Naive WAPE:** {ml['forecasting']['seasonal_naive_wape']}
- **ML (with Eid & Sale Promo Features) WAPE:** {ml['forecasting']['ml_wape']}
- **Selected Model:** `{ml['forecasting']['winner']}`

## 4. Recommendations (Precision@5 vs. Popularity Baseline)
- **Held-Out Baskets Evaluated:** {ml['recommendations']['eval_baskets']}
- **Popularity Baseline Precision@5:** {ml['recommendations']['precision_at_k_popularity_baseline']}
- **Personalized Co-Purchase Precision@5:** {ml['recommendations']['precision_at_k_personalized']}
"""
    out_path = ROOT / "docs" / "DAY2_ACCURACY_REPORT.md"
    out_path.write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
