from enum import StrEnum

class EmailEntityType(StrEnum):
    EMAIL_MESSAGE="EmailMessage"; MAILBOX="Mailbox"; DOMAIN="Domain"; URL="URL"; DKIM_SELECTOR="DKIMSelector"; IP_ADDRESS="IPAddress"; ASN="ASN"

class EmailRelationshipType(StrEnum):
    SENT_BY="SENT_BY"; SENT_TO="SENT_TO"; HAS_MAILBOX="HAS_MAILBOX"; USES_DOMAIN="USES_DOMAIN"
    CONTAINS_URL="CONTAINS_URL"; HAS_ATTACHMENT="HAS_ATTACHMENT"; SIGNED_BY="SIGNED_BY"; REPLY_TO="REPLY_TO"
    RESOLVES_TO="RESOLVES_TO"; ANNOUNCED_BY="ANNOUNCED_BY"; USES_IP="USES_IP"; COMMUNICATES_WITH="COMMUNICATES_WITH"

# Documentation and a future ontology-validator seam. COMMUNICATES_WITH is derived.
RELATION_SIGNATURES = {
    EmailRelationshipType.SENT_BY: (("EmailMessage",), ("Mailbox", "User", "ExternalEntity")),
    EmailRelationshipType.SENT_TO: (("EmailMessage",), ("Mailbox", "User", "ExternalEntity")),
    EmailRelationshipType.CONTAINS_URL: (("EmailMessage",), ("URL",)),
    EmailRelationshipType.HAS_ATTACHMENT: (("EmailMessage",), ("File",)),
    EmailRelationshipType.SIGNED_BY: (("EmailMessage",), ("DKIMSelector",)),
    EmailRelationshipType.USES_IP: (("Host",), ("IPAddress",)),
    EmailRelationshipType.ANNOUNCED_BY: (("IPAddress",), ("ASN",)),
}
