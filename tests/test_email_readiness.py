from dataclasses import replace

import pytest

from csts.domains.email.adapters import CambridgeAdapterContract
from csts.domains.email.snapshot import SnapshotManifest, sha256_file, verify_snapshot, write_snapshot_manifest
from experiments.audit_email_readiness import raw_schema, trajectories


def fixture(directory, content="Email Text,Email Type\nfixture,Safe Email\n"):
    source = directory / "test.csv"
    source.write_text(content, encoding="utf-8")
    return SnapshotManifest("major", "Fixture", "https://example.test", "fixture", None,
                            "2024-01-01T00:00:00Z", "fixture", None, None,
                            [{"filename": source.name, "sha256": sha256_file(source)}], "fixture", "1", "1")


def test_snapshot_verifies_and_rejects_modified_artifact(tmp_path):
    manifest = fixture(tmp_path)
    write_snapshot_manifest(tmp_path / "snapshot.json", manifest)
    assert verify_snapshot(tmp_path, "major", "fixture") == manifest
    (tmp_path / "test.csv").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        verify_snapshot(tmp_path, "major", "fixture")


def test_source_schema_and_manifest_required_fields(tmp_path):
    manifest = fixture(tmp_path, "body,unrecognized\ntext,x\n")
    with pytest.raises(ValueError, match="unsupported MeAJOR"):
        raw_schema(tmp_path, manifest)
    with pytest.raises(ValueError, match="required fields"):
        replace(manifest, license_name="").validate()


def test_empty_temporal_evidence_keeps_joint_capability_unknown():
    row = trajectories({}, {}, {}, None)
    assert row["candidate_repeated_sequences"] == 0
    assert row["compatible_joint_messages_per_repeated_sequence"] is None
    assert row["continuous_recording_verified"] is False


def test_restricted_source_refuses_ingestion():
    with pytest.raises(PermissionError):
        CambridgeAdapterContract().ingest("fixture")
