from __future__ import annotations
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib, json
from pathlib import Path

@dataclass(frozen=True)
class SnapshotManifest:
    dataset_id: str; display_name: str; source_uri: str; snapshot_id: str; release: str | None
    retrieved_at: str; license_name: str; license_uri: str | None; license_text_hash: str | None
    artifacts: list[dict[str,str]]; adapter_name: str; adapter_version: str; mapping_profile_version: str; notes: str=""
    def validate(self) -> None:
        if not all((self.dataset_id,self.display_name,self.source_uri,self.snapshot_id,self.retrieved_at,self.license_name,self.adapter_name,self.adapter_version,self.mapping_profile_version)): raise ValueError("snapshot manifest is missing required fields")

def sha256_file(path: Path) -> str:
    digest=hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024*1024), b""): digest.update(chunk)
    return digest.hexdigest()

def load_snapshot_manifest(path: Path) -> SnapshotManifest:
    data=json.loads(path.read_text(encoding="utf-8")); manifest=SnapshotManifest(**data); manifest.validate(); return manifest

def write_snapshot_manifest(path: Path, manifest: SnapshotManifest) -> None:
    if path.exists(): raise FileExistsError(f"refusing to overwrite frozen snapshot manifest: {path}")
    manifest.validate(); path.parent.mkdir(parents=True,exist_ok=True); payload=json.dumps(asdict(manifest),indent=2)+"\n"; path.write_text(payload,encoding="utf-8")
    # JSON is valid YAML 1.2; retain both conventional names for tooling interoperability.
    (path.parent/"snapshot.yaml").write_text(payload,encoding="utf-8")
    checks="".join(f"{item['sha256']}  {item['filename']}\n" for item in manifest.artifacts)
    (path.parent/"checksums.sha256").write_text(checks,encoding="utf-8")
