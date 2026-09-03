from __future__ import annotations
import hashlib
from pathlib import Path
import pytest
from csts.domains.email.adapters import CambridgeAdapterContract, ingest_dataset
from csts.domains.email.identity import MailboxPrivacyPolicy, mailbox_identity, message_identity, normalize_message_id
from csts.domains.email.parser import parse_eml
from csts.storage import read_canonical_table, write_email_materialization

ORDINARY=b"""Message-ID: <One@Example.COM>\nDate: Tue, 02 Jan 2024 10:00:00 +0000\nFrom: Alice <alice@example.com>\nTo: Bob <bob@example.net>\nReceived: from first.example\nReceived: from second.example\nAuthentication-Results: mx; spf=pass; dkim=pass; dmarc=fail\nDKIM-Signature: v=1; d=example.com; s=mail;\nSubject: Test\nContent-Type: text/plain; charset=utf-8\n\nVisit https://example.org/path.\n"""
MULTIPART=b"""Message-ID: <multi@example.com>\nFrom: a@example.com\nTo: b@example.com\nMIME-Version: 1.0\nContent-Type: multipart/mixed; boundary=x\n\n--x\nContent-Type: text/plain\n\nbody https://example.com\n--x\nContent-Type: application/octet-stream\nContent-Disposition: attachment; filename=test.bin\nContent-Transfer-Encoding: base64\n\nYWJj\n--x--\n"""

def test_parser_headers_auth_urls_and_routes():
    parsed=parse_eml(ORDINARY); assert parsed.message_id=="<One@Example.COM>"; assert len(parsed.received)==2
    assert len(parsed.authentication_results)==1 and len(parsed.dkim_signatures)==1; assert parsed.urls==["https://example.org/path"]

def test_parser_multipart_attachment_and_malformed():
    parsed=parse_eml(MULTIPART); assert parsed.attachments[0].sha256==hashlib.sha256(b"abc").hexdigest()
    malformed=parse_eml(b"Bad Header\nbody"); assert malformed.warnings
    assert parse_eml(b"From: a@example.com\n\nbody").message_id is None

def test_real_schema_defects_are_recoverable():
    parsed=parse_eml(b"From: Broken Group: user@example.test;\nDate: bad\n\nbody http://example.test:%38%37/x")
    assert parsed.warnings

def test_message_identity_paths_and_snapshot_behavior():
    assert normalize_message_id("<A@B.COM>")=="a@b.com"; assert normalize_message_id("bad") is None
    first,method=message_identity(dataset="d",snapshot="s1",message_id="<a@b>",source_record_id="1",raw_sha256="x"); second,_=message_identity(dataset="d",snapshot="s2",message_id="<a@b>",source_record_id="2",raw_sha256="y")
    assert first==second and method=="message_id"
    fallback,method=message_identity(dataset="d",snapshot="s",message_id=None,source_record_id="1",raw_sha256="x"); assert method=="fingerprint" and fallback!=first

def test_mailbox_privacy_policies():
    retained,value=mailbox_identity("A@Example.com",MailboxPrivacyPolicy.RETAIN,dataset="d"); assert retained and value=="a@example.com"
    hashed,value=mailbox_identity("a@example.com",MailboxPrivacyPolicy.HASH,dataset="d"); assert hashed and value=="HASHED"
    assert mailbox_identity("a@example.com",MailboxPrivacyPolicy.REDACT,dataset="d")[1]=="REDACTED"
    assert mailbox_identity("a@example.com",MailboxPrivacyPolicy.SOURCE_SCOPED,dataset="d")[0]

@pytest.mark.parametrize("dataset",["sting9","phishing_pot","enron","epvme","major","phishing_merged_2025","llm_phishing_2026"])
def test_dataset_adapter_fixture(dataset: str,tmp_path: Path):
    source=tmp_path/"mail.eml"; source.write_bytes(ORDINARY); bundle=ingest_dataset(source,dataset=dataset,snapshot="fixture")
    entity_ids={e["entity_id"] for e in bundle.entities}; assert any(e["entity_type"]=="EmailMessage" for e in bundle.entities)
    assert all(e["src_id"] in entity_ids and e["dst_id"] in entity_ids for e in bundle.edges)
    prov_ids={p["provenance_id"] for p in bundle.provenance}; artifact_ids={a["artifact_id"] for a in bundle.artifacts}
    assert all(p["raw_artifact_ref"] in artifact_ids for p in bundle.provenance); assert all(o["provenance_id"] in prov_ids for o in bundle.observations)
    if dataset=="enron": assert all(o["observability"]=="UNAVAILABLE" for o in bundle.observations if o["observation_type"].endswith("_RESULT"))
    output=tmp_path/"out"; write_email_materialization(output,bundle); assert read_canonical_table(output/"entities.parquet","entities")

def test_labels_are_annotations_and_reused_message_id_is_not_merged(tmp_path: Path):
    csv_path=tmp_path/"messages.csv"; csv_path.write_text("id,Message-ID,From,To,label,content\n1,<same@x>,a@x,b@x,phishing,one\n2,<same@x>,a@x,b@x,benign,two\n",encoding="utf-8")
    bundle=ingest_dataset(csv_path,dataset="major",snapshot="s"); messages=[e for e in bundle.entities if e["entity_type"]=="EmailMessage"]
    assert len(messages)==2 and len(bundle.annotations)==2; assert all("label" not in e["attrs_json"] for e in messages)

def test_cambridge_contract_refuses_without_access():
    with pytest.raises(PermissionError): CambridgeAdapterContract().ingest()
