from __future__ import annotations
from datetime import timedelta
from typing import Any,Callable,Iterable,Mapping
from csts.core.time import parse_time

def temporal_join(left: Iterable[Mapping[str,Any]],right: Iterable[Mapping[str,Any]], *, tolerance: timedelta,left_key: str="subject_id",right_key: str="subject_id",time_field: str="event_time") -> list[tuple[Mapping[str,Any],Mapping[str,Any]]]:
    out=[]; rights=list(right)
    for a in left:
        at=parse_time(a.get(time_field))
        if at is None: continue
        for b in rights:
            bt=parse_time(b.get(time_field))
            if a.get(left_key)==b.get(right_key) and bt is not None and abs(at-bt)<=tolerance: out.append((a,b))
    return sorted(out,key=lambda pair:(str(pair[0].get(time_field)),str(pair[1].get(time_field))))
