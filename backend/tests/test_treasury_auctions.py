import json
from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest

NOW = datetime(2026, 11, 22, 3, tzinfo=UTC)


def payload(**changes):
    row = {
        "record_date": "2026-11-30",
        "cusip": "91282CRY9",
        "security_type": "Note",
        "security_desc": "2-Year Note",
        "security_term": "2-Year",
        "comp_auction_close_date": "2026-11-23",
        "comp_auction_close_time": "01:00 PM",
        "issue_date": "2026-11-30",
        "reopening": "No",
        "offering_amt": "69000000000",
        "high_yield": "null",
        "bid_to_cover_ratio": "null",
        "xml_filenm_comp_results": "null",
        **changes,
    }
    return {
        "data": [row],
        "meta": {"count": 1, "total-count": 1, "total-pages": 1},
        "links": {"next": None},
    }


def test_announced_auction_keeps_date_only_identity_and_no_result_or_false_publication_time(
    tmp_path,
):
    from app.adapters.treasury_auctions import TreasuryAuctionAdapter

    calls = []
    adapter = TreasuryAuctionAdapter(
        tmp_path / "auctions.db",
        fetch=lambda url: calls.append(url) or json.dumps(payload()).encode(),
    )
    assert adapter.snapshot(now=NOW)["state"] == "UNAVAILABLE" and not calls
    result = adapter.refresh_if_due(now=NOW)
    assert result["state"] == "READY"
    auction = result["auctions"][0]
    assert auction["state"] == "ANNOUNCED"
    assert auction["time_precision"] == "DATE_ONLY_NOT_INTRADAY_KNOWLEDGE"
    assert auction["source_record_date"] == "2026-11-30"
    assert datetime.fromisoformat(auction["first_observed_at_utc"]) == NOW
    assert (
        auction["high_yield_percent"] is None and auction["bid_to_cover_ratio"] is None
    )
    assert auction["signal_authority"] is False
    adapter.refresh_if_due(now=NOW + timedelta(minutes=1))
    assert len(calls) == 1
    assert adapter.snapshot(now=NOW - timedelta(seconds=1))["auctions"] == []


def test_published_results_revisions_are_append_only_and_reopenings_have_distinct_identity(
    tmp_path,
):
    from app.adapters.treasury_auctions import TreasuryAuctionAdapter

    data = payload(
        comp_auction_close_date="2026-11-19",
        issue_date="2026-11-24",
        reopening="Yes",
        xml_filenm_comp_results="R_20261119_1.xml",
        high_yield="4.2",
        bid_to_cover_ratio="2.55",
    )
    adapter = TreasuryAuctionAdapter(
        tmp_path / "auctions.db", fetch=lambda _: json.dumps(data).encode()
    )
    first = adapter.refresh_if_due(now=NOW)["auctions"][0]
    assert first["state"] == "RESULT_AVAILABLE" and first["bid_to_cover_ratio"] == 2.55
    data["data"][0]["bid_to_cover_ratio"] = "2.56"
    revised = adapter.refresh_if_due(now=NOW + timedelta(minutes=20))["auctions"][0]
    assert (
        first["auction_id"] == revised["auction_id"]
        and first["version_hash"] != revised["version_hash"]
    )
    assert revised["versions_observed"] == 2
    assert datetime.fromisoformat(revised["first_observed_at_utc"]) == NOW + timedelta(
        minutes=20
    )
    assert "tail" not in revised


@pytest.mark.parametrize(
    "changes",
    [
        {"high_yield": "NaN"},
        {"bid_to_cover_ratio": "Infinity"},
        {"cusip": "../unsafe"},
        {"reopening": "Maybe"},
        {"xml_filenm_comp_results": "R_20261123_1.xml"},
        {"issue_date": "not-a-date"},
    ],
)
def test_malformed_or_future_results_are_not_valid_auction_context(tmp_path, changes):
    from app.adapters.treasury_auctions import TreasuryAuctionAdapter

    result = TreasuryAuctionAdapter(
        tmp_path / "auctions.db",
        fetch=lambda _: json.dumps(payload(**changes)).encode(),
    ).refresh_if_due(now=NOW)
    assert result["state"] == "UNAVAILABLE" and not result["auctions"]


def test_pagination_is_bounded_and_never_follows_provider_supplied_urls(tmp_path):
    from app.adapters.treasury_auctions import TreasuryAuctionAdapter

    calls = []

    def fetch(url):
        calls.append(url)
        page = parse_qs(urlsplit(url).query)["page[number]"][0]
        data = payload(cusip="91282CRY9" if page == "1" else "91282CRZ6")
        data["meta"].update({"total-pages": 2, "total-count": 2})
        data["links"]["next"] = "https://attacker.invalid/"
        return json.dumps(data).encode()

    result = TreasuryAuctionAdapter(
        tmp_path / "auctions.db", fetch=fetch
    ).refresh_if_due(now=NOW)
    assert (
        result["state"] == "READY" and len(result["auctions"]) == 2 and len(calls) == 2
    )
    assert all(url.startswith("https://api.fiscaldata.treasury.gov/") for url in calls)
    excessive = payload()
    excessive["meta"]["total-pages"] = 3
    assert (
        TreasuryAuctionAdapter(
            tmp_path / "too-many.db", fetch=lambda _: json.dumps(excessive).encode()
        ).refresh_if_due(now=NOW)["state"]
        == "UNAVAILABLE"
    )


def test_rate_limit_preserves_last_good_and_restart_cooldown(tmp_path):
    from app.adapters.treasury_auctions import TreasuryAuctionAdapter

    path = tmp_path / "auctions.db"
    TreasuryAuctionAdapter(
        path, fetch=lambda _: json.dumps(payload()).encode()
    ).refresh_if_due(now=NOW)

    def limited(_):
        raise HTTPError(
            "https://api.fiscaldata.treasury.gov/",
            429,
            "limit",
            {"Retry-After": "7200"},
            None,
        )

    delayed = TreasuryAuctionAdapter(path, fetch=limited).refresh_if_due(
        now=NOW + timedelta(minutes=20)
    )
    assert delayed["state"] == "DELAYED" and len(delayed["auctions"]) == 1
    restored = TreasuryAuctionAdapter(
        path, fetch=lambda _: pytest.fail("Cooldown must survive restart")
    )
    assert restored.refresh_if_due(now=NOW + timedelta(hours=1))["state"] == "DELAYED"


def test_real_clock_completion_does_not_put_first_observed_after_retrieval(
    tmp_path, monkeypatch
):
    from app.adapters.treasury_auctions import TreasuryAuctionAdapter

    class Clock(datetime):
        tick = 0

        @classmethod
        def now(cls, tz=None):
            cls.tick += 1
            return NOW + timedelta(seconds=cls.tick)

    monkeypatch.setattr("app.adapters.treasury_auctions.datetime", Clock)
    result = TreasuryAuctionAdapter(
        tmp_path / "clock.db", fetch=lambda _: json.dumps(payload()).encode()
    ).refresh_if_due()
    assert result["state"] == "READY"
    row = result["auctions"][0]
    assert datetime.fromisoformat(
        row["first_observed_at_utc"]
    ) <= datetime.fromisoformat(row["retrieved_at_utc"])


def test_auction_context_is_captured_without_numeric_observations_or_network_reads(
    tmp_path,
):
    from types import SimpleNamespace
    from app.adapters.official_context import OfficialContextAdapter
    from app.adapters.treasury_auctions import TreasuryAuctionAdapter

    reader = TreasuryAuctionAdapter(
        tmp_path / "auctions.db", fetch=lambda _: json.dumps(payload()).encode()
    )
    reader.refresh_if_due()
    reader.fetch = lambda _: pytest.fail(
        "A coordinator snapshot must not fetch auctions"
    )
    source = OfficialContextAdapter(
        SimpleNamespace(snapshot=lambda: {"observations": []}), [], auctions=reader
    )
    captured = source.snapshot()
    assert captured["observations"] == [] and captured["reference_sources"] == []
    assert captured["auction_context"]["auctions"][0]["state"] == "ANNOUNCED"


def test_boolean_cannot_masquerade_as_an_auction_amount(tmp_path):
    from app.adapters.treasury_auctions import TreasuryAuctionAdapter

    result = TreasuryAuctionAdapter(
        tmp_path / "boolean.db",
        fetch=lambda _: json.dumps(payload(offering_amt=True)).encode(),
    ).refresh_if_due(now=NOW)
    assert result["state"] == "UNAVAILABLE"
