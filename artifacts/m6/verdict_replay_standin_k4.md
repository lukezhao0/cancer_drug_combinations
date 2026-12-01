# Verdict replay on baseline reveals (M6 Step 4 gate; H2, H11)

Source: `runs/endpoint_cap5/exp6_capped`, target `syn`, seeds [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]; 3200 picks (320-320 per campaign). Made by `scripts/verdict_replay.py`.

## The picks against the GP's prediction made before them

| Quantity | Value |
|:--|--:|
| mean z = (y - mean) / std | +0.030 |
| sd of z (1 if calibrated) | 1.209 |
| share \|z\| > 2 (about 0.046 if calibrated) | 0.093 |
| share z >= +1 / z <= -1 (0.159 each if calibrated) | 0.165 / 0.149 |
| hit rate of the picks | 0.225 |
| mean predicted value vs mean measured value | 4.19 vs 4.40 |
| median noise std / predictive std | 4.70 / 6.16 |

## H2: the reference median

| Seed | seed-set median | revealed-history median at round 10 | at the last round |
|--:|--:|--:|--:|
| 0 | -0.41 | 2.16 | 3.50 |
| 1 | -1.86 | 0.89 | 2.96 |
| 2 | 1.30 | 1.09 | 1.98 |
| 3 | 0.52 | 3.78 | 4.83 |
| 4 | 1.09 | 0.54 | 1.11 |
| 5 | -0.29 | -0.25 | 1.07 |
| 6 | -0.55 | 0.93 | 1.44 |
| 7 | 0.40 | 1.33 | 2.03 |
| 8 | 0.56 | 1.00 | 1.40 |
| 9 | -0.75 | 1.95 | 2.87 |

Hit threshold: 9.2989.

## Verdict shares (each pick given the expectation in the column)

| z0 | expected | basis | supports | refutes | neutral |
|--:|:--|:--|--:|--:|--:|
| 0.5 | hit | residual | 0.286 | 0.299 | 0.415 |
| - | hit | absolute | 0.225 | 0.609 | 0.165 |
| 0.5 | hit | agree | 0.177 | 0.274 | 0.549 |
| 0.5 | hit | per_expectation | 0.177 | 0.274 | 0.549 |
| 0.5 | above_median | residual | 0.286 | 0.299 | 0.415 |
| - | above_median | absolute | 0.671 | 0.107 | 0.222 |
| 0.5 | above_median | agree | 0.286 | 0.104 | 0.610 |
| 0.5 | above_median | per_expectation | 0.286 | 0.299 | 0.415 |
| 0.5 | below_median | residual | 0.299 | 0.286 | 0.415 |
| - | below_median | absolute | 0.329 | 0.400 | 0.272 |
| 0.5 | below_median | agree | 0.223 | 0.265 | 0.512 |
| 0.5 | below_median | per_expectation | 0.299 | 0.286 | 0.415 |
| 1 | hit | residual | 0.165 | 0.149 | 0.685 |
| 1 | hit | agree | 0.139 | 0.140 | 0.720 |
| 1 | hit | per_expectation | 0.139 | 0.140 | 0.720 |
| 1 | above_median | residual | 0.165 | 0.149 | 0.685 |
| 1 | above_median | agree | 0.165 | 0.082 | 0.753 |
| 1 | above_median | per_expectation | 0.165 | 0.149 | 0.685 |
| 1 | below_median | residual | 0.149 | 0.165 | 0.685 |
| 1 | below_median | agree | 0.123 | 0.165 | 0.712 |
| 1 | below_median | per_expectation | 0.149 | 0.165 | 0.685 |
| 1.5 | hit | residual | 0.094 | 0.070 | 0.836 |
| 1.5 | hit | agree | 0.092 | 0.068 | 0.840 |
| 1.5 | hit | per_expectation | 0.092 | 0.068 | 0.840 |
| 1.5 | above_median | residual | 0.094 | 0.070 | 0.836 |
| 1.5 | above_median | agree | 0.094 | 0.051 | 0.855 |
| 1.5 | above_median | per_expectation | 0.094 | 0.070 | 0.836 |
| 1.5 | below_median | residual | 0.070 | 0.094 | 0.836 |
| 1.5 | below_median | agree | 0.064 | 0.094 | 0.842 |
| 1.5 | below_median | per_expectation | 0.070 | 0.094 | 0.836 |

Reading: a basis whose neutral share is near 1 carries no signal. Under the residual basis, a supports share well below the refutes share at the same z0 is the winner's curse (mean z < 0). These baseline picks have no hypothesis behind them, so each share is what a hypothesis with no skill collects by chance (H19, H30).

## Chance rates for the agent's config (`no_skill_rates`, H30)

Per basis and z0, the supports and refutes shares above, in the form `AgentConfig.no_skill_rates` takes. Copy the block of the basis and `verdict_z` the team chooses (O-6) into the agent config.

`verdict_basis: residual`, `verdict_z: 0.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.286, refutes: 0.299}
  above_median: {supports: 0.286, refutes: 0.299}
  below_median: {supports: 0.299, refutes: 0.286}
```

`verdict_basis: absolute`, `verdict_z: 0.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.225, refutes: 0.609}
  above_median: {supports: 0.671, refutes: 0.107}
  below_median: {supports: 0.329, refutes: 0.400}
```

`verdict_basis: agree`, `verdict_z: 0.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.177, refutes: 0.274}
  above_median: {supports: 0.286, refutes: 0.104}
  below_median: {supports: 0.223, refutes: 0.265}
```

`verdict_basis: per_expectation`, `verdict_z: 0.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.177, refutes: 0.274}
  above_median: {supports: 0.286, refutes: 0.299}
  below_median: {supports: 0.299, refutes: 0.286}
```

`verdict_basis: residual`, `verdict_z: 1`:

```yaml
no_skill_rates:
  hit: {supports: 0.165, refutes: 0.149}
  above_median: {supports: 0.165, refutes: 0.149}
  below_median: {supports: 0.149, refutes: 0.165}
```

`verdict_basis: absolute`, `verdict_z: 1`:

```yaml
no_skill_rates:
  hit: {supports: 0.225, refutes: 0.609}
  above_median: {supports: 0.671, refutes: 0.107}
  below_median: {supports: 0.329, refutes: 0.400}
```

`verdict_basis: agree`, `verdict_z: 1`:

```yaml
no_skill_rates:
  hit: {supports: 0.139, refutes: 0.140}
  above_median: {supports: 0.165, refutes: 0.082}
  below_median: {supports: 0.123, refutes: 0.165}
```

`verdict_basis: per_expectation`, `verdict_z: 1`:

```yaml
no_skill_rates:
  hit: {supports: 0.139, refutes: 0.140}
  above_median: {supports: 0.165, refutes: 0.149}
  below_median: {supports: 0.149, refutes: 0.165}
```

`verdict_basis: residual`, `verdict_z: 1.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.094, refutes: 0.070}
  above_median: {supports: 0.094, refutes: 0.070}
  below_median: {supports: 0.070, refutes: 0.094}
```

`verdict_basis: absolute`, `verdict_z: 1.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.225, refutes: 0.609}
  above_median: {supports: 0.671, refutes: 0.107}
  below_median: {supports: 0.329, refutes: 0.400}
```

`verdict_basis: agree`, `verdict_z: 1.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.092, refutes: 0.068}
  above_median: {supports: 0.094, refutes: 0.051}
  below_median: {supports: 0.064, refutes: 0.094}
```

`verdict_basis: per_expectation`, `verdict_z: 1.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.092, refutes: 0.068}
  above_median: {supports: 0.094, refutes: 0.070}
  below_median: {supports: 0.070, refutes: 0.094}
```
