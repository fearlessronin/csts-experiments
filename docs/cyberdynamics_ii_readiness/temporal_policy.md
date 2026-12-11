# Temporal selection policy

Window and state bounds use UTC and half-open intervals `[start, end)`. Original input values are retained. Point selectors use event time by default. Select ingestion time explicitly with `time_field="ingestion_time"`. History also supports overlap queries with `time_field="validity"` or `time_field="observation_interval"`, using `valid_from/valid_to` or `observation_start/observation_end` respectively. A missing validity end is open-ended. Observation intervals require both bounds. Interval overlap describes applicability. For causal evidence use the event-time or ingestion-time cutoff appropriate to the analysis.

Strict policy accepts parseable plausible timestamps. Permissive policy explicitly allows additional quality classes. Allowing ambiguous naive timestamps opts into the legacy UTC interpretation. Audit mode returns each original record with its quality, normalized timestamp when parseable, and exclusion reason. A timestamp can fall outside the recording interval even if it qualifies on quality alone. The default plausibility years are 1970–2030.

Explicit window bounds clip the final partial window and exclude data beyond the recording interval. Callers can drop empty or partial windows. An empty window represents observed zero only when the caller affirms coverage across the recording interval. A maximum window count guards against accidental dense sequences. Window membership uses sorted timestamps and binary searches. Symmetric joins remain available. The backward as-of join uses the latest same-key match at or before the left timestamp, within tolerance.

Entity and interaction builders accept an explicit `prior_start` for lookback `[prior_start, state_start)`. The legacy prior input allows supplied context through the exact state start for compatibility. Subgraph traversal considers only eligible in-window relations and retains provenance from selected edges.

The email adapter tags message-derived timestamps on entities, edges and associated observations. An edge such as SENT_TO uses message Date header context. It supplies no independently measured receipt time. Historical Parquet remains readable and is assessed from its timestamp fields when the embedded metadata is absent. Use newly materialized data when source-derived quality metadata is required on every related record.

The checked-in diagnostic uses the three EML fixtures in `data/fixtures/email` and hourly windows from 10:00 to 13:00 UTC on 2024-01-02. Coverage was left unknown for the empty window.
