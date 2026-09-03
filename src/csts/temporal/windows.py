from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime,timedelta,timezone
from typing import Any,Iterable,Mapping
from csts.core.time import parse_time

@dataclass(frozen=True)
class TemporalWindow:
    start: datetime; end: datetime; records: tuple[Mapping[str,Any],...]

def _ordered(records: Iterable[Mapping[str,Any]], time_field: str) -> list[tuple[datetime,Mapping[str,Any]]]:
    parsed=[]
    for record in records:
        stamp=parse_time(record.get(time_field))
        if stamp is not None: parsed.append((stamp,record))
    return sorted(parsed,key=lambda item:(item[0],str(item[1].get("observation_id") or item[1].get("relation_id") or item[1].get("entity_id") or "")))

def sliding_windows(records: Iterable[Mapping[str,Any]], *, length: timedelta, stride: timedelta, start: datetime|None=None, end: datetime|None=None, time_field: str="event_time") -> list[TemporalWindow]:
    if length.total_seconds()<=0 or stride.total_seconds()<=0: raise ValueError("length and stride must be positive")
    items=_ordered(records,time_field)
    if not items: return []
    cursor=start or items[0][0]; stop=end or (items[-1][0]+timedelta(microseconds=1)); windows=[]
    while cursor<stop:
        right=cursor+length; members=tuple(r for stamp,r in items if cursor<=stamp<right)
        windows.append(TemporalWindow(cursor,right,members)); cursor+=stride
    return windows

def tumbling_windows(records: Iterable[Mapping[str,Any]], *, length: timedelta, start: datetime|None=None, end: datetime|None=None, time_field: str="event_time") -> list[TemporalWindow]:
    return sliding_windows(records,length=length,stride=length,start=start,end=end,time_field=time_field)
