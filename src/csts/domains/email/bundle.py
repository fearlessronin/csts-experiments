from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any

@dataclass
class EmailCSTSBundle:
    entities: list[dict[str,Any]]=field(default_factory=list); edges: list[dict[str,Any]]=field(default_factory=list)
    observations: list[dict[str,Any]]=field(default_factory=list); attribute_history: list[dict[str,Any]]=field(default_factory=list)
    annotations: list[dict[str,Any]]=field(default_factory=list); provenance: list[dict[str,Any]]=field(default_factory=list)
    artifacts: list[dict[str,Any]]=field(default_factory=list); parse_warnings: list[str]=field(default_factory=list)
