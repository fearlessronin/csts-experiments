# CIC 30s Fast Patch Plan

- Target scale: `30s`
- 30s macro rows: `188719`
- 30s window rows: `188719`
- Cheap patch path exists: yes
- Reuse strategy: keep `macrostates.parquet` and `windows.parquet`, add a new 30s deviation sidecar, then adapt the 60s runner.
- Runtime risk: low to medium, still bounded compared with any full recomputation.
