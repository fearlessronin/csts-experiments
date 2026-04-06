from __future__ import annotations

"""Create the first UNSW macrostate geometry figure."""

import argparse
import json
import struct
import zlib

import numpy as np
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

from pipelines.common import repo_path, write_json
from pipelines.experiments.run_unsw_baselines import _load_records

SEED = 7
TARGET_SCALE = 60
ALL_SCALES = [30, 60, 300, 900]
EXCLUDE = {'window_id', 'scale_seconds', 'binary_label', 'primary_attack_category', 'window_start_order'}


def _scatter_png(path, points: np.ndarray, labels: np.ndarray) -> None:
    width, height = 900, 700
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    pad = 60
    image[height-pad:height-pad+2, pad:width-pad] = 0
    image[pad:height-pad, pad:pad+2] = 0
    x = points[:, 0]
    y = points[:, 1]
    x = (x - x.min()) / (x.max() - x.min() + 1e-9)
    y = (y - y.min()) / (y.max() - y.min() + 1e-9)
    xs = (pad + x * (width - 2*pad - 1)).astype(int)
    ys = (height - pad - y * (height - 2*pad - 1)).astype(int)
    for px, py, label in zip(xs, ys, labels):
        color = np.array([200, 60, 60], dtype=np.uint8) if int(label) == 1 else np.array([70, 120, 190], dtype=np.uint8)
        image[max(0, py-2):min(height, py+3), max(0, px-2):min(width, px+3)] = color
    raw = b''.join(b'\x00' + image[yidx].tobytes() for yidx in range(height))
    compressor = zlib.compress(raw, 9)
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack('!I', len(data)) + tag + data + struct.pack('!I', zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('!2I5B', width, height, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', compressor)
    png += chunk(b'IEND', b'')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def run(scale_seconds: int = TARGET_SCALE, max_points: int = 10000) -> dict:
    records = _load_records(scale_seconds)
    feature_cols = [col for col in records[0].keys() if col not in EXCLUDE]
    x = np.asarray([[0.0 if row[col] is None else float(row[col]) for col in feature_cols] for row in records], dtype=float)
    y = np.asarray([int(row['binary_label']) for row in records], dtype=int)
    scaler = StandardScaler()
    x_scaled = scaler.fit_transform(x)
    pca = PCA(n_components=2, random_state=SEED)
    coords = pca.fit_transform(x_scaled)

    if len(coords) > max_points:
        benign_idx = np.flatnonzero(y == 0)
        malicious_idx = np.flatnonzero(y == 1)
        benign_take = min(len(benign_idx), max_points // 2)
        malicious_take = min(len(malicious_idx), max_points - benign_take)
        keep = np.concatenate([benign_idx[:benign_take], malicious_idx[:malicious_take]])
        keep.sort()
        plot_coords = coords[keep]
        plot_y = y[keep]
    else:
        plot_coords = coords
        plot_y = y

    benign_center = coords[y == 0].mean(axis=0)
    malicious_center = coords[y == 1].mean(axis=0)
    center_distance = float(np.linalg.norm(benign_center - malicious_center))

    results = {
        'config': {
            'scale_seconds': scale_seconds,
            'max_points_plotted': max_points,
            'feature_count': len(feature_cols),
            'records_used': len(records),
        },
        'explained_variance_ratio': pca.explained_variance_ratio_.tolist(),
        'center_distance': center_distance,
        'plotted_points': int(len(plot_coords)),
        'visual_assessment': (
            'Some benign/malicious separation is visible in PCA space.'
            if center_distance > 0.5
            else 'Only weak separation is visible in PCA space.'
        ),
    }

    plots_dir = repo_path('results', 'cyber_dynamics_1', 'plots')
    reports_dir = repo_path('data', 'artifacts', 'unsw_nb15', 'reports')
    plots_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    plot_path = plots_dir / f'unsw_macrostate_pca_{scale_seconds}s.png'
    _scatter_png(plot_path, plot_coords, plot_y)
    summary_path = reports_dir / 'unsw_geometry_summary.json'
    write_json(summary_path, results)
    print(json.dumps({'plot': str(plot_path), 'summary': str(summary_path), 'visual_assessment': results['visual_assessment']}, indent=2))
    return results


def run_all_scales(max_points: int = 10000) -> dict:
    reports_dir = repo_path('data', 'artifacts', 'unsw_nb15', 'reports')
    plots_dir = repo_path('results', 'cyber_dynamics_1', 'plots')
    summary = {'per_scale': {}}
    for scale in ALL_SCALES:
        result = run(scale_seconds=scale, max_points=max_points)
        summary['per_scale'][str(scale)] = result
    write_json(reports_dir / 'unsw_geometry_all_scales_summary.json', summary)
    print(json.dumps({'summary': str(reports_dir / 'unsw_geometry_all_scales_summary.json'), 'scales': ALL_SCALES}, indent=2))
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--scale', type=int, default=TARGET_SCALE)
    parser.add_argument('--max-points', type=int, default=10000)
    parser.add_argument('--all-scales', action='store_true')
    args = parser.parse_args()
    if args.all_scales:
        run_all_scales(max_points=args.max_points)
    else:
        run(scale_seconds=args.scale, max_points=args.max_points)
