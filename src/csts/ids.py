from __future__ import annotations

import hashlib
import json
import re
from typing import Any

_ws = re.compile(r"\s+")


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip().lower()
    return _ws.sub(" ", text)


def normalize_ip(value: Any) -> str:
    return normalize_text(value)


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
