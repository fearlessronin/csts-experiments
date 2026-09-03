from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum

class LifecycleState(StrEnum): CREATED="CREATED"; ACTIVE="ACTIVE"; DORMANT="DORMANT"; RETIRED="RETIRED"

@dataclass(frozen=True)
class LifecycleEvent:
    subject_id: str; state: LifecycleState; event_time: str; provenance_id: str | None = None
