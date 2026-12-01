"""Code-computed verdicts: does a revealed result support the hypothesis a pick cited? (M6 Step 4)

The LLM never judges our own results; code does, from the pick's stated expectation, the measured
value and the GP prediction saved when the pick was made. Two bases, both always computed and logged:

absolute (H2)  the result against a fixed bar.
    expected = hit           supports if y >= threshold (the one hit rule, `is_hit_value`);
                             refutes if y < threshold - margin
    expected = above_median  supports if y > m; refutes if y < m - margin
    expected = below_median  supports if y < m; refutes if y > m + margin
    m is the median of the campaign's seed set (32 random experiments, known at round 0), not of the
    revealed history: that median climbs with the method's own picks, past the hit threshold by
    round 10 on seed 0 (known issue H2). `margin` is the GP's noise std for the point (Bliss
    replicates agree only at r ~ 0.21), else its predictive std.

residual (H11)  the result against what the GP already expected, z = (y - mean) / std.
    expected = hit or above_median  supports if z >= z0; refutes if z <= -z0
    expected = below_median         supports if z <= -z0; refutes if z >= z0
    Otherwise a pick the GP already rated likely would "support" whatever hypothesis cites it, and
    hypotheses would be credited with the model's skill.

Anything else is neutral. "Unresolved" is the absence of a verdict, never a value.

Which basis is filed into SHELDON's State (and so drives exploit) is `AgentConfig.verdict_basis`:
`residual` (default), `absolute`, `agree` (a relation only when both bases give it, else neutral), or
`per_expectation` (`agree` for `hit`, `residual` for the two median expectations). Under `residual`
the expectations `hit` and `above_median` are the same test (z >= z0), so it can refute a result that
*is* a hit (predicted 20 +/- 6, measured 12) and support a non-hit (predicted -5 +/- 6, measured 2);
`agree` closes both for `hit`, but for `above_median` it almost never refutes (H24; O-6).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Literal

import numpy as np

from combo_agent.lab.oracle import Result, is_hit_value
from combo_agent.selectors.agent.records import Expected, Relation, SavedPrediction, Verdict

Basis = Literal["residual", "absolute", "agree", "per_expectation"]
BASES: tuple[str, ...] = ("residual", "absolute", "agree", "per_expectation")
EXPECTATIONS: tuple[str, ...] = ("hit", "above_median", "below_median")


def seed_median(history: Sequence[Result], target: str) -> float:
    """The median of the seed set's (round 0) measured values for `target` (H2's fixed reference)."""
    values = [r.y_syn if target == "syn" else r.y_inh for r in history if r.round == 0]
    values = [v for v in values if v is not None and not math.isnan(v)]
    if not values:
        raise ValueError("no seed-set results: the reference median needs the round-0 results")
    return float(np.median(values))


def absolute_relation(y: float, expected: Expected, threshold: float, median: float, margin: float) -> Relation:
    if expected == "hit":
        if is_hit_value(y, threshold):
            return "supports"
        return "refutes" if y < threshold - margin else "neutral"
    if expected == "above_median":
        if y > median:
            return "supports"
        return "refutes" if y < median - margin else "neutral"
    if expected == "below_median":
        if y < median:
            return "supports"
        return "refutes" if y > median + margin else "neutral"
    raise ValueError(f"unknown expectation {expected!r}")


def residual_relation(z: float, expected: Expected, z0: float) -> Relation:
    sign = -1.0 if expected == "below_median" else 1.0
    if expected not in ("hit", "above_median", "below_median"):
        raise ValueError(f"unknown expectation {expected!r}")
    if sign * z >= z0:
        return "supports"
    if sign * z <= -z0:
        return "refutes"
    return "neutral"


def file_relation(absolute: Relation, residual: Relation, basis: Basis, expected: Expected | None = None) -> Relation:
    """The relation filed under `basis`. `per_expectation` needs the pick's `expected`."""
    if basis == "per_expectation":
        if expected not in EXPECTATIONS:
            raise ValueError(f"the per_expectation basis needs the expectation, got {expected!r}")
        basis = "agree" if expected == "hit" else "residual"
    if basis == "residual":
        return residual
    if basis == "absolute":
        return absolute
    if basis == "agree":
        return absolute if absolute == residual else "neutral"
    raise ValueError(f"unknown verdict basis {basis!r}; known: {', '.join(BASES)}")


def _ncdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def chance_of(expected: Expected, saved: SavedPrediction, threshold: float, median: float, z0: float,
              basis: Basis, inflation: float = 1.0) -> tuple[float, float]:
    """(P(supports), P(refutes)) for one pick whose result carries no information beyond the model's
    own prediction: y ~ Normal(mean, (inflation * std)^2), judged by `verdict` under `basis`.

    Why per pick (audit 3, H48): under `absolute`, `agree` and so `per_expectation`, what chance gives
    depends on the pick's prediction. A `hit` pick the model already rates at 25 +/- 6 is supported
    about z0-tail of the time and almost never refuted, so one constant rate per expectation lets a
    hypothesis that cites sure things look skilled. `inflation` widens the model's std on picked rows
    (the capped replay measured sd(z) = 1.235, H19); 1 assumes a calibrated model."""
    if expected not in EXPECTATIONS:
        raise ValueError(f"unknown expectation {expected!r}")
    if basis == "per_expectation":
        basis = "agree" if expected == "hit" else "residual"
    m, s = float(saved.mean), float(saved.std)
    sd = max(inflation, 1e-9) * s
    margin = saved.noise_std if saved.noise_std is not None and saved.noise_std > 0 else s

    def above(x: float) -> float:  # P(y >= x)
        return 1.0 - _ncdf((x - m) / sd)

    def below(x: float) -> float:  # P(y <= x)
        return _ncdf((x - m) / sd)

    hi, lo = m + z0 * s, m - z0 * s  # residual: z >= z0 / z <= -z0
    if expected == "hit":
        ab_s, ab_r = threshold, threshold - margin          # supports y >= thr, refutes y < thr - margin
    elif expected == "above_median":
        ab_s, ab_r = median, median - margin
    else:
        ab_s, ab_r = median, median + margin                # below: supports y < med, refutes y > med + margin
    if expected == "below_median":
        res = (below(lo), above(hi))
        absolute = (below(ab_s), above(ab_r))
        agree = (below(min(ab_s, lo)), above(max(ab_r, hi)))
    else:
        res = (above(hi), below(lo))
        absolute = (above(ab_s), below(ab_r))
        agree = (above(max(ab_s, hi)), below(min(ab_r, lo)))
    out = {"residual": res, "absolute": absolute, "agree": agree}.get(basis)
    if out is None:
        raise ValueError(f"unknown verdict basis {basis!r}; known: {', '.join(BASES)}")
    return float(out[0]), float(out[1])


def verdict(hypothesis_id: str, expected: Expected, y: float, saved: SavedPrediction, threshold: float,
            median: float, z0: float, basis: Basis) -> Verdict:
    """The verdict of one result on one hypothesis, both bases, and the one filed."""
    margin = saved.noise_std if saved.noise_std is not None and saved.noise_std > 0 else saved.std
    z = (float(y) - saved.mean) / saved.std
    ab = absolute_relation(float(y), expected, threshold, median, margin)
    rs = residual_relation(z, expected, z0)
    filed = file_relation(ab, rs, basis, expected)
    bar = {"hit": f"hit threshold {threshold:.1f}", "above_median": f"seed median {median:.1f}",
           "below_median": f"seed median {median:.1f}"}[expected]
    # LLM-facing text: the measured (revealed) value at one decimal, as `get_history` prints it; the
    # model's prediction as integers, so it can never match an unrevealed label by chance (Step 3)
    why = (f"expected {expected.replace('_', ' ')}; measured {y:.1f} vs {bar} -> {ab}; "
           f"vs model {int(np.rint(saved.mean))} +/- {int(np.rint(saved.std))} (z {z:+.1f}) -> {rs}")
    return Verdict(hypothesis_id=hypothesis_id, expected=expected, absolute=ab, residual=rs,
                   z=round(z, 4), filed=filed, why=why)
