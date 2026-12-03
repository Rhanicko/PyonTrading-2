"""Reject unusable broker metadata before arithmetic or JSON evidence capture."""
from math import isfinite

from app.schemas.market import DataStatus, QuoteResponse

POSITIVE_FIELDS = ("point", "tick_size", "tick_value", "volume_min", "volume_max", "volume_step", "contract_size")


def validate_contract(quote: QuoteResponse) -> QuoteResponse:
    invalid = {name: None for name in POSITIVE_FIELDS if (value := getattr(quote, name)) is not None and (not isfinite(value) or value <= 0)}
    if quote.volume_max is not None and quote.volume_min is not None and quote.volume_max < quote.volume_min:
        invalid["volume_max"] = None
    if not invalid:
        return quote
    for name in ("spread_points", "spread_price"):
        value = getattr(quote, name)
        if value is not None and not isfinite(value):
            invalid[name] = None
    return quote.model_copy(update={**invalid, "data_status": DataStatus.SOURCE_ERROR,
        "reason_codes": [*quote.reason_codes, "BROKER_CONTRACT_METADATA_INVALID", *[f"INVALID_{name.upper()}" for name in invalid]]})
