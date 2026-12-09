# ADR 002: FastAPI + SQLAlchemy 2.0 + Pydantic v2 Backend Stack

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
We need a high-velocity Python backend with strict request/response validation, OpenAPI documentation, clean dependency injection for auth/tenant context, and compatibility with both local SQLite (fast CI/unit tests) and PostgreSQL 16 (production/Docker).

## Decision
Use **FastAPI**, **SQLAlchemy 2.0**, and **Pydantic v2** (`pydantic-settings` for environment/secrets validation).

## Consequences
- **Positive:** Automatic OpenAPI schema, dependency-injected `get_current_membership` and `get_tenant_db` guards, and fast `pytest` execution without requiring heavy external services for unit tests.
- **Negative:** Postgres-specific RLS policies are applied via SQL migration/init scripts while SQLite relies on the app-layer tenant repository guard during local unit tests.
