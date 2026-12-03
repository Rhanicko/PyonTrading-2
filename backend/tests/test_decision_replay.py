from copy import deepcopy

import pytest

from app.services.research import ResearchCoordinator
from test_research_service import FakeAdapter, FakeCalendar, fresh_multi_timeframe_candles


def test_optional_depth_read_failure_keeps_other_bots_and_replay_available(tmp_path):
    from app.schemas.market import DataStatus
    from app.services.intelligence import replay_snapshot

    class BrokenDepthAdapter(FakeAdapter):
        def market_depth(self, symbol):
            raise ConnectionError("provider unavailable")

    capture = {}
    result = ResearchCoordinator(BrokenDepthAdapter(fresh_multi_timeframe_candles()), FakeCalendar(), tmp_path / "depth.db").snapshot("XAUUSD", capture=capture)
    assert len(result.bots) == 11
    assert result.professional_analysis.market_depth.data_status == DataStatus.SOURCE_ERROR
    assert result.professional_analysis.market_depth.level_count == 0
    assert "MT5_DEPTH_READ_FAILED" in result.professional_analysis.market_depth.reason_codes
    assert next(bot for bot in result.bots if bot.bot_id == "chart").data_status == DataStatus.LIVE
    assert replay_snapshot(capture).model_dump(mode="json") == result.model_dump(mode="json")


def test_replay_uses_exact_inputs_without_reading_current_broker_or_database(tmp_path):
    from app.services.intelligence import replay_snapshot

    capture = {}
    coordinator = ResearchCoordinator(FakeAdapter(fresh_multi_timeframe_candles()), FakeCalendar(), tmp_path / "live.db")
    original = coordinator.snapshot("XAUUSD", capture=capture)
    restored = replay_snapshot(capture)
    assert restored.model_dump(mode="json") == original.model_dump(mode="json")
    assert original.decision_trace.decision_id
    assert {bot.decision_id for bot in original.bots} == {original.decision_trace.decision_id}
    assert original.live_research_watch.decision_id == original.decision_trace.decision_id


def test_v11_replay_retains_historical_order_flow_status(tmp_path):
    from app.schemas.market import DataStatus
    from app.services.intelligence import replay_snapshot

    capture = {}
    coordinator = ResearchCoordinator(FakeAdapter(fresh_multi_timeframe_candles()), FakeCalendar(), tmp_path / "v11.db")
    old = coordinator.snapshot("XAUUSD", capture=capture, _policy_version="mtf-research-v11-activity-baseline")
    assert next(bot for bot in old.bots if bot.bot_id == "order_flow").data_status == DataStatus.LIVE
    assert replay_snapshot(capture).model_dump(mode="json") == old.model_dump(mode="json")


def test_v8_replay_remains_exact_after_v9_reporting_corrections(tmp_path):
    from app.services.intelligence import LEGACY_POLICY_VERSION, POLICY_VERSION, replay_snapshot

    capture = {}
    coordinator = ResearchCoordinator(FakeAdapter(fresh_multi_timeframe_candles()), FakeCalendar(), tmp_path / "legacy.db")
    original = coordinator.snapshot("XAUUSD", capture=capture, _policy_version=LEGACY_POLICY_VERSION)
    assert capture["policy_version"] != POLICY_VERSION
    assert replay_snapshot(capture).model_dump(mode="json") == original.model_dump(mode="json")
    current = coordinator.snapshot("XAUUSD", persist_evidence=False)
    assert current.decision_trace.policy_version == POLICY_VERSION
    assert current.strategy_ensemble == original.strategy_ensemble


def test_replay_detects_modified_input_and_rejects_unknown_contract(tmp_path):
    from app.services.intelligence import replay_snapshot

    capture = {}
    ResearchCoordinator(FakeAdapter(fresh_multi_timeframe_candles()), FakeCalendar(), tmp_path / "live.db").snapshot("XAUUSD", capture=capture)
    corrupt = deepcopy(capture)
    corrupt["quote"]["bid"] = 1
    with pytest.raises(ValueError, match="FINGERPRINT"):
        replay_snapshot(corrupt)
    capture["contract_version"] = "unknown"
    with pytest.raises(ValueError, match="VERSION"):
        replay_snapshot(capture)


def test_capture_preserves_withheld_decision_when_source_is_missing(tmp_path):
    from app.services.intelligence import replay_snapshot

    capture = {}
    result = ResearchCoordinator(FakeAdapter({}), FakeCalendar(), tmp_path / "missing.db").snapshot("XAUUSD", capture=capture)
    restored = replay_snapshot(capture)
    assert restored.live_research_watch.signal_proof.publication_state == "WITHHELD"
    assert restored.model_dump(mode="json") == result.model_dump(mode="json")


def test_replay_preserves_published_macro_vintage_not_current_revision(tmp_path):
    from types import SimpleNamespace
    from app.services.intelligence import replay_snapshot
    macro = {"source": "BLS_PUBLIC_API_V1", "kind": "PUBLISHED_MACRO_NOT_TICK", "state": "READY", "observations": [{"series_id": "CUUR0000SA0", "period": "2026-M09", "value": 300.0}], "retrieved_at_utc": "2026-11-16T00:00:00+00:00"}
    capture = {}
    result = ResearchCoordinator(FakeAdapter(fresh_multi_timeframe_candles()), FakeCalendar(), tmp_path / "macro.db", public_macro=SimpleNamespace(snapshot=lambda: macro)).snapshot("XAUUSD", capture=capture)
    macro["observations"][0]["value"] = 999.0
    restored = replay_snapshot(capture)
    assert restored.published_macro["observations"][0]["value"] == 300.0
    assert restored.published_macro == result.published_macro


def test_free_official_context_is_frozen_replayable_and_cannot_change_votes(tmp_path):
    from types import SimpleNamespace
    from app.services.intelligence import replay_snapshot
    from app.adapters.official_context import TreasuryRealYieldAdapter, CFTCPositioningAdapter, OfficialContextAdapter
    from app.adapters.public_macro import PublicMacroAdapter
    from test_official_context import NOW, treasury_xml, cot_json
    path = tmp_path / "free.db"
    treasury = TreasuryRealYieldAdapter(path, fetch=lambda url: treasury_xml())
    cot = CFTCPositioningAdapter(path, fetch=lambda url: cot_json())
    treasury.refresh_if_due(now=NOW)
    cot.refresh_if_due(now=NOW)
    macro = OfficialContextAdapter(PublicMacroAdapter(path), [treasury, cot]).snapshot()
    adapter, calendar = FakeAdapter(fresh_multi_timeframe_candles()), FakeCalendar()
    captured = {}
    coordinator = ResearchCoordinator(adapter, calendar, path, public_macro=SimpleNamespace(snapshot=lambda: macro))
    result = coordinator.snapshot("XAUUSD", capture=captured)
    assert len(result.published_macro["reference_sources"]) == 2
    for source in macro["reference_sources"]:
        source["observations"] = []  # Later cache changes cannot rewrite a decision.
    assert replay_snapshot(captured).model_dump(mode="json") == result.model_dump(mode="json")
    changed = coordinator.snapshot("XAUUSD", persist_evidence=False)
    assert changed.strategy_ensemble == result.strategy_ensemble
    assert changed.live_research_watch.signal_proof == result.live_research_watch.signal_proof
