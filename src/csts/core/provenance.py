from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum


class EvidenceClass(StrEnum):
    OBSERVED = "OBSERVED"
    DERIVED = "DERIVED"
    RECONSTRUCTED = "RECONSTRUCTED"
    SYNTHETIC = "SYNTHETIC"


@dataclass(frozen=True)
class Provenance:
    provenance_id: str
    dataset_id: str | None = None
    dataset_version: str | None = None
    source_system: str | None = None
    source_record_id: str | None = None
    raw_artifact_ref: str | None = None
    adapter_name: str | None = None
    adapter_version: str | None = None
    mapping_profile: str | None = None
    mapping_profile_version: str | None = None
    transformation_lineage: str | None = None
    ingestion_time: str | None = None
    confidence: float | None = None
    evidence_class: EvidenceClass = EvidenceClass.OBSERVED
    source: str | None = None

    @classmethod
    def legacy(cls, provenance_id: str, source: str, confidence: float | None = None) -> "Provenance":
        return cls(provenance_id=provenance_id, source=source, source_system=source, confidence=confidence)

    def to_record(self) -> dict[str, object]:
        row = asdict(self); row["evidence_class"] = self.evidence_class.value; return row
