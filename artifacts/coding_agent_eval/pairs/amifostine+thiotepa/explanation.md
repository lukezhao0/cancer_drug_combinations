# Approach

The predictor fits on the pair's visible lines only and takes all expression features from `cells.json`. It imputes each gene using the training-line mean, centers it, and divides by the training standard deviation floored at 1 log-expression unit. The final ensemble combines separate partial least-squares regressions (eight components for synergy; three and five for killing) with a regularized linear kernel regression. A smaller component selects genes by their associations with available other-pair summary outcomes (amifostine synergy or thiotepa killing) and fits kernel regression on the selected genes. Other-pair data are used only for feature selection, never as if observed for the target lines. Target-line summaries are excluded even if supplied, matching the validation setting. Final killing estimates are capped at -5 and 60 to limit extrapolation.

# Validation

The provided five-fold validation removes each held-out line from both the pair outcomes and drug-specific summaries. All preprocessing and feature selection are refitted inside each fold. Mean fold Spearman/MAE was 0.422/2.53 for synergy and 0.340/11.15 for killing. Individual fold correlations ranged from -0.10 to 0.83 for synergy and -0.27 to 0.78 for killing. Exploration also used ten additional random five-fold splits. For instance, expression PLS with the same scaling achieved approximately 0.55/2.40 for synergy (eight components) and 0.34/11.04 for killing (three components), averaged over those extra folds. Multiple candidates were explored, so these development scores are optimistic and not an independent performance estimate.

# Limitations

The training panel contains only 43 pair measurements, with substantial noise, tissue imbalances, and few hematologic lines. Rank and absolute values, especially extrapolations to very sensitive lines, are uncertain. Expression-based associations are not causal. Some cell features may originate from proxies or imputed profiles; these provenance flags do not establish equivalence to the tested material. The model does not assume that missing molecular values indicate absence. No target pair outcomes were used.
