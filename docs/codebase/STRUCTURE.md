# Codebase structure

## Top-level map

| Path | Purpose | Evidence |
| --- | --- | --- |
| `backend/app/` | API, source adapters, research and SQLite storage | `backend/app/main.py` |
| `frontend/src/` | React dashboard, components, typed API clients | `frontend/src/main.tsx`, `frontend/src/App.tsx` |
| `backend/tests/`, `frontend/tests/` | Automated tests | test files and `frontend/playwright.config.ts` |
| `scripts/` | Launcher and research diagnostics | `scripts/launch.py`, `scripts/risk-backtest-audit.py` |
| `data/`, `output/` | Local data, backups and diagnostic artifacts | `backend/app/config.py` |
| `.agents/skills/`, `docs/` | Project procedures and documentation | `AGENTS.md` |

## Entry points

The launcher starts `app.main:app` using Uvicorn; `frontend/src/main.tsx` mounts React. Research, quote polling and source refresh workers start from the FastAPI lifespan in `backend/app/main.py`.

## Module boundaries

| Boundary | Owns | Must not own |
| --- | --- | --- |
| `backend/app/api/` | HTTP validation and route dispatch | Broker execution |
| `backend/app/adapters/` | Source-specific access | Invented replacement data |
| `backend/app/analysis/`, `services/` | Research calculations and orchestration | Broker order placement |
| `backend/app/storage/` | SQLite persistence | Rewriting frozen evidence |

## Naming and organization

Python modules generally use snake_case; React components use PascalCase, service files camelCase. The backend is organized mostly by layer; frontend imports are relative.

## Evidence

`AGENTS.md`, `scripts/launch.py`, `backend/app/main.py`, `frontend/src/main.tsx`.
