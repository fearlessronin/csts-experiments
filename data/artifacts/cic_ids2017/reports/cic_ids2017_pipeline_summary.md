# CIC-IDS2017 Local Pipeline Summary

## Zip Discovery

Local source root:

- `C:\Users\fearl\Downloads\csts`

Zip files discovered:

- `MachineLearningCSV.zip`
- `GeneratedLabelledFlows.zip`
- `kddcup.data.zip`

Zip files used for CIC:

- `MachineLearningCSV.zip`
- `GeneratedLabelledFlows.zip`

KDDCup was discovered but intentionally excluded from this milestone.

## Extraction Summary

MachineLearningCSV extraction:

- `8` CSV files extracted under `data/staging/cic_ids2017/extracted/MachineLearningCVE/`

GeneratedLabelledFlows extraction:

- `8` CSV files extracted under `data/staging/cic_ids2017/extracted/TrafficLabelling/`

Why both matter:

- `MachineLearningCSV` is useful for the local dataset inventory.
- `GeneratedLabelledFlows` preserves source IP, destination IP, ports, protocol, and timestamps, which are required for the thin CSTS mapping.

## Normalization Summary

Primary normalized source:

- `GeneratedLabelledFlows`

Normalized output:

- `data/staging/cic_ids2017/normalized/normalized_full.parquet`

Key normalization facts:

- total rows: `3,119,345`
- CSV files used: `8`
- timestamp handling: `native_timestamp_preserved` for most rows
- native timestamp rows: `2,830,743`
- pseudo timestamp rows: `288,602`

Important data-quality caveat:

- `288,602` rows are missing endpoint-style fields and timestamps in the selected labelled-flow source, so they remain present in normalization but are not usable for thin CSTS object materialization.

## CSTS Summary

Thin CSTS outputs written:

- `data/csts/cic_ids2017/entities/entities.parquet`
- `data/csts/cic_ids2017/relations/relations.parquet`
- `data/csts/cic_ids2017/events/events.parquet`
- `data/csts/cic_ids2017/state_updates/state_updates.parquet`

Counts:

- `Host`: `19,129`
- `NetworkFlow`: `2,830,743`
- `CONNECTS_TO`: `2,830,743`
- `ASSOCIATED_WITH`: `5,661,486`
- `network_session_event`: `2,830,743`

Critical quality note:

- `288,602` normalized rows were skipped during CSTS build because `source_ip` or `destination_ip` was missing.

## Derived Feature Summary

Derived windows:

- `30s`: `188,719`
- `60s`: `94,361`
- `300s`: `18,874`
- `900s`: `6,293`

Transition pairs:

- `30s`: `188,718`
- `60s`: `94,360`
- `300s`: `18,873`
- `900s`: `6,292`

Derived outputs written:

- `data/derived/cic_ids2017/windows/windows.parquet`
- `data/derived/cic_ids2017/macrostates/macrostates.parquet`
- `data/derived/cic_ids2017/transition_pairs/transition_pairs.parquet`

## Readiness

Current status:

- CIC-IDS2017 is ready for a first experiment pass.

## Known Caveats Before First CIC Experiment Pass

1. The current CIC macrostate fast path sets `deviation_js_to_benign_baseline = 0.0` for this pipeline-prep milestone.
2. The generic window and macrostate builders were too slow for full CIC, so CIC-specific fast wrappers were added for practicality.
3. `288,602` rows are normalized but excluded from CSTS and downstream derived data because they lack critical endpoint identity.

These caveats do not block first-pass experiment running, but they should be documented when interpreting early CIC results.
