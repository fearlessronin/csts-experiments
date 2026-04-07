from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

import pyarrow as pa
import pyarrow.parquet as pq
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]


def repo_path(*parts: str) -> Path:
    return REPO_ROOT.joinpath(*parts)


def load_yaml(path: str | Path) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding='utf-8'))


def write_json(path: str | Path, payload: dict[str, Any]) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, sort_keys=False, default=str), encoding='utf-8')
    return output


def ensure_dirs(paths: Iterable[Path]) -> None:
    for path in paths:
        path.mkdir(parents=True, exist_ok=True)


def sha256_file(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b''):
            digest.update(chunk)
    return digest.hexdigest()


def snake_case(name: str) -> str:
    text = name.strip().replace('/', '_').replace('-', '_').replace('.', '_')
    text = re.sub(r'\s+', '_', text)
    text = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', text)
    text = re.sub(r'_+', '_', text)
    return text.strip('_').lower()


def safe_float(value: Any) -> float | None:
    text = str(value).strip()
    if text in {'', '-', 'None', 'nan', 'NaN'}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def safe_int(value: Any) -> int | None:
    text = str(value).strip()
    if text in {'', '-', 'None', 'nan', 'NaN'}:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def binary_label_value(value: Any) -> int | None:
    text = str(value).strip().lower()
    if text in {'', 'none'}:
        return None
    if text in {'1', 'true', 'malicious', 'attack'}:
        return 1
    if text in {'0', 'false', 'benign', 'normal'}:
        return 0
    return safe_int(text)


def iso_from_event_order(event_order: int, interval_seconds: int) -> str:
    base = datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (base + timedelta(seconds=event_order * interval_seconds)).isoformat()


def json_dumps(data: dict[str, Any]) -> str:
    return json.dumps(data, sort_keys=True, default=str)


def write_batch(
    writer: pq.ParquetWriter | None,
    rows: list[dict[str, Any]],
    path: Path,
    schema: pa.Schema | None = None,
) -> pq.ParquetWriter | None:
    if not rows:
        return writer
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pylist(rows, schema=schema) if schema is not None else pa.Table.from_pylist(rows)
    if writer is None:
        writer = pq.ParquetWriter(path, table.schema)
    writer.write_table(table)
    return writer


def close_writer(writer: pq.ParquetWriter | None) -> None:
    if writer is not None:
        writer.close()


def shannon_entropy(values: list[str]) -> float:
    if not values:
        return 0.0
    counts = Counter(values)
    total = float(sum(counts.values()))
    return -sum((count / total) * math.log2(count / total) for count in counts.values() if count)


def js_divergence(p: Counter[str], q: Counter[str]) -> float:
    keys = set(p) | set(q)
    if not keys:
        return 0.0
    p_total = float(sum(p.values()) or 1.0)
    q_total = float(sum(q.values()) or 1.0)
    m = {key: (p.get(key, 0) / p_total + q.get(key, 0) / q_total) / 2.0 for key in keys}
    def kld(counter: Counter[str], total: float) -> float:
        value = 0.0
        for key in keys:
            prob = counter.get(key, 0) / total
            if prob > 0 and m[key] > 0:
                value += prob * math.log2(prob / m[key])
        return value
    return (kld(p, p_total) + kld(q, q_total)) / 2.0


@dataclass(slots=True)
class DatasetPaths:
    raw_source_root: Path
    repo_raw_root: Path
    extraction_root: Path | None
    normalized_root: Path
    csts_root: Path
    derived_root: Path
    artifacts_root: Path


def dataset_paths(config: dict[str, Any]) -> DatasetPaths:
    return DatasetPaths(
        raw_source_root=Path(config['raw_source_root']),
        repo_raw_root=repo_path(config['repo_raw_root']),
        extraction_root=repo_path(config['extraction_root']) if config.get('extraction_root') else None,
        normalized_root=repo_path(config['normalized_root']),
        csts_root=repo_path(config['csts_root']),
        derived_root=repo_path(config['derived_root']),
        artifacts_root=repo_path(config['artifacts_root']),
    )
