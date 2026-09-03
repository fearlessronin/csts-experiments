from __future__ import annotations
from datetime import datetime,timezone
from pathlib import Path
import pytest
from csts.domains.email.snapshot import SnapshotManifest,write_snapshot_manifest
from experiments.acquire_email_dataset import resolve_snapshot_id

def manifest(snapshot: str) -> SnapshotManifest: return SnapshotManifest("d","Demo","https://example.test",snapshot,"v1",datetime.now(timezone.utc).isoformat(),"test",None,None,[],"adapter","1","1")
def test_snapshot_is_immutable_and_writes_checksum_files(tmp_path: Path):
    path=tmp_path/"snapshot.json"; write_snapshot_manifest(path,manifest("s1")); assert (tmp_path/"snapshot.yaml").exists() and (tmp_path/"checksums.sha256").exists()
    with pytest.raises(FileExistsError): write_snapshot_manifest(path,manifest("s1"))

def test_latest_policy_creates_timestamped_snapshot_ids():
    first=resolve_snapshot_id("latest",datetime(2026,1,1,0,0,0,1,tzinfo=timezone.utc)); second=resolve_snapshot_id("latest",datetime(2026,1,1,0,0,0,2,tzinfo=timezone.utc))
    assert first.startswith("latest-20260101T") and first!=second
