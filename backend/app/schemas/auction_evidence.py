"""Date-precision auction context, distinct from numeric releases and signals."""
from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

SOURCE_URL = "https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/"


class AuctionEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    auction_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    version_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    data_class: Literal["OFFICIAL_AUCTION_CONTEXT"] = "OFFICIAL_AUCTION_CONTEXT"
    signal_authority: Literal[False] = False
    state: Literal["ANNOUNCED", "RESULT_AVAILABLE"]
    cusip: str = Field(pattern=r"^[A-Z0-9]{9}$")
    security_type: Literal["Bill", "Note", "Bond"]
    description: str = Field(min_length=1, max_length=100)
    term: str = Field(min_length=1, max_length=60)
    auction_date: date
    auction_close_time_text: str = Field(max_length=20)
    time_precision: Literal["DATE_ONLY_NOT_INTRADAY_KNOWLEDGE"] = "DATE_ONLY_NOT_INTRADAY_KNOWLEDGE"
    issue_date: date
    source_record_date: date
    reopening: bool
    offering_usd: float = Field(ge=0, le=100_000_000_000_000)
    high_yield_percent: float | None = Field(default=None, ge=-10, le=100)
    bid_to_cover_ratio: float | None = Field(default=None, ge=0, le=100)
    first_observed_at_utc: AwareDatetime
    retrieved_at_utc: AwareDatetime
    versions_observed: int = Field(default=1, ge=1)


class AuctionContext(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    source: Literal["US_TREASURY_AUCTIONS_V2"] = "US_TREASURY_AUCTIONS_V2"
    source_url: Literal[SOURCE_URL] = SOURCE_URL
    data_class: Literal["OFFICIAL_AUCTION_CONTEXT"] = "OFFICIAL_AUCTION_CONTEXT"
    signal_authority: Literal[False] = False
    state: Literal["READY", "DELAYED", "UNAVAILABLE"] = "UNAVAILABLE"
    dataset_version: Literal["FISCAL_DATA_V2_FROM_2026_10_01"] = "FISCAL_DATA_V2_FROM_2026_10_01"
    retrieved_at_utc: AwareDatetime | None = None
    next_attempt_at_utc: AwareDatetime | None = None
    auctions: list[AuctionEvidence] = Field(default_factory=list, max_length=400)
    reason_codes: list[str] = Field(default_factory=list)
