from __future__ import annotations
from typing import Iterable, Mapping, Any
from .annotations import Annotation
from .observations import Observation
from .provenance import Provenance
from .time import validate_interval

def validate_entity(entity: Mapping[str, Any]) -> None:
    if not entity.get("entity_id") or not entity.get("entity_type"): raise ValueError("entity_id and entity_type are required")
    validate_interval(entity.get("valid_from", entity.get("t_start")), entity.get("valid_to", entity.get("t_end")))

def validate_annotation(annotation: Annotation) -> None: annotation.validate()
def validate_observation(observation: Observation) -> None: observation.validate()

def validate_substrate(*, entities: Iterable[Mapping[str, Any]], relations: Iterable[Mapping[str, Any]], observations: Iterable[Observation]=(), annotations: Iterable[Annotation]=(), provenance: Iterable[Provenance]=()) -> None:
    entity_rows=list(entities); ids={str(e.get("entity_id")) for e in entity_rows}; prov_ids={p.provenance_id for p in provenance}
    for entity in entity_rows: validate_entity(entity)
    for relation in relations:
        if relation.get("src_id") not in ids or relation.get("dst_id") not in ids: raise ValueError("relation endpoint does not exist")
        validate_interval(relation.get("valid_from"), relation.get("valid_to"))
    for obj in observations:
        obj.validate()
        if obj.subject_id not in ids: raise ValueError("observation subject does not exist")
        if obj.provenance_id and obj.provenance_id not in prov_ids: raise ValueError("observation provenance cannot be traced")
    for obj in annotations:
        obj.validate()
        if obj.subject_id not in ids: raise ValueError("annotation subject does not exist")
        if obj.provenance_id and obj.provenance_id not in prov_ids: raise ValueError("annotation provenance cannot be traced")
