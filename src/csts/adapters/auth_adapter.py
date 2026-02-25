from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from csts.ids import canonical_id, normalize_ip, normalize_text
from csts.schema import EntityType, RelationshipType

ENVB_ALIASES: dict[str, list[str]] = {
    'event_time': ['event_time', 'evt_time', 'timestamp', 'ts', 'time_seen_auth'],
    'acct': ['acct', 'account', 'user', 'principal', 'uid'],
    'client_ip': ['client_ip', 'src_ip', 'client', 'source_ip', 'ip_client'],
    'host': ['host', 'dst_host', 'server', 'node', 'target_host'],
    'proto': ['proto', 'auth_proto', 'method', 'auth_method'],
    'outcome': ['outcome', 'result', 'auth_result', 'status'],
    'label': ['label'],
}


def _entity(entity_id: str, entity_type: EntityType, attrs: dict[str, Any], ts: str, source: str) -> dict[str, Any]:
    return {
        'entity_id': entity_id,
        'entity_type': entity_type.value,
        'attrs_json': json.dumps(attrs, sort_keys=True),
        't_start': ts,
        't_end': ts,
        'source': source,
    }


def _edge(src_id: str, dst_id: str, rel_type: RelationshipType, attrs: dict[str, Any], ts: str, source: str) -> dict[str, Any]:
    return {
        'src_id': src_id,
        'dst_id': dst_id,
        'rel_type': rel_type.value,
        'attrs_json': json.dumps(attrs, sort_keys=True),
        'ts': ts,
        'source': source,
        'confidence': 1.0,
    }


def _host_from_name_or_ip(value: str) -> tuple[str, dict[str, Any]] | None:
    v = str(value or '').strip()
    if not v:
        return None
    if any(ch.isalpha() for ch in v):
        return canonical_id('host', hostname=normalize_text(v)), {'hostname': v}
    return canonical_id('host', ip=normalize_ip(v)), {'ip': v}


def _resolve_envb_columns(fieldnames: list[str] | None) -> dict[str, str] | None:
    cols = set(fieldnames or [])
    resolved: dict[str, str] = {}
    for canon, aliases in ENVB_ALIASES.items():
        hit = next((a for a in aliases if a in cols), None)
        if hit is None and canon != 'label':
            return None
        if hit is not None:
            resolved[canon] = hit
    return resolved


def adapt_auth_csv(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    entities: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    source = path.name
    with path.open('r', encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        cols = set(reader.fieldnames or [])
        is_env_a = {'ts', 'user', 'src_ip', 'dst_host', 'auth_method', 'result'}.issubset(cols)
        envb_map = _resolve_envb_columns(reader.fieldnames)
        is_env_b = envb_map is not None and not is_env_a
        for row in reader:
            if is_env_a:
                ts = row.get('ts', '')
                user_name = row.get('user', '')
                src_ip = row.get('src_ip', '')
                dst_host = row.get('dst_host', '')
                method = row.get('auth_method', '')
                result = row.get('result', '')
                label = int(row.get('label', 0) or 0)
            elif is_env_b:
                assert envb_map is not None
                ts = row.get(envb_map['event_time'], '')
                user_name = row.get(envb_map['acct'], '')
                src_ip = row.get(envb_map['client_ip'], '')
                dst_host = row.get(envb_map['host'], '')
                method = row.get(envb_map['proto'], '')
                result = row.get(envb_map['outcome'], '')
                label_key = envb_map.get('label', 'label')
                label = int(row.get(label_key, 0) or 0)
            else:
                raise ValueError(f'Unsupported auth schema for {path}')

            user_id = canonical_id('user', name=user_name)
            entities.append(_entity(user_id, EntityType.USER, {'name': user_name}, ts, source))

            src_host = _host_from_name_or_ip(src_ip)
            if src_host:
                hid, attrs = src_host
                entities.append(_entity(hid, EntityType.HOST, attrs, ts, source))

            dst_host_info = _host_from_name_or_ip(dst_host)
            if dst_host_info:
                dst_id, dst_attrs = dst_host_info
                entities.append(_entity(dst_id, EntityType.HOST, dst_attrs, ts, source))
                edges.append(
                    _edge(
                        user_id,
                        dst_id,
                        RelationshipType.AUTHENTICATES_TO,
                        {'method': method, 'result': result, 'src_ip': src_ip, 'label': label},
                        ts,
                        source,
                    )
                )
    return entities, edges
