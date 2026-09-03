from __future__ import annotations
from datetime import timedelta
from typing import Any,Iterable,Mapping
from .windows import _ordered

def sessionize(records: Iterable[Mapping[str,Any]], *, gap: timedelta, time_field: str="event_time", key_fields: tuple[str,...]=()) -> list[tuple[Mapping[str,Any],...]]:
    if gap.total_seconds()<0: raise ValueError("gap must be non-negative")
    groups: dict[tuple[Any,...],list[tuple[Any,Mapping[str,Any]]]]={}
    for stamp,record in _ordered(records,time_field): groups.setdefault(tuple(record.get(k) for k in key_fields),[]).append((stamp,record))
    out=[]
    for key in sorted(groups,key=str):
        current=[]; prior=None
        for stamp,record in groups[key]:
            if prior is not None and stamp-prior>gap: out.append(tuple(current)); current=[]
            current.append(record); prior=stamp
        if current: out.append(tuple(current))
    return out
