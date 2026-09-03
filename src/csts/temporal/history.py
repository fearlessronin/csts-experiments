from __future__ import annotations
from datetime import datetime
from typing import Any,Iterable,Mapping
from csts.core.time import parse_time

def _inside(record: Mapping[str,Any],start: datetime,end: datetime,time_field: str) -> bool:
    stamp=parse_time(record.get(time_field)); return stamp is not None and start<=stamp<end
def entity_history(entity_id: str, records: Iterable[Mapping[str,Any]], *, start: datetime,end: datetime,time_field: str="event_time") -> list[Mapping[str,Any]]:
    return sorted((r for r in records if _inside(r,start,end,time_field) and entity_id in {r.get("subject_id"),r.get("src_id"),r.get("dst_id")}),key=lambda r:(str(r.get(time_field)),str(r.get("relation_id") or r.get("observation_id") or "")))
def interaction_history(src_id: str,dst_id: str,relation_type: str,relations: Iterable[Mapping[str,Any]], *, start: datetime,end: datetime) -> list[Mapping[str,Any]]:
    return [r for r in entity_history(src_id,relations,start=start,end=end) if r.get("src_id")==src_id and r.get("dst_id")==dst_id and r.get("rel_type")==relation_type]
