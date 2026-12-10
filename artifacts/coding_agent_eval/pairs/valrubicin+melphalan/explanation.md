# Prediction approach

The predictor fits only on the supplied input directory's pair-training lines. Expression values are centered using training-line means; missing expression is filled with the corresponding training-line median. For standardized features, training-line standard deviations have a 0.3 floor. No target outcomes or target-line other-pair summaries are used.

* **Synergy:** average two joint, two-component PLS regressions on synergy and killing, one using centered expression and the other standardized expression. Combine this 70:30 with a strongly regularized lineage effect, then shrink 25% toward the training synergy median.
* **Killing:** average three ridge regressions using the 50 or 100 expression features most associated with killing in the training fold, under raw and standardized normalizations. Blend 65:35 with a proxy model: a one-component PLS model predicts the training lines' melphalan other-pair killing summary from expression, followed by a regularized linear calibration to the pair's killing. Subtract one CSS point to partially account for right-skew and improve absolute error. The proxy is omitted if too few summary values are available.

All fitting, missing-value imputation, feature selection and proxy calibration are redone within each validation fold. The drug-specific summary is used as a training label for an auxiliary predictor, not as a test-line measurement.

# Training-only validation

The provided five fixed folds yielded mean fold Spearman 0.283 and MAE 2.728 for synergy, and Spearman 0.327 and MAE 6.394 for killing. A fold-training-median constant predictor had MAE 2.798 and 7.865, respectively (and zero rank correlation by the task convention). Over five different five-fold random partitions including the provided partition, the ensemble averaged Spearman 0.384 and MAE 2.657 for synergy, and Spearman 0.331 and MAE 6.960 for killing; the corresponding median baseline MAEs were 2.876 and 7.968. These are development estimates, not independent test performance: numerous model classes and settings were explored on this small dataset. Individual fixed-fold Spearman values varied widely, including negative values.

# Limitations

There are only 46 observed pair outcomes and few lines per lineage. Correlations are noisy, feature selection among 1,000 expression variables is unstable, and the model cannot reliably identify individual mechanisms or predict unusually extreme responses. The outcome-dependent other-pair summaries are correlated with killing but are unavailable for held-out lines, so their predicted values add uncertainty. The melphalan proxy model assumes relationships learned on the measured lines transfer to targets. This is a ranking and point-estimation model, not a causal biomarker analysis. Source, imputation and proxy flags in the cell features are provenance information, not evidence of observed absence; missing expression is imputed rather than interpreted as zero. All listed targets have cellminer expression with no expression-imputation flag and no DepMap proxy flag, but expression and other molecular sources may still be noisy or differ across lines.
