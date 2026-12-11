# Temporal traces and learning-object exports

CSTS supplies canonical email states, ordered traces and descriptive adjacency. Cyber Dynamics II receives these as inputs for its own analysis.

## Constructing traces

Attach a typed `TraceMetadata` record to each learning object. For example, use `dataclasses.replace(state, trace_metadata=metadata)`. Supply dataset, snapshot, recording segment and the temporal policy. Assign a distinct segment identifier to each independently recorded interval. Legacy objects can supply dataset and snapshot through their summaries. Omitted identifiers represent unspecified scope, so callers combining recordings must supply explicit metadata.

Choose `mode="fixed_grid"` with nominal `window_seconds` and `stride_seconds`, or `mode="irregular"` for actual observation times. A final short window can retain the common nominal specification. Coverage is `observed`, `observed_empty`, or `unknown`. Mark observed empty only with affirmative coverage evidence. A known empty window is a state and participates in supported adjacency. An omitted interval is represented by elapsed time and gap metadata.

`to_temporal_trace` accepts a single compatible scope and rejects mixed inputs. Use `to_temporal_traces` for heterogeneous batches. Groups separate focal identities, object types and subtype details, construction policy and version, snapshot, dataset, window specification, temporal policy and recording segment. Each group is sorted by UTC start, end and state ID. Identical duplicates collapse. Conflicting duplicates within a group raise.

## Adjacency contract

`adjacency` describes consecutive entries inside a group. Each record contains endpoint IDs and UTC supports, elapsed start-to-start seconds, expected stride when applicable, positive gap or overlap in seconds, continuity status and coverage and quality at both endpoints. A stride discontinuity flags an unexpected start increment, including skipped starts when window supports still overlap. The legacy `transitions` key contains the subset eligible for contiguous analysis. Gaps, unknown coverage, simultaneous states and off-grid pairs are excluded from that subset. Gap records remain available for diagnostics. No adjacency crosses recording segments.

## Export and persistence

- `to_tabular` retains familiar scalar columns and adds `state_json` with the full typed state. `to_sequence` retains complete state dictionaries in UTC order. Both preserve nested authentication outcomes, joint tuples, observability, motif distributions, provenance and memberships.
- `to_graph` emits scoped node and edge references to canonical `entities` and `edges`. Pass canonical rows to resolve node types, endpoints, relation types, time and provenance. For mixed snapshots, tag resolver rows with dataset and snapshot. If a synthetic focal ID is included in membership, use the reference view or supply only the canonical tables appropriate to that object. Ambiguous IDs in supplied tables raise.
- `write_learning_objects` and `read_learning_objects` in `csts.storage` use versioned JSON with deterministic ordering, object and trace IDs, policy and coverage metadata, artifact references and counts. Supply opaque artifact identifiers in `source_artifact_refs`. Reads reconstruct typed states and recompute traces to detect inconsistent counts or adjacency. The JSON codec uses a reserved `$csts` tagged representation for tuples and mappings with non-string keys. For tabular payloads use `csts.learning.serialization.decode(json.loads(row["state_json"]))`.

Behavioral summaries reject reserved evaluation keys recursively, including nested labels, attack outcomes and model-origin metadata. Keep evaluation annotations in the canonical annotations table and join them separately by scoped identity for evaluation. Callers should use the typed trace metadata for recording details and the documented behavioral summary fields for evidence. Raw artifacts are referenced by ID.
