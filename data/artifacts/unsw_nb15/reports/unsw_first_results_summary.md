# First UNSW Results Summary

- Scale used: 60s
- Sanity status: experiments can proceed = True
- Host cardinality note: Host count appears consistent with endpoint cardinality under the current thin mapping.

## Baseline Results
- Best baseline by AUPRC: one_class_svm (0.9631)
- Best baseline by AUROC: one_class_svm
- Most usable thresholded baseline at 0.5: entropy_vector_logreg / F1@0.5 = 0.7934

## Ablation Results
- Best ablation stage: full_A_H_S_V_P_D
- AUROC: 0.7665
- AUPRC: 0.9730
- F1@0.5: 0.9137
- Interpretation: A + H gives a strong lift over H only, S helps clearly, V helps slightly, and P + D add a small final gain.

## Transition Scoring
- Best transition method by AUPRC: state_only (0.9901)
- Current takeaway: the first-pass state-only score still beats transition-only and fused scoring.

## Geometry Summary
- PCA explained variance ratio: 0.3352, 0.1656
- Center distance: 2.3862
- Visual assessment: Some benign/malicious separation is visible in PCA space.

## Open Concerns
- The train/test split is a simple deterministic chronological split. It is fine for first results but should be revisited before stronger claims.
- Transition scoring is intentionally simple in this first pass and does not yet add value.
- The environment lacks pandas/matplotlib/Pillow, so the runners use pyarrow/numpy/sklearn and lightweight custom PNG writers.

## Recommendation
- Proceed to all scales next before bringing in CIC-IDS2017.
- Reason: the UNSW pipeline is now closed-loop, the first 60s results are meaningful, and the ablation ladder already gives useful signal about which macrostate families matter.
