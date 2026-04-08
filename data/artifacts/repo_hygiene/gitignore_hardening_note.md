# .gitignore Hardening Note

Changes made:
- kept raw, staging, CSTS, and derived parquet outputs ignored
- kept top-level `artifacts/` ignored by default
- selectively unignored lightweight reproducibility reports under `data/artifacts/unsw_nb15/reports/`, `data/artifacts/cic_ids2017/reports/`, `data/artifacts/paper_figures/`, and `data/artifacts/repo_hygiene/`
- selectively unignored lightweight result tables and plots under `results/cyber_dynamics_1/`
- explicitly kept local source-discovery reports out of the repo
- added ignores for temp/editor/junk files and LaTeX build byproducts
- explicitly ignored local junk paths under `experiments/external/`, `experiments/metrics/`, and `data/perturb/_envB_backup_tmp/`
