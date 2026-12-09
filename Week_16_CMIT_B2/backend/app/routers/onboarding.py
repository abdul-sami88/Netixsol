from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import OnboardingSession, Organization
from app.schemas import (
    OnboardingProfileRequest,
    OnboardingStartRequest,
    OnboardingStatusOut,
    SeedResultOut,
)
from app.security import AuthContext, get_current_auth, require_roles
from app.seed import seed_vertical_for_org

router = APIRouter(prefix="/api/v1/onboarding", tags=["onboarding"])


def _get_or_create_session(db: Session, org_id: str) -> OnboardingSession:
    session = db.query(OnboardingSession).filter(OnboardingSession.org_id == org_id).first()
    if session is None:
        session = OnboardingSession(org_id=org_id, status="pending", current_step=1)
        db.add(session)
        db.commit()
        db.refresh(session)
    return session


@router.get("/status", response_model=OnboardingStatusOut)
async def get_onboarding_status(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> OnboardingStatusOut:
    session = _get_or_create_session(db, auth.org_id)
    return OnboardingStatusOut(
        org_id=session.org_id,
        status=session.status,
        current_step=session.current_step,
        vertical_selected=session.vertical_selected,
        started_at=session.started_at,
        completed_at=session.completed_at,
        duration_seconds=session.duration_seconds,
    )


@router.post("/start", response_model=OnboardingStatusOut)
async def start_onboarding(
    payload: OnboardingStartRequest,
    auth: AuthContext = Depends(require_roles("owner", "manager")),
    db: Session = Depends(get_db),
) -> OnboardingStatusOut:
    session = _get_or_create_session(db, auth.org_id)
    if session.started_at is None:
        session.started_at = datetime.now(timezone.utc)
    if session.status == "pending":
        session.status = "in_progress"
    if payload.vertical is not None:
        session.vertical_selected = payload.vertical
    db.commit()
    db.refresh(session)
    return OnboardingStatusOut(
        org_id=session.org_id,
        status=session.status,
        current_step=session.current_step,
        vertical_selected=session.vertical_selected,
        started_at=session.started_at,
        completed_at=session.completed_at,
        duration_seconds=session.duration_seconds,
    )


@router.post("/profile", response_model=OnboardingStatusOut)
async def update_onboarding_profile(
    payload: OnboardingProfileRequest,
    auth: AuthContext = Depends(require_roles("owner", "manager")),
    db: Session = Depends(get_db),
) -> OnboardingStatusOut:
    org = db.query(Organization).filter(Organization.id == auth.org_id).first()
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    org.name = payload.organization_name
    org.vertical = payload.vertical
    org.currency = payload.currency

    session = _get_or_create_session(db, auth.org_id)
    if session.started_at is None:
        session.started_at = datetime.now(timezone.utc)
    session.status = "in_progress"
    session.vertical_selected = payload.vertical
    session.current_step = max(session.current_step, 2)

    db.commit()
    db.refresh(session)
    return OnboardingStatusOut(
        org_id=session.org_id,
        status=session.status,
        current_step=session.current_step,
        vertical_selected=session.vertical_selected,
        started_at=session.started_at,
        completed_at=session.completed_at,
        duration_seconds=session.duration_seconds,
    )


@router.post("/seed", response_model=SeedResultOut)
async def seed_onboarding_data(
    auth: AuthContext = Depends(require_roles("owner", "manager")),
    db: Session = Depends(get_db),
) -> SeedResultOut:
    org = db.query(Organization).filter(Organization.id == auth.org_id).first()
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    session = _get_or_create_session(db, auth.org_id)
    if session.started_at is None:
        session.started_at = datetime.now(timezone.utc)
    vertical = session.vertical_selected or org.vertical

    counts = seed_vertical_for_org(db, org_id=auth.org_id, vertical=vertical)
    session.current_step = max(session.current_step, 3)
    db.commit()

    return SeedResultOut(org_id=auth.org_id, vertical=vertical, **counts)


@router.post("/complete", response_model=OnboardingStatusOut)
async def complete_onboarding(
    auth: AuthContext = Depends(require_roles("owner", "manager")),
    db: Session = Depends(get_db),
) -> OnboardingStatusOut:
    session = _get_or_create_session(db, auth.org_id)
    now = datetime.now(timezone.utc)
    if session.started_at is None:
        session.started_at = now
    started = session.started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)

    session.completed_at = now
    session.duration_seconds = round((now - started).total_seconds(), 3)
    session.status = "completed"
    session.current_step = 4
    db.commit()
    db.refresh(session)

    return OnboardingStatusOut(
        org_id=session.org_id,
        status=session.status,
        current_step=session.current_step,
        vertical_selected=session.vertical_selected,
        started_at=session.started_at,
        completed_at=session.completed_at,
        duration_seconds=session.duration_seconds,
    )
