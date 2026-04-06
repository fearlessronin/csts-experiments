import json
import tempfile
import unittest
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import yaml

import pipelines.common as common
from pipelines.csts.build_unsw_nb15_csts import build_csts
from pipelines.features.build_windows import build_windows
from pipelines.features.compute_macrostates import compute_macrostates
from pipelines.features.build_transition_pairs import build_transition_pairs


class TestUnswPipelineTiny(unittest.TestCase):
    def test_csts_to_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / 'repo'
            repo.mkdir()
            original_root = common.REPO_ROOT
            common.REPO_ROOT = repo
            try:
                normalized_dir = repo / 'data' / 'staging' / 'unsw_nb15' / 'normalized'
                normalized_dir.mkdir(parents=True, exist_ok=True)
                rows = [
                    {'srcip':'1.1.1.1','dstip':'2.2.2.2','proto':'tcp','service':'http','sbytes':100.0,'dbytes':50.0,'spkts':1.0,'dpkts':1.0,'dur':1.0,'binary_label':0,'attack_category':'benign','dataset_name':'unsw_nb15','source_file':'a.csv','row_id':'a:1','event_order':1,'pseudo_time':'1970-01-01T00:00:01+00:00'},
                    {'srcip':'1.1.1.1','dstip':'3.3.3.3','proto':'tcp','service':'dns','sbytes':120.0,'dbytes':60.0,'spkts':2.0,'dpkts':1.0,'dur':1.0,'binary_label':1,'attack_category':'Reconnaissance','dataset_name':'unsw_nb15','source_file':'a.csv','row_id':'a:2','event_order':2,'pseudo_time':'1970-01-01T00:00:02+00:00'},
                ]
                table = pa.Table.from_pylist(rows)
                pq.write_table(table, normalized_dir / 'normalized_full.parquet')
                config = {
                    'dataset_name': 'unsw_nb15',
                    'raw_source_root': str(repo / 'external'),
                    'repo_raw_root': 'data/raw/unsw_nb15',
                    'normalized_root': 'data/staging/unsw_nb15/normalized',
                    'csts_root': 'data/csts/unsw_nb15',
                    'derived_root': 'data/derived/unsw_nb15',
                    'artifacts_root': 'data/artifacts/unsw_nb15',
                }
                cfg = repo / 'cfg.yaml'
                cfg.write_text(yaml.safe_dump(config), encoding='utf-8')
                mapping = repo / 'mapping.yaml'
                mapping.write_text(yaml.safe_dump({'mapping_version':1,'entities':{'srcip':{'id_template':'host::{srcip}'},'dstip':{'id_template':'host::{dstip}'},'flow':{'id_template':'flow::{source_file}::{row_id}'}},'provenance':{'source_system':'unsw_nb15_csv'}}), encoding='utf-8')
                windows_cfg = repo / 'windows.yaml'
                windows_cfg.write_text(yaml.safe_dump({'windowing': {'deltas_seconds':[30], 'stride_fraction':0.5}}), encoding='utf-8')
                macro_cfg = repo / 'macro.yaml'
                macro_cfg.write_text(yaml.safe_dump({'macrostate_families': {'activity': {'enabled': True}}}), encoding='utf-8')
                csts_report = build_csts(cfg, mapping)
                self.assertEqual(csts_report['event_counts_by_type']['network_session_event'], 2)
                windows_report = build_windows(cfg, windows_cfg)
                self.assertTrue(int(windows_report['window_counts_by_scale']['30']) >= 1)
                macro_report = compute_macrostates(cfg, macro_cfg)
                self.assertTrue(macro_report['window_count'] >= 1)
                derived_report = build_transition_pairs(cfg, windows_cfg)
                self.assertIn('transition_pair_counts', derived_report)
            finally:
                common.REPO_ROOT = original_root

if __name__ == '__main__':
    unittest.main()

