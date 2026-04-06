# Local UNSW-NB15 Runbook

## Expected Raw Folder

- `C:\Users\fearl\Downloads\UNSW-NB15-data-4-6-2026`

## Expected Files

Required:
- `UNSW-NB15_1.csv`
- `UNSW-NB15_2.csv`
- `UNSW-NB15_3.csv`
- `UNSW-NB15_4.csv`

Optional local files detected on this machine may include alias spellings such as:
- `NUSW-NB15_features.csv`
- `NUSW-NB15_GT.csv`

## Command Sequence

```powershell
cd C:\Users\fearl\OneDrive\Documents\ar\csts\csts-experiments
python -m pipelines.ingest.validate_local_dataset --config configs/datasets/unsw_nb15.yaml
python -m pipelines.ingest.normalize_unsw_nb15 --config configs/datasets/unsw_nb15.yaml
python -m pipelines.csts.build_unsw_nb15_csts --config configs/datasets/unsw_nb15.yaml --mapping schemas/mappings/unsw_nb15.mapping.yaml
python -m pipelines.features.build_windows --config configs/datasets/unsw_nb15.yaml --windows configs/windows/paper1_windows.yaml
python -m pipelines.features.compute_macrostates --config configs/datasets/unsw_nb15.yaml --macrostate configs/macrostates/paper1_macrostate.yaml
python -m pipelines.features.build_transition_pairs --config configs/datasets/unsw_nb15.yaml --windows configs/windows/paper1_windows.yaml
```

## Output Locations

- `data/raw/unsw_nb15/manifests/`
- `data/raw/unsw_nb15/checksums/`
- `data/staging/unsw_nb15/normalized/`
- `data/csts/unsw_nb15/entities/`
- `data/csts/unsw_nb15/relations/`
- `data/csts/unsw_nb15/events/`
- `data/csts/unsw_nb15/state_updates/`
- `data/derived/unsw_nb15/windows/`
- `data/derived/unsw_nb15/macrostates/`
- `data/derived/unsw_nb15/transition_pairs/`
- `data/artifacts/unsw_nb15/reports/`
- `data/artifacts/unsw_nb15/validation/`

## Reports To Inspect

- `data/artifacts/unsw_nb15/validation/validation_report.json`
- `data/staging/unsw_nb15/normalized/normalization_report.json`
- `data/artifacts/unsw_nb15/reports/csts_report.json`
- `data/artifacts/unsw_nb15/reports/windows_report.json`
- `data/artifacts/unsw_nb15/reports/macrostate_report.json`
- `data/artifacts/unsw_nb15/reports/transition_pairs_report.json`
