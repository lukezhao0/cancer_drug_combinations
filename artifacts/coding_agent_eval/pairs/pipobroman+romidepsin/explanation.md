# PIPOBROMAN + ROMIDEPSIN prediction

I model the 46 measured pair outcomes from cell-line expression. The 1,000 processed expression columns are median-imputed using training lines only, then centered on the training mean. The synergy labels are winsorized to [-8, 8] to limit the effect of an extreme observed value. Predictions average:

* Synergy: 65% Gaussian expression-kernel ridge regression using per-gene training standardization with a 0.5 standard-deviation floor (ridge 0.1), and 35% linear kernel ridge regression on the 100 expression features most correlated with training synergy (ridge 10).
* Killing: 35% Gaussian expression-kernel ridge regression on centered, unscaled expression (ridge 1); 35% linear kernel ridge regression on the 100 training features most correlated with killing (ridge 10); and 30% extra-trees regression with a leaf size of 8.

For Gaussian kernels the bandwidth is the median squared training distance. Kernel regressions fit an unpenalized mean. Feature selection, centering, imputation, kernel bandwidth, and model fitting are recomputed within each training fold. The resulting predictions are deliberately shrunk toward the pair's own training distribution, not the heterogeneous all-pair panel distribution.

## Validation and model choice

The supplied five-fold utility removes held-out lines from both pair outcomes and drug-specific response summaries. The final blend obtains mean fold Spearman 0.256 and MAE 2.642 for synergy, and Spearman 0.360 and MAE 13.633 for killing. Fold synergy correlations ranged from -0.018 to 0.800, and killing correlations from 0.167 to 0.650.

I compared expression-kernel regressions, training-selected features, extra trees, and lineage kernels, including four additional repeated five-fold splits. On these 25 folds, a standardized expression RBF model gave synergy rho 0.164 and MAE 2.686; a 100-feature expression model gave killing rho 0.436 and MAE 13.55, and the unscaled RBF gave killing rho 0.472 and MAE 13.91. Results vary substantially with folds. I also tested predicting each drug's other-pair response summaries from expression and then mapping them to pair outcomes. These did not consistently improve killing error or synergy error, so the final model does not use them; the actual target-line drug summaries are absent. Model and blend choices were informed by the same visible folds, so these figures are exploratory, optimistic selection estimates rather than independent test performance.

## Limitations and provenance

There are only 46 labeled lines, some outcomes are extreme, and the target ranks are uncertain. Small validation folds make Spearman especially noisy; expression associations need not be causal. All requested target expression profiles are reported as non-imputed CellMiner expression. One training line (SR) has imputed expression, and HL-60(TB) has a DepMap proxy flag; these are retained rather than treated as direct measurements from another source. Mutation and copy-number variables are not used, avoiding the need to interpret their missingness as absence. The model cannot directly use any target-line drug-response data and may fail under distribution shift or for strong interactions not predictable from expression. Shrinkage will underestimate genuinely extreme outcomes.
