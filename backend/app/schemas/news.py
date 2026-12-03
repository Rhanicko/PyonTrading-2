"""Source-labelled scenarios, not a forecasting or signal-publication contract."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.market import ApiEnvelope, CalendarEvent, DataStatus
from app.schemas.evidence import CalendarForecastVintage, DocumentSourceSnapshot
from app.schemas.auction_evidence import AuctionContext


class NewsReference(BaseModel):
    title: str
    url: str
    role: Literal["METHODOLOGY_REFERENCE", "ISSUER_RELEASE_LINK"] = "METHODOLOGY_REFERENCE"
    verified_on: str = "2026-11-18"


class NewsScenario(BaseModel):
    condition: str
    gold_bias: Literal["UP", "DOWN", "MIXED"]
    mechanism: str
    confirmation: str


class NewsReaction(BaseModel):
    state: Literal["OBSERVED", "UNAVAILABLE"] = "UNAVAILABLE"
    source: Literal["MT5_COMPLETED_M1", "MT5_COMPLETED_M5"] = "MT5_COMPLETED_M5"
    data_status: DataStatus = DataStatus.NOT_CONFIGURED
    direction: Literal["UP", "DOWN", "FLAT"] | None = None
    change_percent: float | None = None
    baseline_price: float | None = None
    baseline_time_utc: datetime | None = None
    through_utc: datetime | None = None
    completed_bars: int = 0
    max_bar_range_ratio: float | None = None
    mean_pre_range: float | None = None
    move_in_pre_ranges: float | None = None
    directional_closes: int = 0
    volatility: Literal["ELEVATED", "NOT_ELEVATED", "UNAVAILABLE"] = "UNAVAILABLE"
    reason_codes: list[str] = Field(default_factory=list)


class ObservedReleaseVintage(BaseModel):
    value: float
    first_observed_at_utc: datetime


class OfficialReleaseReference(BaseModel):
    source: Literal["PHILADELPHIA_FED_MBOS", "DOL_WEEKLY_CLAIMS", "CENSUS_RESIDENTIAL_CONSTRUCTION", "BEA_NIPA_GDP", "CENSUS_ADVANCE_RETAIL", "CENSUS_ADVANCE_DURABLES", "BLS_REVIEWED_MONTHLY_SERIES"]
    source_url: str
    methodology_url: str
    state: Literal["PUBLISHED_REFERENCE", "AWAITING_VERIFIED_PERIOD"]
    period: str
    actual: float | None = None
    consensus: None = None
    previous_period_value: float | None = None
    units: Literal["SEASONALLY_ADJUSTED_DIFFUSION_INDEX", "COUNT", "THOUSANDS_OF_UNITS_SAAR", "PERCENT_ANNUALIZED_QOQ", "PERCENT_MOM_SA", "PERCENT_SA"]
    known_at_utc: datetime | None = None
    retrieved_at_utc: datetime | None = None
    release_time_utc: datetime | None = None
    distinct_values_observed: int = 0
    earlier_observed_values: list[ObservedReleaseVintage] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list)


class NewsSurpriseCalculation(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    forecast_basis: str = "CURRENT_DISPLAY_NOT_ORIGINAL_VINTAGE"
    actual: float | None = None
    forecast: float | None = None
    delta: float | None = None
    units: Literal["COUNT", "PERCENTAGE_POINTS", "SOURCE_UNITS"] | None = None
    actual_source: str | None = None
    actual_source_url: str | None = None
    forecast_source: str | None = None


class NewsEvidenceCheck(BaseModel):
    key: str
    label: str
    state: Literal["PASS", "WAIT", "CAUTION", "UNAVAILABLE", "FAIL"]
    detail: str
    source: str
    source_url: str | None = None


class NewsConfirmation(BaseModel):
    stage: Literal["UNVERIFIED", "BEFORE_RELEASE", "WAITING", "EARLY_REACTION", "M5_OBSERVED", "PERSISTENT_REACTION", "MIXED_EVIDENCE"]
    evidence_level: Literal["LIMITED", "PARTIAL", "CORROBORATED"] = "LIMITED"
    price_direction: Literal["UP", "DOWN", "FLAT"] | None = None
    source_agreement: Literal["MATCH", "CONFLICT", "UNAVAILABLE"] = "UNAVAILABLE"
    scenario_alignment: Literal["CONSISTENT", "CONTRADICTS", "UNAVAILABLE"] = "UNAVAILABLE"
    next_check_at_utc: datetime | None = None
    summary: str
    checks: list[NewsEvidenceCheck] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list)


class NewsEventIntelligence(CalendarEvent):
    pre_release_consensus: dict[str, str | int | bool] | None = None
    context_channels: dict | None = None
    official_release: OfficialReleaseReference | None = None
    family: Literal["HOUSING", "GROWTH", "LABOR", "INFLATION", "FED", "OIL", "UNCLASSIFIED"]
    phase: Literal["UPCOMING", "RELEASE_WINDOW", "AWAITING_ACTUAL", "REPORTED", "OFFICIAL_REFERENCE", "UNVERIFIED"]
    direction: Literal["UNCONFIRMED"] = "UNCONFIRMED"
    reported_surprise: Literal["ABOVE", "BELOW", "INLINE", "UNAVAILABLE"] = "UNAVAILABLE"
    volatility_watch: Literal["ELEVATED", "POSSIBLE", "UNKNOWN"]
    scenarios: list[NewsScenario] = Field(default_factory=list)
    reaction: NewsReaction = Field(default_factory=NewsReaction)
    early_reaction: NewsReaction = Field(default_factory=lambda: NewsReaction(source="MT5_COMPLETED_M1"))
    surprise_calculation: NewsSurpriseCalculation = Field(default_factory=NewsSurpriseCalculation)
    confirmation: NewsConfirmation | None = None
    overlapping_events: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    references: list[NewsReference] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list)

    @field_validator("pre_release_consensus", mode="before")
    @classmethod
    def forecast_contract(cls, value):
        # Keep the existing JSON/mapping shape while enforcing its typed lineage.
        return CalendarForecastVintage.model_validate(value).model_dump(mode="json") if value is not None else None


class NewsIntelligenceResponse(ApiEnvelope):
    source: str = "CALENDAR_SCENARIO_RESEARCH"
    calendar_source: str
    source_url: str
    symbol: str | None = None
    broker_server: str | None = None
    rule_version: Literal["news-scenarios-v2"] = "news-scenarios-v2"
    signal_authority: Literal[False] = False
    summary: str
    events: list[NewsEventIntelligence] = Field(default_factory=list)
    official_documents: list[DocumentSourceSnapshot] = Field(default_factory=list)
    auction_context: AuctionContext | None = None
    limitations: list[str] = Field(default_factory=list)
