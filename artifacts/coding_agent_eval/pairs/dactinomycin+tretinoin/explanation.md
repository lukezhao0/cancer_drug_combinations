# Dactinomycin + tretinoin predictions

## Method

The predictor fits all components afresh from the supplied input directory. It uses expression features (with training-column mean imputation and fold-specific scaling) to estimate outcomes for lines without observed response summaries. It deliberately excludes requested targets from response-summary training.

The synergy prediction averages five ridge-based estimates: two models using expression features most associated with tretinoin other-pair killing; an all-expression ridge model; and two transfer models. In each transfer model, expression first predicts the two drugs' other-pair synergy and killing summaries, and a regularized model then maps those four predicted summaries to the pair outcome. The average is mildly expanded about the training pair mean.

The killing prediction averages ridge models using expression features associated with dactinomycin other-pair responses, an all-expression model, and transfer estimates. It is blended with a broad expression-neighborhood average, then centered at the pair-training median to reduce sensitivity to the skewed killing distribution. All feature selection and training are repeated within a validation fold; auxiliary measurements of held-out lines are not used.

## Validation

The taskkit fixed five-fold validation (43 measured pair lines) gives mean per-fold Spearman and MAE:

| Outcome | Spearman | MAE |
|---|---:|---:|
| synergy | 0.521 | 6.95 |
| killing | 0.335 | 14.67 |

Mean per-fold correlations vary substantially: synergy 0.071–0.952 and killing 0.024–0.583. In six repeated random five-fold partitions, a closely corresponding ensemble obtained mean correlations of approximately 0.40 and 0.19 and MAEs of about 6.6 and 14.3, respectively. As a rough comparison, a training-median constant had MAEs of 7.37 and 14.63 in the fixed folds and cannot rank lines. These experiments informed model and calibration choices; their reported scores are therefore development estimates rather than unbiased generalization estimates.

## Limitations

There are only 43 pair measurements, and within-lineage responses are variable. Other-pair summaries are not available on target lines; they are predicted imperfectly from expression, rather than observed, and need not equal either drug's single-agent response. Killing rankings in particular were weak and unstable across partitions. The feature selection is associative, not a causal or mechanistic claim. Proxy, imputed, and missing molecular measurements may reduce reliability; missing expression is imputed rather than interpreted as zero. Predictions are conservative and uncertainty is not represented by the two requested point values.
