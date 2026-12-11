from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime,timezone


def parse_time(value: str | datetime | None) -> datetime | None:
    if value is None or value == "":
        return None
    parsed=value if isinstance(value,datetime) else datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed.replace(tzinfo=timezone.utc) if parsed.utcoffset() is None else parsed.astimezone(timezone.utc)


def validate_interval(start: str | datetime | None, end: str | datetime | None) -> None:
    left, right = parse_time(start), parse_time(end)
    if left is not None and right is not None and left > right:
        raise ValueError("valid_from must be <= valid_to")


@dataclass(frozen=True)
class TemporalExtent:
    event_time: str | None = None
    ingestion_time: str | None = None
    valid_from: str | None = None
    valid_to: str | None = None

    def validate(self) -> None:
        for value in (self.event_time, self.ingestion_time, self.valid_from, self.valid_to):
            parse_time(value)
        validate_interval(self.valid_from, self.valid_to)


def normalize_legacy_time(*, ts: str | None = None, t_start: str | None = None, t_end: str | None = None, event_time: str | None = None, valid_from: str | None = None, valid_to: str | None = None, ingestion_time: str | None = None) -> TemporalExtent:
    """Map legacy time fields without conflating event, ingestion, and validity."""
    return TemporalExtent(event_time=event_time or ts, ingestion_time=ingestion_time, valid_from=valid_from or t_start, valid_to=valid_to or t_end)
