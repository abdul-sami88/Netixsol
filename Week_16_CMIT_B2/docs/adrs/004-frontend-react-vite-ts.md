# ADR 004: React + TypeScript + Vite Frontend SPA

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
The Onboarding Wizard, live onboarding timer, and tenant-scoped retail dashboard require fast client-side state transitions, type-safe API contracts, and minimal build complexity.

## Decision
Build the frontend with **React 18+**, **TypeScript**, and **Vite**, communicating with FastAPI over REST JSON.

## Consequences
- **Positive:** Sub-second HMR during development, strict compile-time type safety, and simple static bundle serving via Nginx or CDN in Docker.
- **Negative:** Client-side routing requires fallback to `index.html` in production static servers.
