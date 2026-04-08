# Figure Redesign Summary

Regenerated figures:
- `unsw_ablation_by_scale_clean_splits.png`: switched to a grouped AUPRC bar chart with explicit ablation labels and a 30s/60s/300s/900s legend.
- `unsw_scale_sensitivity_clean_splits.png`: switched to a grouped AUPRC comparison of best baseline vs best macrostate across scales.
- `unsw_multiscale_fusion_comparison_clean_splits.png`: switched to a direct AUPRC method comparison using the cleaned informative single-scale reference.
- `unsw_macrostate_pca_60s.png`: redrawn as a labeled benign-vs-malicious PCA scatter with variance-explained axis labels.
- `cic_30s_vs_60s_comparison.png`: redrawn as a grouped AUPRC comparison showing baseline vs macrostate at 30s and 60s.

Source metrics used:
- `data/artifacts/unsw_nb15/reports/unsw_ablation_metrics_clean_splits.json`
- `data/artifacts/unsw_nb15/reports/unsw_scale_sensitivity_summary_clean_splits.json`
- `data/artifacts/unsw_nb15/reports/unsw_multiscale_fusion_metrics_clean_splits.json`
- `data/derived/unsw_nb15/macrostates/macrostates.parquet`
- `data/artifacts/cic_ids2017/reports/cic_first_pass_30s_metrics.json`
- `data/artifacts/cic_ids2017/reports/cic_first_pass_60s_metrics.json`
- `data/artifacts/cic_ids2017/reports/cic_30s_vs_60s_summary.json`

Publication readiness:
- All regenerated figures now include explicit axis labels.
- Legends are present wherever color encodes groups or series.
- AUPRC is labeled directly on the y-axis for comparison charts.
- Figure sizing and dpi were standardized for IEEE-friendly PNG export.

Remaining weak point:
- The UNSW scale-sensitive figures still need the caption text to carry the high-imbalance caveat for 300s and 900s. The plot itself is now readable, but the paper text should still explain the imbalance issue.
