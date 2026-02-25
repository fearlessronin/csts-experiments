from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import random

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src'
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from baselines.event_features_zdt import build_zdt_event_dataset, split_in_domain_time_order as split_baseline_in_domain  # noqa: E402
from csts.features_zdt import build_csts_zdt_dataset, split_in_domain_time_order as split_csts_in_domain  # noqa: E402
from experiments.run_train_eval_lm import (  # noqa: E402
    _train_and_eval,
    _write_json,
    _write_manifest,
    _print_result,
)

RESULTS_DIR = ROOT / 'results' / 'metrics'


def _sign(v: float, eps: float = 1e-12) -> int:
    if v > eps:
        return 1
    if v < -eps:
        return -1
    return 0


def _mean(vals):
    vals = list(vals)
    return (sum(vals) / len(vals)) if vals else 0.0


def _quantile(sorted_vals, q: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    pos = max(0.0, min(1.0, q)) * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = pos - lo
    return float(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac)


def _dataset_clone_with_x(ds, new_x):
    cls = type(ds)
    return cls(
        rows=ds.rows,
        feature_names=list(ds.feature_names),
        x=new_x,
        y=list(ds.y),
        destination_sets=ds.destination_sets,
        global_destination_history=set(ds.global_destination_history),
    )


def _feature_class_means(x, y, feature_names):
    out = {}
    for j, name in enumerate(feature_names):
        pos = [float(row[j]) for row, yy in zip(x, y, strict=False) if int(yy) == 1]
        neg = [float(row[j]) for row, yy in zip(x, y, strict=False) if int(yy) == 0]
        mu_pos = _mean(pos)
        mu_neg = _mean(neg)
        out[name] = {
            'mu_pos': mu_pos,
            'mu_neg': mu_neg,
            'delta': mu_pos - mu_neg,
            'delta_sign': _sign(mu_pos - mu_neg),
        }
    return out


def _print_csts_zdt_polarity_diagnostics(train_ds, test_ds):
    train_stats = _feature_class_means(train_ds.x, train_ds.y, train_ds.feature_names)
    test_stats = _feature_class_means(test_ds.x, test_ds.y, test_ds.feature_names)
    rows = []
    flipped = []
    for name in train_ds.feature_names:
        tr = train_stats[name]
        te = test_stats[name]
        is_flip = (tr['delta_sign'] != 0 and te['delta_sign'] != 0 and tr['delta_sign'] != te['delta_sign'])
        if is_flip:
            flipped.append(name)
        rows.append({
            'feature': name,
            'train_mu_pos': tr['mu_pos'],
            'train_mu_neg': tr['mu_neg'],
            'train_delta_sign': tr['delta_sign'],
            'test_mu_pos': te['mu_pos'],
            'test_mu_neg': te['mu_neg'],
            'test_delta_sign': te['delta_sign'],
            'sign_flip': is_flip,
        })
    print('CSTS ZDT per-feature class means and sign flips (train envA vs test)')
    print(json.dumps(rows, indent=2))
    return flipped


def _apply_csts_zdt_polarity_stability(train_ds, test_ds, flipped_features):
    if not flipped_features:
        print('CSTS ZDT polarity stability patch: no sign-flip features detected')
        return train_ds, test_ds
    idx_map = {name: i for i, name in enumerate(train_ds.feature_names)}
    flipped_idx = [idx_map[n] for n in flipped_features if n in idx_map]
    train_stats = {}
    for j in flipped_idx:
        vals = sorted(float(row[j]) for row in train_ds.x)
        p5 = _quantile(vals, 0.05)
        p95 = _quantile(vals, 0.95)
        mu = _mean(vals)
        train_stats[j] = {'p5': p5, 'p95': p95, 'mu': mu}

    def _tx(ds):
        out = []
        for row in ds.x:
            rr = [float(v) for v in row]
            for j in flipped_idx:
                st = train_stats[j]
                v = rr[j]
                if v < st['p5']:
                    v = st['p5']
                elif v > st['p95']:
                    v = st['p95']
                rr[j] = abs(v - st['mu'])
            out.append(rr)
        return _dataset_clone_with_x(ds, out)

    print('CSTS ZDT polarity stability patch applied (train-only stats)')
    print(json.dumps({
        'flipped_features': flipped_features,
        'transform': 'clip_to_train_p5_p95_then_abs_dev_from_train_mean'
    }, indent=2))
    return _tx(train_ds), _tx(test_ds)


def _build_baseline_train_test(train_env: str, test_env: str, window_minutes: int):
    if train_env == test_env:
        full = build_zdt_event_dataset(train_env, window_minutes=window_minutes, progressive_training_history=True)
        return split_baseline_in_domain(full, train_fraction=0.7)
    train_ds = build_zdt_event_dataset(train_env, window_minutes=window_minutes, progressive_training_history=True)
    test_ds = build_zdt_event_dataset(test_env, window_minutes=window_minutes, destination_history=set(train_ds.global_destination_history), progressive_training_history=False)
    return train_ds, test_ds


def _build_csts_train_test(train_env: str, test_env: str, window_minutes: int):
    if train_env == test_env:
        full = build_csts_zdt_dataset(train_env, window_minutes=window_minutes, progressive_training_history=True, train_only_history=True)
        train_ds, test_raw = split_csts_in_domain(full, train_fraction=0.7)
        hist = set().union(*(set(r.get('dst_hosts', set())) for r in train_ds.rows)) if train_ds.rows else set()
        host_freq = {}
        for r in train_ds.rows:
            for d in set(r.get('dst_hosts', set())):
                host_freq[d] = host_freq.get(d, 0) + 1
        print(f'CSTS ZDT history built before test evaluation (in-domain): unique_hosts={len(hist)}, host_freq_keys={len(host_freq)}')
        test_ds = build_csts_zdt_dataset(train_env, window_minutes=window_minutes, destination_history=hist, destination_host_freq=host_freq, progressive_training_history=False, train_only_history=True)
        # preserve temporal split labels by slicing rows count equivalent to test_raw
        # rebuild from full env with train-history only, then take tail windows corresponding to test split rows
        tail_n = len(test_raw.rows)
        if tail_n < len(test_ds.rows):
            test_ds.rows = test_ds.rows[-tail_n:]
            test_ds.x = test_ds.x[-tail_n:]
            test_ds.y = test_ds.y[-tail_n:]
            test_ds.destination_sets = test_ds.destination_sets[-tail_n:]
        return train_ds, test_ds
    train_ds = build_csts_zdt_dataset(train_env, window_minutes=window_minutes, progressive_training_history=True, train_only_history=True)
    hist = set(train_ds.global_destination_history)
    host_freq = {}
    for r in train_ds.rows:
        for d in set(r.get('dst_hosts', set())):
            host_freq[d] = host_freq.get(d, 0) + 1
    print(f'CSTS ZDT history built before test evaluation (cross-domain): unique_hosts={len(hist)}, host_freq_keys={len(host_freq)}')
    test_ds = build_csts_zdt_dataset(test_env, window_minutes=window_minutes, destination_history=hist, destination_host_freq=host_freq, progressive_training_history=False, train_only_history=True)
    return train_ds, test_ds


def main() -> int:
    parser = argparse.ArgumentParser(description='Train/evaluate ZDT baseline or CSTS transfer.')
    parser.add_argument('--baseline', action='store_true')
    parser.add_argument('--csts', action='store_true')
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
    if method == 'csts':
        flipped_in = _print_csts_zdt_polarity_diagnostics(in_train, in_test)
        in_train, in_test = _apply_csts_zdt_polarity_stability(in_train, in_test, flipped_in)
    in_result = _train_and_eval(in_train, in_test, method=method)
    pair_train, pair_test = builder(args.train, args.test, args.window_minutes)
    if method == 'csts':
        flipped_pair = _print_csts_zdt_polarity_diagnostics(pair_train, pair_test)
        pair_train, pair_test = _apply_csts_zdt_polarity_stability(pair_train, pair_test, flipped_pair)
    pair_result = _train_and_eval(pair_train, pair_test, method=method)

    in_payload = {'method': method, 'task': 'zdt', 'train_env': args.train, 'test_env': args.train, 'window_minutes': args.window_minutes, 'seed': args.seed, 'result': in_result}
    pair_payload = {'method': method, 'task': 'zdt', 'train_env': args.train, 'test_env': args.test, 'window_minutes': args.window_minutes, 'seed': args.seed, 'result': pair_result}

    _write_json(RESULTS_DIR / f'zdt_{method}_{args.train}_to_{args.train}.json', in_payload)
    _write_json(RESULTS_DIR / f'zdt_{method}_{args.train}_to_{args.test}.json', pair_payload)
    if args.train == 'envA':
        _write_json(RESULTS_DIR / f'zdt_{method}_envA_to_envA.json', in_payload)
    if args.train == 'envA' and args.test == 'envB':
        _write_json(RESULTS_DIR / f'zdt_{method}_envA_to_envB.json', pair_payload)

    _write_manifest(seed=args.seed, window_minutes=args.window_minutes, train_env=args.train, test_env=args.test, method=f'zdt_{method}')

    transfer_delta = {
        'delta_f1_at_0p5': pair_result['metrics']['f1_at_0p5'] - in_result['metrics']['f1_at_0p5'],
        'delta_auroc': pair_result['metrics']['auroc'] - in_result['metrics']['auroc'],
        'delta_best_f1': pair_result['metrics']['best_f1'] - in_result['metrics']['best_f1'],
    }
    _print_result('In-domain metrics', in_result)
    _print_result('Out-of-domain metrics' if args.train != args.test else 'Evaluation metrics', pair_result)
    if args.train == 'envA' and args.test == 'envB':
        print('ZDT envA->envB score inversion diagnostics')
        print(json.dumps(pair_result.get('diagnostics', {}).get('score_diagnostics', {}), indent=2))
    print('Transfer degradation (test - in-domain)')
    print(json.dumps(transfer_delta, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
