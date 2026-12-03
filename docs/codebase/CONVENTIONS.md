# Coding conventions

## Naming rules

| Item | Observed rule | Example |
| --- | --- | --- |
| Python files and functions | snake_case | `backend/app/services/signal_outcomes.py` |
| React components | PascalCase | `frontend/src/components/LiveResearchWatch.tsx` |
| Types | PascalCase | `frontend/src/types/api.ts` |
| Environment variables | upper snake case, `PYON_` prefix | `backend/app/config.py` |

## Formatting and linting

TypeScript strict and unused checks are enabled in `frontend/tsconfig.app.json`. Ruff is installed in `backend/requirements.txt`; a project-level formatter configuration was not established in this audit [TODO]. Run `npm.cmd run typecheck` in `frontend/` and `.venv\Scripts\python.exe -m ruff check` against selected backend paths.

## Imports and modules

Backend imports generally use `app.*`; frontend uses relative imports. A formal barrel-export policy is not established [TODO].

## Errors and logging

Source and research failures use explicit statuses and reason codes; state-changing routes require a local operator token where configured. Logging uses Python `logging`. Do not log tokens, credentials or raw sensitive payloads (`AGENTS.md`).

## Testing conventions

Python tests live under `backend/tests/test_*.py`; frontend unit tests use `frontend/tests/*.test.ts`; browser tests are in `frontend/tests/e2e/`. Fixtures and injected adapters isolate providers. An enforced coverage threshold was not established [TODO].

## Evidence

`AGENTS.md`, `backend/app/api/routes.py`, `backend/app/services/pipeline.py`, `frontend/tsconfig.app.json`, `frontend/package.json`.
