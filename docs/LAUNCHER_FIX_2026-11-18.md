# Launcher repair — 2026-11-18 PHT

## Findings

- The Desktop shortcut correctly points to `scripts/Launch-PyonTrading2.vbs`,
  but the old wrapper waited only 20 seconds and opened the default browser.
- Batch opened a browser before readiness and always attempted another server.
- PowerShell rejected any connection on the selected port rather than reusing a
  ready workstation. This PC also rejects `.ps1` files under its current script
  policy; that policy was not modified or bypassed.
- Two stale duplicate project server instances were still present. During cold
  testing another service bound the port but did not answer HTTP. After verifying
  their project executable/parent-child identity and stopping only those stale
  instances, the patched desktop shortcut started a responsive workstation.
  The exact internal stall mechanism was not proven. No MT5 process was stopped.

## Patch

All three entry points delegate to a standard-library Python launcher using the
existing local virtual environment. It explicitly resolves Chrome, validates the
configured port, checks setup/assets, waits for `PYONTRADING2` + `ready: true`,
and starts a hidden server only if no ready service/listener already exists.
A per-port Windows file lock serializes launches. Errors are retained in local
logs and displayed in an actionable Desktop error dialog. A timeout does not kill
the server; a conflicting process is never killed automatically. PowerShell is
still usable only where local script policy permits it; Desktop/batch do not
depend on `.ps1` execution.

## Verified

- 10 focused tests passed: explicit Chrome, ready-instance reuse, delayed
  readiness, early exit, timeout, conflicting port, missing setup, invalid port,
  no-browser behavior, health identity/ready boolean, missing Chrome and lock
  exclusion/release (some tests cover more than one input case).
- Full backend suite: **242 passed**, one existing Starlette/AnyIO dependency
  deprecation warning. Ruff and whitespace checks passed.
- Actual **PyonTrading 2.lnk** cold launch: health returned the correct identity,
  ready=true and LIVE broker state; bounded verification observed readiness after
  6.4 seconds. Launcher logged readiness and Chrome opening.
- Chrome process window title: **PyonTrading 2 — XAUUSD workstation - Google Chrome**.
  Desktop visual inspection was unavailable because the Computer Use native pipe
  was missing; the title, HTTP response and launch log are the verified evidence,
  not a screenshot or pixel-level UI claim.
- Repeated batch launch returned success and retained listener PID 11208 rather
  than creating another server. The service was left running.

An isolated diagnostic run using Python's scheduled traceback dump crashed inside
the installed Microsoft Store Python runtime (Application Event 1000, access
violation). The diagnostic is not part of the launcher and is not enabled in the
normal application. Normal patched startup subsequently passed; this does not
establish a general interpreter repair.

No trading rules, broker-account settings, database evidence, security policy,
commits or remote publication were changed. Existing unrelated edits were kept.
