from csts.core.timestamp_quality import TimestampQuality,assess_timestamp

def test_timestamp_quality_categories():
    assert assess_timestamp(None,None).quality==TimestampQuality.MISSING
    assert assess_timestamp("bad",None).quality==TimestampQuality.MALFORMED
    assert assess_timestamp("x","0102-01-01T00:00:00+00:00").quality==TimestampQuality.IMPLAUSIBLE
    assert assess_timestamp("x","2025-01-01T00:00:00").quality==TimestampQuality.AMBIGUOUS
    assert assess_timestamp("x","2025-01-01T00:00:00+00:00").quality==TimestampQuality.PLAUSIBLE

def test_auth_header_variants_are_retained():
    from csts.domains.email.parser import parse_eml
    parsed=parse_eml(b"Received-SPF: pass client-ip=192.0.2.1\nAuthentication-Results-Original: mx; DKIM : PASS\n\nbody")
    assert len(parsed.authentication_results)==2
