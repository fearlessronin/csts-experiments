# Final CSTS readiness integration

Repository: [fearlessronin/csts-experiments](https://github.com/fearlessronin/csts-experiments).
Base main was `99f9d5b6250de1e9880bbc37e441bdd249956186`. The readiness tip before this
documentation update was `bfbe0dd8d682aa4c8359268cd4c0a0266f22bdf1`, eight commits ahead
and zero behind. All checkpoint identifiers are recorded in the integration JSON.

## Verification

The full suite ran in a detached worktree at the readiness tip. Python 3.12.10 collected
and passed 73 tests in 3.85 seconds, with zero failures, skips, or reported warnings.
This matches Blob 7's test counts and exceeds the original baseline of 35. Controlled
fixtures cover temporal eligibility, bounded history, behavioral states, authentication,
motifs, continuity, persistence, and snapshot checks.

The README refresh documents these contracts, dataset availability, historical
experiments, measured handoff results, and reproduction. Existing machine-specific
paths were removed from two readiness documents. This integration commit is documentation
and validation metadata only.

## Empirical evidence and limits

Previously committed reports record 313 EPVME states and 313 singleton traces
from the 24-message sample plus one cohort. No adjacency was observed. The strict
authentication recount is 32/9/9/0, compared with the all-time 46/18/16/4. MeAJOR is
the static benchmark and has zero strict eligible timestamps. Frozen snapshot checks,
measurements and the regression table remain in the handoff. The synthetic P3 CSTS AUROC
difference remains unresolved. No new full benchmark training was required for this
documentation integration.

The snapshots do not establish longitudinal organizational or recovery trajectories.
Enron and other candidate acquisitions remain pending. Cambridge requires authorization.
The implementation is ready for review and integration as research infrastructure.
The downstream email-security mathematical agenda remains a separate research stage.

`integration_validation.json` identifies the introducing commit by convention.
Remote integration and the research tag are verified after the pull request merge.
