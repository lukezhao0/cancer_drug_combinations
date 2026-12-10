# Approach

The pair has 46 measured training lines. Both predictors use the 1,000 provided expression features. Missing expression is imputed with the training-line column median and features are centered using training lines only. Original log2 expression scales are retained. The normalized linear expression kernel is the inner product divided by the number of expression features.

For synergy, I use kernel ridge regression against the measured pair Bliss excess, with diagonal regularization 0.1 and a fitted intercept (training mean). For killing, I first use kernel ridge (regularization 0.5) to predict the training-only dexrazoxane other-pair average CSS for each new line. A one-variable ridge regression calibrated on measured pair CSS then converts this predicted drug summary to pair CSS. Other-pair summaries are not assumed to be available for target lines. The approach exploits the strong training correlation between dexrazoxane other-pair killing and the pair's killing, while remaining applicable to lines lacking observed summaries.

# Validation

The official five-fold held-out-line evaluation removes each validation line from both pair outcomes and drug-specific summaries. The mean fold Spearman correlations were 0.474 for synergy and 0.411 for killing; corresponding mean fold MAEs were 3.32 and 13.20. Killing Spearman ranged from -0.28 to 0.75 across folds, indicating substantial uncertainty. I also compared expression kernel models with standardized-expression kernels, lineage, copy-number and mutation features, extra trees, feature-selected regressions and alternative drug-summary proxy models. Across eight five-fold reshuffles, the unstandardized expression synergy kernel averaged approximately 0.47 Spearman and 3.25 MAE, and the dexrazoxane killing proxy using similar regularization averaged approximately 0.38 Spearman and 12.6 MAE. These experiments are model-selection data, not independent test estimates.

# Limitations

Training is small and partly lineage-structured; correlations can reflect tissue and dataset effects rather than drug mechanisms. Predictions of drug summaries add a second source of error, and the true other-pair summaries are not used on validation or target lines. Expression columns can be missing, imputed, or derived from proxies; such provenance limits precision. The validation scores are unstable, and the target distribution may differ from the training panel. No causal interpretation of expression weights or response is warranted.
