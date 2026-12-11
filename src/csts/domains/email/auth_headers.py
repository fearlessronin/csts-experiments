"""Extract reported authentication evidence without verifying a message."""
import re

from csts.ids import dkim_selector_id, ip_address_id
from ipaddress import ip_address
from .authentication import AuthenticationResult, AuthenticationType

_RESULT = re.compile(r"^\s*(spf|dkim|dmarc|arc)\s*[:=]\s*([a-z]+)\b", re.I)
_PROPERTY = re.compile(r'([a-z][\w.-]*)\s*=\s*(?:"([^"]*)"|([^\s;()]+))', re.I)
_SERVICE = re.compile(r"^([a-z0-9][a-z0-9_.-]*)(?:\s+\d+)?$", re.I)
_COMMENT = re.compile(r"\([^()]*\)")


def reported_results(headers):
    for header_index, header in enumerate(headers):
        name, _, body = header.partition(":")
        clauses = _COMMENT.sub("", body).split(";")
        arc = name.lower() == "arc-authentication-results"
        if arc and re.fullmatch(r"\s*i\s*=\s*\d+\s*", clauses[0], re.I):
            clauses = clauses[1:]
        receiver = None
        if clauses and "authentication-results" in name.lower():
            service = _SERVICE.fullmatch(clauses[0].strip())
            if service:
                receiver = service[1].lower()
        if name.lower() in {"received-spf", "x-spf-result"} and clauses and not _RESULT.match(clauses[0]):
            clauses[0] = "spf=" + clauses[0].lstrip()
        for clause_index, clause in enumerate(clauses):
            match = _RESULT.match(clause)
            if not match:
                continue
            mechanism = AuthenticationType(match[1].upper() + "_RESULT")
            try:
                result = AuthenticationResult(match[2].lower())
            except ValueError:
                continue
            properties = {key.lower(): quoted or bare for key, quoted, bare in
                          _PROPERTY.findall(clause[match.end():])}
            if name.lower() == "received-spf":
                properties.update({key.lower(): quoted or bare for tail in clauses[1:]
                                   for key, quoted, bare in _PROPERTY.findall(tail)})
            keys = {
                AuthenticationType.SPF_RESULT: ("smtp.mailfrom", "smtp.helo", "envelope-from", "helo"),
                AuthenticationType.DKIM_RESULT: ("header.d", "header.i"),
                AuthenticationType.DMARC_RESULT: ("header.from",),
            }.get(mechanism, ())
            identity_type = next((key for key in keys if key in properties), None)
            identity = properties.get(identity_type)
            domain = identity.strip("<>").rsplit("@", 1)[-1].lower() if identity else None
            selector = properties.get("header.s")
            source_ip = properties.get("client-ip") or properties.get("smtp.remote-ip")
            try:
                ip_id = ip_address_id(str(ip_address(source_ip))) if source_ip else None
            except ValueError:
                ip_id = None
            try:
                selector_id = dkim_selector_id(selector, domain) if selector and domain else None
            except (ValueError, UnicodeError):
                selector_id = None
            yield header_index, clause_index, mechanism, result, {
                "receiver": receiver,
                "authentication_context": f"{'arc' if arc else 'header'}:{header_index}",
                "evaluated_identity_type": identity_type,
                "evaluated_identity": identity,
                "evaluated_domain": domain,
                "source_ip_id": ip_id,
                "selector_id": selector_id,
            }
