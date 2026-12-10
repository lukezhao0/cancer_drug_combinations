# Prediction approach

There are 44 observed pair-response lines and 11 target lines. Neither target has directly observed other-pair drug-response summaries, so these summaries cannot be used directly at prediction time.

All model fitting, imputation, and standardization use the current training fold only. For killing, the model predicts clofarabine other-pair mean CSS from standardized copy-number features (ridge regression), and separately predicts both drug other-pair mean CSS values from expression (ridge regression). A second ridge regression maps each set of measured training-line summaries to this pair's CSS. The copy-number and expression predictions are blended 75:25. The fitted mean is shifted toward the training median to reduce MAE under the right-skewed killing distribution. A heavily shrunk hematologic-lineage adjustment reflects the higher median response among the few blood cancer lines; it is uncertain because that group is very small.

For synergy, an extra-trees regressor uses mutation indicators, with unusually negative training outcomes winsorized at -7. Its prediction is blended 75:25 with a copy-number-to-clofarabine-summary-to-synergy ridge proxy. These choices shrink uncertain individual predictions towards the center. Missing numeric values are imputed with training medians; no missing mutations are treated as observed negative calls.

## Validation

The prescribed five-fold taskkit validation removes held-out outcomes and both other-pair summaries. The final model obtained mean fold Spearman 0.260 and MAE 2.566 for synergy, and 0.353 and MAE 10.371 for killing. Individual fold correlations range from -0.15 to 0.62 (synergy) and 0.03 to 0.60 (killing). Without the hematologic adjustment, killing correlation was 0.377 and MAE 10.560. In additional repeated random five-fold experiments, a similar copy-number/expression summary-proxy blend yielded killing correlation around 0.35 and MAE around 10.8 using a fixed mean-to-median offset; robust mutation-tree/proxy synergy blends yielded correlations around 0.26–0.27 and MAE around 2.7. These are development results after trying multiple candidates, not unbiased estimates of future performance.

## Limitations

The sample is very small, and there are many features, unstable expression/mutation associations and a few extreme pair outcomes. The two-stage regressions learn cross-drug associations, not a validated causal mechanism, and can shrink away real target-specific effects. Hyperparameters were chosen using the available validation folds, increasing optimism. Drug-summary training measurements and the target pair may be confounded by other drugs and assay conditions. Expression and copy number have different sources and some training records may be imputed or proxy-derived; feature presence is not proof of causal relevance. The hematologic correction is particularly uncertain, and numerical predictions should not be interpreted as clinical evidence.
