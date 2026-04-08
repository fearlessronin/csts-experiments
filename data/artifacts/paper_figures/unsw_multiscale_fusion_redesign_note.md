# UNSW Multiscale Fusion Redesign Note

- Source metrics files used:
  - `data/artifacts/unsw_nb15/reports/unsw_multiscale_fusion_metrics_clean_splits.json`
  - `data/artifacts/unsw_nb15/reports/unsw_scale_sensitivity_summary_clean_splits.json`
- Plotting choices made:
  - switched from a vertical bar chart to a horizontal bar chart
  - used short IEEE-friendly method labels: Baseline, Best single, Max fusion, Mean fusion, Stacked fusion
  - used AUPRC on the x-axis and Method on the y-axis
  - used the cleaned informative single-scale reference for Best single rather than the raw 900s headline
- Numeric bar labels: kept, because they remain readable without cluttering the plot
