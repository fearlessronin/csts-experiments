# UNSW All-Scales Results Summary

## Scale Inventory
- 30s: windows=169337, macrostates=169337, pairs=169336, ready=True
- 60s: windows=84669, macrostates=84669, pairs=84668, ready=True
- 300s: windows=16934, macrostates=16934, pairs=16933, ready=True
- 900s: windows=5645, macrostates=5645, pairs=5644, ready=True

## Best Baseline By Scale
- 30s: one_class_svm with AUPRC=0.8492
- 60s: one_class_svm with AUPRC=0.9631
- 300s: entropy_threshold with AUPRC=1.0000
- 900s: entropy_threshold with AUPRC=1.0000

## Best Macrostate Ablation By Scale
- 30s: full_A_H_S_V_P_D with AUPRC=0.8569
- 60s: full_A_H_S_V_P_D with AUPRC=0.9730
- 300s: H_only with AUPRC=1.0000
- 900s: H_only with AUPRC=1.0000

## Transition Scoring Summary
- 30s: best method = state_only, AUPRC=0.9035
- 60s: best method = state_only, AUPRC=0.9901
- 300s: best method = state_only, AUPRC=1.0000
- 900s: best method = state_only, AUPRC=1.0000

## Multiscale Fusion
- score_max_fusion: AUROC=0.4563, AUPRC=0.9159, F1@0.5=0.9585
- score_mean_fusion: AUROC=0.6940, AUPRC=0.9594, F1@0.5=0.9565
- stacked_logreg_fusion: AUROC=0.7421, AUPRC=0.9663, F1@0.5=0.9575

## Interpretation
- Full macrostate consistently beats entropy-only at the informative scales (30s and 60s).
- Structure helps consistently; persistence and deviation add only small incremental gains.
- Transition scoring does not beat state-only in this first-pass implementation.
- Scale sensitivity is real, but larger scales are partly confounded by degenerate all-malicious test slices under the current chronological split.
- Multiscale fusion helps over the informative single-scale baseline, but does not beat the best single-scale macrostate model.

## Open Issues
- 300s and 900s use chronologically later test regions that are all malicious, which makes AUROC undefined and inflates some AUPRC readings.
- The first multiscale fusion uses simple score projection onto 60s windows; it is useful as a first comparison, not a final fusion design.

## Recommendation
- Revise the paper with the UNSW results now, but present the large-scale findings conservatively and clearly note the split caveat.
- If we extend datasets next, CIC-IDS2017 is the next best candidate after this UNSW package is reviewed.
