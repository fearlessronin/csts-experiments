from __future__ import annotations
from dataclasses import asdict, dataclass
from enum import StrEnum
import json
from typing import Any
from .observability import Observability
from .time import validate_interval

class SubjectKind(StrEnum): ENTITY="entity"; RELATION="relation"

@dataclass(frozen=True)
class AttributeHistory:
    subject_id: str; subject_kind: SubjectKind; attribute_name: str; value: Any
    valid_from: str | None = None; valid_to: str | None = None; provenance_id: str | None = None
    observability: Observability = Observability.OBSERVED
    def validate(self) -> None: validate_interval(self.valid_from, self.valid_to)
    def to_record(self) -> dict[str, object]:
        row=asdict(self); row["value_json"]=json.dumps(row.pop("value"), sort_keys=True); row["subject_kind"]=self.subject_kind.value; row["observability"]=self.observability.value; return row
