# Approach

The predictor fits on the input directory's visible pair outcomes, with no target outcomes or target drug-response summaries. Expression columns are median-imputed using the current training fold only. For synergy, it averages two ridge regressions: one on the three expression features most associated with the training outcome, and one on the top 300, with respective ridge penalties 100 and 1000. For killing, it averages a one-feature screened ridge model (weight 0.3, penalty 10) and an all-expression ridge model (weight 0.7, penalty 100). Screening and fitting are repeated within each fold. Predictions are continuous, without clipping.

The available other-pair drug summaries correlate with observed pair outcomes, particularly killing, but are unavailable for target or held-out lines. Indirect models trained to predict those summaries from expression did not improve validation, so the submitted model does not use them. Lineage-only, multivariate feature selection, partial least squares, and trees were also explored.

# Validation

On the taskkit's five fixed training-only folds, the final predictor achieved mean per-fold Spearman 0.340 and MAE 2.702 for synergy, and Spearman 0.613 and MAE 9.784 for killing. The synergy fold correlations ranged from 0.017 to 0.600; killing ranged from 0.267 to 0.833. Additional four repetitions of shuffled five-fold splits were used to compare variants: a close synergy ensemble achieved mean fold Spearman 0.288 and MAE 2.695; close killing ensembles achieved Spearman about 0.62 and MAE about 10. These are development results, not unbiased final estimates, since model choices were informed by these experiments.

# Limitations

There are only 45 measured training lines, many expression features, and 9 lines per fixed validation fold. Individual selected features and estimated rankings are consequently unstable; molecular correlations need not be causal. The strong shrinkage in synergy reflects its relatively weak predictable signal. Expression measurements have provenance limitations; one training line (SR) has imputed expression, and the implementation does not correct for this separately. Lineage and the drug-summary availability differ across lines, and unseen-line performance can be worse than internal cross-validation.
