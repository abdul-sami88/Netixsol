# System Architecture & Multi-Tenancy Design

## 1. High-Level System Diagram

```mermaid
flowchart TD
    Client["Web Browser (React + Vite SPA)"] -->|"HTTPS / REST JSON + JWT"| API["FastAPI Backend (Uvicorn)"]
    API -->|"Auth & RBAC Middleware"| TenantCtx["Tenant Context Extractor (org_id, role)"]
    TenantCtx -->|"SET LOCAL app.current_org_id + ORM Filter"| DB["PostgreSQL 16 (RLS Enabled)"]
    API -->|"Onboarding Seeder"| Seeder["Synthetic Data Engine (3 Verticals)"]
    Seeder -->|"Tenant-Scoped Batch Insert"| DB
    GH["GitHub Actions CI"] -->|"Lint, Typecheck, Isolation Tests"| API
    GH -->|"Build & Typecheck"| Client
```

---

## 2. Multi-Tenancy Strategy: RLS vs. Schema-per-Tenant

| Dimension | Shared DB + Row-Level Security (RLS) *(Chosen)* | Schema-per-Tenant |
| :--- | :--- | :--- |
| **Operational Overhead** | Low — single schema, single migration pipeline (`alembic upgrade head`) | High — $N$ schemas to migrate; 1,000 tenants = 1,000 DDL runs |
| **Connection Pooling** | Efficient — shared PgBouncer/SQLAlchemy pool across all tenants | Poor — `search_path` switching + per-schema statement caches bloat RAM |
| **Isolation Guarantee** | Strong — PostgreSQL RLS (`USING (org_id = current_setting('app.current_org_id')::uuid)`) + app-layer `org_id` enforcement | Strong — namespace separation, though buggy `search_path` can still leak |
| **Cross-Tenant Analytics** | Easy for platform ops (with superuser/bypass role) | Complex (`UNION ALL` across $N$ schemas) |
| **Cost at 100–1,000 SMEs** | Very low (~$0.35–$1.20 / business / month) | 3x–5x higher DB memory/CPU overhead |

### Decision
We use **Shared Database + Shared Schema with PostgreSQL Row-Level Security (RLS)** paired with **mandatory Application-Layer Tenant Scoping** (`get_current_tenant` dependency injecting `org_id` from the verified JWT into every query and `SET LOCAL app.current_org_id` on PostgreSQL sessions). This defense-in-depth ensures both SQLite-backed fast CI/local unit tests and PostgreSQL production deployments enforce strict tenant boundaries.

---

## 3. Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ MEMBERSHIPS : has
    USERS ||--o{ MEMBERSHIPS : belongs_to
    ORGANIZATIONS ||--o{ PRODUCTS : owns
    ORGANIZATIONS ||--o{ CUSTOMERS : owns
    ORGANIZATIONS ||--o{ SALES : owns
    ORGANIZATIONS ||--o{ BILLS : owns
    ORGANIZATIONS ||--|| ONBOARDING_SESSIONS : tracks
    CUSTOMERS ||--o{ SALES : places
    PRODUCTS ||--o{ SALE_ITEMS : included_in
    SALES ||--o{ SALE_ITEMS : contains

    ORGANIZATIONS {
        string id PK
        string name
        string vertical
        string currency
        datetime created_at
    }
    USERS {
        string id PK
        string email UK
        string full_name
        string password_hash
        datetime created_at
    }
    MEMBERSHIPS {
        string id PK
        string org_id FK
        string user_id FK
        string role
    }
    ONBOARDING_SESSIONS {
        string id PK
        string org_id FK
        string status
        int current_step
        datetime started_at
        datetime completed_at
        float duration_seconds
    }
    PRODUCTS {
        string id PK
        string org_id FK
        string sku
        string name
        string category
        float price
        float cost
        int stock_qty
    }
    CUSTOMERS {
        string id PK
        string org_id FK
        string name
        string phone
        string email
        float total_spent
    }
    SALES {
        string id PK
        string org_id FK
        string customer_id FK
        float total_amount
        string payment_method
        datetime sold_at
    }
    BILLS {
        string id PK
        string org_id FK
        string vendor_name
        string category
        float amount
        string status
        datetime due_date
    }
```

---

## 4. Cost per Business per Month (Unit Economics)

Assumptions per active SME tenant: ~150 SKUs, ~600 customers, ~3,000 sales/6 months, ~40 bills/month, 3–5 staff users, light daily dashboard + AI summary queries.

| Cost Component | 10 Businesses (Pilot) | 100 Businesses (Growth) | 1,000 Businesses (Scale) |
| :--- | :--- | :--- | :--- |
| **Compute (API + Worker)** | $20/mo ($2.00/biz) | $60/mo ($0.60/biz) | $250/mo ($0.25/biz) |
| **Managed PostgreSQL (RLS)** | $15/mo ($1.50/biz) | $50/mo ($0.50/biz) | $200/mo ($0.20/biz) |
| **Frontend CDN / Static Hosting** | $0/mo (Free tier) | $20/mo ($0.20/biz) | $40/mo ($0.04/biz) |
| **Object Storage & Backups** | $2/mo ($0.20/biz) | $10/mo ($0.10/biz) | $50/mo ($0.05/biz) |
| **AI / LLM Inference (Future)** | $5/mo ($0.50/biz) | $40/mo ($0.40/biz) | $300/mo ($0.30/biz) |
| **Monitoring & Logs** | $0/mo (Free tier) | $20/mo ($0.20/biz) | $100/mo ($0.10/biz) |
| **Total Monthly Infra Cost** | **$42/mo** | **$200/mo** | **$940/mo** |
| **Cost per Business / Month** | **$4.20 / biz** | **$2.00 / biz** | **$0.94 / biz** |

At a target SME SaaS price of **$19–$29/month**, gross infrastructure margin exceeds **90%** at 100+ businesses.
