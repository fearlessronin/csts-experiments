from __future__ import annotations

import json
from pathlib import Path

from pipelines.common import repo_path, write_json
from pipelines.experiments.run_unsw_baselines import _load_records, _split

SCALES = [30, 60, 300, 900]


def build_report() -> dict:
    report = {'scales': [], 'summary': {}}
    invalid = []
    for scale in SCALES:
        records = _load_records(scale)
        train, test = _split(records)
        train_b = sum(1 for row in train if int(row['binary_label']) == 0)
        train_m = sum(1 for row in train if int(row['binary_label']) == 1)
        test_b = sum(1 for row in test if int(row['binary_label']) == 0)
        test_m = sum(1 for row in test if int(row['binary_label']) == 1)
        viable = all(value > 0 for value in (train_b, train_m, test_b, test_m))
        explanation = (
            'Current chronological split remains class-viable at this scale.'
            if viable
            else 'Current chronological split is test-degenerate: later windows are all malicious at this scale.'
        )
        if not viable:
            invalid.append(scale)
        report['scales'].append({
            'scale_seconds': scale,
            'train_benign_count': train_b,
            'train_malicious_count': train_m,
            'test_benign_count': test_b,
            'test_malicious_count': test_m,
            'viable': viable,
            'explanation': explanation,
        })
    report['summary'] = {
        'invalid_scales': invalid,
        'healthy_scales': [scale for scale in SCALES if scale not in invalid],
        'pathology_type': 'chronological test-set degeneracy at larger scales',
        'broader_issue': 'train remains class-viable; failure is concentrated in the test region for 300s and 900s',
    }
    return report


def write_markdown(report: dict, path: Path) -> None:
    lines = ['# UNSW Split Pathology Report', '']
    for item in report['scales']:
        lines.append(f"- {item['scale_seconds']}s: train benign={item['train_benign_count']}, train malicious={item['train_malicious_count']}, test benign={item['test_benign_count']}, test malicious={item['test_malicious_count']}, viable={item['viable']}")
    lines += ['', f"- Invalid scales: {report['summary']['invalid_scales']}", f"- Broader issue: {report['summary']['broader_issue']}"]
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


if __name__ == '__main__':
    report = build_report()
    reports_dir = repo_path('data', 'artifacts', 'unsw_nb15', 'reports')
    reports_dir.mkdir(parents=True, exist_ok=True)
    json_path = write_json(reports_dir / 'unsw_split_pathology_report.json', report)
    md_path = reports_dir / 'unsw_split_pathology_report.md'
    write_markdown(report, md_path)
    print(json.dumps({'json': str(json_path), 'markdown': str(md_path), 'invalid_scales': report['summary']['invalid_scales']}, indent=2))
