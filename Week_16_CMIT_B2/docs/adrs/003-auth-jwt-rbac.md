# ADR 003: JWT Stateless Auth & Organization-Scoped RBAC

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
Shop owners need staff (`cashier`/`staff`), `manager`, and `owner` roles with distinct permissions, and every API request must be cryptographically bound to a single `org_id`.

## Decision
Use **HS256/RS256-ready JWT access tokens** containing `sub` (user_id), `org_id`, and `role`, paired with PBKDF2-SHA256 / bcrypt password hashing and a role-hierarchy dependency (`require_role(...)`).

## Consequences
- **Positive:** Zero-lookup token verification at the edge, clean RBAC enforcement on routes, and impossible for a client to spoof `org_id` via request body or query params.
- **Negative:** Role changes or revocations require short token TTLs (or a token version check in future iterations).
