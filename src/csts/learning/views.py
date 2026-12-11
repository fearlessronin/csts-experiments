from __future__ import annotations
import json
from typing import Any,Iterable
from .objects import LearningObject
from .trajectories import state_record, support, to_temporal_trace, to_temporal_traces
from .serialization import encode

def to_tabular(objects: Iterable[LearningObject]) -> list[dict[str,Any]]:
    rows=[]
    for obj in objects:
        row={"object_id":obj.object_id,"focal_id":obj.focal_id,"start_time":obj.temporal_support.start_time,"end_time":obj.temporal_support.end_time,"dataset":obj.summaries.get("dataset"),"snapshot":obj.summaries.get("snapshot")}
        row.update({k:v for k,v in obj.summaries.items()
                    if k not in row and isinstance(v,(str,int,float,bool))})
        row["state_json"] = json.dumps(encode(state_record(obj)), sort_keys=True, allow_nan=False)
        rows.append(row)
    return rows
def to_graph(objects: Iterable[LearningObject], *, entities=None, relations=None):
    """Resolve using scoped canonical rows, or return scoped canonical references."""
    objects = list(objects)
    entity_index = _canonical_index(entities, "entity_id")
    relation_index = _canonical_index(relations, "relation_id")
    nodes, edges = {}, {}
    from .trajectories import scope_key

    def add(output, index, scope, identifier, table):
        key = (*scope, identifier)
        if key in output:
            return
        canonical = index.get(key, index.get((None, None, identifier)))
        if canonical is None and (entities if table == "entities" else relations) is not None:
            raise ValueError(f"unresolved canonical {table} ID {identifier}")
        reference = {"id": identifier, "dataset": scope[0], "snapshot": scope[1],
                     "canonical_table": table}
        if canonical is not None:
            fields = ("entity_type",) if table == "entities" else ("src_id", "dst_id", "rel_type")
            required = fields + ("event_time", "valid_from", "valid_to", "provenance_id")
            reference.update({name: canonical.get(name) for name in required})
        output[key] = reference

    scopes = {(key["dataset"], key["snapshot"]) for obj in objects if (key := scope_key(obj))}
    if len(scopes) > 1 and any(key[:2] == (None, None) for index in (entity_index, relation_index) for key in index):
        raise ValueError("mixed-scope graph resolution requires tagged canonical rows")
    for obj in objects:
        meta = scope_key(obj)
        scope = meta["dataset"], meta["snapshot"]
        for node in obj.entity_ids:
            add(nodes, entity_index, scope, node, "entities")
        for edge in obj.relation_ids:
            add(edges, relation_index, scope, edge, "edges")
            for field in ("src_id", "dst_id"):
                if (endpoint := edges[(*scope, edge)].get(field)) is not None:
                    add(nodes, entity_index, scope, endpoint, "entities")
    return {"nodes": [nodes[key] for key in sorted(nodes, key=str)],
            "edges": [edges[key] for key in sorted(edges, key=str)]}


def _canonical_index(rows, id_field):
    result = {}
    for row in rows if rows is not None else ():
        key = (row.get("dataset_id") or row.get("dataset"),
               row.get("dataset_version") or row.get("snapshot"), row[id_field])
        if key in result and result[key] != row:
            raise ValueError(f"canonical {id_field} {row[id_field]} is ambiguous")
        result[key] = row
    return result
def to_sequence(objects: Iterable[LearningObject]) -> list[dict[str,Any]]:
    return [state_record(obj) for obj in sorted(objects, key=lambda obj: (*support(obj), obj.object_id))]
