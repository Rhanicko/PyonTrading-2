"""Deterministic conditional macro scenarios; never an extra strategy vote.

No headline sentiment, fabricated release values, causal attribution or probabilities.
References explain mechanisms; they are not feeds or verified current releases.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta

from app.schemas.market import Candle, DataStatus, EventsResponse
from app.schemas.news import NewsEventIntelligence, NewsIntelligenceResponse, NewsReaction, NewsReference, NewsScenario
from app.services.news_confirmation import calculate_surprise, confirm_news, eligible_official

GOLD = NewsReference(title="Chicago Fed: What Drives Gold Prices?", url="https://www.chicagofed.org/publications/chicago-fed-letter/2021/464")
NEWS = NewsReference(title="New York Fed: What's News?", url="https://libertystreeteconomics.newyorkfed.org/2013/10/whats-news/")
HOUSING = NewsReference(title="Census: Residential construction methodology", url="https://www.census.gov/construction/nrc/methodology.html")
OIL = NewsReference(title="EIA: Inventories and oil prices", url="https://www.eia.gov/finance/markets/crudeoil/balance.php")
FED = NewsReference(title="Federal Reserve: Monetary policy goals and transmission", url="https://www.federalreserve.gov/monetarypolicy/monetary-policy-what-are-its-goals-how-does-it-work.htm")
FED_RELEASES = NewsReference(title="Federal Reserve: Published speeches (manual verification)", url="https://www.federalreserve.gov/newsevents/speeches.htm", role="ISSUER_RELEASE_LINK", verified_on="2026-11-20")
UMICH_RELEASES = NewsReference(title="University of Michigan: Survey release summary (manual verification; usage restrictions apply)", url="https://www.sca.isr.umich.edu/", role="ISSUER_RELEASE_LINK", verified_on="2026-11-20")


def _family(title: str) -> str:
    title = title.casefold()
    if any(word in title for word in ("fomc", "fed chair", "federal funds", "fed president", "monetary policy")):
        return "FED"
    if any(word in title for word in ("crude oil", "petroleum")):
        return "OIL"
    if any(word in title for word in ("cpi", "ppi", "pce", "inflation", "price index", "average hourly earnings", "employment cost")):
        return "INFLATION"
    if any(word in title for word in ("employment", "payroll", "jobless", "unemployment", "jolts", "job openings", "non-farm")):
        return "LABOR"
    if any(word in title for word in ("housing", "home sales", "building permits")):
        return "HOUSING"
    if any(word in title for word in ("gdp", "retail sales", "pmi", "manufacturing", "durable goods", "consumer confidence", "consumer sentiment", "industrial production")):
        return "GROWTH"
    return "UNCLASSIFIED"


def _surprise(actual: str | None, forecast: str | None) -> str:
    calculation = calculate_surprise(actual, forecast)
    if calculation.delta is None:
        return "UNAVAILABLE"
    return "ABOVE" if calculation.delta > 0 else "BELOW" if calculation.delta < 0 else "INLINE"


def _scenarios(family: str, title: str) -> list[NewsScenario]:
    confirmation = "Check the released details/revisions, USD and real-yield reaction, then completed XAUUSD candles. No channel is confirmed by this scenario."
    if family == "UNCLASSIFIED":
        return []
    if family == "FED":
        rows = [
            ("More hawkish than markets expected", "DOWN", "If expected real rates/USD rise, gold may face pressure; the information/risk channel can offset it."),
            ("More dovish than markets expected", "UP", "If expected real rates/USD fall, gold may find support; other news may dominate."),
            ("Unchanged, mixed or already priced in", "MIXED", "Statement details, projections and questions can cause reversals. A speech title is not its content."),
        ]
    elif family == "OIL":
        rows = [
            ("Larger inventory draw than expected", "MIXED", "May tighten the oil balance; gold's inflation, rate and risk channels can conflict. Not a direct gold rule."),
            ("Larger inventory build than expected", "MIXED", "May ease the oil balance, but production, imports and demand details matter. Gold direction is unresolved."),
            ("Near expectations or conflicting oil details", "MIXED", "Oil inventories alone cannot establish a gold direction or its volatility."),
        ]
    elif family == "INFLATION":
        rows = [
            ("Hotter inflation than expected", "MIXED", "Higher expected real rates/USD could push gold DOWN; inflation hedging or risk demand could push it UP."),
            ("Cooler inflation than expected", "MIXED", "Lower expected real rates/USD could support gold UP; reduced inflation hedging can offset this."),
            ("Near consensus or mixed components", "MIXED", "Core/headline differences and revisions can dominate the headline number."),
        ]
    else:
        inverse = any(word in title.casefold() for word in ("unemployment", "jobless"))
        stronger = "Below consensus (fewer claims/lower unemployment)" if inverse else "Above consensus"
        weaker = "Above consensus (more claims/higher unemployment)" if inverse else "Below consensus"
        rows = [
            (stronger, "DOWN", "Stronger activity could lift expected rates/USD and pressure gold, if that channel dominates risk or inflation demand."),
            (weaker, "UP", "Weaker activity could lower expected rates/USD and support gold, if that channel dominates liquidity or other news."),
            ("Near consensus or offsetting revisions", "MIXED", "A priced-in headline can produce little movement or a reversal; details may matter more."),
        ]
    return [NewsScenario(condition=condition, gold_bias=bias, mechanism=mechanism, confirmation=confirmation) for condition, bias, mechanism in rows]


def _valid_bar(bar: Candle) -> bool:
    return (bar.source == "MT5" and all(math.isfinite(value) and value > 0 for value in (bar.open, bar.high, bar.low, bar.close))
            and bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high)


def _reaction(at: datetime, now: datetime, symbol: str | None, status: DataStatus, bars: list[Candle], *, minutes: int = 5, context_proxy: bool = False) -> NewsReaction:
    step = timedelta(minutes=minutes)
    source = f"MT5_COMPLETED_M{minutes}"
    unavailable = NewsReaction(source=source, data_status=status, reason_codes=["COMPLETED_EVENT_WINDOW_UNAVAILABLE"])
    if not symbol or (not context_proxy and not symbol.upper().startswith("XAUUSD")) or status not in {DataStatus.LIVE, DataStatus.MARKET_CLOSED} or at > now:
        return unavailable
    completed = sorted((bar for bar in bars if bar.completed and bar.open_time_utc + step <= now), key=lambda bar: bar.open_time_utc)
    pre = [bar for bar in completed if bar.open_time_utc + step <= at]
    # Only candles fully after the release; a partially overlapping M5 bar is not attributed to the event.
    post = [bar for bar in completed if at <= bar.open_time_utc < at + 3 * step]
    if not pre or not post or not (timedelta(0) <= at - pre[-1].open_time_utc - step < step):
        return unavailable
    baseline = pre[-1]
    first = at.replace(second=0, microsecond=0)
    first += timedelta(minutes=(-first.minute) % minutes)
    if first < at:
        first += step
    expected = []
    for index in range(3):
        timestamp = first + index * step
        if timestamp < at + 3 * step and timestamp + step <= now:
            expected.append(timestamp)
    if [bar.open_time_utc for bar in post] != expected:
        return unavailable
    selected = [baseline, *post]
    if (len({bar.open_time_utc for bar in completed}) != len(completed) or not all(_valid_bar(bar) for bar in selected)
            or any(bar.open_time_utc.second or bar.open_time_utc.microsecond or bar.open_time_utc.minute % minutes for bar in selected)):
        return unavailable
    change = (post[-1].close / baseline.close - 1) * 100
    if not math.isfinite(change):
        return unavailable
    ranges = pre[-12:]
    contiguous = len(ranges) == 12 and all(_valid_bar(bar) for bar in ranges) and all(b.open_time_utc - a.open_time_utc == step for a, b in zip(ranges, ranges[1:]))
    mean_range = sum(bar.high - bar.low for bar in ranges) / 12 if contiguous else 0
    if not math.isfinite(mean_range):
        mean_range = 0
    ratio = max(bar.high - bar.low for bar in post) / mean_range if mean_range > 0 else None
    normalized = abs(post[-1].close - baseline.close) / mean_range if mean_range > 0 else None
    if (ratio is not None and not math.isfinite(ratio)) or (normalized is not None and not math.isfinite(normalized)):
        return unavailable
    directional = sum((b.close - a.close) * change > 0 for a, b in zip(selected, selected[1:]))
    return NewsReaction(state="OBSERVED", source=source, data_status=status, direction="UP" if change > 0 else "DOWN" if change < 0 else "FLAT",
                        change_percent=round(change, 4), baseline_price=baseline.close,
                        baseline_time_utc=baseline.open_time_utc + step, through_utc=post[-1].open_time_utc + step,
                        completed_bars=len(post), max_bar_range_ratio=round(ratio, 2) if ratio is not None else None,
                        mean_pre_range=mean_range or None, directional_closes=directional,
                        move_in_pre_ranges=normalized,
                        volatility="UNAVAILABLE" if ratio is None else "ELEVATED" if ratio >= 2 else "NOT_ELEVATED",
                        reason_codes=["NOT_CAUSAL_ATTRIBUTION", f"FIRST_THREE_COMPLETED_M{minutes}_ONLY"])


def build_news_intelligence(calendar: EventsResponse, *, now: datetime, symbol: str | None = None,
                            candle_status: DataStatus = DataStatus.NOT_CONFIGURED,
                            candles: list[Candle] | None = None, official_release_snapshot: dict | None = None,
                            early_candle_status: DataStatus = DataStatus.NOT_CONFIGURED,
                            early_candles: list[Candle] | None = None, broker_server: str | None = None,
                            official_release_snapshots: dict | None = None,
                            consensus_vintages: list[dict] | None = None, context_series: dict | None = None,
                            official_documents: list[dict] | None = None) -> NewsIntelligenceResponse:
    stamp = calendar.source_timestamp_utc
    fresh = calendar.data_status == DataStatus.LIVE and stamp is not None and -60 <= (now - stamp).total_seconds() <= 900
    status = calendar.data_status if fresh or calendar.data_status != DataStatus.LIVE else DataStatus.STALE
    codes = [*calendar.reason_codes, "CONDITIONAL_SCENARIOS_NOT_SIGNALS"]
    if not fresh:
        codes.append("CALENDAR_UNVERIFIED")
    from app.schemas.evidence import CalendarForecastVintage
    forecasts = []
    for vintage in consensus_vintages or []:
        try:
            forecasts.append(CalendarForecastVintage.model_validate(vintage).model_dump(mode="json"))
        except (TypeError, ValueError):
            if "FORECAST_VINTAGE_INVALID" not in codes:
                codes.append("FORECAST_VINTAGE_INVALID")
    forecasts.sort(key=lambda row: datetime.fromisoformat(row["known_at_utc"]), reverse=True)
    items = []
    # The adapter bounds this window. De-duplicate without conflating distinct indicators at the same time.
    unique = {(item.title, item.event_time_utc): item for item in [*calendar.events, *calendar.risk_events]}
    events = sorted((item for item in unique.values() if -timedelta(hours=6) <= item.event_time_utc - now <= timedelta(hours=24)), key=lambda item: item.event_time_utc)
    for event in events:
        pre = next((v for v in forecasts if v["title"].casefold() == event.title.casefold()
            and datetime.fromisoformat(v["event_time_utc"]) == event.event_time_utc
            and datetime.fromisoformat(v["known_at_utc"]) < event.event_time_utc
            and datetime.fromisoformat(v["known_at_utc"]) <= now and v["source"] == event.source), None)
        forecast = pre["forecast"] if pre else event.forecast
        from app.adapters.mbos import release_fact
        official = release_fact(event, official_release_snapshot or {}, now=now)
        if official is None:
            from app.adapters.release_sources import claims_release_fact
            official = claims_release_fact(event, (official_release_snapshots or {}).get("DOL_WEEKLY_CLAIMS", {}), now=now)
        if official is None:
            from app.adapters.structured_releases import structured_release_fact
            for snapshot in (official_release_snapshots or {}).values():
                official = structured_release_fact(event, snapshot, now=now)
                if official is not None:
                    break
        family = _family(event.title)
        until = event.event_time_utc - now
        reported = fresh and until <= timedelta(0) and bool(event.actual)
        phase = "UNVERIFIED" if not fresh else "REPORTED" if reported else "UPCOMING" if until > timedelta(minutes=15) else "RELEASE_WINDOW" if until > timedelta(0) else "AWAITING_ACTUAL"
        official_usable = fresh and eligible_official(official, event, now)
        if official_usable and not event.actual:
            phase = "OFFICIAL_REFERENCE"
        overlap = [other.title for other in events if other is not event and abs(other.event_time_utc - event.event_time_utc) <= timedelta(minutes=15)]
        refs = [GOLD, NEWS, *([HOUSING] if family == "HOUSING" else [OIL] if family == "OIL" else [FED] if family == "FED" else [])]
        if family == "FED":
            refs.append(FED_RELEASES)
        if "uom" in event.title.casefold() or "michigan" in event.title.casefold():
            refs.append(UMICH_RELEASES)
        missing = ["Official release and revisions not independently verified", "Live USD / real-yield response not confirmed", "Directional probabilities and news-specific predictive accuracy not calibrated"]
        if not event.actual:
            missing.append("Calendar actual absent; official current-file actual is separate from the original release vintage" if official_usable else "Actual release value unavailable; the public weekly export is not an actual-release feed")
        if not event.forecast:
            missing.append("Consensus forecast unavailable; previous is not a substitute")
        if family == "FED":
            missing.append("Statement/transcript content and market expectations not ingested")
        if "uom" in event.title.casefold() or "michigan" in event.title.casefold():
            missing.append("UoM release data is not ingested; review redistribution/predictor licensing before integrating its data")
        reason_codes = ["SCENARIO_ONLY", "PUBLIC_CALENDAR_NOT_OFFICIAL_RELEASE"]
        if overlap:
            reason_codes.append("OVERLAPPING_RELEASES")
        if family == "UNCLASSIFIED":
            reason_codes.append("NO_EVENT_RULE")
        if official and official["actual"] is not None:
            missing[0] = "Official current-file reference verified; original release vintage and official consensus remain unavailable"
        calculation = calculate_surprise(event.actual, forecast) if reported and family not in {"FED", "UNCLASSIFIED"} else calculate_surprise(None, None)
        actual_source, actual_url = event.source, event.source_url
        if official_usable and not event.actual:
            from app.services.news_confirmation import official_actual_text
            calculation = calculate_surprise(official_actual_text(official), forecast)
            actual_source, actual_url = official["source"], official["source_url"]
        if calculation.delta is not None:
            calculation.actual_source, calculation.actual_source_url, calculation.forecast_source = actual_source, actual_url, event.source
            calculation.forecast_basis = "OBSERVED_PRE_RELEASE_VINTAGE" if pre else "CURRENT_DISPLAY_NOT_ORIGINAL_VINTAGE"
        reaction = _reaction(event.event_time_utc, now, symbol, candle_status, candles or [])
        early = _reaction(event.event_time_utc, now, symbol, early_candle_status, early_candles or [], minutes=1)
        from app.services.event_context import synchronized_context
        channels = synchronized_context(event.event_time_utc, now=now, gold=early_candles or [], channels=context_series or {})
        confirmation = confirm_news(event=event, now=now, fresh=fresh, family=family, calculation=calculation,
                                    official=official, early=early, reaction=reaction, overlaps=overlap, context_channels=channels)
        items.append(NewsEventIntelligence(**event.model_dump(), context_channels=channels, pre_release_consensus=pre, official_release=official, family=family, phase=phase,
                     reported_surprise=_surprise(event.actual, forecast) if reported and family not in {"FED", "UNCLASSIFIED"} else "UNAVAILABLE",
                     volatility_watch="UNKNOWN" if not fresh or event.impact == "Unknown" else "ELEVATED" if event.impact == "High" and abs(until) <= timedelta(minutes=30) else "POSSIBLE",
                     scenarios=_scenarios(family, event.title), reaction=reaction, early_reaction=early,
                     surprise_calculation=calculation, confirmation=confirmation,
                     overlapping_events=overlap, references=refs, missing_evidence=missing, reason_codes=reason_codes))
    if not items:
        codes.append("NO_EVENTS_NOT_NO_RISK")
    return NewsIntelligenceResponse(observed_at_utc=now, source_timestamp_utc=stamp, data_status=status,
               calendar_source=calendar.source, source_url=calendar.source_url, symbol=symbol, broker_server=broker_server, reason_codes=codes,
               summary="Conditional gold scenarios; direction remains unconfirmed. Observed reactions are not proof of causation.", events=items,
               official_documents=official_documents or [],
               limitations=["Calendar cache refreshes at the provider's configured interval; polling is not a tick-level news feed.",
                            "The weekly export is not an actual-release wire. Eligible DOL, MBOS, Census or BEA current-file references may supply actuals with their own period/vintage limits; no official consensus is supplied.",
                            "Early M1 observations can precede M5 confirmation but are noisy; both are the same broker's price evidence, not independent sources.",
                            "Evidence levels describe source corroboration and first-window observations, not calibrated probabilities, causation or future returns.",
                            "Methodology links are background references, not ingested current release confirmations.",
                            "Scheduled events only: unscheduled/geopolitical headlines are not covered. No exhaustive possibilities or calibrated probabilities.",
                            "Scenario research has no signal authority and cannot override source, event-risk, top-down or performance gates."])
