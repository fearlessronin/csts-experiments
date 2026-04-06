from __future__ import annotations

"""Chronology-aware split helpers with class-viability constraints for UNSW experiments."""

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(slots=True)
class SplitManifest:
    scale_seconds: int
    split_strategy: str
    train_start_order: int
    train_end_order: int
    test_start_order: int
    test_end_order: int
    train_benign_count: int
    train_malicious_count: int
    test_benign_count: int
    test_malicious_count: int
    viable: bool


def load_split_config(path: str | Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding='utf-8'))


def choose_viable_split(records: list[dict], config: dict, scale_seconds: int, label_key: str = 'binary_label', order_key: str = 'window_start_order') -> tuple[list[dict], list[dict], SplitManifest]:
    desired = int(len(records) * float(config.get('train_fraction', 0.6)))
    min_train_b = int(config.get('min_benign_train', 1))
    min_train_m = int(config.get('min_malicious_train', 1))
    min_test_b = int(config.get('min_benign_test', 1))
    min_test_m = int(config.get('min_malicious_test', 1))

    records = sorted(records, key=lambda row: int(row[order_key]))

    def counts(rows: list[dict]) -> tuple[int, int]:
        benign = sum(1 for row in rows if int(row[label_key]) == 0)
        malicious = sum(1 for row in rows if int(row[label_key]) == 1)
        return benign, malicious

    candidate_indices = sorted(set([desired] + list(range(max(1, desired - 5000), min(len(records) - 1, desired + 5000) + 1, 250))))
    best = None
    best_distance = None
    for idx in candidate_indices:
        train = records[:idx]
        test = records[idx:]
        train_b, train_m = counts(train)
        test_b, test_m = counts(test)
        viable = train_b >= min_train_b and train_m >= min_train_m and test_b >= min_test_b and test_m >= min_test_m
        if viable:
            distance = abs(idx - desired)
            if best is None or distance < best_distance:
                best = (train, test, train_b, train_m, test_b, test_m, idx)
                best_distance = distance
    if best is None:
        idx = desired
        train = records[:idx]
        test = records[idx:]
        train_b, train_m = counts(train)
        test_b, test_m = counts(test)
        viable = False
    else:
        train, test, train_b, train_m, test_b, test_m, idx = best
        viable = True

    manifest = SplitManifest(
        scale_seconds=scale_seconds,
        split_strategy='blocked_chronological_viable_cut_search',
        train_start_order=int(train[0][order_key]),
        train_end_order=int(train[-1][order_key]),
        test_start_order=int(test[0][order_key]),
        test_end_order=int(test[-1][order_key]),
        train_benign_count=train_b,
        train_malicious_count=train_m,
        test_benign_count=test_b,
        test_malicious_count=test_m,
        viable=viable,
    )
    return train, test, manifest
