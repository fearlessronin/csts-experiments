import csv
import json
import tempfile
import unittest
from pathlib import Path

from pipelines.common import sha256_file, snake_case
from pipelines.ingest.validate_local_dataset import validate_dataset
from pipelines.ingest.normalize_unsw_nb15 import normalize_dataset

RAW_COLUMNS = ['srcip','sport','dstip','dsport','proto','state','dur','sbytes','dbytes','sttl','dttl','sloss','dloss','service','sload','dload','spkts','dpkts','swin','dwin','stcpb','dtcpb','smeansz','dmeansz','trans_depth','res_bdy_len','sjit','djit','stime','ltime','sintpkt','dintpkt','tcprtt','synack','ackdat','is_sm_ips_ports','ct_state_ttl','ct_flw_http_mthd','is_ftp_login','ct_ftp_cmd','ct_srv_src','ct_srv_dst','ct_dst_ltm','ct_src_ltm','ct_src_dport_ltm','ct_dst_sport_ltm','ct_dst_src_ltm','attack_cat','label']

class TestUnsWIngest(unittest.TestCase):
    def test_snake_case(self):
        self.assertEqual(snake_case('Attack Category'), 'attack_category')
        self.assertEqual(snake_case('ct_src_ ltm'), 'ct_src_ltm')

    def test_checksum_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'x.txt'
            path.write_text('abc', encoding='utf-8')
            self.assertEqual(len(sha256_file(path)), 64)

    def test_validate_and_normalize_small_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / 'repo'
            raw = Path(tmp) / 'raw'
            repo.mkdir()
            raw.mkdir()
            for idx in range(1, 5):
                with (raw / f'UNSW-NB15_{idx}.csv').open('w', encoding='utf-8', newline='') as fh:
                    writer = csv.writer(fh)
                    writer.writerow(['1.1.1.1','1111','2.2.2.2','80','tcp','CON','1.0','100','200','1','1','0','0','http','1','1','1','1','1','1','1','1','1','1','0','0','0','0','1','2','1','2','1','1','1','0','1','1','0','0','1','1','1','1','1','1','1','Reconnaissance','1'])
            cfg = {
                'dataset_name': 'unsw_nb15',
                'raw_source_root': str(raw),
                'repo_raw_root': 'data/raw/unsw_nb15',
                'normalized_root': 'data/staging/unsw_nb15/normalized',
                'csts_root': 'data/csts/unsw_nb15',
                'derived_root': 'data/derived/unsw_nb15',
                'artifacts_root': 'data/artifacts/unsw_nb15',
                'required_files': [f'UNSW-NB15_{i}.csv' for i in range(1,5)],
                'optional_files': [],
                'time_handling': {'pseudo_interval_seconds': 1},
            }
            config_path = repo / 'config.yaml'
            config_path.parent.mkdir(parents=True, exist_ok=True)
            import yaml
            config_path.write_text(yaml.safe_dump(cfg), encoding='utf-8')
            import pipelines.common as common
            original_root = common.REPO_ROOT
            common.REPO_ROOT = repo
            try:
                report = validate_dataset(config_path)
                self.assertTrue(report['ready'])
                norm = normalize_dataset(config_path)
                self.assertEqual(norm['total_row_count'], 4)
            finally:
                common.REPO_ROOT = original_root

if __name__ == '__main__':
    unittest.main()
