# Validation limits and reproduction

EPVME is a controlled synthetic scenario corpus. The validation uses a deterministic sample of
24 eligible messages, prioritizing records with historical authentication reports, plus one
authentication cohort over all 15,922 strict eligible messages. Message-level support uses
one-microsecond half-open intervals to isolate each observed timestamp. Every message is assigned
a separate recording segment. These supports establish temporal placement for export testing,
and do not establish recording duration or observation continuity.

EPVME's frozen record-scoped mailbox IDs offer no repeated eligible sender, recipient or pair.
Singleton traces therefore contain no temporal adjacency. Repeated-pair and authentication-change
motif objects expose single observations with undefined recurrence or change measures. Canonical
URL-domain edges were unavailable in the sample. Receiver-compatible joint authentication tuples
are unsupported by the legacy observation context. No receiver trust was assumed.

MeAJOR lacks strict eligible event time and supports the static benchmark. Enron remains the
next organizational corpus candidate, subject to acquisition and continuity validation.
Sting9 and Phishing Pot require confirmation of permitted use and schema. Cambridge requires
authorized access. See [dataset readiness](../../docs/cyberdynamics_ii_readiness/dataset_readiness.md)
for the remaining releases. Longitudinal authentication, independently annotated episodes and
post-episode observation remain unverified. Performance timings are wall-clock measurements from
one local run. Peak memory was not measured.

## Reproduce

From the readiness checkout on PowerShell, set the snapshot root to the checkout that contains
the frozen data. Use a new staging version for an independent rerun.

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
python -m pytest -ra
python -m experiments.validate_cdii_handoff --snapshot-root $snapshotRoot --summary-dir data/staged/cdii-blob7-rerun/reports --artifact-dir data/staged/cdii-blob7-rerun/artifacts
```

The benchmark rerun was isolated in `data/staged/cdii-blob7-v1/regression`. Reproduce in an
independent checkout with the frozen email inputs available read-only at the usual data paths.
Run the following modules in order.

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
python -m experiments.make_synth_data --seed 42
python -m experiments.run_build_substrate --env envA
python -m experiments.run_build_substrate --env envB
python -m experiments.run_all_transfer --seed 42
python -m experiments.run_zdt_transfer --seed 42
python -m experiments.run_robustness_eval --seed 42
python -m experiments.run_email_consolidation
python -m experiments.run_email_baselines --all --seed 42
```

The original tables remain available for comparison. The historical classification and conditional
email runners write overlapping table names, so compare the classification table immediately after
consolidation. See the [regression comparison](regression_comparison.csv) for observed results.

Merge recommendation: review and merge the infrastructure and measured handoff through a pull
request. Track the missing longitudinal data and empirical claims as separate follow-up work.
