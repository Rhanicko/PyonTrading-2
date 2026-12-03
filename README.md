# PyonTrading 2

PyonTrading 2 is a local, read-only XAUUSD market-data workstation for a **locally installed and already logged-in MetaTrader 5 terminal**. It is a new independent application: it has no broker-order code and does not request broker passwords.

## Current scope

- Starts a configured or conventionally installed MT5 terminal once when PyonTrading starts, then reports a clear disconnected state if MT5 is absent, still starting, or later closed.
- Uses only MT5 broker bid/ask, symbol metadata and candle data for broker pricing. It never replaces a missing broker quote with a reference or synthetic price.
- Marks the latest MT5 candle as **FORMING** and keeps prior candles as completed. Displayed prices use two decimals; the API preserves broker precision.
- Serves a React dashboard from the single local FastAPI process at `http://127.0.0.1:8765` with REST snapshots and a bounded WebSocket quote poller.
- Creates a local SQLite database in WAL mode for non-sensitive settings plus immutable, completed broker-candle and research evidence records.
- Includes completed-candle technical context: confirmed swings, completed-close BOS/CHOCH events, three-candle fair value gaps, EMA, RSI and ATR. Each pattern retains confirmation timing so it cannot appear before it could have been known.
- Runs a background research pipeline independently of the browser. It archives completed M5/M15/H1/H4 bars, queues a cross-bot review on a new completed M5 bar, persists the exact public-calendar response used, and creates outcome labels only after later completed M5 bars exist.
- Provides an **Monitoring** screen for the background research worker. A local operator token is required to pause or resume it; the choice persists across app restarts and is audited. An in-flight cycle may finish before the pause takes effect. This control does not arm or submit broker orders.
- Offers optional **Keep PC awake while monitoring** in Monitoring: Windows idle-sleep protection only while plugged in and research is running, off by default and protected by the same operator token. It does not override lid/manual sleep or change the power plan. Validation shows gaps in the recorded monitoring sample; see [signal availability diagnosis](docs/SIGNAL_AVAILABILITY_DIAGNOSIS_2026-11-17.md).
- Keeps live reviews separate from historical calibration, retries a transient failed current-candle review safely (three total attempts before any persisted decision), and isolates optional context/depth and per-timeframe source failures. Research network shows actual worker health, evaluation age and actionable capability limitations; see [bot continuity review](docs/BOT_CONTINUITY_REVIEW_2026-11-17.md).
- Runs a bounded chronological strategy calibration only when the broker exposes at least 5,000 completed M5 bars. Every calibration remains `REVIEW_REQUIRED`; it is never automatically promoted into an execution model.
- Runs source-labelled research bots for broker data quality, multi-timeframe structure, momentum, public/official macro schedules, optional cross-market context, and a versioned deterministic-rule ensemble. Each bot can abstain independently.
- Shows indicative entry, stop, TP1 and TP2 reference levels on the main desk only for an active directional watch with a fresh nearby MT5 quote and completed M5 ATR. The simple 1R/2R levels are unvalidated research, disappear when gates withhold the watch, and are never broker orders.
- Adds professional completed-candle research for liquidity sweeps/reclaims, IANA-session opening ranges, VWAP/relative tick activity, estimated delta and a close-bucket profile proxy. Each result identifies whether it is broker tick activity, an estimate, genuine futures data, or unavailable.
- Persists append-only professional strategy-module observations with their source labels and risk-review disposition after a completed M5 pipeline run.
- Checks tick freshness, completed-candle gaps, spread anomalies, retained broker-clock normalization, and observed broker-session state transitions before a research watch condition can pass.
- Reads official release schedules from BLS, BEA and the Federal Reserve with source URLs and retrieval timestamps. Official schedule availability is not represented as official forecast/actual data; the configured public calendar remains separately labelled.
- Freezes completed-candle decision inputs, rule versions, source state, spread and known missing cost fields in SQLite. Hypothetical paper candidates are outcome-labelled only after 12 later completed M5 bars exist.
- Exposes descriptive frozen-observation and paper-candidate counts, local audit events, and a token-protected paper-candidate kill switch. Legacy unscoped, overlapping labels do not provide held-out accuracy; the separate archive lab reports its own chronological research partitions. Model promotion remains manual and research-only.
- **Sources & rules** separates required source health from supporting tick proxies and optional context/depth/futures research. Checks refresh every 30 seconds while the page is visible, with **Check sources** for manual retry and broker-scoped historical archive diagnostics. It never accepts provider credentials; unavailable licensed futures flow is not a mandatory setup step.
- Withholds hypothetical paper candidates unless commission and slippage inputs are source-backed; a directional watch alone cannot become a paper result.
- Keeps an append-only local **Signal History** of every research screen returned after **Analyze market**, including `NO_TRADE` and unavailable outcomes, their source timestamp, reason codes, and an evidence fingerprint. It is an audit trail of research provided—not a trade ledger or execution log.

Not implemented yet: a licensed COMEX/futures executed-flow and consolidated-depth provider, authentic volume-at-price/footprint data, verified broker commission/slippage/swap capture, tick-level observed fill-quality measurement, complete multi-provider calendar/news verification, validated structural entry/stop/target strategies, position sizing, drift thresholds, human-reviewed promotion acceptance thresholds, a multi-pair screener, full event-driven bid/ask replay, and real machine-learning/Kronos model training. A local calibration or historical replay is not a performance guarantee or high-confidence signal. Real-money order execution is intentionally absent.

## Recent research-control additions

- Local owner-controlled enablement for the three deterministic research votes,
  scoped to the exact configured broker symbol. Changes require the existing
  local operator token and apply only to future research.
- A central research veto consumes quote freshness, broker contract metadata,
  data-integrity/spread state, calendar risk and strategy conflicts. It can
  only reduce eligibility; it cannot create an order, trade level or size.
- Typed local API endpoints now cover exact symbols, calendar, worker/jobs,
  model registry, strategy configuration, and explicitly disabled Kronos
  status/forecasts.

## Recorded research intelligence

The market desk calendar now includes **inline news analysis** and a full
**News intelligence** view: read-only,
conditional gold up/down/two-way scenarios, public actual-versus-forecast
comparisons, overlapping-release warnings, methodology sources, and observed
completed-M5 reactions when available. The calendar preview and dialog share a
five-second refresh while the market desk is active; the shared calendar retains
its configured cache interval. These
are not calibrated predictions or extra signal votes. See
[scope, formulas and test evidence](docs/NEWS_INTELLIGENCE_2026-11-18.md).

Open **Validation → Research intelligence lab** for broker-scoped publication
bottlenecks, paired rule agreement, recorded-input replay and source contracts.
The background worker records new reviews automatically; historical runs without
the original inputs are not fabricated or upgraded into replay evidence.

- `Verify latest replay` compares the complete coordinator response against its
  frozen quote, candle, calendar, depth, context and control inputs.
- Outcome experiments evaluate 15/60/240-minute completed-close returns, not
  broker fills. Spread-adjusted points are not net profit.
- Set `PYON_OPERATOR_TOKEN` before startup (or provision the private owner file
  below) and enter the same token in the lab to
  run/persist experiments or reserve a future evaluation period. The browser does
  not save it. Basic collection, diagnostics and replay do not require the token.
- The optional public BLS CPI reader uses a six-hour persistent cache. Revisions
  retain their first observed vintage; missing values remain missing. It is not
  an instant news-release/consensus feed and does not change live votes.
- Free official context now also includes Treasury 5/10-year daily real yields
  and CFTC weekly gold positioning. The lab shows their recorded values, dates
  and delay status. These are shadow context, not replacements for broker yields,
  real-time flow or calibrated confidence. See the
  [source contracts and boundaries](docs/FREE_OFFICIAL_SOURCES.md).

Details, verification evidence and remaining prerequisites:
[intelligence implementation report](docs/INTELLIGENCE_IMPLEMENTATION_2026-11-16.md).

**Validation → Shadow research workbench** also offers broader historical
coordinator replay and fixed shadow comparisons. Reconstructed price candidates
are separate from complete-policy frozen decisions; missing historical quote,
calendar and cost evidence does not become a qualified signal. New shadow models
collect prospective-only forecasts; the automatic monitor checks calibration,
baseline loss and deterioration every five minutes without promoting models.

Provision local research access once, without printing or rotating its token:

```powershell
.\.venv\Scripts\python.exe scripts\configure-research-access.py
```

Restart normally. The private `%LOCALAPPDATA%\PyonTrading2\operator-token.txt`
file is outside this repository and restricted to the Windows owner. Read it
locally for the operator field; never share or commit it. Existing explicit
environment tokens take precedence. The browser never persists it.
With Microsoft Store Python, Windows may redirect this folder into LocalCache;
use the physical file path printed by the provisioning command.

News records genuinely observed pre-release consensus vintages. Census public
bulk construction references need no key; optional structured BEA GDP and FRED
require server-only `PYON_BEA_API_KEY` / `PYON_FRED_API_KEY`. These references do
not supply a guaranteed original-release/consensus wire. Exact configured DXY and
US10Y symbols can provide synchronized completed-M1 broker context; nominal
bond/yield prices are not real yields. Licensed futures flow stays unavailable
unless an entitled source is supplied. See the
[second-stage implementation report](docs/RESEARCH_PHASE2_IMPLEMENTATION_2026-11-20.md).

Read-only running-system check:

```powershell
.\.venv\Scripts\python.exe scripts/audit-intelligence.py --seconds 330 --output output/intelligence-audit.json
```

## Prerequisites

1. Windows 10/11 x64.
2. Python **3.11 or 3.12 x64** installed from python.org and available as `python` in a new PowerShell window. The pinned MT5 wheel is Windows x64 compatible with both versions.
3. Node.js and npm for the first frontend build.
4. MetaTrader 5 desktop terminal installed and logged in to the intended account at least once. PyonTrading starts it once on application startup using MT5's saved session; no password is entered into this application.

## First run

Open ordinary PowerShell in this folder. This project deliberately does not bypass your PowerShell execution policy.

```powershell
.\scripts\environment-report.ps1
.\setup.ps1
.\Start-PyonTrading2.ps1
```

The launcher opens `http://127.0.0.1:8765`. If your PowerShell policy blocks local scripts, use the policy your organization permits, or use the direct Command Prompt alternatives below; neither route bypasses the policy:

```bat
setup.bat
Start-PyonTrading2.bat
```

## Daily desktop launch

After the first setup, double-click **PyonTrading 2** on your Windows Desktop. It starts the local workstation in the background when needed, starts MT5 once if it is not already running, waits for the workstation to become ready, then opens the dashboard explicitly in **Google Chrome**. Chrome must be installed. It also starts/reuses the separate workflow monitor at `http://127.0.0.1:8766` and opens that in your default browser. Closing MT5 later disconnects the feed; the running workstation does not relaunch it.

The [workflow monitoring guide](docs/WORKFLOW_MONITOR.md) explains real execution traces, module inspection, read-only health checks, isolated regression tests, retention and unverified workflows. The monitor uses its own SQLite file, never changes trading records and never submits orders. `--no-browser` starts/reuses both services without opening tabs. A monitoring failure does not stop the workstation.

The Desktop, batch and permitted PowerShell entry points share `scripts/launch.py`.
Startup waits up to 90 seconds, verifies the application's health identity, and
serializes repeated clicks to avoid duplicate servers. `PYON_PORT` is respected;
the default is 8765. The batch alternative works without changing PowerShell's
script execution policy. `Start-PyonTrading2.bat --no-browser` starts/reuses the
background service without opening a tab. Errors are recorded in
`logs/launcher.log` and `logs/server-error.log`; unrelated port owners are never
stopped automatically. If startup times out, check those logs before retrying.

For feed errors, double-click `Check-Market-Source.bat` for a read-only diagnosis.
See [source troubleshooting](docs/SOURCE_TROUBLESHOOTING.md). No Codex subscription
is required to run the system or this checker. Clock verification can wait for
advancing ticks during closure; an available exact-broker archive keeps the chart
readable but never enables live quotes or signals.

On first connection, add your broker's exact gold symbol to MT5 Market Watch, then select the discovered alias in the dashboard. The app will not guess `XAUUSD`, `XAUUSDm`, or `GOLD`.

## Market data and signal research

PyonTrading is a read-only market-analysis and signal provider. MT5 supplies quotes,
completed candles and source metadata. Connect the desktop terminal to the intended
market-data source and choose its exact discovered gold symbol. Trading permissions
are not required. Credentials stay in MT5.

There is no HFM account selector, demo binding, balance/equity view, account-management
API, broker-order controller or position management. Background analyst bots are
coordinated research functions, not autonomous traders. Existing immutable signal
history and decision evidence are preserved.

For optional DXY, Treasury-yield, oil, or volatility context, use **Context setup** in the dashboard and enter the corresponding exact broker symbol only after it is available from that broker. The app validates the exact symbol, adds it to MT5 Market Watch when needed, persists it locally, and refreshes the read-only context service without a restart. Startup environment values remain optional defaults only. These features are explicitly contextual, never causal proof or an execution trigger. To operate the local paper kill switch, set a strong `PYON_OPERATOR_TOKEN`; the API rejects control changes when that token is not configured.

Use **Monitoring** to inspect the connected workflow and pause/resume background
research. State changes require a strong local `PYON_OPERATOR_TOKEN`; the browser
keeps it in memory only. The worker starts with the app when monitoring is enabled,
independently of which page is open. Pausing stops new worker cycles, not on-demand
research reads. Keep-awake protection remains optional and off unless you enable it.

History recovery can continue from verified completed broker candles while the
current quote is stale or closed; this never permits stale-quote signal publication.
Recent collection expands within bounded timeframe limits after an outage. Missing
broker data and outages beyond those limits remain explicitly incomplete.

## Development and checks

```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m pytest
..\.venv\Scripts\python.exe -m ruff check app tests
Pop-Location

Push-Location frontend
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
Pop-Location
```

For development UI work, use `npm.cmd run dev` in `frontend`; daily use always goes through `Start-PyonTrading2.ps1` so FastAPI serves the built files.

## Data status meanings

`LIVE`, `DELAYED`, `STALE`, `DISCONNECTED`, `MARKET_CLOSED`, `NOT_CONFIGURED`, `HISTORY_INSUFFICIENT`, and `SOURCE_ERROR` are explicit API and UI states. A stale or unavailable quote never becomes a signal. The current Phase 1 decision remains `DATA UNAVAILABLE` or `NO TRADE`; it does not recommend an order.

## Privacy and safety

- Binds only to `127.0.0.1`.
- `.env`, the local database, logs, generated assets and dependencies are ignored by Git.
- The application does not contain an MT5 trade placement call.
- A connected MT5 account mode is shown as Demo/Live/Unknown without displaying the account number.

See [architecture](docs/ARCHITECTURE.md), [professional analysis](docs/PROFESSIONAL_ANALYSIS.md), [data provenance](docs/DATA_PROVENANCE.md), [risk policy](docs/RISK_POLICY.md), and [troubleshooting](docs/TROUBLESHOOTING.md).

