# Approach

The target lines have no outcome-derived response summaries. The predictor uses only their molecular features and fits everything anew on the supplied training lines. For synergy it averages two- and four-nearest neighbors using standardized expression, blending the neighbors' observed pair synergies and their fluorouracil other-pair mean synergies with a ridge model trained on unstandardized expression and pair synergy. The predicted deviations are shrunk toward the training pair median. The other-pair averages are used only as training labels, never as target inputs.

For killing it averages models trained on mutation indicators and copy number: a 15-neighbor regressor, a highly regularized extra-trees model, ridge regression, and an elastic net trained on the fluorouracil other-pair killing mean. Predictions are centered on the training pair median. Missing numerical features are median-imputed from the training fold; standardization is also learned from that fold. Hydroxyurea summaries were inspected but not used in the final model.

# Validation

On the taskkit five fixed folds (which remove each validation line from the pair table and both drug summaries), mean per-fold Spearman and MAE were 0.517 and 5.87 for synergy, and 0.469 and 9.03 for killing. Fold-level correlations varied considerably: synergy -0.12 to 0.90 and killing 0.23 to 0.73. Experiments also compared regularized regression, expression neighbors, tree ensembles, feature selection and biological-gene subsets over three sets of five training-only folds; the selected ensembles generally improved stability compared with individual models. These validation scores are exploratory, not unbiased estimates, because model choices were made using the same visible data.

# Limitations

Only 46 pair-measured lines are available, so ranks and hyperparameter choices are unstable. Selected gene expression columns cover only part of the relevant drug biology. The models exploit correlations and do not establish molecular mechanisms. The mean other-pair scores are imperfect proxies for pair response. Source, identity and imputation flags are not interpreted as biological absence; features derived from proxies or imputations carry additional uncertainty, and the median imputer does not fully represent that uncertainty. Shrinkage limits extreme predictions, which may underpredict unusually sensitive or antagonistic lines. Accuracy on unseen targets is unknown.
