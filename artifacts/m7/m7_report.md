# M7: held-out tests of the agent's frozen predictions (`runs/m8_agent_v3`)

Pre-registered in `docs/project-notes/m6-decisions.md` D-23 (design §9). Held-out lines: 11, never shown to the agent. Per prediction: at least 8 lines and 3 per side, one-sided Mann-Whitney, BH 10%. Pooled per hypothesis: mean within-pair AUROC, exact permutation over line subsets (at least 20), BH 10%. Null (a): 200 random rules with the same number of terms; null (b): the best single-term rule mined from the campaign's revealed rows for the same pairs.

## 1. Per-prediction score (design §9, primary)

| selector | target | n | testable | confirmed | auroc_median | frac_testable | frac_confirmed_of_testable |
|:--|:--|:--|:--|:--|:--|:--|:--|
| agent | inh | 1753 | 0 | 0 | – | 0.00 | – |
| agent | syn | 1242 | 0 | 0 | – | 0.00 | – |
| agent_masked | inh | 401 | 12 | 0 | 0.69 | 0.03 | 0.00 |
| agent_masked | syn | 243 | 0 | 0 | – | 0.00 | – |
| agent_no_lit | inh | 1413 | 0 | 0 | – | 0.00 | – |
| agent_no_lit | syn | 1463 | 27 | 0 | 0.46 | 0.02 | 0.00 |
| agent_single_hyp | inh | 1630 | 0 | 0 | – | 0.00 | – |
| agent_single_hyp | syn | 1349 | 31 | 0 | 0.33 | 0.02 | 0.00 |


Why predictions were untestable:

| reason | n |
|:--|:--|
| fewer than 3 lines on a side | 9412 |
| fewer than 8 lines | 8 |
| pair not measured on held-out lines | 4 |


By rule (top 15):

| rule | n | testable | confirmed | auroc_median | frac_testable | frac_confirmed_of_testable |
|:--|:--|:--|:--|:--|:--|:--|
| lineage == Lymphoid | 3115 | 0 | 0 | – | 0.00 | – |
| lineage == Myeloid | 1599 | 0 | 0 | – | 0.00 | – |
| lineage == Lung | 1002 | 0 | 0 | – | 0.00 | – |
| lineage == Breast | 840 | 0 | 0 | – | 0.00 | – |
| lineage == CNS/Brain | 551 | 0 | 0 | – | 0.00 | – |
| lineage == Bowel | 531 | 0 | 0 | – | 0.00 | – |
| lineage == Kidney | 507 | 0 | 0 | – | 0.00 | – |
| lineage == Prostate | 496 | 0 | 0 | – | 0.00 | – |
| lineage == Ovary/Fallopian Tube | 301 | 0 | 0 | – | 0.00 | – |
| lineage == Skin | 204 | 0 | 0 | – | 0.00 | – |
| lineage == lung | 60 | 0 | 0 | – | 0.00 | – |
| lineage == prostate | 52 | 0 | 0 | – | 0.00 | – |
| lineage == lymphoid | 46 | 0 | 0 | – | 0.00 | – |
| EGFR_expr == high | 32 | 31 | 0 | 0.33 | 0.97 | 0.00 |
| TP53_mut == 1 | 31 | 31 | 0 | 0.54 | 1.00 | 0.00 |


By explanation level:

| level | n | testable | confirmed | auroc_median | frac_testable | frac_confirmed_of_testable |
|:--|:--|:--|:--|:--|:--|:--|
| cross_cancer | 68 | 0 | 0 | – | 0.00 | – |
| mechanistic | 9426 | 70 | 0 | 0.44 | 0.01 | 0.00 |


By pair fame:

| fame | n | testable | confirmed | auroc_median | frac_testable | frac_confirmed_of_testable |
|:--|:--|:--|:--|:--|:--|:--|
| famous | 4837 | 28 | 0 | 0.46 | 0.01 | 0.00 |
| middle | 3651 | 36 | 0 | 0.48 | 0.01 | 0.00 |
| obscure | 1006 | 6 | 0 | 0.37 | 0.01 | 0.00 |


Testable predictions: median AUROC 0.44; median percentile among random rules 0.40 (0.5 = no better than a random rule).

## 2. Pooled score per hypothesis (D-23)

| selector | target | n | testable | confirmed | auroc_median | frac_testable | frac_confirmed_of_testable |
|:--|:--|:--|:--|:--|:--|:--|:--|
| agent | inh | 335 | 35 | 0 | 0.53 | 0.10 | 0.00 |
| agent | syn | 292 | 71 | 0 | 0.46 | 0.24 | 0.00 |
| agent_masked | inh | 318 | 14 | 0 | 0.63 | 0.04 | 0.00 |
| agent_masked | syn | 189 | 24 | 0 | 0.51 | 0.13 | 0.00 |
| agent_no_lit | inh | 333 | 29 | 0 | 0.49 | 0.09 | 0.00 |
| agent_no_lit | syn | 305 | 77 | 0 | 0.47 | 0.25 | 0.00 |
| agent_single_hyp | inh | 349 | 30 | 0 | 0.56 | 0.09 | 0.00 |
| agent_single_hyp | syn | 264 | 81 | 0 | 0.46 | 0.31 | 0.00 |


By explanation level:

| level | n | testable | confirmed | auroc_median | frac_testable | frac_confirmed_of_testable |
|:--|:--|:--|:--|:--|:--|:--|
| cross_cancer | 137 | 2 | 0 | 0.44 | 0.01 | 0.00 |
| mechanistic | 2225 | 359 | 0 | 0.48 | 0.16 | 0.00 |
| statistical | 23 | 0 | 0 | – | 0.00 | – |


By pair fame (`mixed` = pairs from several groups):

| fame | n | testable | confirmed | auroc_median | frac_testable | frac_confirmed_of_testable |
|:--|:--|:--|:--|:--|:--|:--|
| famous | 439 | 60 | 0 | 0.45 | 0.14 | 0.00 |
| middle | 362 | 48 | 0 | 0.49 | 0.13 | 0.00 |
| mixed | 1331 | 247 | 0 | 0.49 | 0.19 | 0.00 |
| obscure | 113 | 6 | 0 | 0.39 | 0.05 | 0.00 |
| – | 140 | 0 | 0 | – | 0.00 | – |


Why hypotheses were untestable:

| reason | n |
|:--|:--|
| fewer than 20 line subsets | 1364 |
| no frozen prediction | 140 |
| no held-out line on one side | 520 |


Against the nulls (testable hypotheses):

- median AUROC 0.48; null (a) mean 0.52, median percentile among random rules 0.39;
- null (b) mined rule scored on held-out: median AUROC 0.49; hypothesis beats it in 123 of 236 (design §9: a mechanistic prediction is only interesting if it beats (b));
- confirmed at BH 10%: 0 of 361.

## 3. Hits by the level of the hypothesis a pick cited (H85)

`none` = a pick that cited no hypothesis (`bo_ucb` slots and top-ups).

| selector | source | level | n_picks | n_hits | hit_rate |
|:--|:--|:--|:--|:--|:--|
| agent | llm | cross_cancer | 340 | 62 | 0.18 |
| agent | llm | mechanistic | 2625 | 897 | 0.34 |
| agent | llm | statistical | 19 | 0 | 0.00 |
| agent | model | none | 3200 | 1636 | 0.51 |
| agent | topup | none | 216 | 84 | 0.39 |
| agent_masked | llm | cross_cancer | 122 | 41 | 0.34 |
| agent_masked | llm | mechanistic | 1541 | 690 | 0.45 |
| agent_masked | llm | statistical | 50 | 25 | 0.50 |
| agent_masked | model | none | 3200 | 1644 | 0.51 |
| agent_masked | topup | none | 1487 | 455 | 0.31 |
| agent_no_lit | llm | cross_cancer | 117 | 5 | 0.04 |
| agent_no_lit | llm | mechanistic | 2911 | 932 | 0.32 |
| agent_no_lit | llm | statistical | 14 | 0 | 0.00 |
| agent_no_lit | model | none | 3200 | 1609 | 0.50 |
| agent_no_lit | topup | none | 158 | 47 | 0.30 |
| agent_single_hyp | llm | cross_cancer | 173 | 64 | 0.37 |
| agent_single_hyp | llm | mechanistic | 2720 | 829 | 0.30 |
| agent_single_hyp | llm | statistical | 4 | 0 | 0.00 |
| agent_single_hyp | model | none | 3200 | 1679 | 0.52 |
| agent_single_hyp | topup | none | 303 | 87 | 0.29 |

