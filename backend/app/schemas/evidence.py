"""Document evidence cannot masquerade as numeric releases or signal votes."""
import re
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

FED_FEEDS = {
    "monetary": ("FED_MONETARY_RSS", "https://www.federalreserve.gov/feeds/press_monetary.xml", "FRB: Press Release - Monetary Policy"),
    "speeches": ("FED_SPEECHES_RSS", "https://www.federalreserve.gov/feeds/speeches.xml", "FRB: Speeches"),
}


def fed_document_url(value: str) -> str:
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or parsed.netloc != "www.federalreserve.gov"
            or parsed.query or parsed.fragment
            or not re.fullmatch(r"/newsevents/(pressreleases|speech)/[a-zA-Z0-9_-]+\.htm", parsed.path)):
        raise ValueError("FED_DOCUMENT_URL_NOT_ALLOWED")
    return value


class DocumentTextChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    before: str = Field(max_length=600)
    after: str = Field(max_length=600)


class DocumentComparison(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: Literal["TEXT_CHANGES_OBSERVED", "NO_TEXT_CHANGE"]
    method: Literal["paragraph-diff-v1"] = "paragraph-diff-v1"
    signal_authority: Literal[False] = False
    before_url: str
    after_url: str
    before_hash: str
    after_hash: str
    compared_at_utc: AwareDatetime
    changes: list[DocumentTextChange] = Field(default_factory=list, max_length=4)
    limitation: str = "Text differences only; not policy-stance classification, causation or a gold forecast."


class DocumentTextEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    data_class: Literal["OFFICIAL_DOCUMENT_TEXT"] = "OFFICIAL_DOCUMENT_TEXT"
    signal_authority: Literal[False] = False
    state: Literal["AVAILABLE", "DELAYED", "UNAVAILABLE"]
    body_hash: str | None = None
    first_observed_at_utc: AwareDatetime | None = None
    retrieved_at_utc: AwareDatetime | None = None
    next_attempt_at_utc: AwareDatetime | None = None
    paragraph_count: int = Field(default=0, ge=0, le=160)
    excerpt: str = Field(default="", max_length=800)
    comparison: DocumentComparison | None = None
    reason_codes: list[str] = Field(default_factory=list)


class OfficialDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")
    data_class: Literal["OFFICIAL_DOCUMENT"] = "OFFICIAL_DOCUMENT"
    signal_authority: Literal[False] = False
    source: Literal["FED_MONETARY_RSS", "FED_SPEECHES_RSS"]
    source_url: str
    document_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    version_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    url: str
    title: str = Field(min_length=1, max_length=300)
    summary: str = Field(max_length=600)
    document_type: Literal["POLICY_STATEMENT", "MINUTES", "SPEECH", "POLICY_NOTICE"]
    published_at_utc: AwareDatetime
    first_observed_at_utc: AwareDatetime
    retrieved_at_utc: AwareDatetime
    text_evidence: DocumentTextEvidence | None = None

    _official_url = field_validator("url")(fed_document_url)

    @model_validator(mode="after")
    def check_lineage(self):
        expected = next(row[1] for row in FED_FEEDS.values() if row[0] == self.source)
        if self.source_url != expected:
            raise ValueError("FED_SOURCE_MISMATCH")
        if not self.published_at_utc <= self.first_observed_at_utc <= self.retrieved_at_utc:
            raise ValueError("DOCUMENT_TIME_ORDER_INVALID")
        if (self.source == "FED_SPEECHES_RSS") != (self.document_type == "SPEECH"):
            raise ValueError("DOCUMENT_TYPE_SOURCE_MISMATCH")
        return self


class DocumentAttention(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    document_id: str
    version_hash: str
    source: Literal["FED_MONETARY_RSS", "FED_SPEECHES_RSS"]
    kind: Literal["NEW_DOCUMENT", "REVISED_DOCUMENT"]
    signal_authority: Literal[False] = False
    title: str = Field(max_length=300)
    url: str
    observed_at_utc: AwareDatetime
    published_at_utc: AwareDatetime

    _official_url = field_validator("url")(fed_document_url)


class DocumentSourceSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["FED_MONETARY_RSS", "FED_SPEECHES_RSS"]
    source_url: str
    data_class: Literal["OFFICIAL_DOCUMENT_FEED"] = "OFFICIAL_DOCUMENT_FEED"
    signal_authority: Literal[False] = False
    state: Literal["READY", "DELAYED", "UNAVAILABLE"]
    retrieved_at_utc: AwareDatetime | None = None
    next_attempt_at_utc: AwareDatetime | None = None
    documents: list[OfficialDocument] = Field(default_factory=list, max_length=50)
    reason_codes: list[str] = Field(default_factory=list)
    attention: list[DocumentAttention] = Field(default_factory=list, max_length=20)


class CalendarForecastVintage(BaseModel):
    """An observed calendar forecast is not a survey consensus or model actual."""
    model_config = ConfigDict(extra="forbid")
    data_class: Literal["PUBLIC_CALENDAR_FORECAST"] = "PUBLIC_CALENDAR_FORECAST"
    signal_authority: Literal[False] = False
    source: str = Field(min_length=1, max_length=100)
    source_url: str
    title: str = Field(min_length=1, max_length=300)
    event_time_utc: AwareDatetime
    known_at_utc: AwareDatetime
    forecast: str = Field(min_length=1, max_length=100, pattern=r"^[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?[%KMBkmb]?$")
    distinct_vintages: int = Field(default=1, ge=1)

    @field_validator("source_url")
    @classmethod
    def public_source_url(cls, value):
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("FORECAST_SOURCE_URL_INVALID")
        return value

    @model_validator(mode="after")
    def prior_knowledge(self):
        if self.known_at_utc >= self.event_time_utc:
            raise ValueError("FORECAST_NOT_OBSERVED_BEFORE_RELEASE")
        return self


class ResearchSourceHealthItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(pattern=r"^[A-Z0-9_]{1,80}$")
    state: Literal["READY", "DELAYED", "UNAVAILABLE", "NOT_CONFIGURED"]
    data_class: str
    upstream_origin: str
    allowed_horizon: str
    consumer_ids: list[str] = Field(max_length=5)
    signal_authority: Literal[False] = False
    policy_effect: Literal["NONE_ADVISORY_ONLY"] = "NONE_ADVISORY_ONLY"
    records: int = Field(ge=0)
    retrieved_at_utc: AwareDatetime | None = None
    next_attempt_at_utc: AwareDatetime | None = None
    source_url: str | None = None
    reason_codes: list[str] = Field(default_factory=list)


class ResearchSourceHealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    observed_at_utc: AwareDatetime
    scope: Literal["CURRENT_CACHED_RESEARCH_CONTEXT_NOT_BROKER_HEALTH"] = "CURRENT_CACHED_RESEARCH_CONTEXT_NOT_BROKER_HEALTH"
    signal_authority: Literal[False] = False
    ready_sources: int = Field(default=0, ge=0)
    sources: list[ResearchSourceHealthItem] = Field(default_factory=list, max_length=32)
    reason_codes: list[str] = Field(default_factory=list)
