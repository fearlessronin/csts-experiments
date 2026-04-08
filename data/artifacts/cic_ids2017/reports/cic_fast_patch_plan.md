# CIC Fast Patch Plan

## Reusable Artifacts

- `normalized_full`
  - path: `C:\Users\fearl\OneDrive\Documents\ar\csts\csts-experiments\data\staging\cic_ids2017\normalized\normalized_full.parquet`
  - exists: `True`
  - size_bytes: `418084697`
  - rows_60s: `None`
- `windows`
  - path: `C:\Users\fearl\OneDrive\Documents\ar\csts\csts-experiments\data\derived\cic_ids2017\windows\windows.parquet`
  - exists: `True`
  - size_bytes: `35844411`
  - rows_60s: `94361`
- `macrostates`
  - path: `C:\Users\fearl\OneDrive\Documents\ar\csts\csts-experiments\data\derived\cic_ids2017\macrostates\macrostates.parquet`
  - exists: `True`
  - size_bytes: `14250309`
  - rows_60s: `94361`
- `transition_pairs`
  - path: `C:\Users\fearl\OneDrive\Documents\ar\csts\csts-experiments\data\derived\cic_ids2017\transition_pairs\transition_pairs.parquet`
  - exists: `True`
  - size_bytes: `6193695`
  - rows_60s: `94360`

## Minimal Patch Strategy

- patch_mode: `write_new_60s_augmented_macrostate_file`
- columns_needed: `['window_id', 'scale_seconds', 'binary_label', 'service_distribution_json']`
- estimated_runtime_risk: `low_to_moderate`
- recommendation: Use a 60s-only train-benign service-distribution baseline and write a patched macrostate artifact for runtime joins.
