# ShopPulse AI — Day 1: Multi-Tenant Retail SaaS Foundation

Multi-tenant SaaS platform for independent retail shop owners (**Apparel Boutiques**, **Mobile & Accessories Shops**, and **Bakeries / Neighborhood Groceries**).

## Deliverables Index
- **User Research & Personas:** [docs/USER_RESEARCH.md](docs/USER_RESEARCH.md)
- **2-Page PRD (User Stories, AC, MoSCoW):** [docs/PRD.md](docs/PRD.md)
- **Architecture, RLS vs Schema-per-Tenant, ER Diagram & Unit Economics:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Architecture Decision Records (ADRs 001–005):** `docs/adrs/`
- **CI, Pre-commit & PR Workflow:** [.github/workflows/ci.yml](.github/workflows/ci.yml), [.pre-commit-config.yaml](.pre-commit-config.yaml), [CONTRIBUTING.md](CONTRIBUTING.md)
- **Docker Compose:** [docker-compose.yml](docker-compose.yml)

## Quickstart (Local)

### Backend
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
ruff check app tests
pytest -v
uvicorn app.main:app --reload
```

### Seed 3 Demo Businesses & Measure Onboarding Time
```bash
python scripts/generate_synthetic_data.py
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

### Docker Compose (Postgres 16 RLS + Backend + Frontend)
```bash
docker compose up --build
```
