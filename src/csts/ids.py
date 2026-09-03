from __future__ import annotations

import hashlib
import json
import re
import ipaddress
from urllib.parse import urlsplit, urlunsplit
from typing import Any

_ws = re.compile(r"\s+")


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip().lower()
    return _ws.sub(" ", text)


def normalize_ip(value: Any) -> str:
    text = normalize_text(value)
    if not text:
        return ""
    return ipaddress.ip_address(text).compressed


def normalize_domain(value: Any) -> str:
    return str(value or "").strip().rstrip(".").lower().encode("idna").decode("ascii")


def normalize_asn(value: Any) -> str:
    text = normalize_text(value).removeprefix("as").strip()
    if not text.isdigit():
        raise ValueError(f"Invalid ASN: {value!r}")
    return f"AS{int(text)}"


def normalize_url(value: Any) -> str:
    parsed = urlsplit(str(value or "").strip())
    scheme, host = parsed.scheme.lower(), (parsed.hostname or "").lower()
    port = parsed.port
    netloc = host if port is None or (scheme, port) in {("http", 80), ("https", 443)} else f"{host}:{port}"
    return urlunsplit((scheme, netloc, parsed.path or "/", parsed.query, ""))


def normalize_hostname(value: Any) -> str:
    return normalize_text(value)


def normalize_host_or_ip(value: Any) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if "." in raw and any(ch.isdigit() for ch in raw):
        return normalize_ip(raw)
    return normalize_hostname(raw)


def normalize_path(value: Any) -> str:
    text = str(value or "").strip()
    text = text.replace("\\", "/")
    return normalize_text(text)


def _normalize_part(key: str, value: Any) -> str:
    k = normalize_text(key)
    if k in {"ip", "src_ip", "dst_ip", "client_ip", "server_ip"}:
        return normalize_ip(value)
    if k in {"host", "hostname", "dst_host", "node"}:
        return normalize_host_or_ip(value)
    if "path" in k or k in {"file", "file_target"}:
        return normalize_path(value)
    return normalize_text(value)


def _hash_payload(kind: str, payload: dict[str, Any]) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(f"{kind}:{body}".encode("utf-8")).hexdigest()
    return digest[:20]


def canonical_id(kind: str, **parts: Any) -> str:
    norm_parts: dict[str, str] = {}
    for key, value in parts.items():
        normalized = _normalize_part(key, value)
        if normalized:
            norm_parts[key] = normalized
    return f"{kind}:{_hash_payload(kind, norm_parts)}"


def domain_id(domain: Any) -> str:
    return canonical_id("domain", domain=normalize_domain(domain))


def ip_address_id(ip: Any) -> str:
    return canonical_id("ip_address", ip=normalize_ip(ip))


def asn_id(asn: Any) -> str:
    return canonical_id("asn", asn=normalize_asn(asn))


def url_id(url: Any) -> str:
    return canonical_id("url", url=normalize_url(url))


def dkim_selector_id(selector: Any, signing_domain: Any) -> str:
    return canonical_id("dkim_selector", selector=selector, domain=normalize_domain(signing_domain))


def source_scoped_id(kind: str, source_namespace: Any, source_key: Any) -> str:
    return canonical_id(kind, source_namespace=source_namespace, source_key=source_key)
