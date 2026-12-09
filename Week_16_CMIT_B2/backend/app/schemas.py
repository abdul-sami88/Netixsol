from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

VerticalType = Literal["boutique", "mobile_shop", "bakery_grocery"]
RoleType = Literal["owner", "manager", "staff"]


class SignupRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    organization_name: str = Field(min_length=2, max_length=120)
    vertical: VerticalType = "boutique"
    currency: str = Field(default="USD", max_length=10)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    org_id: str
    org_name: str
    role: str
    vertical: str


class MeResponse(BaseModel):
    user_id: str
    email: EmailStr
    full_name: str
    org_id: str
    org_name: str
    role: str
    vertical: str
    currency: str


class AddMemberRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    role: Literal["manager", "staff"] = "staff"


class MemberOut(BaseModel):
    user_id: str
    email: EmailStr
    full_name: str
    role: str


class ProductCreate(BaseModel):
    sku: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=80)
    price: float = Field(gt=0)
    cost: float = Field(ge=0)
    stock_qty: int = Field(ge=0, default=0)


class ProductOut(BaseModel):
    id: str
    org_id: str
    sku: str
    name: str
    category: str
    price: float
    cost: float
    stock_qty: int

    model_config = {"from_attributes": True}


class CustomerCreate(BaseModel):
    name: str = Field(min_length=2, max_length=140)
    phone: str = Field(min_length=5, max_length=40)
    email: EmailStr


class CustomerOut(BaseModel):
    id: str
    org_id: str
    name: str
    phone: str
    email: str
    total_spent: float

    model_config = {"from_attributes": True}


class SaleCreate(BaseModel):
    customer_id: str | None = None
    product_id: str
    quantity: int = Field(gt=0)
    payment_method: str = Field(default="cash", max_length=30)


class SaleOut(BaseModel):
    id: str
    org_id: str
    customer_id: str | None
    total_amount: float
    payment_method: str
    sold_at: datetime

    model_config = {"from_attributes": True}


class BillCreate(BaseModel):
    vendor_name: str = Field(min_length=2, max_length=140)
    category: str = Field(min_length=2, max_length=60)
    amount: float = Field(gt=0)
    status: Literal["paid", "pending"] = "pending"


class BillOut(BaseModel):
    id: str
    org_id: str
    vendor_name: str
    category: str
    amount: float
    status: str
    due_date: datetime

    model_config = {"from_attributes": True}


class DashboardSummary(BaseModel):
    org_id: str
    org_name: str
    vertical: str
    products_count: int
    customers_count: int
    sales_count: int
    total_revenue: float
    bills_count: int
    total_bills: float
    low_stock_count: int


class OnboardingStartRequest(BaseModel):
    vertical: VerticalType | None = None


class OnboardingProfileRequest(BaseModel):
    organization_name: str = Field(min_length=2, max_length=120)
    vertical: VerticalType
    currency: str = Field(default="USD", max_length=10)


class OnboardingStatusOut(BaseModel):
    org_id: str
    status: str
    current_step: int
    vertical_selected: str | None
    started_at: datetime | None
    completed_at: datetime | None
    duration_seconds: float | None


class SeedResultOut(BaseModel):
    org_id: str
    vertical: str
    products_created: int
    customers_created: int
    sales_created: int
    bills_created: int
