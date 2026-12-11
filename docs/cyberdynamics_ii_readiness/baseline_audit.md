# CD-II readiness baseline

Audited December 11, 2026 at baseline commit `99f9d5b6250de1e9880bbc37e441bdd249956186`. The research program retains its established title, scope, mathematical objectives, and email-security focus. CSTS supplies canonical evidence, state and export interfaces. Cyber Dynamics II consumes those interfaces downstream.

## Test baseline

`python -m pytest -ra` on Windows with Python 3.12.10 collected 35 tests. All 35 passed in 3.15 seconds. Zero failures, skips, or reported warnings. No environment-dependent failure occurred in this run. The suite covers core contracts, email ingestion, legacy build, perturbation isolation, snapshot policy, temporal learning and timestamp quality. See the [machine-readable report](../../results/cyberdynamics_handoff/readiness_baseline.json) for installed versions.

## Gaps to resolve

- Timestamp assessment distinguishes ambiguous and invalid evidence, while `parse_time` assumes UTC for naive inputs and raises on malformed input. Temporal joins sort original timestamp strings and accept matching absent keys. Define eligibility, UTC ordering, key handling and window bounds explicitly before longitudinal work.
- Sender fanout currently counts recipient edges across the supplied iterable. A dedicated recipient-state builder was not found. Scope evidence to the appropriate messages, identity and window.
- Authentication wrappers count observations without consistently enforcing mechanism, subject and window together. Preserve evidence and observability distinctions.
- Email motif names currently dispatch to a generic motif builder. Establish motif-specific predicates and evidence support before interpreting recurrence.
- Historical EPVME and MeAJOR results remain useful for their documented scopes. Neither establishes human longitudinal continuity. A verified longitudinal email corpus is required for that validation.

Blob 1 can proceed using existing fixtures and focused temporal tests. See the [implementation plan](implementation_plan.md).
