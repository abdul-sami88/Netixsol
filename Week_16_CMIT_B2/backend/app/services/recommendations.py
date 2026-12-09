from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import Customer, Product, Sale, SaleItem

SEGMENT_OFFERS: dict[str, str] = {
    "VIP": "Early access to new arrivals + 10% loyalty appreciation voucher",
    "Regular": "Bundle & save 12% on frequently bought together items",
    "At-Risk": "We miss you! 15% win-back discount valid for 7 days",
    "New": "Welcome! Free gift / 10% off on your second purchase",
}


def compute_rfm_segments(db: Session, org_id: str) -> dict[str, Any]:
    customers = db.query(Customer).filter(Customer.org_id == org_id).all()
    sales = (
        db.query(Sale.customer_id, Sale.total_amount, Sale.sold_at)
        .filter(Sale.org_id == org_id, Sale.customer_id.isnot(None))
        .all()
    )

    now = datetime.now(timezone.utc)
    last_order: dict[str, datetime] = {}
    freq: dict[str, int] = defaultdict(int)
    monetary: dict[str, float] = defaultdict(float)

    for cust_id, amt, sold_at in sales:
        if not cust_id:
            continue
        dt = sold_at.replace(tzinfo=timezone.utc) if sold_at.tzinfo is None else sold_at
        if cust_id not in last_order or dt > last_order[cust_id]:
            last_order[cust_id] = dt
        freq[cust_id] += 1
        monetary[cust_id] += float(amt)

    segments_count: Counter[str] = Counter()
    segmented_customers: list[dict[str, Any]] = []

    mon_values = [monetary.get(c.id, c.total_spent) for c in customers]
    vip_threshold = sorted(mon_values)[int(len(mon_values) * 0.8)] if mon_values else 100.0

    for c in customers:
        f = freq.get(c.id, 0)
        m = round(monetary.get(c.id, c.total_spent), 2)
        if c.id in last_order:
            recency_days = max(0, (now - last_order[c.id]).days)
        else:
            recency_days = 999

        if f == 0 or (f == 1 and recency_days <= 30):
            seg = "New"
        elif recency_days > 75:
            seg = "At-Risk"
        elif m >= vip_threshold and f >= 2:
            seg = "VIP"
        else:
            seg = "Regular"

        segments_count[seg] += 1
        segmented_customers.append(
            {
                "customer_id": c.id,
                "name": c.name,
                "email": c.email,
                "recency_days": recency_days,
                "frequency": f,
                "monetary": m,
                "segment": seg,
                "recommended_offer": SEGMENT_OFFERS[seg],
            }
        )

    return {
        "org_id": org_id,
        "total_customers": len(customers),
        "segment_counts": dict(segments_count),
        "offers_by_segment": SEGMENT_OFFERS,
        "customers": sorted(segmented_customers, key=lambda x: x["monetary"], reverse=True)[:50],
    }


def compute_recommendations_and_eval(db: Session, org_id: str, k: int = 5) -> dict[str, Any]:
    products = {p.id: p for p in db.query(Product).filter(Product.org_id == org_id).all()}
    sales = (
        db.query(Sale.id, Sale.customer_id, Sale.sold_at)
        .filter(Sale.org_id == org_id)
        .order_by(Sale.sold_at.asc())
        .all()
    )
    items = db.query(SaleItem.sale_id, SaleItem.product_id).filter(SaleItem.org_id == org_id).all()

    sale_products: dict[str, list[str]] = defaultdict(list)
    for s_id, p_id in items:
        if p_id in products:
            sale_products[s_id].append(p_id)

    # Split 80% train / 20% holdout chronologically by sale for Precision@K evaluation
    split_idx = max(1, int(len(sales) * 0.8))
    train_sales = sales[:split_idx]
    test_sales = sales[split_idx:]

    pop_counts: Counter[str] = Counter()
    cust_history: dict[str, list[str]] = defaultdict(list)
    cat_counts: dict[str, Counter[str]] = defaultdict(Counter)
    co_counts: dict[str, Counter[str]] = defaultdict(Counter)

    for s_id, cust_id, _ in train_sales:
        prods = sale_products.get(s_id, [])
        for p_id in prods:
            pop_counts[p_id] += 1
            cat_counts[products[p_id].category][p_id] += 1
            if cust_id:
                cust_history[cust_id].append(p_id)
        # Also build customer-level co-occurrence across orders so single-item POS orders still link
        for i in range(len(prods)):
            for j in range(i + 1, len(prods)):
                a, b = prods[i], prods[j]
                if a != b:
                    co_counts[a][b] += 1
                    co_counts[b][a] += 1

    # Customer-level co-purchase transitions for Frequently Bought Together
    for hist in cust_history.values():
        unique_hist = list(dict.fromkeys(hist))
        for i in range(len(unique_hist)):
            for j in range(i + 1, len(unique_hist)):
                a, b = unique_hist[i], unique_hist[j]
                co_counts[a][b] += 1
                co_counts[b][a] += 1

    top_popular = [pid for pid, _ in pop_counts.most_common(k)]

    # Evaluate Precision@K vs Popularity Baseline on test_sales
    pop_hits = 0
    rec_hits = 0
    eval_cases = 0

    for s_id, cust_id, _ in test_sales:
        actual = set(sale_products.get(s_id, []))
        if not actual or not cust_id or cust_id not in cust_history:
            continue
        eval_cases += 1

        # Popularity baseline
        pop_hits += len(actual.intersection(top_popular[:k]))

        # Personalized co-purchase + category affinity recommender
        scores: Counter[str] = Counter()
        for prev_pid in cust_history[cust_id]:
            for co_pid, cnt in co_counts[prev_pid].most_common(10):
                scores[co_pid] += cnt * 2
            prev_cat = products[prev_pid].category
            for cat_pid, cnt in cat_counts[prev_cat].most_common(5):
                scores[cat_pid] += cnt * 0.25
        for pid, cnt in pop_counts.most_common(k):
            scores[pid] += cnt * 0.05

        personalized_topk = [pid for pid, _ in scores.most_common(k)]
        rec_hits += len(actual.intersection(personalized_topk))

    pop_precision = round(pop_hits / (eval_cases * k), 4) if eval_cases > 0 else 0.0
    rec_precision = round(rec_hits / (eval_cases * k), 4) if eval_cases > 0 else 0.0

    # Top "Frequently Bought Together" bundles
    fbt_pairs: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for a, counter in co_counts.items():
        for b, cnt in counter.most_common(2):
            pair = tuple(sorted((a, b)))
            if pair in seen_pairs or a not in products or b not in products:
                continue
            seen_pairs.add(pair)
            fbt_pairs.append(
                {
                    "product_a": products[pair[0]].name,
                    "product_b": products[pair[1]].name,
                    "co_occurrence_count": cnt,
                    "bundle_discount_suggestion": "10% off when bought together",
                }
            )
    fbt_pairs.sort(key=lambda x: x["co_occurrence_count"], reverse=True)

    return {
        "org_id": org_id,
        "k": k,
        "evaluation": {
            "eval_baskets": eval_cases,
            "precision_at_k_popularity_baseline": pop_precision,
            "precision_at_k_personalized": rec_precision,
        },
        "frequently_bought_together": fbt_pairs[:12],
        "top_popular_products": [
            {"product_id": pid, "name": products[pid].name, "sales_count": pop_counts[pid]}
            for pid in top_popular
            if pid in products
        ],
    }
