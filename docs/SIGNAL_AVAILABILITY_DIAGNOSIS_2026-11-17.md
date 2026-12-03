# Signal availability diagnosis — 2026-11-17 PHT

## Finding

The live research worker runs, but **no automatic published signal was verified**.
This is not evidence of profitable or reliably frequent signals. Two distinct
problems must not be confused:

1. **Monitoring was interrupted overnight.** Windows power-event XML reports
   sleep from Nov 16 **22:23:43 PHT** to Nov 17 **07:40:33 PHT**. Recorded reviews
   have a corresponding 561.8-minute gap, from 22:20:02 to 07:41:47 PHT. The same
   web-server process survived the interval. These observations establish sleep,
   not whether idle timeout, the lid or a manual action caused it. No local bot
   can monitor or publish while Windows is asleep.
2. **The observed setups did not pass the publication rules.** At the initial
   inspection the structure vote was short, but momentum abstained (ADX about
   15.5, below its 18 threshold) and the range rule had no completed-close
   breakout. Only one of the required two rule votes supported the
   direction. M15 setup and M5 close-trigger stages were pending. A watch is not
   an entry signal.

At 08:07:50 PHT, the current-policy recorded-input funnel contained 28 decisions:
zero ensemble candidates, confirmed setups, eligible proofs or publications.
Rule agreement, completed-close trigger, source-backed levels and top-down
confirmation failed in all 28. Other data/risk gates failed in subsets, so no
single gate removal would have made this sample eligible. The existing 26
signal-history records were manual research snapshots, not automatic signals.

The primary M5 window also contained a gap. Some archive gaps coincide with
weekends or apparent broker session closures; the exact broker schedule has not
been independently verified. They were **not silently whitelisted**. Optional
cross-market configuration and licensed order-flow access remain separate
capability limitations, not invented data or extra directional votes.

## Changes

- **Automation → Keep PC awake while monitoring**: optional, off by default,
  protected by the existing local operator token and audited. A saved opt-in
  survives restart, but an idle-sleep lease is held only on verified AC power
  while the background research worker reports RUNNING.
- Battery power, unknown power, pause/stop or a detected error releases an
  existing lease; the check runs every five seconds and control changes wake it
  immediately. Acquisition and release use the same dedicated Windows thread.
  Shutdown releases the lease. No power plan, display timeout, lid policy,
  wake timer or broker setting is changed.
- Windows/API failures remain visible and do not claim active protection.
  The polling read explicitly closes its SQLite connection, including on errors.
  The browser shows pending changes immediately and rolls back failed requests.
- **Validation → recorded intelligence** now reports gaps longer than ten minutes
  in the current-policy recorded sample. It does not infer the cause, claim
  24-hour coverage or fill missing decisions with hindsight.
- Signal rules, thresholds, risk checks and publication requirements are
  unchanged. No historical signals were fabricated or backfilled.

Windows' documented API cannot prevent manual sleep or lid-triggered sleep:
[SetThreadExecutionState](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate).
AC status must be positively online; unknown is not accepted:
[SYSTEM_POWER_STATUS](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-system_power_status).

## Rule reachability diagnostic — not a profitability backtest

A read-only scan applied the current price/rule calculations to the last 1,000
archived completed M5 closes, Nov 9 01:20 UTC through Nov 16 23:45 UTC, retaining
only higher-timeframe candles available at each historical close.

| Price-only condition | M5 closes |
| --- | ---: |
| Two supporting rules without opposition | 106 |
| All required price confirmation stages | 12 |
| Directional completed-close breakout | 51 |
| All above plus required M5 continuity | 5 |

The five price-only short-context timestamps were Nov 13 **13:15, 13:20, 13:30,
16:00 and 16:05 UTC**. They show that the price rules are reachable, not that five
valid signals should have been published. Historical quote freshness, spread,
calendar/risk inputs and complete costs were unavailable for this diagnostic.
No live-policy replay, fill, profit or win-rate claim follows from these counts.
The diagnostic made no writes to production history.

## Verification

- Final backend full suite: **221 passed** in 122.35 seconds, including the
  connection-cleanup regression. The preceding affected run passed all 46 tests.
  One existing Starlette/AnyIO deprecation warning remains.
- Frontend: **39 unit tests passed**, TypeScript and production build passed.
- Affected Playwright suite: **21 passed** across desktop/tablet/mobile, including
  token protection, default-off, enable/disable, battery suspension, failed-control
  rollback, monitoring-gap display, qualified-signal alerts and frozen history.
  Fixture-qualified signals prove the application path, not real market quality.
- Actual rebuilt app: no horizontal overflow at 375/768/1024/1440 pixels; optional
  control visibly off; browser console reported zero errors and warnings.
- Real Windows integration with an isolated database: AC verified, lease acquired,
  then released on service stop; exit status zero. Production preference was not
  enabled. An earlier temporary-directory harness hit Windows file-cleanup locking;
  the retained-artifact rerun passed. This is not a claim to have repaired every
  existing database helper's resource lifetime.
- Restarted live app audit: **63.5 seconds, 30 HTTP checks, six observations, six
  MATCH replays, zero errors**. All 11 bot reports and the watch shared the decision
  trace. MT5 source was LIVE; publications remained WITHHELD.
  After loading the final connection-cleanup change, a readiness-checked restart
  audit passed **21.9 seconds, 15 HTTP checks, three MATCH replays, zero errors**.
  The actual power endpoint confirmed enabled=false, active=false and state=OFF.
- SQLite quick check `ok`, no foreign-key violations. Every baseline row across
  eight signal/research/archive tables retained unchanged. Ruff and whitespace
  checks passed (Git emitted normal Windows line-ending warnings).

Evidence: `output/signal-availability-2026-11-17/` contains the pre-change database
backup, live-audit JSON and isolated native-lease result. Browser screenshots are
under `output/playwright/monitoring-power*.png`. Runtime artifacts are ignored by
Git and can contain local market research; do not publish database backups.

## Use and remaining limits

Open **Automation**, enter the existing local operator token and enable the
checkbox if desired. Configure `PYON_OPERATOR_TOKEN` in the server's local
environment and restart first if it has not been configured. Never share the token.
Leave MT5, the app and internet available. Protection does not wake a sleeping PC
and is suspended on battery. Production remains **off until explicitly enabled**.

The operational sleep gap now has an opt-in mitigation and visible diagnostics;
signal profitability and live publication frequency remain **unvalidated**.
Broker-session schedule verification, uninterrupted forward evidence, genuine
historical quote/calendar inputs and complete costs are still needed. No bots
were retrained, no thresholds were loosened, and no orders were placed. These
changes are local only; nothing was committed or pushed.
