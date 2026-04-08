# UNSW-NB15 Clean Final Results Summary

## Split Pathology Diagnosis

The original all-scale UNSW evaluation used a simple deterministic chronological split. That was acceptable at `30s` and `60s`, but it became misleading at `300s` and `900s` because the test slice collapsed into a single or near-single class regime.

Under the repaired evaluation policy:

- `30s`: viable and informative
- `60s`: viable and informative
- `300s`: viable but highly imbalanced
- `900s`: viable but highly imbalanced

The clean split policy is:

- blocked chronological split
- viability-constrained cut search
- minimum benign and malicious counts required in both train and test

This removes the invalid single-class test pathology while keeping temporal ordering as much as possible.

## Best Baseline By Scale

- `30s`: `one_class_svm`
  - AUPRC `0.8492`
  - AUROC `0.6854`
- `60s`: `one_class_svm`
  - AUPRC `0.9631`
  - AUROC `0.6822`
- `300s`: `isolation_forest`
  - AUPRC `0.99998`
  - AUROC `0.9980`
- `900s`: `one_class_svm`
  - AUPRC `0.999997`
  - AUROC `0.99994`

Paper-safe interpretation:

- `30s` and `60s` are the informative scales for comparison.
- `300s` and `900s` are no longer invalid, but they remain highly imbalanced and should be presented with that caveat.

## Best Macrostate Stage By Scale

At every scale, the best macrostate stage is:

- `full_A_H_S_V_P_D`

Key metrics:

- `30s` full macrostate:
  - AUPRC `0.8569`
  - AUROC `0.7358`
- `60s` full macrostate:
  - AUPRC `0.9730`
  - AUROC `0.7665`
- `300s` full macrostate:
  - AUPRC `0.999994`
  - AUROC `0.99936`
- `900s` full macrostate:
  - AUPRC `0.9999999`
  - AUROC `0.999998`

Structure continues to help consistently:

- `A + H` improves over `H only`
- `A + H + S + V` improves clearly over `A + H + V`
- `P + D` add a smaller but consistent final lift on top of `A + H + S + V`

One constant feature remains explicitly reported:

- `activity_total_flows`

## Cleaned Scale-Sensitivity Interpretation

The cleaned split results still support scale sensitivity, but the claim must be framed carefully.

What is strongly supported:

- macrostate features beat entropy-only baselines at the informative scales
- structure helps consistently
- `60s` is the strongest clean scale to emphasize in the paper
- `30s` is also informative, but weaker than `60s`

What should be presented conservatively:

- `300s` and `900s` score extremely well, but they do so under highly imbalanced test sets
- those larger scales are useful evidence, but they should not be the centerpiece of the claim

Recommended paper emphasis:

- primary scale: `60s`
- supporting scale: `30s`
- larger scales: secondary evidence with class-imbalance caveat

## Cleaned Multiscale Fusion Interpretation

Fusion strategies tested:

- `score_max_fusion`
- `score_mean_fusion`
- `stacked_logreg_fusion`

Best fusion:

- `stacked_logreg_fusion`
  - AUROC `0.7315`
  - AUPRC `0.9661`
  - F1@0.5 `0.9497`

Interpretation:

- simple multiscale fusion is useful
- it improves over the informative single-scale baseline regime
- it does **not** beat the best single-scale full macrostate result at `60s`

So the current evidence supports a modest multiscale usefulness claim, not a strong fusion superiority claim.

## Transition Interpretation

The cleaned transition rerun makes the first-pass transition result more trustworthy, and it remains weak.

At the informative scales:

- `30s`: `state_only` is best
  - AUPRC `0.9035`
- `60s`: `state_only` is best
  - AUPRC `0.9901`

`transition_only` underperforms, and `fused` does not beat `state_only` at the informative scales.

Paper-safe conclusion:

- transition scoring remains a negative or neutral result in this first implementation
- we should not claim a transition benefit from UNSW yet

## Exact Paper-Safe Claims Supported By UNSW

The UNSW results now support the following claims:

1. Entropy-only summaries are insufficient.
2. Richer macrostate features outperform entropy-only baselines.
3. Structural macrostate features contribute meaningful performance gains.
4. Scale matters materially, with `60s` providing the strongest clean evidence.
5. Simple multiscale fusion is useful but not superior to the best single-scale full macrostate model.
6. First-pass transition scoring does not add value over state-only scoring on the informative scales.

## Recommendation

- Update the paper with the cleaned UNSW results now.
- Use `60s` as the primary result scale.
- Use `30s` as supporting evidence.
- Keep `300s` and `900s` as secondary, caveated results.
- Move to `CIC-IDS2017` next for external validation rather than spending more time polishing first-pass transition scoring on UNSW.
