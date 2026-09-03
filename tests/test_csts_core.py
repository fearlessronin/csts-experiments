from pathlib import Path
import pytest
from csts.core.annotations import Annotation
from csts.core.manifests import load_manifest
from csts.core.observability import Observability
from csts.core.observations import Observation
from csts.core.provenance import EvidenceClass, Provenance
from csts.core.time import TemporalExtent
from csts.domains.email import AuthenticationObservation, AuthenticationResult, AuthenticationType
from csts.ids import asn_id, dkim_selector_id, domain_id, ip_address_id, source_scoped_id
from csts.schema import EntityType, RelationshipType
from csts.storage import read_canonical_table, write_canonical_table

def test_legacy_enum_values_are_unchanged():
    assert EntityType.USER.value == "User"; assert EntityType.HOST.value == "Host"
    assert RelationshipType.AUTHENTICATES_TO.value == "AUTHENTICATES_TO"
    assert RelationshipType.CONNECTS_TO.value == "CONNECTS_TO"

def test_ids_are_deterministic_and_scoped():
    assert domain_id("EXAMPLE.COM.") == domain_id("example.com")
    assert ip_address_id("2001:0db8::1") == ip_address_id("2001:db8::1")
    assert asn_id("AS00123") == asn_id(123)
    assert dkim_selector_id("s1", "a.example") != dkim_selector_id("s1", "b.example")
    assert source_scoped_id("message", "a", "1") != source_scoped_id("message", "b", "1")

def test_time_dimensions_and_interval():
    extent=TemporalExtent("2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z", "2023-01-01T00:00:00Z", "2025-01-01T00:00:00Z")
    extent.validate(); assert extent.event_time != extent.ingestion_time
    with pytest.raises(ValueError): TemporalExtent(valid_from="2025-01-01", valid_to="2024-01-01").validate()

def test_provenance_dimensions_and_legacy():
    assert {e.value for e in EvidenceClass} == {"OBSERVED","DERIVED","RECONSTRUCTED","SYNTHETIC"}
    assert Provenance.legacy("p", "envA", .9).source == "envA"

def test_observability_is_not_auth_failure():
    assert Observability.MISSING != Observability.UNAVAILABLE
    unavailable=AuthenticationObservation("o", AuthenticationType.SPF_RESULT, "m", observability=Observability.UNAVAILABLE).to_observation()
    assert unavailable.value["result"] is None
    with pytest.raises(ValueError): AuthenticationObservation("o", AuthenticationType.SPF_RESULT, "m", AuthenticationResult.FAIL, observability=Observability.UNAVAILABLE).to_observation()

def test_authentication_and_selector_linkage():
    selector=dkim_selector_id("mail", "example.org")
    obs=AuthenticationObservation("o", AuthenticationType.DKIM_RESULT, "m", AuthenticationResult.PASS, selector_id=selector, source_ip_id=ip_address_id("192.0.2.1")).to_observation()
    assert obs.value["selector_id"] == selector
    assert AuthenticationObservation("d", AuthenticationType.DMARC_RESULT, "m", AuthenticationResult.FAIL).to_observation().observation_type == "DMARC_RESULT"

def test_annotation_is_external():
    canonical={"entity_id":"m", "entity_type":"EmailMessage"}
    annotation=Annotation("a", "m", "classification", "phishing", "analyst")
    annotation.validate(); assert "classification" not in canonical

def test_manifest_and_serialization(tmp_path: Path):
    manifest=tmp_path/"manifest.json"; manifest.write_text('{"dataset":"mail","snapshot":"v1","capabilities":{"spf":"observed","source_ip":"redacted"}}')
    assert load_manifest(manifest).capabilities["source_ip"] == "redacted"
    obs=Observation("o", "SPF_RESULT", "m", value={"result":"pass"})
    path=write_canonical_table(tmp_path, "mail", "observations", [obs.to_record()])
    rows=read_canonical_table(path, "observations")
    assert rows[0]["observation_id"] == "o" and list(rows[0]) == __import__("csts.storage", fromlist=["TABLE_COLUMNS"]).TABLE_COLUMNS["observations"]
