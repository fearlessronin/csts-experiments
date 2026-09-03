from __future__ import annotations
from typing import Any,Callable,Iterable
from .windows import TemporalWindow

def adjacent_window_trace(windows: Iterable[TemporalWindow], builder: Callable[[TemporalWindow],Any]) -> tuple[Any,...]:
    ordered=sorted(windows,key=lambda w:w.start)
    if any(a.end>b.start for a,b in zip(ordered,ordered[1:])): raise ValueError("adjacent trace windows must not overlap")
    return tuple(builder(window) for window in ordered)
