# Architecture

## Architectural style

Layered local workstation with adapter-based sources, a React client, SQLite persistence and asynchronous polling. It is explicitly signal-only and source-labelled (`AGENTS.md`).

## System flow

```text
MT5 and public/official sources -> adapters -> coordinator and risk checks
 -> scoped SQLite review/evidence -> HTTP/WebSocket -> React dashboard
```

The lifespan constructs services, starts the quote poller and research worker, and closes them on shutdown (`backend/app/main.py`). `ResearchPipeline` archives completed bars, coordinates research and stores a completed review; `ResearchCoordinator` builds analyst and gate results. API routes expose source state and decisions to the client.

## Responsibilities

| Layer | Owns | Must not own | Evidence |
| --- | --- | --- | --- |
| Adapters | Provider access and source status | Assumed replacement prices | `backend/app/adapters/mt5.py` |
| Research | Completed-candle analysis and abstention | Orders | `backend/app/services/research.py` |
| Pipeline | Background scheduling and atomic review persistence | Retrospective new facts | `backend/app/services/pipeline.py`, `backend/app/storage/connection.py` |
| Client | Presentation and user requests | Secret persistence or market-data invention | `frontend/src/App.tsx`, `frontend/src/services/api.ts` |

## Reused patterns

Provider adapters isolate external sources; SQLite transactions group related review writes; typed schemas define API payloads; the WebSocket broadcasts quote and review updates.

## Known architectural risks

Legacy evidence is symbol-only and may mix broker history; it is not a broker-scoped performance sample. Provider availability, complete historical costs and profitability remain unproven.

## Evidence

`backend/app/main.py`, `backend/app/services/pipeline.py`, `backend/app/services/research.py`, `backend/app/storage/database.py`, `frontend/src/App.tsx`.
