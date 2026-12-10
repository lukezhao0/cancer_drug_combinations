# Approach

The predictor uses only the supplied input directory and fits all transformations on the available training lines in each run. It predicts the two endpoints separately:

* **Synergy:** Predict each target's mean vinblastine synergy across other drug pairs from expression, with a blend of a strongly regularized ridge and an extra-trees model. Map this predicted auxiliary quantity to the pair's synergy using a regularized regression learned from training lines with both measurements, with a median residual shift. Blend this with a direct expression-to-pair extra-trees model. The extra training line that has other-pair summaries but no pair outcome can be used in the auxiliary molecular model. The drug summaries of a line being predicted are never needed.
* **Killing:** Blend a direct expression-to-pair extra-trees predictor with a lineage mean shrunk toward the pair-training median. Shift the direct model part partway toward the median to reduce sensitivity to extreme observations. This pair's observed CSS values are much lower than the overall panel summary, so the predictor uses the pair-specific distribution rather than the overall median.

Features are median-imputed using available training lines. Models use 1,000 expression columns, without assuming individual features are causal. Auxiliary everolimus summaries and mutation/copy-number features were inspected but did not improve validation sufficiently to include. Models are intentionally regularized in this small sample.

# Training-only validation

In the fixed five folds from `taskkit.py`, with held-out lines removed from both the pair outcomes and the drug-specific summaries, the final model obtained mean per-fold Spearman 0.220 and MAE 3.926 for synergy, and Spearman 0.271 and MAE 5.097 for killing. Across five additional shuffled five-fold splits (seeds 15–19), average Spearman/MAE were 0.301/3.776 for synergy and 0.309/5.249 for killing. The model and these experiments were developed on the same visible data; results are exploratory, not an unbiased estimate of performance. For context, a training-median constant on the fixed folds had MAE 4.029 for synergy and 5.568 for killing, with no ranking ability.

# Limitations

There are only 45 measured pair lines, and each validation fold has nine lines, so rank correlations are noisy and model selection may overfit. Mean other-pair summaries are indirect surrogate labels, not measurements of this combination. The lineage component assumes partial transfer between lines of the same tissue, which may fail for a specific target. Molecular measurements can include missing or imputed values and proxy-derived mutation/copy-number data; median imputation is not evidence of absent expression. Target-specific uncertainty is not quantified, and the predictions shrink toward central pair-specific values, so extreme responses may be missed.
