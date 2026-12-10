# THALIDOMIDE + BENDAMUSTINE prediction

The predictor fits pair-specific models using only the pair outcomes in the supplied input directory. It uses the cell feature table for training and requested target lines. Other-pair drug summaries are not available for the requested targets, and are also removed from validation lines, so they are not used as predictors. All preprocessing is fitted within the available training subset.

* Synergy: clip the training responses to [-6, 6] to reduce sensitivity to outliers. Combine 75% of a ridge regression on lineage indicators (alpha 1) with 25% of an Extra Trees regression on the 1,000 expression features (250 trees, minimum leaf size 5). This shrinks tissue effects and uses expression to distinguish lines within tissues.
* Killing: clip training responses to [-6, 6]. Predict with 70% ridge regression on the first five expression principal components (alpha 100) and 30% the mean response of the ten nearest training lines by unscaled expression distance. Expression values are log2(FPKM+1); missing entries are imputed using training medians. Predictions retain the pair-specific scale, which is much lower in the visible data than the global panel summary.

## Validation

The taskkit fixed five-fold evaluation, which removes each held-out line from all outcome-derived inputs, gives mean per-fold Spearman 0.533 and MAE 2.284 for synergy, and Spearman 0.143 and MAE 2.268 for killing. The fold correlations range from 0.317 to 0.850 for synergy and from -0.450 to 0.867 for killing. A median-only predictor gives mean MAE 2.519 and 2.319, respectively, and zero rank correlations. A simpler lineage-only synergy and PCA-only killing model gives correlations 0.539 and 0.160 and MAEs 2.298 and 2.311. Exploratory comparisons also tested mutation/copy-number ridge, neighbor models, random trees, PCA and partial least squares across the fixed folds and additional training-only random splits. Lineage synergy was fairly stable, whereas killing predictions were weak and split-dependent. The fixed-fold evaluation was used for model development and is therefore optimistic rather than an independent test.

## Limitations

Only 45 pair measurements are visible, often with just a few examples per lineage; association with tissue or expression need not be causal. Some feature records have imputation, parent-derived mutation, or proxy annotations. The model does not interpret missing or parent-derived molecular values as causal mutation evidence; it only uses lineage and expression, and imputed expression can make lines artificially similar. Several individual outcomes are outliers, and clipping intentionally limits extremes. Killing accuracy and ranking are especially uncertain. There is no target-outcome feedback.
