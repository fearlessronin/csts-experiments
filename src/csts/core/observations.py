from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from typing import Any

from .observability import Observability
from .time import TemporalExtent


@dataclass(frozen=True)
class Observation:
    observation_id: str
    observation_type: str
    subject_id: str
    event_time: str | None = None
    ingestion_time: str | None = None
    valid_from: str | None = None
    valid_to: str | None = None
    value: Any = None
    evidence: str | None = None
    provenance_id: str | None = None
    observability: Observability = Observability.OBSERVED
    confidence: float | None = None

    def validate(self) -> None:
        if not self.observation_id or not self.observation_type or not self.subject_id:
            raise ValueError("observation id, type, and subject are required")
        TemporalExtent(self.event_time, self.ingestion_time, self.valid_from, self.valid_to).validate()
        if self.confidence is not None and not 0 <= self.confidence <= 1:
            raise ValueError("confidence must be in [0, 1]")

    def to_record(self) -> dict[str, object]:
        row = asdict(self); row["value_json"] = json.dumps(row.pop("value"), sort_keys=True); row["observability"] = self.observability.value; return row
