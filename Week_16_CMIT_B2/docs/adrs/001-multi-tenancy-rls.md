# ADR 001: Shared Database with Row-Level Security (RLS) + App-Layer Tenant Scoping

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
ShopPulse AI serves independent retail SMEs (boutiques, mobile shops, bakeries). Each tenant stores sensitive pricing, supplier bills, customer PII, and sales history. We evaluated Database-per-Tenant, Schema-per-Tenant, and Shared-Schema with Row-Level Security (RLS).

## Decision
Adopt **Shared Database + Shared Schema with PostgreSQL RLS** combined with **mandatory Application-Layer `org_id` filtering** derived strictly from the verified JWT.

## Consequences
- **Positive:** Single migration pipeline, efficient connection pooling, sub-$1/month unit economics at 1,000 tenants, and defense-in-depth (if an ORM query ever omits a filter, Postgres RLS still blocks cross-tenant rows).
- **Negative:** Every tenant-owned table must carry a non-nullable indexed `org_id` column, and automated isolation tests must run on every PR.
