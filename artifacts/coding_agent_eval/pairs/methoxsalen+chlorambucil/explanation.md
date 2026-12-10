# Prediction approach

The predictor trains only on the input directory supplied at invocation and predicts every requested line. The 46 measured pair lines are joined to their molecular features by accession. Missing numeric features are median-imputed using training lines only, and standardized with training-line means and scales. There are 1,000 expression columns plus mutation and copy-number features. This makes the problem substantially underdetermined.

For synergy, the prediction is the equally weighted mean of (1) an Extra Trees regressor with 300 trees and a minimum leaf size of five, using expression, and (2) a strongly regularized ridge regression using mutation and copy number. For killing, a ridge regression is fitted using the 10 expression features most associated with the pair outcome within the training set, averaging ridge penalties 50 and 100. A 25% contribution comes from a second expression model trained on chlorambucil other-pair mean killing and translated to pair killing using a training-only linear ridge calibration. Other-pair summaries are not assumed available for targets. If there are insufficient auxiliary training values, only the direct model is used.

## Validation

In the supplied five-fold validation, mean per-fold Spearman correlations were 0.441 for synergy and 0.345 for killing; mean per-fold MAEs were 3.739 and 10.750, respectively. Fold correlations varied substantially, from 0.28 to 0.70 for synergy and -0.05 to 0.68 for killing. The training-only baseline using the training mean predicted MAEs of approximately 4.02 and 13.03, with no within-fold ranking. Five repeated random five-fold experiments, which were also used to choose models and blend weights, gave average correlations approximately 0.25 for synergy and 0.44 for killing and pooled MAEs about 4.02 and 10.68. Model selection was not nested, so all these development estimates may be optimistic.

## Limitations

This is a small, noisy panel with limited lineage coverage, many more features than samples, and some extreme outcomes. Correlations and selected expression genes are unstable; a ranking should not be interpreted as a mechanistic claim. Auxiliary summaries concern different drug combinations, not target-line measurements. Molecular data carry source, proxy, imputation and missingness caveats, and missing mutations or copy number were imputed rather than interpreted as confirmed absence. Predictions are shrunk and cannot be expected to reproduce extreme killing or synergy values. No hidden-test outcomes were available.
