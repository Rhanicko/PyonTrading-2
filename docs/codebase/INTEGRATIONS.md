# External integrations

## Integration inventory

| System | Type | Purpose | Auth / criticality | Evidence |
| --- | --- | --- | --- | --- |
| MetaTrader 5 | Local terminal | Broker quotes and candles | Existing terminal session; core source | `backend/app/adapters/mt5.py` |
| Public calendar | HTTP | Event context | Public; supporting source | `backend/app/adapters/calendar.py` |
| Fed, BLS, BEA, Census, Treasury, NY Fed, EIA and other public sources | HTTP | Labelled macro context | Some optional keys; supporting evidence | `backend/app/main.py`, `backend/app/config.py` |
| SQLite | Local database | Archived candles and research evidence | Local filesystem; core storage | `backend/app/storage/database.py` |

## Data stores

SQLite uses a local database and WAL; broker scope, timestamps, historical gaps and legacy symbol-only tables must be respected. `backend/app/storage/connection.py` owns the atomic review unit of work.

## Secrets and credentials

Operator and optional provider keys are loaded from environment or an owner token file (`backend/app/security/operator_access.py`, `backend/app/config.py`). A focused source-pattern scan did not find matching embedded private-key or common API-key patterns; this is not a complete secret audit. Rotation policy is not established [TODO].

## Reliability and failure behavior

The research pipeline uses bounded polling and retry settings; individual provider adapters have their own cache, timeout and fallback rules. Unavailable data remains labelled, not replaced with fabricated prices (`backend/app/config.py`, `backend/app/services/pipeline.py`).

## Observability

Bounded HTTP, worker, analyst, transaction and WebSocket-send spans feed a separate loopback Python monitor. It has its own SQLite history and read-only main-runtime collection. See `../WORKFLOW_MONITOR.md`. Frontend render acknowledgment, provider-internal traces and extended reliability remain unverified.

## Evidence

`backend/app/main.py`, `backend/app/config.py`, `backend/app/security/operator_access.py`, `backend/app/services/pipeline.py`.
