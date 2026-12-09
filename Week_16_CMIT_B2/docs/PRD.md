# Product Requirements Document (PRD): ShopPulse AI

**Version:** 1.0 (Day 1 Foundation)  
**Target Audience:** Independent Retail Shop Owners (Boutiques, Mobile Shops, Bakeries & Groceries)  
**North Star Metric:** Time-to-First-Value (Onboarding completion < 3 minutes) & 100% Tenant Data Isolation

---

## 1. Problem Statement
Small and medium retail owners run their operations across fragmented spreadsheets, paper bill books, and shared device logins. Existing enterprise ERPs take days to configure and expose unnecessary complexity, while simple POS apps lack multi-role access control, supplier bill tracking, and clean historical analytics. Shop owners need a multi-tenant SaaS platform that provisions an isolated workspace in minutes, enforces strict role-based access, and unifies products, customers, sales, and supplier bills.

## 2. Goals & Non-Goals
- **Goals (Day 1 Foundation):**
  1. Deliver secure, multi-tenant authentication with organization-scoped RBAC (`owner`, `manager`, `staff`).
  2. Guarantee zero cross-tenant data leakage via database + application-layer tenant isolation.
  3. Provide a guided, timed Onboarding Wizard (< 3 minutes) with realistic synthetic data seeding for 3 retail verticals.
  4. Establish production-grade CI, linting, secrets hygiene, and Dockerized local deployment.
- **Non-Goals (Deferred to Later Days):**
  - Live payment gateway / FBR / Stripe tax filing integrations.
  - External WhatsApp / SMS campaign delivery.
  - Custom LLM fine-tuning on proprietary merchant POS hardware.

---

## 3. User Stories & Acceptance Criteria

### Epic 1: Multi-Tenant Auth & Organization RBAC
- **US-1.1 (Sign Up & Org Creation):** As a shop owner, I want to sign up and create my business organization so my store gets an isolated workspace immediately.
  - *AC:* `POST /api/v1/auth/signup` creates a `User`, `Organization`, and `Membership (role=owner)` atomically, returning a signed JWT scoped to `org_id` and `role`.
- **US-1.2 (Login & Token Scoping):** As a team member, I want to log in with my email and password so I only access my organization's data according to my role.
  - *AC:* Invalid credentials return `401`. Valid login returns JWT with `sub`, `org_id`, and `role`.
- **US-1.3 (Role-Based Access Control):** As an owner, I want to invite managers and staff with scoped permissions so cashiers cannot delete products or view sensitive owner settings.
  - *AC:* `staff` can read catalog/customers and record sales; `manager` can manage products, customers, and bills; `owner` can manage organization members and settings. Unauthorized roles receive `403 Forbidden`.
- **US-1.4 (Strict Tenant Isolation):** As a business owner, I want certainty that no other business can view, modify, or delete my products, customers, sales, or bills.
  - *AC:* All tenant-owned queries filter by `org_id` derived exclusively from the verified JWT (never trusting client-supplied `org_id` query/body overrides). Cross-tenant ID lookups return `404` or `403`, verified by automated isolation tests.

### Epic 2: Guided Onboarding & Synthetic Store Seeding
- **US-2.1 (Timed Onboarding Wizard):** As a new shop owner, I want a step-by-step onboarding wizard that measures my setup time so I can go live quickly.
  - *AC:* Wizard tracks `started_at` and `completed_at`, calculates `duration_seconds`, and persists onboarding status (`pending` -> `in_progress` -> `completed`) per organization.
- **US-2.2 (Vertical Template & Demo Data Load):** As a new user evaluating the platform, I want to pick my store type (Boutique, Mobile Shop, or Bakery/Grocery) and load realistic sample data (100+ products, 500+ customers, 6 months of sales, 30+ bills) in one click.
  - *AC:* Selecting a vertical seeds >=100 products, >=500 customers, 6 months of sales transactions, and >=30 bills scoped strictly to the user's `org_id`.

### Epic 3: Core Retail Operations (Tenant-Scoped)
- **US-3.1 (Catalog & Customer Management):** As a manager, I want to list, create, and inspect products and customers within my store.
  - *AC:* Paginated `GET /api/v1/products` and `GET /api/v1/customers` return only records belonging to the authenticated `org_id`.
- **US-3.2 (Sales & Supplier Bills):** As a store owner, I want to view 6-month sales history and supplier/utility bills to monitor cash flow.
  - *AC:* `GET /api/v1/sales` and `GET /api/v1/bills` return tenant-scoped records with summary totals.

---

## 4. MoSCoW Prioritization

| Priority | Capability | Rationale |
| :--- | :--- | :--- |
| **Must Have** | JWT Auth, Org Creation, RBAC (`owner`/`manager`/`staff`) | Core security & multi-user foundation |
| **Must Have** | Strict Tenant Data Isolation + Automated Isolation Tests | Non-negotiable SaaS trust requirement |
| **Must Have** | 4-Step Timed Onboarding Wizard + Vertical Seeders (3 businesses) | Solves setup friction & enables instant demo |
| **Must Have** | Tenant-scoped CRUD/List for Products, Customers, Sales, Bills | Core operational entities |
| **Must Have** | CI Pipeline (lint, test, build), Docker Compose, Secrets Hygiene | Engineering velocity & PR quality |
| **Should Have** | Dashboard KPI cards (6-month revenue, bill totals, low-stock count) | Immediate post-onboarding value |
| **Should Have** | Member invitation endpoint for owners | Enables multi-staff testing |
| **Could Have** | CSV product import preview in onboarding Step 3 | Helpful for real store migration |
| **Won't Have (Day 1)** | Live payment processing, WhatsApp/SMS bots, hardware POS drivers | Out of scope for Day 1 foundation |
