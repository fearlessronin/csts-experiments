# Figure Redesign Plan

## unsw_ablation_by_scale_clean_splits.png
- Sources: data/artifacts/unsw_nb15/reports/unsw_ablation_metrics_clean_splits.json
- Chart type: grouped_bar
- X-axis: Ablation stage
- Y-axis: AUPRC
- Legend: 30s, 60s, 300s, 900s

## unsw_scale_sensitivity_clean_splits.png
- Sources: data/artifacts/unsw_nb15/reports/unsw_scale_sensitivity_summary_clean_splits.json
- Chart type: grouped_bar
- X-axis: Window scale
- Y-axis: AUPRC
- Legend: Best baseline, Best macrostate

## unsw_multiscale_fusion_comparison_clean_splits.png
- Sources: data/artifacts/unsw_nb15/reports/unsw_multiscale_fusion_metrics_clean_splits.json, data/artifacts/unsw_nb15/reports/unsw_scale_sensitivity_summary_clean_splits.json
- Chart type: bar
- X-axis: Method
- Y-axis: AUPRC
- Legend: none

## unsw_macrostate_pca_60s.png
- Sources: data/derived/unsw_nb15/macrostates/macrostates.parquet
- Chart type: scatter
- X-axis: PC1
- Y-axis: PC2
- Legend: Benign, Malicious

## cic_30s_vs_60s_comparison.png
- Sources: data/artifacts/cic_ids2017/reports/cic_first_pass_30s_metrics.json, data/artifacts/cic_ids2017/reports/cic_first_pass_60s_metrics.json, data/artifacts/cic_ids2017/reports/cic_30s_vs_60s_summary.json
- Chart type: grouped_bar
- X-axis: Window scale
- Y-axis: AUPRC
- Legend: Best baseline, Best macrostate
