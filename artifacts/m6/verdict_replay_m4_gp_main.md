# Verdict replay on baseline reveals (M6 Step 4 gate; H2, H11)

Source: `runs/m4_gp_main`, target `syn`, seeds [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]; 3200 picks (320-320 per campaign). Made by `scripts/verdict_replay.py`.

## The picks against the GP's prediction made before them

| Quantity | Value |
|:--|--:|
| mean z = (y - mean) / std | -0.006 |
| sd of z (1 if calibrated) | 1.260 |
| share \|z\| > 2 (about 0.046 if calibrated) | 0.102 |
| share z >= +1 / z <= -1 (0.159 each if calibrated) | 0.171 / 0.177 |
| hit rate of the picks | 0.369 |
| mean predicted value vs mean measured value | 7.73 vs 7.75 |
| median noise std / predictive std | 5.20 / 6.20 |

## H2: the reference median

| Seed | seed-set median | revealed-history median at round 10 | at the last round |
|--:|--:|--:|--:|
| 0 | -0.41 | 15.12 | 17.23 |
| 1 | -1.86 | 1.01 | 1.10 |
| 2 | 1.30 | 3.00 | 3.36 |
| 3 | 0.52 | 5.48 | 11.69 |
| 4 | 1.09 | 2.60 | 5.00 |
| 5 | -0.29 | 4.35 | 9.22 |
| 6 | -0.55 | 1.81 | 1.94 |
| 7 | 0.40 | 2.02 | 2.94 |
| 8 | 0.56 | 1.83 | 4.05 |
| 9 | -0.75 | 2.74 | 5.36 |

Hit threshold: 9.2989.

## Verdict shares (each pick given the expectation in the column)

| z0 | expected | basis | supports | refutes | neutral |
|--:|:--|:--|--:|--:|--:|
| 0.5 | hit | residual | 0.290 | 0.328 | 0.383 |
| - | hit | absolute | 0.369 | 0.451 | 0.180 |
| 0.5 | hit | agree | 0.227 | 0.249 | 0.524 |
| 0.5 | above_median | residual | 0.290 | 0.328 | 0.383 |
| - | above_median | absolute | 0.803 | 0.062 | 0.134 |
| 0.5 | above_median | agree | 0.290 | 0.062 | 0.648 |
| 1 | hit | residual | 0.171 | 0.177 | 0.652 |
| 1 | hit | agree | 0.161 | 0.143 | 0.696 |
| 1 | above_median | residual | 0.171 | 0.177 | 0.652 |
| 1 | above_median | agree | 0.171 | 0.057 | 0.773 |
| 1.5 | hit | residual | 0.103 | 0.087 | 0.809 |
| 1.5 | hit | agree | 0.103 | 0.077 | 0.820 |
| 1.5 | above_median | residual | 0.103 | 0.087 | 0.809 |
| 1.5 | above_median | agree | 0.103 | 0.048 | 0.848 |

Reading: a basis whose neutral share is near 1 carries no signal. Under the residual basis, a supports share well below the refutes share at the same z0 is the winner's curse (mean z < 0).
