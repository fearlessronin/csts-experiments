from enum import StrEnum


class Observability(StrEnum):
    OBSERVED = "OBSERVED"
    MISSING = "MISSING"
    REDACTED = "REDACTED"
    UNAVAILABLE = "UNAVAILABLE"
    NOT_APPLICABLE = "NOT_APPLICABLE"
