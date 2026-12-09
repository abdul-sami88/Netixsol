# ADR 005: Deterministic Synthetic Seeding & Timed Onboarding Pipeline

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
User research showed shop owners abandon ERPs when initial setup takes more than a few minutes, and our Day 1 evaluation requires realistic data for 3 verticals (Boutique, Mobile Shop, Bakery/Grocery) plus measured onboarding time.

## Decision
Implement an idempotent, deterministic **Synthetic Data Seeder** (`seed.py`) generating 100+ products, 500+ customers, 6 months of sales, and 30+ bills per business, integrated directly into Step 3 of a **4-step Timed Onboarding Wizard** (`onboarding_sessions` table).

## Consequences
- **Positive:** New tenants reach a populated, actionable dashboard in seconds; onboarding duration is accurately measured server-side (`completed_at - started_at`).
- **Negative:** Demo-seeded records must be clearly tagged or isolated per tenant so they never pollute other organizations.
