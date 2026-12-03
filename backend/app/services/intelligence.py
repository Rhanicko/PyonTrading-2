"""Decision-time input capture and offline replay; no broker or network fallback."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from app.schemas.market import Candle, CrossMarketFeature, DataStatus, EventsResponse, MarketDepthReport, OfficialMacroSource, QuoteResponse

CONTRACT_VERSION = "decision-inputs-v1"
LEGACY_POLICY_VERSION = "mtf-research-v8-replay-inputs"
PREVIOUS_POLICY_VERSION = "mtf-research-v9-observable-quality"
RESILIENT_POLICY_VERSION = "mtf-research-v10-resilient-inputs"
ACTIVITY_POLICY_VERSION = "mtf-research-v11-activity-baseline"
POLICY_VERSION = "mtf-research-v12-source-status"
SUPPORTED_REPLAY_POLICIES = (LEGACY_POLICY_VERSION, PREVIOUS_POLICY_VERSION, RESILIENT_POLICY_VERSION, ACTIVITY_POLICY_VERSION, POLICY_VERSION)


def fingerprint(payload: dict[str, Any]) -> str:
    body = {key: value for key, value in payload.items() if key != "input_fingerprint"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


class RecordingReader:
    def __init__(self, adapter: Any) -> None:
        self.adapter = adapter
        self.windows: dict[str, Any] = {}

    def candles(self, symbol: str | None, timeframe: str, limit: int):
        try:
            status, reasons, candles = self.adapter.candles(symbol, timeframe, limit)
        except Exception as error:
            self.windows[timeframe] = {"limit": limit, "error": type(error).__name__}
            raise
        self.windows[timeframe] = {
            "limit": limit, "status": status.value, "reasons": reasons,
            "candles": [bar.model_dump(mode="json") for bar in candles],
        }
        return status, reasons, candles


class ReplayReader:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload

    def candles(self, symbol: str | None, timeframe: str, limit: int):
        if symbol != self.payload["symbol"] or timeframe not in self.payload["windows"]:
            raise ValueError("REPLAY_INPUT_MISSING")
        item = self.payload["windows"][timeframe]
        if limit != item["limit"]:
            raise ValueError("REPLAY_WINDOW_CONTRACT_CHANGED")
        if item.get("error"):
            raise type(item["error"], (Exception,), {})("RECORDED_SOURCE_ERROR")
        return DataStatus(item["status"]), item["reasons"], [Candle.model_validate(bar) for bar in item["candles"]]

    def market_depth(self, _symbol):
        return MarketDepthReport.model_validate(self.payload["depth"])


def replay_snapshot(payload: dict[str, Any]):
    from app.services.research import ResearchCoordinator

    if payload.get("contract_version") != CONTRACT_VERSION or payload.get("policy_version") not in SUPPORTED_REPLAY_POLICIES:
        raise ValueError("REPLAY_VERSION_UNSUPPORTED")
    if payload.get("input_fingerprint") != fingerprint(payload):
        raise ValueError("REPLAY_FINGERPRINT_MISMATCH")
    reader = ReplayReader(payload)
    calendar = EventsResponse.model_validate(payload["calendar"])
    macro = [OfficialMacroSource.model_validate(item) for item in payload["macro"]]
    context = [CrossMarketFeature.model_validate(item) for item in payload["context"]]
    coordinator = ResearchCoordinator(
        reader, SimpleNamespace(upcoming_usd_events=lambda: calendar), Path("REPLAY_MUST_NOT_ACCESS_DATABASE"),
        SimpleNamespace(snapshot=lambda: macro), SimpleNamespace(snapshot=lambda: context),
        SimpleNamespace(snapshot=lambda: payload.get("published_macro")),
    )
    return coordinator.snapshot(
        payload["symbol"], calendar_response=calendar, persist_evidence=False,
        quote_snapshot=QuoteResponse.model_validate(payload["quote"]),
        observed_at_utc=datetime.fromisoformat(payload["observed_at_utc"]),
        runtime_state=payload["runtime_state"],
        _policy_version=payload["policy_version"],
    )
