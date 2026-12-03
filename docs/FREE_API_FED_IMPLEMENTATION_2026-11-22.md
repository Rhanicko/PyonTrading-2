# Free API implementation — first verified slice

Implemented locally on 2026-11-22. This is a software/source integration report,
not proof of more accurate or profitable XAUUSD predictions.

## Findings and changes

1. **Evidence separation:** a document must not enter numeric actual/reference
   storage with a dummy value. Added strict typed document/feed contracts, separate
   append-only metadata versions (SQLite migration 15), aware ordered timestamps
   and explicit `signal_authority: false`. Existing release/consensus contracts
   remain compatible; broader forecast-contract expansion is not complete.
2. **Scheduling bottleneck:** an Event-controlled slow reference blocked a new
   short-document refresh on the sequential optional lane. Added one bounded,
   independently coalesced document worker with shutdown and operational metrics.
   No thread per provider, new event bus or network work in a snapshot/replay.
3. **Fed sources:** connected the official monetary-policy and speech feeds through
   raw-byte/BOM-aware, bounded, issuer-validated parsing. Classifies statement,
   minutes, speech and notice without inferring a gold direction. Rejects unsafe
   XML, forbidden URLs/redirects, conflicting duplicates and future timestamps.
4. **Recovery:** last-good notices remain explicitly delayed after failure;
   persistent retries survive restarts and parser upgrades. A reproduced parser-
   upgrade cooldown bypass was corrected. One cache failure cannot hide the other
   feed or numeric research context. RSS corrections append versions; they do not
   rewrite historical evidence. Even changes after the display excerpt alter the
   metadata version hash.
5. **Connections/UI:** research snapshots capture `document_sources` separately
   from numeric observations. The news API exposes independent typed feed states.
   News intelligence has an expandable Fed panel with publication/retrieval times,
   source evidence and issuer links. React escapes summaries; the panel does not
   render arbitrary provider HTML. Removed an empty event selector/navigation
   found during real-browser testing. No extra dashboard height or polling loop.

## Verification

All fixtures use temporary databases. No synthetic signal was inserted into the
live journal. Generated evidence and the private backup are ignored by Git.

| Check | Observed result |
| --- | --- |
| Read-only P0 baseline | 84 focused tests; seven HTTP 200 reads; 11 analysts sharing one decision; SQLite checks clean |
| First complete backend run | 612 passed; no failures. Its 72 warnings include the existing dependency warning plus JUnit format warnings |
| Latest Fed focused suite | 26 passed, one existing Starlette/AnyIO deprecation warning |
| Final complete backend rerun | 615 passed in 302.56s; one existing Starlette/AnyIO warning; no failures |
| Frontend | 113 tests passed; TypeScript/Vite production build passed |
| Post-integration frozen replay | 246 MATCH: 55 v8, 77 v9, 114 v10; read-only; no test signals |
| Actual Fed HTTP/cache | Both READY, 15 monetary-policy notices and 15 speeches; 30 version records |
| Chrome layout | 375/768/1024/1440px; no horizontal page/dialog/feed overflow; dialog inside viewport |
| Browser fault/recovery | Delayed retained metadata, unavailable/empty speech feed, independent calendar failure and recovery passed using browser-only GET interception |
| Browser empty-state regression | Failed before the patch; passed after rebuilding: no blank event selector or empty left navigation |
| Database | Consistent pre-migration backup; post-migration quick_check ok, zero foreign-key violations |
| Runtime connections | Ten successful GETs, 11 analysts sharing one decision, both document sources captured; worker failures zero |
| Code/browser checks | Focused Ruff and whitespace checks passed; Chrome console had zero errors/warnings during the checked flow |
| Second real refresh | Both feeds refreshed automatically after becoming due, preserving first-observed times; ordinary monitoring-cycle delay remained explicitly DELAYED until completion |

Detailed local evidence:

- `output/free-api-baseline-focused-2026-11-22.xml`
- `output/free-api-fed-contracts-2026-11-22.xml`
- `output/free-api-fed-backend-2026-11-22.xml`
- `output/free-api-fed-backend-final-2026-11-22.xml` (final rerun)
- `output/free-api-fed-replay-2026-11-22.json`
- `output/free-api-fed-runtime-2026-11-22.json`
- `output/playwright/fed-documents-{375,768,1024,1440}.png`
- `output/playwright/fed-documents-feed-failure.png`

Private pre-migration backup:
`output/backups/pre-fed-documents-20261122T015128Z.db` (191,713,280 bytes;
quick_check ok, schema version 14). Do not publish the database or restore an
older copy over newer live evidence. Migration 15 is additive; disable document
wiring first if rollback is needed, leaving the version table/audits intact.

## Market evidence and remaining work

- The broker remains `SOURCE_ERROR / BROKER_CLOCK_CALIBRATION_PENDING`; document
  success does not restore missing market prices or authorize entry levels.
  Existing automatic XAUUSD journal count is ten, not new signals from this work.
- These feeds have a 15-minute cache/due time; the next active monitoring cycle
  schedules downloads. Screen polling is five seconds, not a release wire. A
  current cache can contain an old publication. No full linked
  article, text-diff prediction, hawkish keyword vote, signal notification lane,
  calibrated probability, training promotion or trading-rule relaxation was added.
- P1 forecast/consensus contract expansion and the rest of P2 (bounded issuer-only
  article retrieval, deterministic supported comparisons and deduplicated attention)
  remain next. Then implement P3 SOFR/EFFR matched-date reference context. P4 onward
  and owner-key-dependent live tests remain pending, as specified in the plan.
- Statistical promotion still needs chronological cost-aware history and forward
  outcomes. A short local check is not a 24-hour soak or reopening test. Existing
  synchronous shadow-run timeout and insufficient usable labels remain unresolved.
- No orders, broker/account/MT5/power changes, credentials, model weights, Git
  commit/push or deployment. Existing unrelated worktree edits were preserved.

The controlled local service restart briefly produced five expected connection-
refused/WebSocket console messages while its port was down. They were inspected;
the service and browser reconnected, the ten-GET audit passed again, and a fresh
browser load had zero console errors/warnings. These are not hidden as successful
market-data fetches; broker clock calibration is still unresolved.
