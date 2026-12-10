# Approach

The predictor uses the available 46 pair measurements and outcome-free expression measurements. Expression columns are centered using training-line means; missing entries, if present, are filled using training-line means. A second representation divides each centered expression column by the square root of its training standard deviation, floored at 0.5. All preprocessing and fitting are repeated inside each validation fold.

The target lines do not have response summaries, so I first model the four drug-specific other-pair summaries (synergy and CSS for each drug) from expression. A ridge regression maps those summaries to the observed pair outcomes. This mapping is trained on the observed summaries for training lines and applied to *predicted* summaries for target lines. For synergy, an ensemble averages kernel ridge prediction of all summaries, separate outcome-guided expression screening followed by kernel ridge, and extremely randomized trees. The selected genes for each summary are determined only from the training fold. For killing, the ensemble averages two partial least-squares auxiliary-summary models, a direct partial least-squares pair-outcome model, and a kernel ridge auxiliary-summary model. The ridge and PLS models are intentionally regularized or low dimensional for the small sample size. All four auxiliary summaries are removed from validation lines, and no target outcomes are used.

# Validation

The supplied five-fold validation, in which all outcome-derived information is withheld for each validation line, gave:

| Endpoint | Mean fold Spearman | Mean fold MAE |
|---|---:|---:|
| Synergy | 0.322 | 4.33 |
| Killing | 0.402 | 13.40 |

Single-fold correlations were variable: synergy ranged from -0.04 to 0.58 and killing from 0.02 to 0.60. A separate 10-repeat, five-fold analysis of a closely related ensemble yielded approximately 0.19 and 4.42 for synergy and 0.33 and 14.06 for killing. These are development results, not unbiased estimates: several model variants were compared on the same small training set, including the fixed folds. In particular, synergy performance is uncertain.

# Limitations

Only 46 training lines and 1,000 expression columns are available, so correlations and selected features are unstable and may reflect tissue identity or unrelated biological variation, not causal mechanisms. The auxiliary response regression is fitted to measured training summaries but receives noisy predicted summaries at inference, so shrinkage and calibration may differ between training and targets. Expression sources include an imputed training line; mutation features can derive from parent or proxy lines, though the predictor does not use mutation features. This is a ranking and point-prediction model, not a mechanistic or clinical claim; predictions for individual lines may be substantially wrong.
