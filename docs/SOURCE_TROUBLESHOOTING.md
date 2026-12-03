# Fixing market-source problems without Codex

PyonTrading runs locally. It does not need a Codex subscription to fetch prices,
run its analysts, record signals or retry its connection. It does need this PC,
the local backend, MT5, an active broker connection and available market data.
No program can create fresh broker ticks while the symbol is closed or the
broker feed is stopped.

## Quick check

1. Open `Start-PyonTrading2.bat` normally. Leave MT5 open.
2. Double-click `Check-Market-Source.bat` in the project folder. It only reads
   four local API endpoints. It does not change settings, expose account login
   IDs/passwords or send orders.
3. Read its **Next** instruction. The chart also has **Source help & retry** and
   a **Check source** button. The button refreshes data; it does not switch
   accounts, change rules or reset your database.

PowerShell alternative, from the project folder:

```powershell
.\.venv\Scripts\python.exe scripts\source-doctor.py
```

If using a nonstandard port, add `--port 8766` with your actual port. Exit code
0 means verified at that check, 2 means waiting/degraded, 1 means action is
needed. A nonzero code never means the tool modified anything.

## What the states mean

| State | Meaning / action |
| --- | --- |
| VERIFYING CLOCK | MT5 is connected, but two recent advancing observations have not yet confirmed its clock. A frozen tick cannot establish the offset. Leave MT5 open; polling continues automatically. On a closed market this wait can last until fresh ticks resume. |
| RECORDED HISTORY | Display-only completed candles from your existing exact broker/symbol/timeframe archive. The recording time is shown below the chart. These are not live quotes or new signals. |
| RECORDED M5 → M30 | A display-only M30 view aggregated from six contiguous completed same-broker M5 bars per bucket. Incomplete buckets are skipped; no gaps are filled and no broker M30 spread is invented. |
| STALE / DELAYED / MARKET CLOSED | The latest broker tick is old or the session is inactive. Check the actual symbol schedule and MT5 connection. Indicative session names are not a broker holiday calendar. |
| DISCONNECTED | Check MT5's connection indicator, internet and login inside MT5. Do not paste passwords into this application or chat. Reopen the launcher if MT5 was closed. |
| SYMBOL NOT SELECTED / missing history | Select only an exact symbol listed by your broker. Open that chart in MT5 and allow its history to load. A first installation may have no local archive yet. |
| FUTURE BROKER TIMESTAMP | Check Windows automatic date/time and time synchronization. Do not manually force an offset. If correct time and advancing ticks still produce this after reopening the app, save the reason codes for a developer. |
| Source identity unavailable | No archive from an unknown/different broker is substituted. Restore MT5's connection first. |

When advancing ticks return, the existing two-observation calibration and fresh
quote checks must pass before live prices or signals resume. Archived candles
are returned only by the display endpoint, never injected into the live adapter
or used to bypass publication checks. The chart switches back on its next
successful native refresh; **Check source** can request that refresh immediately.

## If the backend itself will not start

Check `logs/launcher.log` and `logs/server-error.log`. Reopen the launcher once.
If it reports a port conflict, do not terminate unknown processes. Close the
duplicate PyonTrading instance you recognize, or ask a developer to identify it.
Do not delete `data/pyontrading2.db`, reinstall everything, disable security or
reset strategy thresholds as a feed repair.

For a developer, share the checker output and the relevant error lines, not the
whole data directory, operator-token file or broker credentials. Logs can
contain local paths; inspect/redact before sharing. No subscription or paid feed
purchase is required for these checks. Broker outages, closed sessions, a
sleeping PC and clock changes cannot be guaranteed away by this patch.

## Saved reviews, settings and experiments

An owner-token error is not an MT5 feed failure. Settings changes, saved manual
reviews and new validation/backtest runs require the local operator token.
Automatic monitoring and read-only source/history views do not require this UI
token. The **Sources & rules → Local operator token** field is in-memory only;
reload clears it. Do not enter a broker password or share the private token file.

If owner access has not been configured, follow the UI bootstrap instructions.
From the project root, an owner can explicitly run:

```powershell
.\.venv\Scripts\python.exe scripts\configure-research-access.py
```

Read the script's private-file/restart instructions. This test run did not execute
it or alter access configuration. Do not disable authentication as a workaround.
A failed **Save review snapshot** now reports its error beside that button,
separately from source-refresh failures.

Archive jobs can report failed startup/scheduling instead of remaining falsely
running. Check existing job results before retrying an expensive experiment.
Browser polling stops after 15 minutes, even if server work is still running;
refresh results instead of assuming a timeout cancelled it.

## Optional reference or news failures

Validation's **USD / real-yield backdrop** shows dated official reference data,
not live DXY or a signal approval. Missing/stale/misaligned sources produce no
assessment. No key purchase is required for the Fed broad-dollar or Treasury
reference readers. HTTP failures retain reason codes and bounded cooldown;
reloading a page must not force requests past provider rate limits. The Fed HTML
reader's explicit content negotiation fixes the reproduced 406 response, not all
possible upstream outages. Keep the source URL, status and reason code if an
issuer changes its page again; do not delete the database/cache to bypass checks.

Invalid, future or timezone-naive official-news timestamps withhold confirmation
instead of crashing the whole analysis. More unavailable sources never justify
pretending they confirmed a signal. See `FREE_OFFICIAL_SOURCES.md` for cadence,
units, known-at timestamps and remaining coverage gaps.

## Timestamp reference

The [official MT5 Python documentation](https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesfrom_py)
documents UTC input/output semantics and terminal history limits. This app also
retains raw timestamps and empirically confirmed broker corrections because its
connected feed has exhibited a server-clock offset. It never infers a new
correction merely from the age of a frozen tick.
