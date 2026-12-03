# Codebase concerns

## Top risks

| Severity | Concern | Evidence | Impact | Suggested action |
| --- | --- | --- | --- | --- |
| High | Historical costs, fills and independent out-of-sample evidence remain incomplete | `docs/BACKTEST_METHOD.md`, `README.md` | No credible net-profit or calibrated confidence claim | Collect source-backed prospective evidence before promotion |
| Medium | Legacy evidence is symbol-only and may overlap | `backend/app/storage/database.py` | Counts cannot establish broker-scoped independent outcomes | Preserve legacy evidence and design a versioned scoped successor |
| Medium | Quote/clock calibration may remain pending when market ticks do not advance | `backend/app/market/timestamps.py`, `backend/tests/test_broker_clock_recovery.py` | Source is unavailable until verified | Keep unavailable state and retry when ticks resume |
| Medium | Validation previously decoded full review JSON under load | `frontend/src/services/api.ts`, `backend/app/storage/database.py` | Panel could time out; proof extraction was narrowed | Continue load testing; no latency SLO has been established |

## Technical debt

The SQLite storage and dashboard modules are large and combine multiple responsibilities. Split only with parity tests and preserved API contracts (`backend/app/storage/database.py`, `frontend/src/App.tsx`).

## Security concerns

The live WebSocket previously accepted arbitrary browser origins; a source patch adds a loopback same-origin check. Local HTTP mutations use an operator token, but this is not a complete penetration test (`backend/app/main.py`, `backend/app/api/routes.py`).

## Performance and scaling

Research summaries still scan stored proof fields; refreshes and broker calls share limited local resources. The proof query now extracts only the needed JSON subdocument. Continue measuring worker latency and preserve source freshness when considering further caching (`backend/app/storage/database.py`, `backend/app/services/pipeline.py`).

## Fragile and high-churn areas

The scan sees only two recent Git commits, so churn is not a reliable risk estimate; substantial uncommitted changes also exist. Use focused regression tests when changing the coordinator, pipeline, storage and dashboard (`docs/codebase/.codebase-scan.txt`).

## Intent-dependent questions

No decision is required for the existing signal-only product boundary. [TODO] Long-term requirements for any future provider entitlements and retention policy remain unspecified.

## Evidence

`AGENTS.md`, `README.md`, `docs/BACKTEST_METHOD.md`, `backend/app/main.py`, `backend/app/storage/database.py`, `docs/codebase/.codebase-scan.txt`.
