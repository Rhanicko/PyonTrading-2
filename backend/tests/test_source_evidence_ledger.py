from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from test_research_service import (
    FakeAdapter,
    FakeCalendar,
    fresh_multi_timeframe_candles,
)

NOW = datetime(2026, 11, 22, 3, tzinfo=UTC)


def reference(source, now=NOW):
    return {
        "source": source,
        "state": "READY",
        "retrieved_at_utc": now.isoformat(),
        "observations": [],
        "reason_codes": [],
    }


def test_upstream_origins_and_allowed_consumers_do_not_become_independent_votes():
    from app.analysis.source_evidence import source_evidence_ledger

    result = source_evidence_ledger(
        {
            "reference_sources": [
                reference("US_TREASURY_REAL_YIELDS"),
                reference("FRED_ALFRED"),
                reference("NYFED_SOFR"),
                reference("NYFED_EFFR"),
                reference("BEA_RELEASE_NOTICES"),
            ]
        },
        now=NOW,
    )
    by_source = {row["source"]: row for row in result["items"]}
    assert (
        by_source["FRED_ALFRED"]["upstream_origin"]
        == by_source["US_TREASURY_REAL_YIELDS"]["upstream_origin"]
    )
    assert (
        by_source["NYFED_SOFR"]["upstream_origin"]
        == by_source["NYFED_EFFR"]["upstream_origin"]
    )
    assert by_source["BEA_RELEASE_NOTICES"]["data_class"] == "RELEASE_NOTICE_NOT_ACTUAL"
    assert all(
        row["signal_authority"] is False and "quality" in row["consumer_ids"]
        for row in result["items"]
    )
    assert (
        result["probability"] is None
        and result["policy_effect"] == "NONE_ADVISORY_ONLY"
    )


def test_future_and_invalid_retrieval_cannot_count_as_available_evidence():
    from app.analysis.source_evidence import source_evidence_ledger

    result = source_evidence_ledger(
        {
            "reference_sources": [
                reference("NYFED_SOFR", NOW + timedelta(seconds=1)),
                {**reference("NYFED_EFFR"), "retrieved_at_utc": "not-a-date"},
            ]
        },
        now=NOW,
    )
    assert result["available_sources"] == 0
    assert all(row["state"] == "UNAVAILABLE" for row in result["items"])


def test_malformed_optional_observation_collection_does_not_break_the_ledger():
    from app.analysis.source_evidence import source_evidence_ledger

    result = source_evidence_ledger(
        {
            "reference_sources": [
                {**reference("FRED_ALFRED"), "observations": None},
                {**reference("NYFED_SOFR"), "observations": ["invalid"]},
            ]
        },
        now=NOW,
    )
    assert result["available_sources"] == 0
    assert all(row["state"] == "UNAVAILABLE" for row in result["items"])


def test_recorded_source_catalog_keeps_documents_and_auctions_out_of_numeric_observations():
    from app.api.intelligence import source_contracts

    result = source_contracts(
        {
            "published_macro": {
                "source": "BLS_PUBLIC_API_V1",
                "kind": "MONTHLY",
                "state": "READY",
                "observations": [],
                "document_sources": [
                    {
                        "source": "FED_MONETARY_RSS",
                        "source_url": "https://www.federalreserve.gov/feeds/press_monetary.xml",
                        "state": "READY",
                        "documents": [{"document_id": "a"}],
                    }
                ],
                "auction_context": {
                    "source": "US_TREASURY_AUCTIONS_V2",
                    "source_url": "https://fiscaldata.treasury.gov/",
                    "state": "READY",
                    "auctions": [{"auction_id": "a"}],
                },
            }
        }
    )
    documents = next(row for row in result if row["source"] == "FED_MONETARY_RSS")
    auctions = next(row for row in result if row["source"] == "US_TREASURY_AUCTIONS_V2")
    assert (
        documents["kind"] == "OFFICIAL_DOCUMENT"
        and documents["observation_series_total"] == 0
    )
    assert (
        auctions["kind"] == "OFFICIAL_AUCTION_CONTEXT"
        and auctions["observation_series_total"] == 0
    )


def test_current_policy_analysts_share_captured_ledger_without_changing_core_votes(
    tmp_path,
):
    from app.services.research import ResearchCoordinator
    from app.services.intelligence_lab import verify_replay

    now = datetime.now(UTC)
    adapter, calendar = FakeAdapter(fresh_multi_timeframe_candles()), FakeCalendar()
    quote, events = adapter.quote("XAUUSD"), calendar.upcoming_usd_events()
    source = ResearchCoordinator(adapter, calendar, tmp_path / "research.db")
    baseline = source.snapshot(
        "XAUUSD",
        events,
        quote_snapshot=quote,
        observed_at_utc=now,
        persist_evidence=False,
    )
    source.public_macro = SimpleNamespace(
        snapshot=lambda: {
            "state": "READY",
            "source": "BLS_PUBLIC_API_V1",
            "retrieved_at_utc": now.isoformat(),
            "observations": [],
            "reference_sources": [reference("NYFED_SOFR", now)],
        }
    )
    capture = {}
    enriched = source.snapshot(
        "XAUUSD",
        events,
        quote_snapshot=quote,
        observed_at_utc=now,
        persist_evidence=False,
        capture=capture,
    )
    assert enriched.strategy_ensemble == baseline.strategy_ensemble
    assert [
        (r.code, r.passed) for r in enriched.live_research_watch.signal_proof.checks
    ] == [(r.code, r.passed) for r in baseline.live_research_watch.signal_proof.checks]
    assert (
        capture["published_macro"]["evidence_ledger"]
        == enriched.published_macro["evidence_ledger"]
    )
    macro = next(bot for bot in enriched.bots if bot.bot_id == "calendar")
    assert any("Optional evidence ledger" in fact for fact in macro.facts)
    assert len({bot.decision_id for bot in enriched.bots}) == 1
    assert (
        verify_replay(
            {
                "record_id": "test-only",
                "inputs": capture,
                "response": enriched.model_dump(mode="json"),
            }
        )["state"]
        == "MATCH"
    )
