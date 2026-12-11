from __future__ import annotations
from dataclasses import dataclass,field
from typing import Any
import re

_EVALUATION_KEYS = {
    "label", "labels", "annotation", "annotations", "ground_truth", "attack_label",
    "attack_labels", "phishing_label", "phishing_classification", "attack_outcome",
    "attack_outcome_annotation", "model_origin", "model_origin_label", "llm_origin",
    "synthetic_origin", "is_phishing", "attack_scenario", "target_label",
}


def validate_behavior_metadata(value):
    """Reject evaluation fields anywhere in a behavioral payload."""
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", str(key))
            normalized = re.sub(r"[^a-z0-9]+", "_", normalized.lower()).strip("_")
            if normalized in _EVALUATION_KEYS:
                raise ValueError(f"evaluation field is external to learning objects: {key}")
            validate_behavior_metadata(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            validate_behavior_metadata(child)


@dataclass(frozen=True)
class TraceMetadata:
    dataset: str | None = None
    snapshot: str | None = None
    recording_segment: str | None = None
    mode: str = "irregular"
    window_seconds: float | None = None
    stride_seconds: float | None = None
    coverage: str = "unknown"
    temporal_policy: str | None = None
    source_artifact_refs: tuple[str, ...] = ()

@dataclass(frozen=True)
class TemporalSupport: start_time: str; end_time: str
@dataclass(frozen=True)
class LearningObject:
    object_id: str; focal_id: str; entity_ids: tuple[str,...]; relation_ids: tuple[str,...]; temporal_support: TemporalSupport
    summaries: dict[str,Any]; provenance_references: tuple[str,...]; observability_summary: dict[str,int]; construction_policy: str; construction_version: str="1"
    trace_metadata: TraceMetadata = field(default_factory=TraceMetadata, kw_only=True)

    def __post_init__(self) -> None:
        validate_behavior_metadata(self.summaries)
@dataclass(frozen=True)
class EntityState(LearningObject): pass
@dataclass(frozen=True)
class InteractionState(LearningObject): src_id: str=""; dst_id: str=""; relation_type: str=""
@dataclass(frozen=True)
class SubgraphState(LearningObject): hop_depth: int=1
@dataclass(frozen=True)
class MotifState(LearningObject): motif_type: str="generic"
