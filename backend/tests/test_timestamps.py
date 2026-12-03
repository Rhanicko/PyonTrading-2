from datetime import UTC, datetime, timedelta

from app.market import timestamps
from app.market.freshness import data_status_for_tick
from app.market.timestamps import normalize_broker_timestamp


def test_whole_hour_future_broker_clock_is_normalized_with_raw_provenance():
    observed = datetime(2026, 10, 22, 10, 0, tzinfo=UTC)
    normalized = normalize_broker_timestamp(observed + timedelta(hours=3, seconds=1), observed_at_utc=observed, broker_clock_offset_seconds=10_800)

    assert normalized.normalized is True
    assert normalized.broker_clock_offset_seconds == 10_800
    assert normalized.raw_utc == observed + timedelta(hours=3, seconds=1)
    assert normalized.effective_utc == observed + timedelta(seconds=1)


def test_non_aligned_future_timestamp_remains_rejected_by_freshness_guard():
    observed = datetime(2026, 10, 22, 10, 0, tzinfo=UTC)
    normalized = normalize_broker_timestamp(observed + timedelta(minutes=17), observed_at_utc=observed)

    assert normalized.normalized is False
    assert normalized.broker_clock_offset_seconds == 0
    assert normalized.effective_utc == observed + timedelta(minutes=17)


def test_one_frozen_future_tick_cannot_establish_a_clock_offset():
    clock = timestamps.BrokerClock()
    raw = datetime(2026, 11, 18, 22, 59, 59, tzinfo=UTC)
    for observed in [datetime(2026, 11, 18, 21, 0, tzinfo=UTC), datetime(2026, 11, 18, 22, 0, tzinfo=UTC)]:
        clock.observe("XAUUSD", raw, observed_at_utc=observed)
    assert clock.offset_seconds is None


def test_advancing_ticks_confirm_offset_and_paused_ticks_cannot_change_it():
    clock = timestamps.BrokerClock()
    observed = datetime(2026, 11, 18, 21, 0, tzinfo=UTC)
    clock.observe("EURUSD", observed + timedelta(hours=2), observed_at_utc=observed)
    clock.observe("EURUSD", observed + timedelta(hours=2, seconds=2), observed_at_utc=observed + timedelta(seconds=2))
    assert clock.offset_seconds == 7200
    raw = datetime(2026, 11, 18, 23, 0, 2, tzinfo=UTC)
    for later, expected_age in [(datetime(2026, 11, 18, 22, 0, 2, tzinfo=UTC), 3600), (datetime(2026, 11, 18, 23, 0, 2, tzinfo=UTC), 7200)]:
        clock.observe("EURUSD", raw, observed_at_utc=later)
        stamp = normalize_broker_timestamp(raw, observed_at_utc=later, broker_clock_offset_seconds=clock.offset_seconds)
        status, age = data_status_for_tick(stamp.effective_utc, now=later)
        assert stamp.broker_clock_offset_seconds == 7200
        assert status.value == "STALE"
        assert age == expected_age


def test_a_single_whole_hour_future_tick_is_not_implicitly_corrected():
    observed = datetime(2026, 11, 18, 21, 0, tzinfo=UTC)
    stamp = normalize_broker_timestamp(observed + timedelta(hours=2), observed_at_utc=observed)
    assert stamp.normalized is False
    assert stamp.broker_clock_offset_seconds == 0


def test_clock_requires_progress_separated_by_time_and_a_plausible_rate():
    clock = timestamps.BrokerClock()
    now = datetime(2026, 11, 18, 21, 0, tzinfo=UTC)
    clock.observe("EURUSD", now + timedelta(hours=2), observed_at_utc=now)
    clock.observe("EURUSD", now + timedelta(hours=2, seconds=1), observed_at_utc=now + timedelta(milliseconds=1))
    assert clock.offset_seconds is None
    clock.observe("EURUSD", now + timedelta(hours=2, seconds=30), observed_at_utc=now + timedelta(seconds=2))
    assert clock.offset_seconds is None


def test_utc_clock_is_confirmed_explicitly_instead_of_assumed():
    clock = timestamps.BrokerClock()
    now = datetime(2026, 11, 18, 21, 0, tzinfo=UTC)
    clock.observe("EURUSD", now, observed_at_utc=now)
    clock.observe("EURUSD", now + timedelta(seconds=2), observed_at_utc=now + timedelta(seconds=2))
    assert clock.offset_seconds == 0
