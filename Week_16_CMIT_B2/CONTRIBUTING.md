# Contributing & PR-Based Workflow

## Branching & Pull Requests
1. Never commit directly to `main`.
2. Create a feature branch from `main`:
   ```bash
   git checkout -b feat/short-description
   ```
3. Run local checks before opening a PR:
   - Backend: `cd backend && ruff check app tests && pytest -v`
   - Frontend: `cd frontend && npx tsc --noEmit && npm run build`
4. Open a Pull Request using `.github/pull_request_template.md`.
5. Require green GitHub Actions CI (`Backend Lint & Isolation Tests` + `Frontend Typecheck & Build`) before merging.

## Secrets Management
- Copy `.env.example` to `.env` for local runs.
- Never commit `.env`, API keys, or private keys (`detect-private-key` pre-commit hook enforces this).
- Production secrets are injected via environment variables / GitHub Actions Secrets.
