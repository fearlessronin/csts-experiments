from __future__ import annotations
from dataclasses import asdict
from typing import Any,Iterable
from .objects import LearningObject

def to_tabular(objects: Iterable[LearningObject]) -> list[dict[str,Any]]:
    rows=[]
    for obj in objects:
        row={"object_id":obj.object_id,"focal_id":obj.focal_id,"start_time":obj.temporal_support.start_time,"end_time":obj.temporal_support.end_time,"dataset":obj.summaries.get("dataset"),"snapshot":obj.summaries.get("snapshot")}
        row.update({k:v for k,v in obj.summaries.items() if isinstance(v,(str,int,float,bool))}); rows.append(row)
    return rows
def to_graph(objects: Iterable[LearningObject]) -> dict[str,list[dict[str,Any]]]:
    objects=list(objects); nodes=sorted({node for obj in objects for node in obj.entity_ids}); edges=sorted({edge for obj in objects for edge in obj.relation_ids}); return {"nodes":[{"id":n} for n in nodes],"edges":[{"id":e} for e in edges]}
def to_sequence(objects: Iterable[LearningObject]) -> list[dict[str,Any]]:
    return [asdict(obj) for obj in sorted(objects,key=lambda o:(o.temporal_support.start_time,o.object_id))]
def to_temporal_trace(objects: Iterable[LearningObject]) -> dict[str,Any]:
    sequence=to_sequence(objects); return {"length":len(sequence),"states":sequence,"transitions":[{"from":a["object_id"],"to":b["object_id"]} for a,b in zip(sequence,sequence[1:])]}
