from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Bill, Customer, Organization, Product, Sale, SaleItem
from app.schemas import (
    BillCreate,
    BillOut,
    CustomerCreate,
    CustomerOut,
    DashboardSummary,
    ProductCreate,
    ProductOut,
    SaleCreate,
    SaleOut,
)
from app.security import AuthContext, get_current_auth, require_roles

router = APIRouter(prefix="/api/v1", tags=["tenant-data"])


@router.get("/products", response_model=list[ProductOut])
async def list_products(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[ProductOut]:
    items = (
        db.query(Product)
        .filter(Product.org_id == auth.org_id)
        .order_by(Product.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [ProductOut.model_validate(item) for item in items]


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreate,
    auth: AuthContext = Depends(require_roles("owner", "manager")),
    db: Session = Depends(get_db),
) -> ProductOut:
    product = Product(org_id=auth.org_id, **payload.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    return ProductOut.model_validate(product)


@router.get("/products/{product_id}", response_model=ProductOut)
async def get_product(
    product_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ProductOut:
    product = (
        db.query(Product).filter(Product.id == product_id, Product.org_id == auth.org_id).first()
    )
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return ProductOut.model_validate(product)


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(
    product_id: str,
    auth: AuthContext = Depends(require_roles("owner", "manager")),
    db: Session = Depends(get_db),
) -> None:
    product = (
        db.query(Product).filter(Product.id == product_id, Product.org_id == auth.org_id).first()
    )
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    db.delete(product)
    db.commit()


@router.get("/customers", response_model=list[CustomerOut])
async def list_customers(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[CustomerOut]:
    items = (
        db.query(Customer)
        .filter(Customer.org_id == auth.org_id)
        .order_by(Customer.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [CustomerOut.model_validate(item) for item in items]


@router.post("/customers", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
async def create_customer(
    payload: CustomerCreate,
    auth: AuthContext = Depends(require_roles("owner", "manager", "staff")),
    db: Session = Depends(get_db),
) -> CustomerOut:
    customer = Customer(org_id=auth.org_id, **payload.model_dump())
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return CustomerOut.model_validate(customer)


@router.get("/customers/{customer_id}", response_model=CustomerOut)
async def get_customer(
    customer_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CustomerOut:
    customer = (
        db.query(Customer)
        .filter(Customer.id == customer_id, Customer.org_id == auth.org_id)
        .first()
    )
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    return CustomerOut.model_validate(customer)


@router.get("/sales", response_model=list[SaleOut])
async def list_sales(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[SaleOut]:
    items = (
        db.query(Sale)
        .filter(Sale.org_id == auth.org_id)
        .order_by(Sale.sold_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [SaleOut.model_validate(item) for item in items]


@router.post("/sales", response_model=SaleOut, status_code=status.HTTP_201_CREATED)
async def create_sale(
    payload: SaleCreate,
    auth: AuthContext = Depends(require_roles("owner", "manager", "staff")),
    db: Session = Depends(get_db),
) -> SaleOut:
    product = (
        db.query(Product)
        .filter(Product.id == payload.product_id, Product.org_id == auth.org_id)
        .first()
    )
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    if payload.customer_id is not None:
        customer = (
            db.query(Customer)
            .filter(Customer.id == payload.customer_id, Customer.org_id == auth.org_id)
            .first()
        )
        if customer is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    else:
        customer = None

    total = round(product.price * payload.quantity, 2)
    sale = Sale(
        org_id=auth.org_id,
        customer_id=customer.id if customer else None,
        total_amount=total,
        payment_method=payload.payment_method,
    )
    db.add(sale)
    db.flush()

    db.add(
        SaleItem(
            org_id=auth.org_id,
            sale_id=sale.id,
            product_id=product.id,
            quantity=payload.quantity,
            unit_price=product.price,
        )
    )
    if customer is not None:
        customer.total_spent = round(customer.total_spent + total, 2)
    product.stock_qty = max(0, product.stock_qty - payload.quantity)
    db.commit()
    db.refresh(sale)
    return SaleOut.model_validate(sale)


@router.get("/bills", response_model=list[BillOut])
async def list_bills(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[BillOut]:
    items = (
        db.query(Bill)
        .filter(Bill.org_id == auth.org_id)
        .order_by(Bill.due_date.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [BillOut.model_validate(item) for item in items]


@router.post("/bills", response_model=BillOut, status_code=status.HTTP_201_CREATED)
async def create_bill(
    payload: BillCreate,
    auth: AuthContext = Depends(require_roles("owner", "manager")),
    db: Session = Depends(get_db),
) -> BillOut:
    bill = Bill(org_id=auth.org_id, **payload.model_dump())
    db.add(bill)
    db.commit()
    db.refresh(bill)
    return BillOut.model_validate(bill)


@router.get("/dashboard/summary", response_model=DashboardSummary)
async def dashboard_summary(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> DashboardSummary:
    org = db.query(Organization).filter(Organization.id == auth.org_id).first()
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    products_count = db.query(func.count(Product.id)).filter(Product.org_id == auth.org_id).scalar()
    customers_count = (
        db.query(func.count(Customer.id)).filter(Customer.org_id == auth.org_id).scalar()
    )
    sales_count = db.query(func.count(Sale.id)).filter(Sale.org_id == auth.org_id).scalar()
    total_revenue = (
        db.query(func.coalesce(func.sum(Sale.total_amount), 0.0))
        .filter(Sale.org_id == auth.org_id)
        .scalar()
    )
    bills_count = db.query(func.count(Bill.id)).filter(Bill.org_id == auth.org_id).scalar()
    total_bills = (
        db.query(func.coalesce(func.sum(Bill.amount), 0.0))
        .filter(Bill.org_id == auth.org_id)
        .scalar()
    )
    low_stock_count = (
        db.query(func.count(Product.id))
        .filter(Product.org_id == auth.org_id, Product.stock_qty <= 10)
        .scalar()
    )

    return DashboardSummary(
        org_id=org.id,
        org_name=org.name,
        vertical=org.vertical,
        products_count=int(products_count or 0),
        customers_count=int(customers_count or 0),
        sales_count=int(sales_count or 0),
        total_revenue=round(float(total_revenue or 0.0), 2),
        bills_count=int(bills_count or 0),
        total_bills=round(float(total_bills or 0.0), 2),
        low_stock_count=int(low_stock_count or 0),
    )
