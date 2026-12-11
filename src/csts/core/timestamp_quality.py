"""Derived quality labels for source timestamps; source values are never rewritten."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

class TimestampQuality(StrEnum):
    PLAUSIBLE="PLAUSIBLE"; IMPLAUSIBLE="IMPLAUSIBLE"; MALFORMED="MALFORMED"; MISSING="MISSING"; AMBIGUOUS="AMBIGUOUS"

@dataclass(frozen=True)
class TimestampAssessment:
    quality: TimestampQuality
    reason_codes: tuple[str,...]=()

def assess_timestamp(raw_value: str|None, parsed_value: str|None, *, min_year: int=1970, max_year: int=2030) -> TimestampAssessment:
    if raw_value is None or isinstance(raw_value, str) and not raw_value.strip():
        return TimestampAssessment(TimestampQuality.MISSING, ("HEADER_MISSING",))
    if not isinstance(raw_value, str):
        return TimestampAssessment(TimestampQuality.MALFORMED, ("PARSE_FAILED",))
    if not parsed_value: return TimestampAssessment(TimestampQuality.MALFORMED,("PARSE_FAILED",))
    try: instant=datetime.fromisoformat(parsed_value)
    except (ValueError, TypeError): return TimestampAssessment(TimestampQuality.MALFORMED,("PARSE_FAILED",))
    if not min_year <= instant.year <= max_year: return TimestampAssessment(TimestampQuality.IMPLAUSIBLE,("YEAR_OUT_OF_EXPECTED_RANGE",))
    if instant.tzinfo is None: return TimestampAssessment(TimestampQuality.AMBIGUOUS,("TIMEZONE_MISSING",))
    return TimestampAssessment(TimestampQuality.PLAUSIBLE)
