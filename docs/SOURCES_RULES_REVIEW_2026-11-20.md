# Sources & rules review — 20 November 2026

## What these controls do

This page configures **read-only analysis**, not broker trading. The three switches affect future completed-candle votes in the same coordinator:

| Rule | Actual calculation | Purpose |
| --- | --- | --- |
| Structure alignment | Multi-timeframe completed-candle structure | Directional context |
| Momentum alignment | EMA 20/60, RSI, MACD and ADX agreement | Momentum confirmation or abstention |
| Range breakout | Completed close beyond the prior 20 closes, with range/context checks | Breakout confirmation or abstention |

At least two rules must agree. Disabling a rule makes its vote abstain; it does not weaken data, calendar, risk or publication gates. Enabled is not proof of profitability.

| Source group | Inputs | Meaning |
| --- | --- | --- |
| Required availability checks | MT5 terminal, fresh quote, completed M5 candles, USD calendar | Core source prerequisites; full timeframe coverage and publication proof are checked separately |
| Supporting analysis | Broker tick activity | Broker participation proxy, not consolidated traded volume |
| Optional research | Broker depth, exact cross-market symbols, licensed futures flow | Missing inputs limit dependent research; they are not mandatory setup tasks for core price rules |

## Problems corrected

- A connected terminal/readable history could look healthy even when its quote was stale. Added an explicit quote check and preserved quote status in the response.
- Context exceptions and stale configured inputs could be misreported as unconfigured, or hidden by another healthy context symbol. Failures, partial availability and unconfigured inputs are now distinct.
- Exceptions from core native reads or archive queries could erase the diagnostic response. Independent checks remain inspectable, with explicit failure reasons and no private exception messages.
- A terminal-source change during the check could mix evidence. The connection is rechecked; mismatched/unverified scope discards broker readiness and archive coverage while keeping the public-calendar result separate.
- Missing optional feeds appeared compulsory. They now live under optional diagnostics. There is no nonfunctional futures activation button or guessed substitute.
- Settings/strategy errors used the global market-feed banner and could be cleared by an unrelated refresh. Feedback is now local to the relevant card.
- Unbounded settings writes could leave controls stuck. PUT requests now time out and release busy state for retry. A timeout does not prove that a server-side write was rolled back.
- Concurrent rule writes and older refresh responses could display stale choices. Writes are serialized, pre-mutation refreshes cannot overwrite their response, and source-generation guards reject obsolete UI results.
- Rule controls did not explain an absent server-side operator secret. The response now exposes only a boolean availability flag; editing is locked with guidance when no secret is configured.
- An unverified settings read cannot permit blank defaults to overwrite configuration. Exact-symbol save/clear validation remains intact.
- Checks run on entry and every 30 seconds while settings is visible; leaving the page cancels its requests. Draft inputs survive refreshes.
- Fast rule/settings/history responses no longer wait for an unrelated slow validation query. Each optional response updates independently within its request/source guard; delayed validation cannot hold settings in a loading state.
- Required health, supporting proxies, optional extensions and archive size are separated. Rule descriptions and readable labels replace raw setup clutter. Expanded diagnostics no longer create an expanding gap between rules and context.
- Archive count/span readiness is explicitly readiness to **attempt** walk-forward testing, not performance approval or proof of gap-free history.

## Verification

- Full backend suite: **442 passed**. Existing Starlette/AnyIO deprecation and JUnit `record_property` warnings remain.
- Full frontend unit suite: **79 passed**.
- Final targeted Playwright flows: **36 passed** across desktop Chromium, tablet Chrome and mobile Chrome. Covers rule writes/token checks, invalid/successful context saves, failure recovery, periodic refresh/draft retention, independent startup responses, workspace width and the signal-only boundary.
- Final spacing/responsive regression rerun: **9 passed** across the same three projects.
- Typecheck/production build, Ruff and `git diff --check` passed.
- New failure cases were observed failing before their fixes: stale quotes, optional/required distinction, context failures/partial context, native-read exceptions, source changes, archive failure isolation, control availability, stalled PUT, local UI errors and expanding layout gaps.
- Actual local production service reloaded. Around **07:30 PHT**, MetaQuotes-Demo / XAUUSD returned **4/4 required sources available**, a running worker with zero reported failures, three enabled rules and unchanged blank optional context settings.
- A live coordinator read returned **11 reports with one shared decision ID**. Its watch was `ACTIVE_RESEARCH_WATCH`; this is not a claim that a new signal was published or will be profitable.
- Real production browser checks at **375, 768, 1024 and 1440 px** showed four required checks, no horizontal page overflow and a consistent 14px rules/context gap. Optional diagnostics and four context fields opened. Final inspection recorded no HTTP errors, non-cancellation request failures, console errors or warnings.

Local ignored evidence: `output/sources-rules-backend-2026-11-20.xml`, `output/sources-rules-final-flows-2026-11-20.json`, `output/sources-rules-final-layout-2026-11-20.json`, and `output/playwright/sources-rules-live-*.png`.

## Remaining limits / unchanged settings

- Broker depth returned no current book. Genuine futures executed flow is not integrated. Neither can be fabricated from tick activity.
- Cross-market symbols remain blank because no exact symbols were selected; no aliases were guessed or saved.
- `PYON_OPERATOR_TOKEN` is not configured in the running server. Rule editing therefore remains locked by design. Three enabled default rules continue running; the token is only needed to change them.
- No live rule, context, account, power setting or broker order was changed for testing. Mutation tests used temporary databases or mocked browser endpoints. No Git commit or push was made.
- These checks verify software behavior and source availability, not accuracy, independent forecast confidence, profitability or continuous operation during PC sleep/provider outages.
