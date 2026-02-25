from __future__ import annotations

import argparse
import csv
import json
import random
import string
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ENVB_RAW = ROOT / 'data' / 'raw' / 'envB'
OUT_ROOT = ROOT / 'data' / 'perturb' / 'envB'

FILES = ['auth_envB.csv', 'flow_envB.csv', 'procfile_envB.csv']
LABEL_COL = 'label'
TIMESTAMP_COLS = {'event_time', 'time_seen', 'event_ts'}

PERTURB_LEVELS = {
    'P0': {'critical_rename': 0.0, 'critical_delete': 0.0, 'timestamp_shift': 0.0, 'nested_json': 0.0, 'type_coerce': 0.0},
    'P1': {'critical_rename': 0.10, 'critical_delete': 0.10, 'timestamp_shift': 0.0, 'nested_json': 0.0, 'type_coerce': 0.05},
    'P2': {'critical_rename': 0.30, 'critical_delete': 0.30, 'timestamp_shift': 0.10, 'nested_json': 0.0, 'type_coerce': 0.10},
    'P3': {'critical_rename': 0.60, 'critical_delete': 0.60, 'timestamp_shift': 0.15, 'nested_json': 0.20, 'type_coerce': 0.25},
}

# Baseline-critical columns (used directly by baseline event feature extraction).
BASELINE_CRITICAL_COLS = {
    'auth_envB.csv': ['event_time', 'acct', 'client_ip', 'host', 'outcome'],
    'flow_envB.csv': ['time_seen', 'client', 'tx_bytes', 'rx_bytes'],
    'procfile_envB.csv': ['event_ts', 'account'],
}

# Adapter alias recovery targets for envB canonical fields.
CSTS_ALIAS_OPTIONS = {
    'event_time': ['evt_time', 'timestamp', 'ts', 'time_seen_auth'],
    'acct': ['account', 'user', 'principal', 'uid'],
    'client_ip': ['src_ip', 'client', 'source_ip', 'ip_client'],
    'host': ['dst_host', 'server', 'node', 'target_host'],
    'outcome': ['result', 'auth_result', 'status'],
    'proto': ['auth_proto', 'method', 'auth_method'],
    'time_seen': ['ts', 'event_time', 'flow_ts'],
    'client': ['src_ip', 'client_ip', 'source', 'flow_client'],
    'server': ['dst_ip', 'dst_host', 'target', 'flow_server'],
    'dport': ['dst_port', 'port'],
    'l4': ['proto', 'protocol'],
    'tx_bytes': ['bytes_out', 'sent_bytes'],
    'rx_bytes': ['bytes_in', 'recv_bytes'],
    'event_ts': ['ts', 'time_seen', 'proc_ts'],
    'node': ['host', 'server', 'hostname'],
    'account': ['acct', 'user', 'principal'],
    'proc': ['process', 'process_name'],
    'parent': ['parent_process', 'ppid_name'],
    'file_target': ['file_path', 'path', 'target_file'],
    'action': ['op', 'event_type'],
    'size_delta': ['bytes_written', 'bytes', 'delta_bytes'],
    'shannon': ['entropy'],
}

REQUIRED_FOR_PARSER = {
    'auth_envB.csv': {'event_time', 'acct', 'client_ip', 'host', 'proto', 'outcome'},
    'flow_envB.csv': {'time_seen', 'client', 'server', 'dport', 'l4', 'tx_bytes', 'rx_bytes'},
    'procfile_envB.csv': {'event_ts', 'node', 'account', 'proc', 'parent', 'file_target', 'action'},
}

OPTIONAL_ENVB_COLS = {
    'auth_envB.csv': {'device_zone'},
    'flow_envB.csv': {'conn_state', 'segment'},
    'procfile_envB.csv': {'size_delta', 'shannon', 'file_ext', 'hash_sha256'},
}


def _rand_col_name(rng: random.Random, k: int = 8) -> str:
    return ''.join(rng.choice(string.ascii_lowercase) for _ in range(k))


def _timestamp_shift(v: str, rng: random.Random) -> str:
    if not v:
        return v
    # Parse-compatible ISO tweaks: Z suffix / trimmed timezone colon variants are risky; use Z replacement only.
    if v.endswith('+00:00'):
        return v[:-6] + 'Z'
    return v


def _type_coerce(col: str, v: str, rng: random.Random) -> str:
    if v == '':
        return v
    if col in {'tx_bytes', 'rx_bytes', 'size_delta', 'dport'}:
        # Keep parseable numerics but alter representation.
        s = str(v).strip()
        if s.lstrip('-').isdigit():
            sign = '-' if s.startswith('-') else ''
            digits = s[1:] if sign else s
            return sign + digits.zfill(len(digits) + rng.randint(1, 2))
        return s
    if col in {'shannon'}:
        try:
            return f"{float(str(v).strip()):.3f}"
        except Exception:
            return str(v)
    if col in {'outcome', 'proto', 'l4', 'action'}:
        mode = rng.choice(['lower', 'upper', 'pad'])
        s = str(v)
        if mode == 'lower':
            return s.lower()
        if mode == 'upper':
            return s.upper()
        return f' {s} '
    return str(v)


def _nested_json_wrap(v: str) -> str:
    if v == '':
        return v
    return json.dumps({'value': v})


def _build_rename_map(filename: str, fieldnames: list[str], cfg: dict[str, float], rng: random.Random) -> dict[str, str]:
    rename_map: dict[str, str] = {}
    critical = set(BASELINE_CRITICAL_COLS.get(filename, []))
    for col in fieldnames:
        if col == LABEL_COL:
            continue
        p = cfg['critical_rename'] if col in critical else 0.02
        if rng.random() >= p:
            continue
        aliases = [a for a in CSTS_ALIAS_OPTIONS.get(col, []) if a not in fieldnames and a not in rename_map.values()]
        if aliases:
            rename_map[col] = rng.choice(aliases)
        else:
            new_name = _rand_col_name(rng)
            while new_name in fieldnames or new_name in rename_map.values():
                new_name = _rand_col_name(rng)
            rename_map[col] = new_name
    return rename_map


def _perturb_file(src: Path, dst: Path, *, cfg: dict[str, float], rng: random.Random) -> dict[str, Any]:
    with src.open('r', encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    critical = set(BASELINE_CRITICAL_COLS.get(src.name, []))
    rename_map = _build_rename_map(src.name, fieldnames, cfg, rng)
    out_fieldnames = [rename_map.get(c, c) for c in fieldnames]

    out_rows: list[dict[str, str]] = []
    deletion_counts = {c: 0 for c in fieldnames}
    for row in rows:
        out_row: dict[str, str] = {}
        for col in fieldnames:
            out_col = rename_map.get(col, col)
            v = row.get(col, '')
            if col != LABEL_COL:
                # targeted deletions on critical baseline columns only
                p_del = cfg['critical_delete'] if col in critical else 0.01
                if col in TIMESTAMP_COLS:
                    p_del = 0.0  # keep rows parseable enough to continue
                if rng.random() < p_del:
                    v = ''
                    deletion_counts[col] += 1

                # timestamp format shift (critical schema-breakage target)
                if col in TIMESTAMP_COLS and rng.random() < cfg['timestamp_shift']:
                    v = _timestamp_shift(v, rng)

                # type coercions
                if rng.random() < cfg['type_coerce']:
                    v = _type_coerce(col, v, rng)

                # nested JSON reshapes only for non-label and mostly non-required optional fields (schema breakage without total parser collapse)
                if rng.random() < cfg['nested_json'] and col in OPTIONAL_ENVB_COLS.get(src.name, set()):
                    v = _nested_json_wrap(v)

            out_row[out_col] = v
        out_rows.append(out_row)

    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=out_fieldnames)
        writer.writeheader()
        writer.writerows(out_rows)

    return {
        'source_file': src.name,
        'rows': len(out_rows),
        'config': cfg,
        'baseline_critical_columns': sorted(critical),
        'required_for_parser': sorted(REQUIRED_FOR_PARSER.get(src.name, set())),
        'rename_map': rename_map,
        'deletion_counts': {k: v for k, v in deletion_counts.items() if v > 0},
    }


def generate_variants(seed: int) -> list[Path]:
    written: list[Path] = []
    for level, cfg in PERTURB_LEVELS.items():
        level_dir = OUT_ROOT / level
        meta: dict[str, Any] = {
            'level': level,
            'seed': seed,
            'baseline_critical_columns': BASELINE_CRITICAL_COLS,
            'files': {},
        }
        for idx, filename in enumerate(FILES):
            rng = random.Random((seed * 1000) + (idx * 101) + sum(ord(c) for c in level))
            src = ENVB_RAW / filename
            dst = level_dir / filename
            info = _perturb_file(src, dst, cfg=cfg, rng=rng)
            meta['files'][filename] = info
            written.append(dst)
        (level_dir / 'schema_maps.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
        written.append(level_dir / 'schema_maps.json')
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description='Generate schema-breakage-targeted EnvB variants P0..P3')
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    written = generate_variants(args.seed)
    print(f'generated {len(written)} artifacts under {OUT_ROOT}')
    for p in written:
        print(p)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
