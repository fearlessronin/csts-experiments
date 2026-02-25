from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
from typing import Any
from datetime import datetime, UTC
import random

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src'
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from baselines.event_features import build_event_centric_dataset, split_in_domain_time_order as split_event_in_domain  # noqa: E402
from csts.features_lm import build_csts_lm_dataset, split_in_domain_time_order as split_csts_in_domain  # noqa: E402

RESULTS_DIR = ROOT / 'results' / 'metrics'


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def _standardize_fit(x: list[list[float]]) -> tuple[list[float], list[float]]:
    if not x:
        return [], []
    n = len(x)
    m = len(x[0])
    means: list[float] = []
    stds: list[float] = []
    for j in range(m):
        vals = [row[j] for row in x]
        mean = sum(vals) / n
        var = sum((v - mean) ** 2 for v in vals) / n
        std = math.sqrt(var)
        means.append(mean)
        stds.append(std if std > 1e-12 else 1.0)
    return means, stds


def _standardize_apply(x: list[list[float]], means: list[float], stds: list[float]) -> list[list[float]]:
    return [[(v - means[j]) / stds[j] for j, v in enumerate(row)] for row in x]


def _fit_logreg_gd(x: list[list[float]], y: list[int], lr: float = 0.08, epochs: int = 800, l2: float = 1e-3) -> tuple[list[float], float]:
    if not x:
        return [], 0.0
    n = len(x)
    m = len(x[0])
    w = [0.0] * m
    b = 0.0
    n_pos = max(1, sum(1 for v in y if v == 1))
    n_neg = max(1, n - n_pos)
    pos_weight = n_neg / n_pos
    for _ in range(epochs):
        grad_w = [0.0] * m
        grad_b = 0.0
        for i in range(n):
            z = b + sum(w[j] * x[i][j] for j in range(m))
            p = _sigmoid(z)
            err = (p - float(y[i])) * (pos_weight if y[i] == 1 else 1.0)
            for j in range(m):
                grad_w[j] += err * x[i][j]
            grad_b += err
        inv_n = 1.0 / n
        for j in range(m):
            w[j] -= lr * (grad_w[j] * inv_n + l2 * w[j])
        b -= lr * (grad_b * inv_n)
    return w, b


def _predict_logits(x: list[list[float]], w: list[float], b: float) -> list[float]:
    return [b + sum(w[j] * row[j] for j in range(len(w))) for row in x]


def _predict_proba_from_logits(logits: list[float]) -> list[float]:
    return [_sigmoid(z) for z in logits]


def _auroc(y_true: list[int], y_prob: list[float]) -> float:
    n_pos = sum(1 for y in y_true if y == 1)
    n_neg = sum(1 for y in y_true if y == 0)
    if n_pos == 0 or n_neg == 0:
        return 0.5
    ranked = sorted(zip(y_prob, y_true, strict=False), key=lambda t: t[0])
    rank_sum_pos = 0.0
    i = 0
    rank = 1
    n = len(ranked)
    while i < n:
        j = i + 1
        while j < n and ranked[j][0] == ranked[i][0]:
            j += 1
        avg_rank = (rank + (rank + (j - i) - 1)) / 2.0
        pos_in_tie = sum(1 for k in range(i, j) if ranked[k][1] == 1)
        rank_sum_pos += avg_rank * pos_in_tie
        rank += (j - i)
        i = j
    u = rank_sum_pos - (n_pos * (n_pos + 1) / 2.0)
    return u / (n_pos * n_neg)


def _f1_precision_recall_at_threshold(y_true: list[int], y_prob: list[float], threshold: float) -> dict[str, float]:
    y_pred = [1 if p >= threshold else 0 for p in y_prob]
    tp = sum(1 for yt, yp in zip(y_true, y_pred, strict=False) if yt == 1 and yp == 1)
    fp = sum(1 for yt, yp in zip(y_true, y_pred, strict=False) if yt == 0 and yp == 1)
    tn = sum(1 for yt, yp in zip(y_true, y_pred, strict=False) if yt == 0 and yp == 0)
    fn = sum(1 for yt, yp in zip(y_true, y_pred, strict=False) if yt == 1 and yp == 0)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) else 0.0
    return {
        'f1': f1,
        'precision': precision,
        'recall': recall,
        'tp': float(tp),
        'fp': float(fp),
        'tn': float(tn),
        'fn': float(fn),
    }


def _metrics_with_threshold_sweep(y_true: list[int], y_prob: list[float]) -> dict[str, float]:
    at_05 = _f1_precision_recall_at_threshold(y_true, y_prob, 0.5)
    thresholds = [round(t, 2) for t in [i / 100 for i in range(5, 100, 5)]]
    best_f1 = -1.0
    best_thr = 0.5
    for thr in thresholds:
        cur = _f1_precision_recall_at_threshold(y_true, y_prob, thr)
        if cur['f1'] > best_f1:
            best_f1 = cur['f1']
            best_thr = thr
    return {
        'auroc': _auroc(y_true, y_prob),
        'f1_at_0p5': at_05['f1'],
        'precision_at_0p5': at_05['precision'],
        'recall_at_0p5': at_05['recall'],
        'tp_at_0p5': at_05['tp'],
        'fp_at_0p5': at_05['fp'],
        'tn_at_0p5': at_05['tn'],
        'fn_at_0p5': at_05['fn'],
        'best_f1': best_f1,
        'best_f1_threshold': best_thr,
        # Backward-compatible aliases
        'f1': at_05['f1'],
        'precision': at_05['precision'],
        'recall': at_05['recall'],
    }


def _class_counts(y: list[int]) -> dict[str, int]:
    return {'positives': sum(1 for v in y if int(v) == 1), 'negatives': sum(1 for v in y if int(v) == 0)}


def _prob_stats(probs: list[float]) -> dict[str, float]:
    if not probs:
        return {'min': 0.0, 'max': 0.0, 'mean': 0.0}
    return {'min': min(probs), 'max': max(probs), 'mean': sum(probs) / len(probs)}


def _first_predictions(y_true: list[int], logits: list[float], probs: list[float], n: int = 10) -> list[dict[str, float | int]]:
    out: list[dict[str, float | int]] = []
    for i, (yt, z, p) in enumerate(zip(y_true, logits, probs, strict=False)):
        if i >= n:
            break
        out.append({'idx': i, 'y_true': int(yt), 'logit': float(z), 'prob': float(p), 'y_pred@0.5': int(p >= 0.5)})
    return out


def _git_commit() -> str | None:
    try:
        res = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, capture_output=True, text=True, check=True)
        return res.stdout.strip() or None
    except Exception:
        return None


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding='utf-8')


def _write_manifest(*, seed: int, window_minutes: int, train_env: str, test_env: str, method: str) -> None:
    manifest = {
        'git_commit': _git_commit(),
        'seed': seed,
        'window_minutes': window_minutes,
        'train_env': train_env,
        'test_env': test_env,
        'method': method,
        'timestamp': datetime.now(UTC).isoformat(),
    }
    _write_json(RESULTS_DIR / 'run_manifest.json', manifest)


def _make_rows_like(base: Any, rows: list[dict[str, Any]], destination_key: str) -> Any:
    feature_names = list(base.feature_names)
    dest_sets = [set(r.get(destination_key, set())) for r in rows]
    hist = set()
    for ds in dest_sets:
        hist.update(ds)
    cls = type(base)
    return cls(
        rows=rows,
        feature_names=feature_names,
        x=[[float(r.get(name, 0.0)) for name in feature_names] for r in rows],
        y=[int(r['label']) for r in rows],
        destination_sets=dest_sets,
        global_destination_history=hist,
    )


def _build_baseline_train_test(train_env: str, test_env: str, window_minutes: int) -> tuple[Any, Any]:
    if train_env == test_env:
        full = build_event_centric_dataset(train_env, window_minutes=window_minutes, progressive_training_history=False)
        return split_event_in_domain(full, train_fraction=0.7)
    train_ds = build_event_centric_dataset(train_env, window_minutes=window_minutes, progressive_training_history=False)
    test_ds = build_event_centric_dataset(test_env, window_minutes=window_minutes, destination_history=set(), progressive_training_history=False)
    return train_ds, test_ds


def _build_csts_train_test(train_env: str, test_env: str, window_minutes: int) -> tuple[Any, Any]:
    if train_env == test_env:
        full = build_csts_lm_dataset(train_env, window_minutes=window_minutes, progressive_training_history=True, train_only_history=True)
        train_ds, test_raw = split_csts_in_domain(full, train_fraction=0.7)
        train_hist = set().union(*(set(r.get('auth_dst_hosts', set())) for r in train_ds.rows)) if train_ds.rows else set()
        host_freq: dict[str, int] = {}
        for r in train_ds.rows:
            for d in set(r.get('auth_dst_hosts', set())):
                host_freq[d] = host_freq.get(d, 0) + 1
        print(f'CSTS history built before test evaluation (in-domain): unique_hosts={len(train_hist)}, host_freq_keys={len(host_freq)}')
        test_rows = []
        for r in test_raw.rows:
            rr = dict(r)
            dsts = set(rr.get('auth_dst_hosts', set()))
            if not dsts:
                rr['new_dst_hosts_ratio'] = 0.0
                rr['dst_host_rarity_score'] = 0.0
            else:
                rr['new_dst_hosts_ratio'] = sum(1 for d in dsts if d not in train_hist) / float(len(dsts))
                rr['dst_host_rarity_score'] = sum(1.0 / max(1, host_freq.get(d, 0) or 1) for d in dsts) / float(len(dsts))
            test_rows.append(rr)
        return train_ds, _make_rows_like(test_raw, test_rows, 'auth_dst_hosts')

    train_ds = build_csts_lm_dataset(train_env, window_minutes=window_minutes, progressive_training_history=True, train_only_history=True)
    train_hist = set(train_ds.global_destination_history)
    host_freq: dict[str, int] = {}
    for r in train_ds.rows:
        for d in set(r.get('auth_dst_hosts', set())):
            host_freq[d] = host_freq.get(d, 0) + 1
    print(f'CSTS history built before test evaluation (cross-domain): unique_hosts={len(train_hist)}, host_freq_keys={len(host_freq)}')
    test_ds = build_csts_lm_dataset(
        test_env,
        window_minutes=window_minutes,
        destination_history=train_hist,
        destination_host_freq=host_freq,
        progressive_training_history=False,
        train_only_history=True,
    )
    return train_ds, test_ds


def _train_and_eval(train_ds: Any, test_ds: Any, *, method: str) -> dict[str, Any]:
    if any(int(v) not in (0, 1) for v in train_ds.y + test_ds.y):
        raise ValueError('Labels must be binary 0/1 integers')
    if any(name == 'label' for name in train_ds.feature_names):
        raise ValueError('Label leakage: feature matrix includes label column')

    means, stds = _standardize_fit(train_ds.x)
    x_train = _standardize_apply(train_ds.x, means, stds)
    x_test = _standardize_apply(test_ds.x, means, stds)
    w, b = _fit_logreg_gd(x_train, train_ds.y)
    logits = _predict_logits(x_test, w, b)
    probs = _predict_proba_from_logits(logits)
    metrics = _metrics_with_threshold_sweep(test_ds.y, probs)
    metrics.update(
        {
            'n_train': len(train_ds.y),
            'n_test': len(test_ds.y),
            'positive_rate_train': (sum(train_ds.y) / len(train_ds.y)) if train_ds.y else 0.0,
            'positive_rate_test': (sum(test_ds.y) / len(test_ds.y)) if test_ds.y else 0.0,
            'model': 'logistic_regression_gd_fallback_weighted',
            'feature_names': list(train_ds.feature_names),
        }
    )
    checks = {
        'sigmoid_applied_before_threshold': True,
        'threshold_probability': 0.5,
        'labels_binary_int_0_1': True,
        'label_not_in_feature_matrix': True,
    }
    if method == 'baseline':
        checks.update({'history_features_disabled_temporarily': True, 'using_simple_count_features_only': True})
    else:
        checks.update({'training_only_history_features': True, 'uses_csts_substrate_only': True})
    pos_scores = [float(p) for yt, p in zip(test_ds.y, probs, strict=False) if int(yt) == 1]
    neg_scores = [float(p) for yt, p in zip(test_ds.y, probs, strict=False) if int(yt) == 0]
    auroc_scores = _auroc(test_ds.y, probs)
    auroc_flipped = _auroc(test_ds.y, [1.0 - float(p) for p in probs])
    score_diag = {
        'mean_score_positive': (sum(pos_scores) / len(pos_scores)) if pos_scores else 0.0,
        'mean_score_negative': (sum(neg_scores) / len(neg_scores)) if neg_scores else 0.0,
        'auroc_scores': auroc_scores,
        'auroc_flipped_scores': auroc_flipped,
        'score_inversion_likely': bool(auroc_scores < 0.5 and auroc_flipped > 0.5),
    }
    diagnostics = {
        'train_class_distribution': _class_counts(train_ds.y),
        'test_class_distribution': _class_counts(test_ds.y),
        'predicted_probability_stats': _prob_stats(probs),
        'first_10_predictions': _first_predictions(test_ds.y, logits, probs, 10),
        'score_diagnostics': score_diag,
        'checks': checks,
    }
    return {'metrics': metrics, 'diagnostics': diagnostics}


def _print_result(title: str, result: dict[str, Any]) -> None:
    print(title)
    print(json.dumps(result['metrics'], indent=2))
    d = result['diagnostics']
    print('Class distribution (train/test):')
    print(json.dumps({'train': d['train_class_distribution'], 'test': d['test_class_distribution']}, indent=2))
    print('Predicted probability stats (test):')
    print(json.dumps(d['predicted_probability_stats'], indent=2))
    print('First 10 predictions (test):')
    print(json.dumps(d['first_10_predictions'], indent=2))
    if 'score_diagnostics' in d:
        print('Score diagnostics:')
        print(json.dumps(d['score_diagnostics'], indent=2))
    print('Checks:')
    print(json.dumps(d['checks'], indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description='Train/evaluate LM baseline or CSTS transfer.')
    parser.add_argument('--baseline', action='store_true', help='Use event-centric baseline features')
    parser.add_argument('--csts', action='store_true', help='Use CSTS graph-based features')
    parser.add_argument('--train', choices=['envA', 'envB'], required=True)
    parser.add_argument('--test', choices=['envA', 'envB'], required=True)
    parser.add_argument('--window-minutes', type=int, default=30)
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()

    random.seed(args.seed)

    methods = [m for m, enabled in [('baseline', args.baseline), ('csts', args.csts)] if enabled]
    if len(methods) != 1:
        parser.error('Pass exactly one of --baseline or --csts')
    method = methods[0]
    builder = _build_baseline_train_test if method == 'baseline' else _build_csts_train_test

    in_train, in_test = builder(args.train, args.train, args.window_minutes)
    in_result = _train_and_eval(in_train, in_test, method=method)
    pair_train, pair_test = builder(args.train, args.test, args.window_minutes)
    pair_result = _train_and_eval(pair_train, pair_test, method=method)

    in_payload = {'method': method, 'task': 'lm', 'train_env': args.train, 'test_env': args.train, 'window_minutes': args.window_minutes, 'seed': args.seed, 'result': in_result}
    pair_payload = {'method': method, 'task': 'lm', 'train_env': args.train, 'test_env': args.test, 'window_minutes': args.window_minutes, 'seed': args.seed, 'result': pair_result}

    prefix = f'lm_{method}_{args.train}'
    _write_json(RESULTS_DIR / f'{prefix}_to_{args.train}.json', in_payload)
    _write_json(RESULTS_DIR / f'{prefix}_to_{args.test}.json', pair_payload)
    if args.train == 'envA':
        _write_json(RESULTS_DIR / f'lm_{method}_envA_to_envA.json', in_payload)
    if args.train == 'envA' and args.test == 'envB':
        _write_json(RESULTS_DIR / f'lm_{method}_envA_to_envB.json', pair_payload)

    _write_manifest(seed=args.seed, window_minutes=args.window_minutes, train_env=args.train, test_env=args.test, method=method)

    transfer_delta = {
        'delta_f1_at_0p5': pair_result['metrics']['f1_at_0p5'] - in_result['metrics']['f1_at_0p5'],
        'delta_auroc': pair_result['metrics']['auroc'] - in_result['metrics']['auroc'],
        'delta_best_f1': pair_result['metrics']['best_f1'] - in_result['metrics']['best_f1'],
    }
    _print_result('In-domain metrics', in_result)
    _print_result('Out-of-domain metrics' if args.train != args.test else 'Evaluation metrics', pair_result)
    print('Transfer degradation (test - in-domain)')
    print(json.dumps(transfer_delta, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
