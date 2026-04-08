# CIC Runtime Diagnostic

## Biggest Runtime Bottlenecks

- thin CSTS build
  - observed runtime: about `921.9s`
  - this is the largest one-time preprocessing cost
- generic full-dataset window builder
  - timed out under the 20-minute wrapper
  - should not be reused for CIC
- generic full-dataset macrostate builder
  - timed out under the 20-minute wrapper
  - should not be reused for CIC
- focused `60s` first-pass experiment runner
  - observed runtime: about `131.6s`
  - acceptable
- `60s` deviation sidecar patch
  - observed runtime: about `2.72s`
  - preferred path

## Biggest Reusable Artifacts

- `normalized_full.parquet`
- `windows.parquet`
- `macrostates.parquet`
- `macrostates_60s_deviation_patch.parquet`
- `transition_pairs.parquet`

## What Should Not Be Recomputed By Default

- zip extraction
- normalization
- thin CSTS build
- all-scale windows
- all-scale macrostates

## Recommendations

1. Patch `60s` only first.
2. Reuse the `60s` deviation sidecar for repeated experiments.
3. Pre-materialize deterministic split manifests for future CIC experiment runners.
4. Column-prune parquet reads aggressively.
5. Avoid service-distribution JSON parsing in hot loops unless it is absolutely necessary.
6. Treat transition scoring as optional until the state-only `60s` regime is stable enough to justify the extra runtime.
