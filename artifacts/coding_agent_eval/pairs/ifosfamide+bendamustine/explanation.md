# Approach

The 45 visible pair outcomes have much lower killing than the overall panel summary, so the model is calibrated to this pair rather than the panel. I used the cell mutation and copy-number columns, standardized using training lines only, and a same-lineage indicator. Missing numerical features are mean-imputed from training lines. The predictor never assumes a missing mutation or copy-number value is an observed zero.

Drug-specific other-pair summaries are available only on training lines, not on the target or held-out lines. A regularized linear kernel predicts their four synergy/killing summary values from mutation and copy-number features (and, in a second variant, lineage). A second ridge regression uses the training summaries to predict pair outcomes; its test-time inputs are the inferred summaries, not held-out measured summaries. Synergy is a 70/30 ensemble of the two proxy variants. Killing averages the lineage-augmented proxy model with a direct, strongly regularized mutation/copy-number kernel regression on the pair outcomes. This two-stage approach leverages the auxiliary summaries while avoiding their use on evaluation lines.

# Validation

In the provided five-fold validation, after removal of both pair and drug-specific outcomes on held-out lines, mean fold Spearman and MAE were 0.310 and 2.821 for synergy, and 0.310 and 1.880 for killing. In an additional ten repeated random five-fold splits, the same model obtained average fold Spearman/MAE of approximately 0.217/2.889 for synergy and 0.260/1.923 for killing. These are development results, not an unbiased estimate after selection; multiple candidate models and parameterizations were examined. A constant training-mean predictor had five-fold MAE 3.015 for synergy and 1.960 for killing, and no ranking ability.

# Limitations

The training sample is small, and validation results vary substantially by fold. Predicted auxiliary responses are noisy; their relationships with pair outcomes are not necessarily causal. Mutation/copy-number information can come from different sources or proxies, and expression may be imputed; such features should not be interpreted as certain direct measurements or mechanistic evidence. The model shrinks toward the pair-specific mean and may miss extreme responses or transfer poorly to held-out lineages. There is no access to target outcomes or final-test accuracy.
