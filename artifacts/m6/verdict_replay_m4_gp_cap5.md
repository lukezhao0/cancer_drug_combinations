# Verdict replay on baseline reveals (M6 Step 4 gate; H2, H11)

Source: `runs/m4_gp_cap5`, target `syn`, seeds [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]; 3200 picks (320-320 per campaign). Made by `scripts/verdict_replay.py`.

## The picks against the GP's prediction made before them

| Quantity | Value |
|:--|--:|
| mean z = (y - mean) / std | +0.034 |
| sd of z (1 if calibrated) | 1.235 |
| share \|z\| > 2 (about 0.046 if calibrated) | 0.099 |
| share z >= +1 / z <= -1 (0.159 each if calibrated) | 0.188 / 0.163 |
| hit rate of the picks | 0.310 |
| mean predicted value vs mean measured value | 6.31 vs 6.55 |
| median noise std / predictive std | 5.13 / 6.51 |

## H2: the reference median

| Seed | seed-set median | revealed-history median at round 10 | at the last round |
|--:|--:|--:|--:|
| 0 | -0.41 | 6.73 | 6.47 |
| 1 | -1.86 | 1.14 | 2.31 |
| 2 | 1.30 | 2.83 | 2.82 |
| 3 | 0.52 | 5.38 | 7.92 |
| 4 | 1.09 | 2.85 | 2.94 |
| 5 | -0.29 | 2.25 | 4.62 |
| 6 | -0.55 | 1.08 | 2.17 |
| 7 | 0.40 | 2.10 | 3.80 |
| 8 | 0.56 | 1.63 | 4.74 |
| 9 | -0.75 | 2.51 | 5.66 |

Hit threshold: 9.2989.

## Verdict shares (each pick given the expectation in the column)

| z0 | expected | basis | supports | refutes | neutral |
|--:|:--|:--|--:|--:|--:|
| 0.5 | hit | residual | 0.300 | 0.322 | 0.378 |
| - | hit | absolute | 0.310 | 0.483 | 0.207 |
| 0.5 | hit | agree | 0.236 | 0.282 | 0.482 |
| 0.5 | hit | per_expectation | 0.236 | 0.282 | 0.482 |
| 0.5 | above_median | residual | 0.300 | 0.322 | 0.378 |
| - | above_median | absolute | 0.764 | 0.065 | 0.171 |
| 0.5 | above_median | agree | 0.300 | 0.065 | 0.636 |
| 0.5 | above_median | per_expectation | 0.300 | 0.322 | 0.378 |
| 0.5 | below_median | residual | 0.322 | 0.300 | 0.378 |
| - | below_median | absolute | 0.236 | 0.497 | 0.267 |
| 0.5 | below_median | agree | 0.203 | 0.292 | 0.505 |
| 0.5 | below_median | per_expectation | 0.322 | 0.300 | 0.378 |
| 1 | hit | residual | 0.188 | 0.163 | 0.649 |
| 1 | hit | agree | 0.176 | 0.148 | 0.676 |
| 1 | hit | per_expectation | 0.176 | 0.148 | 0.676 |
| 1 | above_median | residual | 0.188 | 0.163 | 0.649 |
| 1 | above_median | agree | 0.188 | 0.058 | 0.754 |
| 1 | above_median | per_expectation | 0.188 | 0.163 | 0.649 |
| 1 | below_median | residual | 0.163 | 0.188 | 0.649 |
| 1 | below_median | agree | 0.124 | 0.188 | 0.688 |
| 1 | below_median | per_expectation | 0.163 | 0.188 | 0.649 |
| 1.5 | hit | residual | 0.111 | 0.077 | 0.812 |
| 1.5 | hit | agree | 0.111 | 0.072 | 0.817 |
| 1.5 | hit | per_expectation | 0.111 | 0.072 | 0.817 |
| 1.5 | above_median | residual | 0.111 | 0.077 | 0.812 |
| 1.5 | above_median | agree | 0.111 | 0.046 | 0.843 |
| 1.5 | above_median | per_expectation | 0.111 | 0.077 | 0.812 |
| 1.5 | below_median | residual | 0.077 | 0.111 | 0.812 |
| 1.5 | below_median | agree | 0.065 | 0.111 | 0.824 |
| 1.5 | below_median | per_expectation | 0.077 | 0.111 | 0.812 |

Reading: a basis whose neutral share is near 1 carries no signal. Under the residual basis, a supports share well below the refutes share at the same z0 is the winner's curse (mean z < 0). These baseline picks have no hypothesis behind them, so each share is what a hypothesis with no skill collects by chance (H19, H30).

## Chance rates for the agent's config (`no_skill_rates`, H30)

Per basis and z0, the supports and refutes shares above, in the form `AgentConfig.no_skill_rates` takes. Copy the block of the basis and `verdict_z` the team chooses (O-6) into the agent config.

`verdict_basis: residual`, `verdict_z: 0.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.300, refutes: 0.322}
  above_median: {supports: 0.300, refutes: 0.322}
  below_median: {supports: 0.322, refutes: 0.300}
```

`verdict_basis: absolute`, `verdict_z: 0.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.310, refutes: 0.483}
  above_median: {supports: 0.764, refutes: 0.065}
  below_median: {supports: 0.236, refutes: 0.497}
```

`verdict_basis: agree`, `verdict_z: 0.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.236, refutes: 0.282}
  above_median: {supports: 0.300, refutes: 0.065}
  below_median: {supports: 0.203, refutes: 0.292}
```

`verdict_basis: per_expectation`, `verdict_z: 0.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.236, refutes: 0.282}
  above_median: {supports: 0.300, refutes: 0.322}
  below_median: {supports: 0.322, refutes: 0.300}
```

`verdict_basis: residual`, `verdict_z: 1`:

```yaml
no_skill_rates:
  hit: {supports: 0.188, refutes: 0.163}
  above_median: {supports: 0.188, refutes: 0.163}
  below_median: {supports: 0.163, refutes: 0.188}
```

`verdict_basis: absolute`, `verdict_z: 1`:

```yaml
no_skill_rates:
  hit: {supports: 0.310, refutes: 0.483}
  above_median: {supports: 0.764, refutes: 0.065}
  below_median: {supports: 0.236, refutes: 0.497}
```

`verdict_basis: agree`, `verdict_z: 1`:

```yaml
no_skill_rates:
  hit: {supports: 0.176, refutes: 0.148}
  above_median: {supports: 0.188, refutes: 0.058}
  below_median: {supports: 0.124, refutes: 0.188}
```

`verdict_basis: per_expectation`, `verdict_z: 1`:

```yaml
no_skill_rates:
  hit: {supports: 0.176, refutes: 0.148}
  above_median: {supports: 0.188, refutes: 0.163}
  below_median: {supports: 0.163, refutes: 0.188}
```

`verdict_basis: residual`, `verdict_z: 1.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.111, refutes: 0.077}
  above_median: {supports: 0.111, refutes: 0.077}
  below_median: {supports: 0.077, refutes: 0.111}
```

`verdict_basis: absolute`, `verdict_z: 1.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.310, refutes: 0.483}
  above_median: {supports: 0.764, refutes: 0.065}
  below_median: {supports: 0.236, refutes: 0.497}
```

`verdict_basis: agree`, `verdict_z: 1.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.111, refutes: 0.072}
  above_median: {supports: 0.111, refutes: 0.046}
  below_median: {supports: 0.065, refutes: 0.111}
```

`verdict_basis: per_expectation`, `verdict_z: 1.5`:

```yaml
no_skill_rates:
  hit: {supports: 0.111, refutes: 0.072}
  above_median: {supports: 0.111, refutes: 0.077}
  below_median: {supports: 0.077, refutes: 0.111}
```
