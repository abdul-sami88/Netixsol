import random
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.database import set_postgres_tenant_context
from app.models import Bill, Customer, Product, Sale, SaleItem

VERTICAL_CATALOGS: dict[str, dict] = {
    "boutique": {
        "sku_prefix": "BTQ",
        "categories": ["Dresses", "Kurtas", "Shawls", "Handbags", "Footwear", "Accessories"],
        "adjectives": ["Silk", "Embroidered", "Linen", "Festive", "Velvet", "Cotton", "Printed"],
        "nouns": ["Tunic", "Kurta", "Scarf", "Maxi", "Tote", "Sandals", "Clutch", "Dupatta"],
        "price_range": (18.0, 145.0),
        "vendors": [
            "Lahore Silk Mills",
            "Karachi Textile Hub",
            "Artisan Looms Co.",
            "Metro Packaging",
            "City Electric & Utilities",
        ],
    },
    "mobile_shop": {
        "sku_prefix": "MOB",
        "categories": ["Smartphones", "Chargers", "Cases", "Audio", "Screen Guards", "Power Banks"],
        "adjectives": ["Pro", "Fast-Charge", "MagSafe", "Tempered", "Wireless", "Ultra", "Rugged"],
        "nouns": ["USB-C Cable", "Adapter 45W", "Earbuds", "Case", "PowerBank", "Phone", "Glass"],
        "price_range": (8.0, 699.0),
        "vendors": [
            "Apex Mobile Distributors",
            "VoltTech Wholesale",
            "ShieldCase Imports",
            "AudioWave Supply",
            "Commercial Plaza Rent",
        ],
    },
    "bakery_grocery": {
        "sku_prefix": "BKR",
        "categories": ["Artisan Bread", "Pastries", "Dairy", "Beverages", "Pantry", "Snacks"],
        "adjectives": ["Fresh", "Organic", "Wholegrain", "Sourdough", "Artisan", "Farm", "Classic"],
        "nouns": ["Loaf", "Croissant", "Milk 1L", "Butter", "Muffin", "Honey", "Tea", "Cookies"],
        "price_range": (1.5, 28.0),
        "vendors": [
            "Golden Flour Mills",
            "Valley Dairy Farms",
            "SweetSugar Wholesale",
            "EcoPack Containers",
            "ColdChain Logistics",
        ],
    },
}

FIRST_NAMES = [
    "Ayesha",
    "Bilal",
    "Zara",
    "Hamza",
    "Nadia",
    "Omar",
    "Sana",
    "Tariq",
    "Hina",
    "Usman",
    "Mariam",
    "Saad",
    "Fatima",
    "Ali",
    "Kiran",
    "Zain",
]
LAST_NAMES = [
    "Malik",
    "Khan",
    "Tariq",
    "Hussain",
    "Ahmed",
    "Siddiqui",
    "Raza",
    "Sheikh",
    "Qureshi",
    "Butt",
    "Chaudhry",
    "Mirza",
]
PAYMENT_METHODS = ["cash", "card", "bank_transfer", "wallet"]
BILL_CATEGORIES = ["Inventory", "Utilities", "Rent", "Logistics", "Packaging"]


def seed_vertical_for_org(
    db: Session,
    org_id: str,
    vertical: str,
    *,
    num_products: int = 110,
    num_customers: int = 520,
    num_sales: int = 540,
    num_bills: int = 36,
    seed: int = 42,
) -> dict[str, int]:
    """Seed >=100 products, >=500 customers, 6 months of sales, and >=30 bills for an org."""
    if vertical not in VERTICAL_CATALOGS:
        raise ValueError(f"Unsupported vertical: {vertical}")

    set_postgres_tenant_context(db, org_id)
    existing_products = db.query(Product).filter(Product.org_id == org_id).count()
    if existing_products >= num_products:
        return {
            "products_created": 0,
            "customers_created": 0,
            "sales_created": 0,
            "bills_created": 0,
        }

    cfg = VERTICAL_CATALOGS[vertical]
    rng = random.Random(f"{seed}:{vertical}:{org_id}")
    now = datetime.now(timezone.utc)

    products: list[Product] = []
    min_p, max_p = cfg["price_range"]
    for i in range(1, num_products + 1):
        price = round(rng.uniform(min_p, max_p), 2)
        cost = round(price * rng.uniform(0.52, 0.78), 2)
        adj = rng.choice(cfg["adjectives"])
        noun = rng.choice(cfg["nouns"])
        category = rng.choice(cfg["categories"])
        products.append(
            Product(
                org_id=org_id,
                sku=f"{cfg['sku_prefix']}-{i:04d}",
                name=f"{adj} {noun} #{i}",
                category=category,
                price=price,
                cost=cost,
                stock_qty=rng.randint(2, 120),
            )
        )
    db.add_all(products)
    db.flush()

    customers: list[Customer] = []
    for i in range(1, num_customers + 1):
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)
        customers.append(
            Customer(
                org_id=org_id,
                name=f"{first} {last}",
                phone=f"+92-300-{1000000 + i:07d}",
                email=f"{first.lower()}.{last.lower()}.{i}@example.com",
                total_spent=0.0,
            )
        )
    db.add_all(customers)
    db.flush()

    # 6 months of sales (~180 days) distributed across all 6 months
    sales: list[Sale] = []
    sale_items: list[SaleItem] = []
    for i in range(num_sales):
        days_ago = int((i / num_sales) * 180)
        sold_at = now - timedelta(days=days_ago, hours=rng.randint(0, 12))
        customer = rng.choice(customers)
        product = rng.choice(products)
        qty = rng.randint(1, 3)
        total = round(product.price * qty, 2)
        customer.total_spent = round(customer.total_spent + total, 2)

        sale = Sale(
            org_id=org_id,
            customer_id=customer.id,
            total_amount=total,
            payment_method=rng.choice(PAYMENT_METHODS),
            sold_at=sold_at,
        )
        sales.append(sale)
        sale_items.append((sale, product, qty))

    db.add_all(sales)
    db.flush()

    db.add_all(
        [
            SaleItem(
                org_id=org_id,
                sale_id=sale.id,
                product_id=product.id,
                quantity=qty,
                unit_price=product.price,
            )
            for sale, product, qty in sale_items
        ]
    )

    bills: list[Bill] = []
    for i in range(num_bills):
        days_ago = int((i / num_bills) * 180)
        due_date = now - timedelta(days=days_ago)
        bills.append(
            Bill(
                org_id=org_id,
                vendor_name=rng.choice(cfg["vendors"]),
                category=rng.choice(BILL_CATEGORIES),
                amount=round(rng.uniform(45.0, 1250.0), 2),
                status="paid" if days_ago > 15 else rng.choice(["paid", "pending"]),
                due_date=due_date,
            )
        )
    db.add_all(bills)
    db.commit()

    return {
        "products_created": len(products),
        "customers_created": len(customers),
        "sales_created": len(sales),
        "bills_created": len(bills),
    }
