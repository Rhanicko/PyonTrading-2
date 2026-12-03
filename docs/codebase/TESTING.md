# Testing patterns

## Test stack and commands

pytest 9.0.3 and FastAPI TestClient cover backend behavior. Vitest covers frontend units; Playwright covers browser flows (`backend/requirements.txt`, `frontend/package.json`).

```powershell
cd backend; ..\.venv\Scripts\python.exe -m pytest -q
cd frontend; npm.cmd test
npm.cmd run test:e2e
```

Run directory-changing examples in separate shells. A configured coverage command and threshold were not established [TODO].

## Test layout

`backend/tests/test_*.py`, `frontend/tests/*.test.ts` and `frontend/tests/e2e/*.spec.ts`; browser projects are configured in `frontend/playwright.config.ts`.

## Scope matrix

| Scope | Covered | Target | Notes |
| --- | --- | --- | --- |
| Unit | Yes | Calculations, contracts, UI services | Fixtures are not market validation |
| Integration | Yes | SQLite and API boundaries | Some providers use test doubles |
| Browser | Yes | Desktop, tablet and mobile Chromium projects | Full run results vary; inspect current output |
| Live source | Partial | Local MT5 and optional public sources | Market closure and entitlements constrain verification |

## Mocking and isolation

Tests use pytest temporary directories and injected source doubles; Playwright routes fixture responses. Tests must never use live order execution or rewrite the user database.

## Coverage and quality signals

Numerical coverage and a verified CI threshold are [TODO]. Historical replay is not a broker fill or evidence of profitability.

## Evidence

`backend/tests/test_research_pipeline.py`, `frontend/tests/e2e/research-bots.spec.ts`, `frontend/playwright.config.ts`.
