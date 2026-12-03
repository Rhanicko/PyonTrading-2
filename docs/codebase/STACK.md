# Technology stack

## Runtime summary

| Area | Value | Evidence |
| --- | --- | --- |
| Languages | Python and TypeScript/React | `backend/app/`, `frontend/src/` |
| Python runtime | Python 3.12 in the inspected local environment; README specifies Windows x64 Python 3.11 or 3.12 | `README.md`, `.venv` |
| Package managers | pip and npm | `backend/requirements.txt`, `frontend/package.json` |
| Build | Vite and TypeScript | `frontend/package.json`, `frontend/vite.config.ts` |

## Production frameworks and dependencies

| Dependency | Version | Role | Evidence |
| --- | --- | --- | --- |
| FastAPI / Starlette / Uvicorn | 0.140.0 / 1.3.1 / 0.34.0 | Local HTTP and WebSocket service | `backend/requirements.txt`, `backend/app/main.py` |
| MetaTrader5 / NumPy | 5.0.6231 / 2.2.4 | Read-only terminal interface and arrays | `backend/requirements.txt`, `backend/app/adapters/mt5.py` |
| React / Lightweight Charts | 19.1.0 / 5.0.8 | Dashboard and charts | `frontend/package.json` |
| SQLite | Python standard library | Local research and source records | `backend/app/storage/database.py` |

## Development toolchain

pytest, Ruff, Vitest, TypeScript and Playwright are listed in `backend/requirements.txt` and `frontend/package.json`.

## Key commands

```powershell
.\setup.bat
cd backend; ..\.venv\Scripts\python.exe -m pytest -q
cd frontend; npm.cmd test
npm.cmd run build
npm.cmd run test:e2e
```

Run the directory-changing examples in separate shells. Ruff is available as `.venv\Scripts\python.exe -m ruff`.

## Environment and config

`backend/app/config.py` reads optional `PYON_*` variables; `.env.example` documents options. The launcher binds to localhost and depends on a local MT5 terminal for broker data. Official-source keys are optional and must not be printed.

## Evidence

`backend/requirements.txt`, `frontend/package.json`, `frontend/tsconfig.app.json`, `.env.example`, `scripts/launch.py`.
