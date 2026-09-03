from __future__ import annotations
from dataclasses import asdict, dataclass
import json
from typing import Any
from .time import TemporalExtent

@dataclass(frozen=True)
class Annotation:
    annotation_id: str
    subject_id: str
    annotation_type: str
    value: Any
    source: str
    confidence: float | None = None
    event_time: str | None = None
    valid_from: str | None = None
    valid_to: str | None = None
    provenance_id: str | None = None
    def validate(self) -> None:
        if not all((self.annotation_id, self.subject_id, self.annotation_type, self.source)): raise ValueError("annotation id, subject, type, and source are required")
        TemporalExtent(self.event_time, None, self.valid_from, self.valid_to).validate()
    def to_record(self) -> dict[str, object]:
        row=asdict(self); row["value_json"]=json.dumps(row.pop("value"), sort_keys=True); return row
