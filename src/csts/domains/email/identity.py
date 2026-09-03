from __future__ import annotations
from enum import StrEnum
import hashlib, re
from csts.ids import canonical_id, normalize_text, source_scoped_id

MID_RE=re.compile(r"^<([^<>\s]+@[^<>\s]+)>$")
class MailboxPrivacyPolicy(StrEnum): RETAIN="RETAIN"; HASH="HASH"; REDACT="REDACT"; SOURCE_SCOPED="SOURCE_SCOPED"

def normalize_message_id(value: str | None) -> str | None:
    if not value: return None
    match=MID_RE.match(value.strip())
    return match.group(1).lower() if match else None

def message_identity(*, dataset: str, snapshot: str, message_id: str | None, source_record_id: str, raw_sha256: str, key_headers: str="") -> tuple[str,str]:
    normalized=normalize_message_id(message_id)
    if normalized: return canonical_id("email_message", dataset=dataset, message_id=normalized), "message_id"
    return canonical_id("email_message", dataset=dataset, snapshot=snapshot, source_record_id=source_record_id, raw_sha256=raw_sha256, key_headers=key_headers), "fingerprint"

def mailbox_identity(address: str | None, policy: MailboxPrivacyPolicy, *, dataset: str, source_key: str="") -> tuple[str | None,str | None]:
    normalized=(address or "").strip().lower()
    if policy==MailboxPrivacyPolicy.REDACT: return None, "REDACTED"
    if not normalized: return None, "MISSING"
    if policy==MailboxPrivacyPolicy.RETAIN: return canonical_id("mailbox", address=normalized), normalized
    if policy==MailboxPrivacyPolicy.HASH: return canonical_id("mailbox", dataset=dataset, digest=hashlib.sha256(normalized.encode()).hexdigest()), "HASHED"
    return source_scoped_id("mailbox", dataset, source_key or normalized), normalized
