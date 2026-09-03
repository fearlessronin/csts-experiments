from __future__ import annotations
from dataclasses import asdict, dataclass

@dataclass(frozen=True)
class RawArtifactRef:
    artifact_id: str; dataset_id: str; dataset_version: str | None = None
    location: str | None = None; checksum: str | None = None; media_type: str | None = None
    record_type: str | None = None; ingestion_time: str | None = None
    def to_record(self) -> dict[str, object]: return asdict(self)
