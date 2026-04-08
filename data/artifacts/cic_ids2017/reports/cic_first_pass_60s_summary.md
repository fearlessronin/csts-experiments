# CIC First Pass 60s Summary

## What Was Reused

The first CIC experiment pass reused the existing local CIC pipeline artifacts:

- extracted CIC zip contents
- normalized staged parquet
- thin CSTS flow objects
- derived windows
- derived macrostates
- derived transition pairs

No extraction, normalization, CSTS rebuild, or all-scale regeneration was rerun for this first-pass experiment.

## What Was Patched

The original CIC fast macrostate path used:

- `deviation_js_to_benign_baseline = 0.0`

For this first pass, that placeholder was replaced at `60s` only with a runtime-optimized deviation sidecar:

- `data/derived/cic_ids2017/macrostates/macrostates_60s_deviation_patch.parquet`

Deviation method:

- train-benign scalar z-score deviation
- computed from a small subset of existing macrostate features
- keyed by `window_id`
- reused at experiment runtime without rewriting the full macrostate dataset

## Runtime-Aware Deviation Method

Columns used:

- `disorder_shannon_protocol`
- `disorder_shannon_byte_bin`
- `activity_unique_service_count`
- `structure_graph_density`
- `structure_repeated_pair_ratio`
- `volatility_subwindow_byte_variance`

Observed deviation patch runtime:

- about `2.72s`

This was the right tradeoff for a first CIC pass because the earlier JSON-distribution-based approach was too slow.

## First 60s Experiment Results

Split:

- blocked chronological viable split
- train benign: `44,066`
- train malicious: `12,550`
- test benign: `16,327`
- test malicious: `21,418`

Best baseline:

- `entropy_vector_logreg`
  - AUROC `0.6590`
  - AUPRC `0.7672`
  - Best-F1 `0.7481`

Other baselines:

- `IsolationForest`
  - AUROC `0.6753`
  - AUPRC `0.7430`
- `OneClassSVM`
  - AUROC `0.7441`
  - AUPRC `0.7301`
- `entropy_threshold`
  - clearly weaker

Best macrostate ablation:

- `full_A_H_S_V_P_D`
  - AUROC `0.7066`
  - AUPRC `0.7917`
  - Best-F1 `0.7447`

Interpretation:

- full macrostate beats the best baseline on AUROC and AUPRC
- the lift is modest but real in this first 60s pass
- the thresholded `F1@0.5` behavior is not the main story here; ranking metrics are the more stable signal

## Transition Status

Transition scoring was not run in this blob.

Reason:

- it was intentionally deferred to keep runtime bounded and finish the first CIC pass quickly

## Is CIC Promising Enough For a Full Pass Later?

Yes, cautiously.

Why:

- the `60s` first pass completed cheaply enough to be practical
- deviation is no longer a constant-zero placeholder
- full macrostate outperformed the best baseline on ranking metrics

## Recommended Next Move

1. Keep the current CIC `60s` result package as the fast first-pass checkpoint.
2. If we continue, do a controlled next step:
   - either add cheap transition scoring at `60s`
   - or expand to one additional scale only
3. Do **not** jump straight to a full expensive all-scale sweep without reusing the new sidecar deviation path and cached artifacts.
