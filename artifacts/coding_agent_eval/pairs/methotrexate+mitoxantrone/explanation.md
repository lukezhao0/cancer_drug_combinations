# Method

The model uses the 1,000 processed expression features, imputing missing feature values with training-line medians. It fits all imputation, centering, scaling, and regressions on the supplied training lines only; validation targets' response summaries are never used.

For synergy, the prediction is the equal-weight average of (1) an eight-component PLS regression on unstandardized expression and both pair outcomes, (2) a ridge regression on unstandardized expression and the pair outcomes, and (3) a two-stage model that predicts the two drugs' other-pair mean synergies from standardized expression with ridge and maps those predicted means to the pair synergy using ridge. Standardization uses a minimum gene standard deviation of 0.2. The auxiliary mapping is trained only on observed summaries from pair-training lines.

For killing, a ridge regression maps the two drugs' observed other-pair mean killing scores to the pair CSS. At inference its inputs are themselves expression-based predictions. Four estimates are averaged: two-component PLS regressions for each drug separately; three-component multivariate PLS; and ten-component PCA followed by ridge, once on unstandardized and once on standardized expression. PLS uses no internal scaling. The two-stage model does not assume measured target-line drug summaries are available.

# Validation

The taskkit five-fold held-out-line evaluation gave mean Spearman 0.483 and MAE 3.47 for synergy, and mean Spearman 0.373 and MAE 12.52 for killing. Per-fold killing rank correlations ranged from 0.15 to 0.88, indicating considerable uncertainty. Experiments also compared ridge, PLS, PCA, expression-neighbor smoothing, lineage, mutations/copy number, and auxiliary-summary models over eight shuffled five-fold splits. A close synergy ensemble had mean correlation 0.355 and MAE 3.70 across those splits; close three-member killing ensembles had mean correlations about 0.49 and MAEs about 12.4. These repeated results are exploratory model-selection estimates, not unbiased final-test scores. A foldwise training-median-only baseline is less informative for ranking.

# Limitations

There are only 45 observed pair-training lines and the model choices were selected after experimentation on these same lines. Results are therefore variable and may be optimistic. Drug summaries aggregate many other combinations, so their relationship to this particular pair is indirect; those summaries must first be predicted from molecular features. Expression features are high-dimensional and mostly not mechanism-specific, and correlations do not establish causal effects. Source, proxy, and imputation metadata describe feature provenance; expression-imputed training lines and proxy molecular profiles may be less reliable. Target lines have measured CellMiner expression in this dataset, but unmodeled assay and biological differences can still limit transfer. Predictions are point estimates, not calibrated uncertainty intervals.
