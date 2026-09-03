from __future__ import annotations
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

ALLOWED_CAPABILITIES={"observed", "derived", "redacted", "unavailable", "not_applicable", "missing", "hashed", "supplied", "OBSERVED", "DERIVED", "REDACTED", "UNAVAILABLE", "NOT_APPLICABLE", "MISSING"}
@dataclass(frozen=True)
class DatasetCapabilityManifest:
    dataset: str; snapshot: str | None; capabilities: dict[str, str]
    def validate(self) -> None:
        if not self.dataset or not isinstance(self.capabilities, dict): raise ValueError("dataset and capabilities mapping are required")
        bad={k:v for k,v in self.capabilities.items() if not isinstance(k,str) or v not in ALLOWED_CAPABILITIES}
        if bad: raise ValueError(f"invalid capability states: {bad}")

def load_manifest(path: str | Path) -> DatasetCapabilityManifest:
    path=Path(path); text=path.read_text(encoding="utf-8")
    if path.suffix.lower()==".json": data=json.loads(text)
    else:
        try:
            import yaml
        except ImportError as exc: raise RuntimeError("PyYAML is required for YAML manifests; JSON needs no extra dependency") from exc
        data=yaml.safe_load(text)
    if not isinstance(data, dict): raise ValueError("manifest root must be an object")
    manifest=DatasetCapabilityManifest(str(data.get("dataset", "")), data.get("snapshot"), data.get("capabilities"))
    manifest.validate(); return manifest
