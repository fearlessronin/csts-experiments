# Commit Inventory

## KEEP_AND_COMMIT
- `.gitignore`
- `configs/`
- `schemas/`
- `pipelines/`
- `tests/`
- `README.md` and other repo docs already committed on the working branch
- lightweight reports under:
  - `data/artifacts/unsw_nb15/reports/*.json`
  - `data/artifacts/unsw_nb15/reports/*.md`
  - `data/artifacts/cic_ids2017/reports/*.json`
  - `data/artifacts/cic_ids2017/reports/*.md`
  - `data/artifacts/paper_figures/*.json`
  - `data/artifacts/paper_figures/*.md`
  - `data/artifacts/repo_hygiene/*.md`
- lightweight result tables and plots under:
  - `results/cyber_dynamics_1/tables/*.csv`
  - `results/cyber_dynamics_1/plots/*.png`

## KEEP_BUT_OPTIONAL
- larger but still reasonable plots such as `results/cyber_dynamics_1/plots/unsw_macrostate_pca_60s.png` (~302 KB)
- local hygiene notes under `data/artifacts/repo_hygiene/`

## EXCLUDE_FROM_REPO
- `data/raw/**`
- `data/staging/**`
- `data/csts/**`
- `data/derived/**`
- parquet/arrow/pickle/joblib artifacts
- `data/artifacts/cic_ids2017/reports/local_zip_inventory.json`
- `data/artifacts/cic_ids2017/reports/local_zip_inventory.md`
- local junk paths:
  - `data/perturb/_envB_backup_tmp/`
  - `experiments/external/`
  - `experiments/metrics/`
  - `experiments/_write_test.tmp`
- manuscript-only `.tex`, `.bib`, and Overleaf assets

## AMBIGUOUS / LEAVE OUT FOR NOW
- `experiments/run_train_eval_lm.py`
- `pipelines/features/compute_macrostates.py`
- `src/csts/features_lm.py`

Reason:
- these are locally modified tracked files outside the clean reproducibility scope for this push and should remain unstaged unless separately reviewed
