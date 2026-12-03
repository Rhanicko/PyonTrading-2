"""Transparent evidence ladder. Rules describe observations, not win probabilities."""
import math
import re
from datetime import datetime, timedelta
from decimal import Decimal

from app.schemas.market import CalendarEvent
from app.schemas.news import NewsConfirmation, NewsEvidenceCheck, NewsReaction, NewsSurpriseCalculation

NUMBER = re.compile(r"([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)([%KMB]?)", re.IGNORECASE)


def official_actual_text(official):
    value = official["actual"]
    if official.get("units") == "THOUSANDS_OF_UNITS_SAAR":
        return f"{value:g}K"
    if official.get("units") in {"PERCENT_ANNUALIZED_QOQ", "PERCENT_MOM_SA", "PERCENT_SA"}:
        return f"{value:g}%"
    return f"{value / 1000:g}K" if official.get("units") == "COUNT" else str(value)


def calculate_surprise(actual: str | None, forecast: str | None) -> NewsSurpriseCalculation:
    parsed = [NUMBER.fullmatch((value or "").strip()) for value in (actual, forecast)]
    if not all(parsed):
        return NewsSurpriseCalculation()
    values, units = [], []
    for match in parsed:
        number, unit = match.groups()
        unit = unit.upper()
        units.append("COUNT" if unit in {"K", "M", "B"} else "PERCENTAGE_POINTS" if unit == "%" else "SOURCE_UNITS")
        values.append(Decimal(number.replace(",", "")) * {"K": 1000, "M": 1000000, "B": 1000000000}.get(unit, 1))
    if units[0] != units[1] or not all(math.isfinite(float(value)) for value in [*values, values[0] - values[1]]):
        return NewsSurpriseCalculation()
    return NewsSurpriseCalculation(actual=float(values[0]), forecast=float(values[1]),
                                   delta=float(values[0] - values[1]), units=units[0])


def eligible_official(official: dict | None, event: CalendarEvent, now: datetime) -> bool:
    if not official or official.get("state") != "PUBLISHED_REFERENCE" or official.get("actual") is None:
        return False
    try:
        known, retrieved = official.get("known_at_utc"), official.get("retrieved_at_utc")
        known = datetime.fromisoformat(known) if isinstance(known, str) else known
        retrieved = datetime.fromisoformat(retrieved) if isinstance(retrieved, str) else retrieved
        return bool(isinstance(known, datetime) and isinstance(retrieved, datetime)
                    and known.utcoffset() is not None and retrieved.utcoffset() is not None
                    and event.event_time_utc <= known <= retrieved <= now)
    except (TypeError, ValueError, OverflowError):
        return False


def confirm_news(*, event: CalendarEvent, now: datetime, fresh: bool, family: str,
                 calculation: NewsSurpriseCalculation, official: dict | None,
                 early: NewsReaction, reaction: NewsReaction, overlaps: list[str], context_channels=None) -> NewsConfirmation:
    checks = []

    def check(key, label, state, detail, source, url=None):
        checks.append(NewsEvidenceCheck(key=key, label=label, state=state, detail=detail, source=source, source_url=url))

    check("calendar", "Calendar freshness", "PASS" if fresh else "FAIL",
          "Fresh public schedule; not an official release wire." if fresh else "Calendar unavailable, stale or future-dated.", event.source, event.source_url)
    check("actual", "Comparable release values", "PASS" if calculation.delta is not None else "WAIT",
          "Published/reported actual minus currently displayed public forecast; compatible units. Not an original-vintage or standardized surprise."
          if calculation.delta is not None else "Awaiting a released, numeric actual and a same-unit consensus; the weekly calendar export does not supply actuals. Previous is not consensus.", calculation.actual_source or event.source, calculation.actual_source_url or event.source_url)
    agreement = "UNAVAILABLE"
    if fresh and eligible_official(official, event, now):
        comparison = calculate_surprise(event.actual, official_actual_text(official))
        if comparison.delta is not None:
            agreement = "MATCH" if comparison.delta == 0 else "CONFLICT"
    check("official", "Official published cross-check", "PASS" if agreement == "MATCH" else "CAUTION" if agreement == "CONFLICT" else "UNAVAILABLE",
          "Same-period public and official current-file values match; revisions/vintage may differ."
          if agreement == "MATCH" else "Public and official current-file values differ. Could be revision or source conflict; do not silently select one."
          if agreement == "CONFLICT" else "No eligible same-period independently published actual corroborates this calendar value.",
          official["source"] if official else "NO_OFFICIAL_RELEASE_FEED", official.get("source_url") if official else None)
    for key, label, observed in (("early", "Early M1 observation", early), ("m5", "M5 follow-through", reaction)):
        check(key, label, "PASS" if observed.state == "OBSERVED" else "WAIT",
              f"{observed.completed_bars} completed bars; first-window move, not independent votes or causal proof."
              if observed.state == "OBSERVED" else "Requires a valid pre-event baseline and all elapsed completed bars in the first event window.", observed.source)
    persistent = (reaction.state == "OBSERVED" and reaction.completed_bars == 3 and reaction.directional_closes == 3
                  and reaction.move_in_pre_ranges is not None and reaction.move_in_pre_ranges >= 1)
    check("persistence", "Price persistence", "PASS" if persistent else "WAIT",
          "Requires 3/3 successive M5 close changes in the net direction and a net move ≥1 preceding 12-bar mean range. Heuristic, not calibrated skill.", "MT5_COMPLETED_M5")
    codes = ["EVIDENCE_NOT_WIN_PROBABILITY", "M1_M5_SAME_BROKER_NOT_INDEPENDENT", "NO_CAUSAL_ATTRIBUTION", "NO_SIGNAL_AUTHORITY"]
    if overlaps:
        codes.append("OVERLAPPING_RELEASES_NOT_INDEPENDENT")
    check("overlap", "Release isolation", "CAUTION" if overlaps else "PASS",
          "Other scheduled releases within ±15 minutes: " + ", ".join(overlaps) if overlaps else "No overlapping event in this calendar window; unscheduled headlines remain possible.", event.source, event.source_url)
    proxies = fresh and context_channels and context_channels["state"] == "SYNCHRONIZED_BROKER_PROXIES"
    check("transmission", "USD / real-yield transmission", "CAUTION" if proxies else "UNAVAILABLE",
          "Same-window DXY and US10Y broker proxies observed; nominal bond/yield prices are not real yields or causal proof."
          if proxies else "No synchronized USD and real-yield release reaction is verified here. Daily/lagged reference data cannot confirm a minute-level channel.",
          "MT5_COMPLETED_M1_BROKER_PROXIES" if proxies else "NO_SYNCHRONIZED_CHANNEL_FEED")
    check("predictive_skill", "Calibrated news prediction skill", "UNAVAILABLE",
          "No held-out event-specific probability model is validated. Evidence levels measure observation support, not future direction or returns.", "NO_CALIBRATED_NEWS_MODEL")
    # Compare a conditional channel with observation, never convert surprise directly to a trade.
    alignment = "UNAVAILABLE"
    if family in {"GROWTH", "HOUSING", "LABOR"} and calculation.delta not in {None, 0} and reaction.direction in {"UP", "DOWN"}:
        stronger = calculation.delta > 0
        if any(word in event.title.casefold() for word in ("unemployment", "jobless")):
            stronger = not stronger
        scenario = "DOWN" if stronger else "UP"
        alignment = "CONSISTENT" if reaction.direction == scenario else "CONTRADICTS"
    reversal = early.direction in {"UP", "DOWN"} and reaction.direction in {"UP", "DOWN"} and early.direction != reaction.direction
    if reversal:
        codes.append("EARLY_MOVE_REVERSED")
    if alignment == "CONTRADICTS":
        codes.append("OBSERVATION_CONTRADICTS_CONDITIONAL_CHANNEL")
    stage, level, direction = "WAITING", "LIMITED", None
    if not fresh:
        stage = "UNVERIFIED"
    elif now < event.event_time_utc:
        stage = "BEFORE_RELEASE"
    else:
        observed = reaction if reaction.state == "OBSERVED" else early
        if observed.state == "OBSERVED":
            stage = "PERSISTENT_REACTION" if persistent else "M5_OBSERVED" if reaction.state == "OBSERVED" else "EARLY_REACTION"
            direction, level = observed.direction, "PARTIAL"
        if agreement == "CONFLICT" or reversal or alignment == "CONTRADICTS":
            stage, level = "MIXED_EVIDENCE", "LIMITED"
        elif persistent and agreement == "MATCH" and not overlaps and alignment == "CONSISTENT":
            level = "CORROBORATED"
    summaries = {
        "UNVERIFIED": "Refresh source evidence before interpreting this event.",
        "BEFORE_RELEASE": "Scenarios only. The unpublished outcome and gold direction are not known.",
        "WAITING": "Waiting for valid post-release completed candles. No directional result yet.",
        "EARLY_REACTION": "Early completed-M1 observation; noisy and reversible. M5 follow-through is not established.",
        "M5_OBSERVED": "M5 move observed; the persistence rule is not established. Not a forecast.",
        "PERSISTENT_REACTION": "First-window price persistence observed. This does not prove causation or future continuation.",
        "MIXED_EVIDENCE": "Source, scenario or early/slow price evidence conflicts. Do not treat it as confirmed direction.",
    }
    first = event.event_time_utc.replace(second=0, microsecond=0)
    if first < event.event_time_utc:
        first += timedelta(minutes=1)
    possible = [first + timedelta(minutes=i) for i in (1, 2, 3)]
    next_at = next((at for at in possible if at > now), None)
    if next_at is None:
        first_m5 = event.event_time_utc.replace(second=0, microsecond=0)
        first_m5 += timedelta(minutes=(-first_m5.minute) % 5)
        if first_m5 < event.event_time_utc:
            first_m5 += timedelta(minutes=5)
        next_at = next((first_m5 + timedelta(minutes=i) for i in (5, 10, 15) if first_m5 + timedelta(minutes=i) > now), None)
    return NewsConfirmation(stage=stage, evidence_level=level, price_direction=direction, source_agreement=agreement,
                            scenario_alignment=alignment, next_check_at_utc=next_at, summary=summaries[stage], checks=checks, reason_codes=codes)
