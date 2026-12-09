from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db, set_postgres_tenant_context
from app.models import Membership, OnboardingSession, Organization, User
from app.schemas import (
    AddMemberRequest,
    LoginRequest,
    MemberOut,
    MeResponse,
    SignupRequest,
    TokenResponse,
)
from app.security import (
    AuthContext,
    create_access_token,
    get_current_auth,
    hash_password,
    require_roles,
    verify_password,
)

router = APIRouter(prefix="/api/v1", tags=["auth"])


@router.post("/auth/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> TokenResponse:
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    org = Organization(
        name=payload.organization_name,
        vertical=payload.vertical,
        currency=payload.currency,
    )
    db.add(user)
    db.add(org)
    db.flush()
    set_postgres_tenant_context(db, org.id)

    membership = Membership(org_id=org.id, user_id=user.id, role="owner")
    onboarding = OnboardingSession(
        org_id=org.id,
        status="pending",
        current_step=1,
        vertical_selected=payload.vertical,
    )
    db.add(membership)
    db.add(onboarding)
    db.commit()

    token = create_access_token(user_id=user.id, org_id=org.id, role=membership.role)
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        org_id=org.id,
        org_name=org.name,
        role=membership.role,
        vertical=org.vertical,
    )


@router.post("/auth/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    membership = db.query(Membership).filter(Membership.user_id == user.id).first()
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User has no organization membership",
        )
    org = db.query(Organization).filter(Organization.id == membership.org_id).first()
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    token = create_access_token(user_id=user.id, org_id=org.id, role=membership.role)
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        org_id=org.id,
        org_name=org.name,
        role=membership.role,
        vertical=org.vertical,
    )


@router.get("/auth/me", response_model=MeResponse)
async def get_me(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> MeResponse:
    user = db.query(User).filter(User.id == auth.user_id).first()
    org = db.query(Organization).filter(Organization.id == auth.org_id).first()
    if user is None or org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")

    return MeResponse(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        org_id=org.id,
        org_name=org.name,
        role=auth.role,
        vertical=org.vertical,
        currency=org.currency,
    )


@router.post("/org/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
async def add_member(
    payload: AddMemberRequest,
    auth: AuthContext = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
) -> MemberOut:
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()

    membership = Membership(org_id=auth.org_id, user_id=user.id, role=payload.role)
    db.add(membership)
    db.commit()

    return MemberOut(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=membership.role,
    )


@router.get("/org/members", response_model=list[MemberOut])
async def list_members(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[MemberOut]:
    rows = (
        db.query(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .filter(Membership.org_id == auth.org_id)
        .all()
    )
    return [
        MemberOut(user_id=u.id, email=u.email, full_name=u.full_name, role=m.role) for u, m in rows
    ]
