from __future__ import annotations
from dataclasses import dataclass,field
from typing import Any

@dataclass(frozen=True)
class TemporalSupport: start_time: str; end_time: str
@dataclass(frozen=True)
class LearningObject:
    object_id: str; focal_id: str; entity_ids: tuple[str,...]; relation_ids: tuple[str,...]; temporal_support: TemporalSupport
    summaries: dict[str,Any]; provenance_references: tuple[str,...]; observability_summary: dict[str,int]; construction_policy: str; construction_version: str="1"
    def __post_init__(self) -> None:
        if "label" in self.summaries or "annotation" in self.summaries: raise ValueError("labels and annotations are external to learning objects")
@dataclass(frozen=True)
class EntityState(LearningObject): pass
@dataclass(frozen=True)
class InteractionState(LearningObject): src_id: str=""; dst_id: str=""; relation_type: str=""
@dataclass(frozen=True)
class SubgraphState(LearningObject): hop_depth: int=1
@dataclass(frozen=True)
class MotifState(LearningObject): motif_type: str="generic"
