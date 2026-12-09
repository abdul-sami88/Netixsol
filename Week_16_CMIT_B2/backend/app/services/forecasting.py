from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sqlalchemy.orm import Session

from app.models import Product, Sale, SaleItem


def _is_eid_window(dt: datetime) -> int:
    """Flag peak Eid-like shopping windows (configurable calendar spikes)."""
    # In our 6-month window, model 2 high-traffic 5-day festival spikes
    day_of_year = dt.timetuple().tm_yday
    return int(
        (85 <= day_of_year <= 92) or (155 <= day_of_year <= 162) or (335 <= day_of_year <= 342)
    )


def _is_sale_promo(dt: datetime) -> int:
    """Flag month-end / payday promo periods (days 25-31 or 1-3)."""
    return int(dt.day >= 25 or dt.day <= 3)


def _compute_wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = float(np.sum(np.abs(y_true)))
    if denom == 0.0:
        return 0.0
    return round(float(np.sum(np.abs(y_true - y_pred)) / denom), 4)


def compute_demand_forecasts(
    db: Session,
    org_id: str,
    horizon_days: int = 14,
    lead_time_days: int = 7,
) -> dict[str, Any]:
    products = db.query(Product).filter(Product.org_id == org_id).all()
    if not products:
        return {
            "org_id": org_id,
            "evaluation": {"seasonal_naive_wape": 0.0, "ml_wape": 0.0, "winner": "none"},
            "low_stock_alerts": [],
            "dead_stock_alerts": [],
            "top_products": [],
            "slow_products": [],
            "forecasts": [],
        }

    now = datetime.now(timezone.utc)
    start_day = (now - timedelta(days=180)).date()
    total_days = 181

    sales_rows = (
        db.query(SaleItem.product_id, SaleItem.quantity, Sale.sold_at)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .filter(SaleItem.org_id == org_id)
        .all()
    )

    daily_qty: dict[str, np.ndarray] = {p.id: np.zeros(total_days, dtype=float) for p in products}
    total_sold: dict[str, int] = defaultdict(int)
    last_45_sold: dict[str, int] = defaultdict(int)
    cutoff_45 = (now - timedelta(days=45)).date()

    for prod_id, qty, sold_at in sales_rows:
        if prod_id not in daily_qty:
            continue
        sold_d = sold_at.date() if isinstance(sold_at, datetime) else sold_at
        idx = (sold_d - start_day).days
        if 0 <= idx < total_days:
            daily_qty[prod_id][idx] += float(qty)
        total_sold[prod_id] += int(qty)
        if sold_d >= cutoff_45:
            last_45_sold[prod_id] += int(qty)

    # Build panel features across top active products for ML model vs Seasonal Naive
    holdout_days = 28
    split_idx = total_days - holdout_days
    X_train, y_train = [], []
    X_val, y_val, naive_val = [], [], []

    calendar_feats = []
    for d_idx in range(total_days):
        dt = datetime.combine(
            start_day + timedelta(days=d_idx), datetime.min.time(), tzinfo=timezone.utc
        )
        calendar_feats.append(
            [
                dt.weekday(),
                int(dt.weekday() >= 5),
                _is_eid_window(dt),
                _is_sale_promo(dt),
            ]
        )

    for p_idx, p in enumerate(products):
        series = daily_qty[p.id]
        for d_idx in range(14, total_days):
            lag7 = series[d_idx - 7]
            lag14 = series[d_idx - 14]
            roll7 = float(np.mean(series[d_idx - 7 : d_idx]))
            feats = [p_idx % 20, p.price, lag7, lag14, roll7, *calendar_feats[d_idx]]
            if d_idx < split_idx:
                X_train.append(feats)
                y_train.append(series[d_idx])
            else:
                X_val.append(feats)
                y_val.append(series[d_idx])
                naive_val.append(lag7)

    naive_wape = 0.0
    ml_wape = 0.0
    model: HistGradientBoostingRegressor | None = None

    if len(X_train) >= 30 and len(X_val) >= 10:
        y_val_arr = np.array(y_val, dtype=float)
        naive_arr = np.array(naive_val, dtype=float)
        naive_wape = _compute_wape(y_val_arr, naive_arr)

        model = HistGradientBoostingRegressor(max_depth=4, max_iter=60, random_state=42)
        model.fit(np.array(X_train, dtype=float), np.array(y_train, dtype=float))
        ml_pred = np.clip(model.predict(np.array(X_val, dtype=float)), 0.0, None)
        ml_wape = _compute_wape(y_val_arr, ml_pred)

    winner = "ml_gradient_boosting" if ml_wape <= naive_wape else "seasonal_naive"

    forecasts: list[dict[str, Any]] = []
    low_stock_alerts: list[dict[str, Any]] = []
    dead_stock_alerts: list[dict[str, Any]] = []

    for p_idx, p in enumerate(products):
        series = daily_qty[p.id]
        recent_7 = float(np.mean(series[-7:]))
        recent_28 = float(np.mean(series[-28:]))

        if model is not None and winner == "ml_gradient_boosting":
            future_preds = []
            for h in range(1, horizon_days + 1):
                f_dt = now + timedelta(days=h)
                feats = np.array(
                    [
                        [
                            p_idx % 20,
                            p.price,
                            recent_7,
                            recent_28,
                            recent_7,
                            f_dt.weekday(),
                            int(f_dt.weekday() >= 5),
                            _is_eid_window(f_dt),
                            _is_sale_promo(f_dt),
                        ]
                    ],
                    dtype=float,
                )
                future_preds.append(max(0.0, float(model.predict(feats)[0])))
            avg_daily = float(np.mean(future_preds))
        else:
            avg_daily = recent_7

        forecast_14d = round(avg_daily * horizon_days, 1)
        safety_stock = max(2, round(avg_daily * 3))
        reorder_point = round(avg_daily * lead_time_days + safety_stock)

        if p.stock_qty <= reorder_point:
            low_stock_alerts.append(
                {
                    "product_id": p.id,
                    "sku": p.sku,
                    "name": p.name,
                    "stock_qty": p.stock_qty,
                    "reorder_point": reorder_point,
                    "suggested_order_qty": max(5, reorder_point * 2 - p.stock_qty),
                }
            )
        if p.stock_qty > 0 and last_45_sold[p.id] == 0:
            dead_stock_alerts.append(
                {
                    "product_id": p.id,
                    "sku": p.sku,
                    "name": p.name,
                    "stock_qty": p.stock_qty,
                    "days_since_last_sale": 45,
                }
            )

        forecasts.append(
            {
                "product_id": p.id,
                "sku": p.sku,
                "name": p.name,
                "category": p.category,
                "stock_qty": p.stock_qty,
                "avg_daily_demand": round(avg_daily, 2),
                "forecast_next_14d": forecast_14d,
                "reorder_point": reorder_point,
                "total_sold_6m": total_sold[p.id],
                "revenue_6m": round(total_sold[p.id] * p.price, 2),
            }
        )

    top_products = sorted(forecasts, key=lambda x: x["revenue_6m"], reverse=True)[:10]
    slow_products = sorted(forecasts, key=lambda x: (x["total_sold_6m"], -x["stock_qty"]))[:10]

    return {
        "org_id": org_id,
        "evaluation": {
            "seasonal_naive_wape": naive_wape,
            "ml_wape": ml_wape,
            "winner": winner,
            "eid_and_sale_features_enabled": True,
        },
        "low_stock_alerts": low_stock_alerts[:20],
        "dead_stock_alerts": dead_stock_alerts[:20],
        "top_products": top_products,
        "slow_products": slow_products,
        "forecasts": sorted(forecasts, key=lambda x: x["forecast_next_14d"], reverse=True)[:30],
    }
