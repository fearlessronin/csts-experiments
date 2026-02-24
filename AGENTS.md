# CSTS Experiments Agent Instructions

You are building a minimal experimental harness to validate CSTS.

Hard rules:
1) Work milestone-by-milestone. After each milestone, run the validation commands and fix failures before moving on.
2) Keep scope minimal. Do not add features unless required by acceptance criteria.
3) Prefer simple models (logistic regression, small MLP autoencoder) and deterministic synthetic data generation first.
4) Output must include CSV tables in results/tables/ ready to paste into LaTeX.

Deliverables (must exist):
- results/tables/table_transfer.csv
- results/tables/table_perturb.csv
- results/tables/table_integration.csv
- scripts to reproduce them from scratch

Directory conventions:
- src/csts/ for substrate code
- experiments/ for runnable scripts
- data/raw/envA and data/raw/envB for synthetic inputs
- data/csts/ for substrate outputs
