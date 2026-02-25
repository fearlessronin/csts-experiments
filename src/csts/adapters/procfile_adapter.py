from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from csts.ids import canonical_id, normalize_path, normalize_text
from csts.schema import EntityType, RelationshipType

ENVB_ALIASES: dict[str, list[str]] = {
    'event_ts': ['event_ts', 'ts', 'time_seen', 'proc_ts'],
    'node': ['node', 'host', 'server', 'hostname'],
    'account': ['account', 'acct', 'user', 'principal'],
    'proc': ['proc', 'process', 'process_name'],
    'parent': ['parent', 'parent_process', 'ppid_name'],
    'file_target': ['file_target', 'file_path', 'path', 'target_file'],
    'action': ['action', 'op', 'event_type'],
    'size_delta': ['size_delta', 'bytes_written', 'bytes', 'delta_bytes'],
    'shannon': ['shannon', 'entropy'],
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


def _edge(src_id: str, dst_id: str, rel_type: RelationshipType, attrs: dict[str, Any], ts: str, source: str, confidence: float = 1.0) -> dict[str, Any]:
    return {
        'src_id': src_id,
        'dst_id': dst_id,
        'rel_type': rel_type.value,
        'attrs_json': json.dumps(attrs, sort_keys=True),
        'ts': ts,
        'source': source,
        'confidence': confidence,
    }


def _resolve_envb_columns(fieldnames: list[str] | None) -> dict[str, str] | None:
    cols = set(fieldnames or [])
    resolved: dict[str, str] = {}
    for canon, aliases in ENVB_ALIASES.items():
        hit = next((a for a in aliases if a in cols), None)
        if hit is None and canon not in {'size_delta', 'shannon', 'label'}:
            return None
        if hit is not None:
            resolved[canon] = hit
    return resolved




def _unwrap_value(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    s = value.strip()
    if not s or not s.startswith('{'):
        return value
    try:
        parsed = json.loads(s)
    except Exception:
        return value
    if isinstance(parsed, dict) and 'value' in parsed:
        return parsed.get('value')
    return value


def _as_int(value: Any, default: int = 0) -> int:
    v = _unwrap_value(value)
    s = str(v or '').strip()
    if not s:
        return default
    try:
        return int(s)
    except Exception:
        try:
            return int(float(s))
        except Exception:
            return default


def _as_float(value: Any, default: float = 0.0) -> float:
    v = _unwrap_value(value)
    s = str(v or '').strip()
    if not s:
        return default
    try:
        return float(s)
    except Exception:
        return default

def adapt_procfile_csv(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    entities: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    source = path.name
    with path.open('r', encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        cols = set(reader.fieldnames or [])
        is_env_a = {'ts', 'host', 'user', 'process_name', 'file_path', 'op'}.issubset(cols)
        envb_map = _resolve_envb_columns(reader.fieldnames)
        is_env_b = envb_map is not None and not is_env_a
        for row in reader:
            if is_env_a:
                ts = row.get('ts', '')
                host = row.get('host', '')
                user = row.get('user', '')
                proc_name = row.get('process_name', '')
                parent = row.get('parent_process', '')
                file_path = row.get('file_path', '')
                action = row.get('op', '')
                label = int(row.get('label', 0) or 0)
                bytes_metric = int(row.get('bytes_written', 0) or 0)
                entropy = float(row.get('entropy', 0.0) or 0.0)
            elif is_env_b:
                assert envb_map is not None
                ts = str(_unwrap_value(row.get(envb_map['event_ts'], '')) or '')
                host = str(_unwrap_value(row.get(envb_map['node'], '')) or '')
                user = str(_unwrap_value(row.get(envb_map['account'], '')) or '')
                proc_name = str(_unwrap_value(row.get(envb_map['proc'], '')) or '')
                parent = str(_unwrap_value(row.get(envb_map['parent'], '')) or '')
                file_path = str(_unwrap_value(row.get(envb_map['file_target'], '')) or '')
                action = str(_unwrap_value(row.get(envb_map['action'], '')) or '')
                label_key = envb_map.get('label', 'label')
                label = _as_int(row.get(label_key, 0), default=0)
                size_key = envb_map.get('size_delta')
                shannon_key = envb_map.get('shannon')
                bytes_metric = _as_int(row.get(size_key, 0), default=0) if size_key else 0
                entropy = _as_float(row.get(shannon_key, 0.0), default=0.0) if shannon_key else 0.0
            else:
                raise ValueError(f'Unsupported proc/file schema for {path}')

            host_id = canonical_id('host', hostname=host)
            user_id = canonical_id('user', name=user)
            proc_id = canonical_id('process', host=host, user=user, name=proc_name, parent=parent)
            file_id = canonical_id('file', path=normalize_path(file_path))

            entities.append(_entity(host_id, EntityType.HOST, {'hostname': host}, ts, source))
            entities.append(_entity(user_id, EntityType.USER, {'name': user}, ts, source))
            entities.append(_entity(proc_id, EntityType.PROCESS, {'name': proc_name, 'parent': parent}, ts, source))
            entities.append(_entity(file_id, EntityType.FILE, {'path': file_path}, ts, source))

            exec_attrs = {'host': host, 'process': proc_name, 'parent': parent, 'label': label}
            edges.append(_edge(user_id, proc_id, RelationshipType.EXECUTES, exec_attrs, ts, source, confidence=1.0))
            edges.append(_edge(host_id, proc_id, RelationshipType.EXECUTES, exec_attrs, ts, source, confidence=0.95))

            action_norm = normalize_text(action)
            rel = RelationshipType.WRITES if action_norm == 'write' else RelationshipType.MODIFIES
            if action_norm == 'rename':
                rel = RelationshipType.MODIFIES
            edges.append(
                _edge(
                    proc_id,
                    file_id,
                    rel,
                    {
                        'action': action,
                        'bytes_metric': bytes_metric,
                        'entropy': entropy,
                        'label': label,
                    },
                    ts,
                    source,
                )
            )
    return entities, edges
