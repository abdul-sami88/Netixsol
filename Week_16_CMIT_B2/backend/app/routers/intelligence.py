from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.security import AuthContext, get_current_auth
from app.services.forecasting import compute_demand_forecasts
from app.services.recommendations import (
    compute_recommendations_and_eval,
    compute_rfm_segments,
)

router = APIRouter(prefix="/api/v1", tags=["intelligence"])


@router.get("/forecasts")
async def get_forecasts(
    horizon_days: int = Query(default=14, ge=7, le=60),
    lead_time_days: int = Query(default=7, ge=1, le=30),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return compute_demand_forecasts(
        db, org_id=auth.org_id, horizon_days=horizon_days, lead_time_days=lead_time_days
    )


@router.get("/customers/segments")
async def get_customer_segments(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return compute_rfm_segments(db, org_id=auth.org_id)


@router.get("/recommendations")
async def get_recommendations(
    k: int = Query(default=5, ge=1, le=20),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return compute_recommendations_and_eval(db, org_id=auth.org_id, k=k)
