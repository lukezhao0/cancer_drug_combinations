"""The numeric baselines (target_design.md §7).

| name          | rule                                                                 |
|---------------|----------------------------------------------------------------------|
| random        | uniform over untested candidates (no model)                          |
| greedy        | highest predicted mean for the target                                |
| uncertainty   | highest predicted std for the target                                 |
| bo_ucb        | mean + beta*std, then diverse greedy selection (beta=2, alpha=0.5)   |
| bo_qei        | expected improvement over the public hit threshold (hit-aware, D1)   |
| bo_qei_best   | Monte-Carlo batch EI over the best value so far (the literal design) |
| bo_ts         | batch Thompson sampling on the UCB shortlist (one draw per slot)     |

Ablation variants (not in the main grid): bo_ucb_b1, bo_ucb_b3 (beta 1 and 3), bo_ucb_nodiv
(alpha 0: plain top-k UCB, to show what the diversity penalty buys).

**The per-pair rule (team decision 2026-11-30).** When the campaign sets `max_lines_per_pair`
(`SelectionContext`; the runner's default is 5), the candidates already leave out pairs at the
limit, and every selector stops a pair at its remaining allowance within the batch: `random` walks a
random permutation, the score-ranked selectors take their ranking in order, and `bo_ucb` runs its
diverse greedy pick with the allowance (`capped_diverse_greedy`; the rule `bo_ucb_cap5` of the
endpoint experiments). With no rule, every selector is exactly its pre-rule self.

**Diversity penalty (bo_ucb).** M3 found that right after the seed set, UCB's top picks are the
most extreme extrapolations and pile onto a few drug pairs (16 picks on 3 pairs in a demo). So
bo_ucb takes the top `shortlist` candidates by UCB and picks greedily by maximal marginal
relevance: `(1 - alpha) * s - alpha * (max similarity to the picks so far)`. The similarity comes
from the surrogate: for the ensemble, the cosine of its last hidden layer (centered over the
shortlist, L2-normalized); for the GP, its normalized prior kernel. s is UCB
rescaled to [0, 1] over the shortlist. Rescaling bounds the score term, so a few extreme
extrapolations cannot outrun the penalty (with z-scores they did: a synthetic test kept all six
picks in one cluster at lambda = 1).

**Hit-aware expected improvement (bo_qei).** Campaigns are scored by hits, and a hit only has to
clear the public threshold (synergy 9.30, killing 62.95). So each candidate scores the expected
amount by which its measured value clears the threshold, E[max(y - threshold, 0)], in closed form
from the surrogate's mean and predictive std, and the batch is the top scores. Expected hits add up
over a batch, so no joint sampling is needed. (Until 2026-11-29 `bo_qei` was the variant below; its
reference, the best value seen so far, is usually far above the threshold, known issue D1.)

**Batch expected improvement over the incumbent (bo_qei_best, not in the grids).** Draw `n_samples` joint outcomes for the shortlist from the
surrogate (`sample`). For the ensemble, each sample picks one member at random and adds Gaussian
noise at that member's held-out noise level; for the GP, it is a draw from the joint posterior plus
noise. Starting from the best value revealed so far, add the
candidate that most raises the average over samples of max(best so far, batch values), and repeat.
The joint draw correlates candidates within a sample, so the batch hedges across possible worlds.

**Thompson sampling (bo_ts).** On the same UCB shortlist, draw one joint sample of the underlying
function per batch slot (no measurement noise) and give that slot the sample's best experiment not
already picked. Exact joint draws over all ~219k candidates are infeasible for the GP, so both
surrogates sample the shortlist.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from combo_agent.lab.oracle import Triplet
from combo_agent.models.prediction import cosine_similarity
from combo_agent.selectors.base import TARGETS, SelectionContext, capped_order, pair_allowance, top_k

SHORTLIST = 2000


def _check(ctx: SelectionContext, target: str, needs_pred: bool) -> None:
    if target not in TARGETS:
        raise ValueError(f"target must be one of {TARGETS}")
    if needs_pred and (ctx.pred is None or len(ctx.pred.mean_syn) != len(ctx.candidates)):
        raise ValueError("this selector needs model predictions for every candidate")


@dataclass
class RandomSelector:
    name: str = "random"
    needs_model: bool = False

    def select(self, ctx, batch_size, target, rng) -> list[Triplet]:
        _check(ctx, target, needs_pred=False)
        k = min(batch_size, len(ctx.candidates))
        cap = pair_allowance(ctx)
        if cap is None:
            return ctx.triplets(np.sort(rng.choice(len(ctx.candidates), size=k, replace=False)))
        code, allowance = cap
        return ctx.triplets(np.sort(capped_order(rng.permutation(len(ctx.candidates)), k, code, allowance)))


def _ranked(ctx: SelectionContext, scores: np.ndarray, k: int) -> np.ndarray:
    """The top k rows by score; under the per-pair rule, in score order within each pair's allowance."""
    cap = pair_allowance(ctx)
    if cap is None:
        return top_k(scores, k)
    code, allowance = cap
    return capped_diverse_greedy(np.asarray(scores, dtype=float), None, k, 0.0, code, allowance)


@dataclass
class GreedySelector:
    name: str = "greedy"
    needs_model: bool = True

    def select(self, ctx, batch_size, target, rng) -> list[Triplet]:
        _check(ctx, target, needs_pred=True)
        return ctx.triplets(_ranked(ctx, ctx.pred.mean(target), batch_size))


@dataclass
class UncertaintySelector:
    name: str = "uncertainty"
    needs_model: bool = True

    def select(self, ctx, batch_size, target, rng) -> list[Triplet]:
        _check(ctx, target, needs_pred=True)
        return ctx.triplets(_ranked(ctx, ctx.pred.std(target), batch_size))


def diverse_greedy(scores: np.ndarray, sim, k: int, alpha: float) -> np.ndarray:
    """Maximal marginal relevance: greedy picks maximizing
    (1 - alpha) * score rescaled to [0, 1] - alpha * max similarity to earlier picks.

    `sim` is either an embedding (rows x dims; cosine similarity, rows centered and L2-normalized
    here) or a function j -> similarity of every row to row j, from the surrogate's `similarity`.
    Returns positions into `scores`, in pick order.
    """
    k = min(k, len(scores))
    span = scores.max() - scores.min()
    z = (scores - scores.min()) / (span if span > 0 else 1.0)
    if alpha == 0 or k <= 1:
        return top_k(z, k)
    sim_to = sim if callable(sim) else cosine_similarity(sim)
    maxsim = np.full(len(z), -np.inf)
    taken = np.zeros(len(z), dtype=bool)
    picks = []
    for _ in range(k):
        penalty = np.where(np.isfinite(maxsim), maxsim, 0.0)
        s = np.where(taken, -np.inf, (1 - alpha) * z - alpha * penalty)
        j = int(np.argmax(s))
        picks.append(j)
        taken[j] = True
        maxsim = np.maximum(maxsim, sim_to(j))
    return np.array(picks)


def capped_diverse_greedy(scores: np.ndarray, sim, k: int, alpha: float, code: np.ndarray,
                          allowance: np.ndarray) -> np.ndarray:
    """`diverse_greedy` with a per-pair allowance: once a pair has used its allowance, its remaining
    rows can't be picked. `code` is each row's pair code; `allowance[code]` the picks left for that
    pair. With unlimited allowances it returns exactly what `diverse_greedy` returns. With alpha 0 it
    is the score ranking, in order, within the allowances."""
    scores = np.asarray(scores, dtype=float)
    code = np.asarray(code)
    k = min(k, len(scores))
    if k == 0:
        return np.array([], dtype=int)
    span = scores.max() - scores.min()
    z = (scores - scores.min()) / (span if span > 0 else 1.0)
    left = np.array(allowance, dtype=np.int64, copy=True)
    taken = left[code] <= 0
    picks: list[int] = []

    def take(j: int) -> None:
        picks.append(j)
        taken[j] = True
        c = code[j]
        left[c] -= 1
        if left[c] <= 0:
            taken[code == c] = True

    if alpha == 0 or k <= 1:
        for j in np.argsort(-np.asarray(z, dtype=float), kind="stable"):
            if len(picks) >= k:
                break
            if not taken[j]:
                take(int(j))
        return np.array(picks, dtype=int)
    sim_to = sim if callable(sim) else cosine_similarity(sim)
    maxsim = np.full(len(z), -np.inf)
    for _ in range(k):
        if taken.all():
            break
        penalty = np.where(np.isfinite(maxsim), maxsim, 0.0)
        s = np.where(taken, -np.inf, (1 - alpha) * z - alpha * penalty)
        j = int(np.argmax(s))
        take(j)
        maxsim = np.maximum(maxsim, sim_to(j))
    return np.array(picks, dtype=int)


@dataclass
class UCBSelector:
    name: str = "bo_ucb"
    beta: float = 2.0
    alpha: float = 0.5
    shortlist: int = SHORTLIST
    needs_model: bool = True

    def select(self, ctx, batch_size, target, rng) -> list[Triplet]:
        _check(ctx, target, needs_pred=True)
        ucb = ctx.pred.ucb(target, self.beta)
        cap = pair_allowance(ctx)
        if cap is not None:
            return self._select_capped(ctx, ucb, batch_size, target, *cap)
        short = top_k(ucb, max(self.shortlist, batch_size))
        if self.alpha == 0:
            return ctx.triplets(short[:batch_size])
        if ctx.model is None:
            raise ValueError("bo_ucb with a diversity penalty needs the model's similarity")
        sim = ctx.model.similarity(ctx.candidates.iloc[short], target)
        picks = diverse_greedy(ucb[short], sim, batch_size, self.alpha)
        return ctx.triplets(short[picks])

    def _select_capped(self, ctx, ucb, batch_size, target, code, allowance) -> list[Triplet]:
        """Under the per-pair rule: rows of pairs with no allowance left are dropped before the
        shortlist, and the diverse greedy pick stops each pair at its allowance (the same rule as the
        endpoint experiments' `bo_ucb_cap5`)."""
        masked = np.where(allowance[code] > 0, ucb, -np.inf)
        short = top_k(masked, max(self.shortlist, batch_size))
        short = short[np.isfinite(masked[short])]
        if self.alpha == 0:
            picks = capped_diverse_greedy(ucb[short], None, batch_size, 0.0, code[short], allowance)
        else:
            if ctx.model is None:
                raise ValueError("bo_ucb with a diversity penalty needs the model's similarity")
            sim = ctx.model.similarity(ctx.candidates.iloc[short], target)
            picks = capped_diverse_greedy(ucb[short], sim, batch_size, self.alpha, code[short], allowance)
        return ctx.triplets(short[picks])


def greedy_qei(samples: np.ndarray, incumbent: float, k: int, code: np.ndarray | None = None,
               allowance: np.ndarray | None = None) -> np.ndarray:
    """Sequential greedy batch expected improvement over joint samples (n_samples x n_candidates).
    With `code`/`allowance` (the per-pair rule), a pair's rows close once its allowance is used."""
    k = min(k, samples.shape[1])
    best = np.full(samples.shape[0], incumbent, dtype=float)
    taken = np.zeros(samples.shape[1], dtype=bool)
    left = None if allowance is None else np.array(allowance, dtype=np.int64, copy=True)
    if left is not None:
        taken |= left[code] <= 0
    picks = []
    for _ in range(k):
        if taken.all():
            break
        value = np.maximum(best[:, None], samples).mean(0)
        value[taken] = -np.inf
        j = int(np.argmax(value))
        picks.append(j)
        taken[j] = True
        best = np.maximum(best, samples[:, j])
        if left is not None:
            left[code[j]] -= 1
            if left[code[j]] <= 0:
                taken[code == code[j]] = True
    return np.array(picks, dtype=int)


def expected_improvement(mean: np.ndarray, std: np.ndarray, reference: float) -> np.ndarray:
    """Closed-form expected improvement E[max(y - reference, 0)] for y ~ Normal(mean, std^2)."""
    from scipy.stats import norm

    mean, std = np.asarray(mean, dtype=float), np.asarray(std, dtype=float)
    sd = np.maximum(std, 1e-12)
    z = (mean - reference) / sd
    return np.where(std > 0, (mean - reference) * norm.cdf(z) + sd * norm.pdf(z), np.maximum(mean - reference, 0.0))


@dataclass
class HitEISelector:
    """Hit-aware expected improvement (known issue D1): the reference is the public hit threshold,
    not the best value seen so far, because campaigns are scored by how many hits they find.

    Each candidate scores E[max(y - threshold, 0)] under the surrogate's predictive distribution (mean
    and predictive std, i.e. a measured value, since a hit is a measured value). Expected hits in a
    batch add up over its members, so the batch is the top `batch_size` scores over all candidates;
    no sampling and no shortlist."""

    name: str = "bo_qei"
    needs_model: bool = True

    def select(self, ctx, batch_size, target, rng) -> list[Triplet]:
        _check(ctx, target, needs_pred=True)
        if not ctx.thresholds or f"y_{target}" not in ctx.thresholds:
            raise ValueError(f"{self.name} needs the public hit threshold for {target!r} (SelectionContext.thresholds)")
        ei = expected_improvement(ctx.pred.mean(target), ctx.pred.std(target), float(ctx.thresholds[f"y_{target}"]))
        return ctx.triplets(_ranked(ctx, ei, batch_size))


@dataclass
class QEISelector:
    """The design's literal batch EI (kept as `bo_qei_best`): improvement over the best value revealed
    so far. It chases record-breakers rather than hits (known issue D1), so it is not in the grids."""

    name: str = "bo_qei_best"
    n_samples: int = 128
    shortlist: int = SHORTLIST
    beta: float = 2.0
    needs_model: bool = True

    def select(self, ctx, batch_size, target, rng) -> list[Triplet]:
        _check(ctx, target, needs_pred=True)
        if ctx.model is None:
            raise ValueError(f"{self.name} needs the model's joint samples")
        short = top_k(ctx.pred.ucb(target, self.beta), max(self.shortlist, batch_size))
        samples = ctx.model.sample(ctx.candidates.iloc[short], self.n_samples, target, rng, noise=True)
        values = [r.y_syn if target == "syn" else r.y_inh for r in ctx.history]
        incumbent = max(values) if values else -np.inf
        cap = pair_allowance(ctx)
        if cap is None:
            return ctx.triplets(short[greedy_qei(samples, incumbent, batch_size)])
        code, allowance = cap
        return ctx.triplets(short[greedy_qei(samples, incumbent, batch_size, code[short], allowance)])


@dataclass
class ThompsonSelector:
    """Batch Thompson sampling on the UCB shortlist: draw one possible world per batch slot (the
    underlying function, no measurement noise) and take its best experiment not chosen yet."""

    name: str = "bo_ts"
    shortlist: int = SHORTLIST
    beta: float = 2.0
    needs_model: bool = True

    def select(self, ctx, batch_size, target, rng) -> list[Triplet]:
        _check(ctx, target, needs_pred=True)
        if ctx.model is None:
            raise ValueError("bo_ts needs the model's joint samples")
        short = top_k(ctx.pred.ucb(target, self.beta), max(self.shortlist, batch_size))
        k = min(batch_size, len(short))
        draws = ctx.model.sample(ctx.candidates.iloc[short], k, target, rng, noise=False)
        taken = np.zeros(len(short), dtype=bool)
        cap = pair_allowance(ctx)
        code, left = (None, None) if cap is None else (cap[0][short], np.array(cap[1], dtype=np.int64, copy=True))
        picks = []
        for draw in draws:
            if taken.all():
                break
            j = int(np.argmax(np.where(taken, -np.inf, draw)))
            picks.append(j)
            taken[j] = True
            if left is not None:
                left[code[j]] -= 1
                if left[code[j]] <= 0:
                    taken[code == code[j]] = True
        return ctx.triplets(short[np.array(picks, dtype=int)])


SELECTORS = {
    "random": RandomSelector,
    "greedy": GreedySelector,
    "uncertainty": UncertaintySelector,
    "bo_ucb": UCBSelector,
    "bo_qei": HitEISelector,
    "bo_qei_best": QEISelector,
    "bo_ts": ThompsonSelector,
    "bo_ucb_b1": lambda: UCBSelector(name="bo_ucb_b1", beta=1.0),
    "bo_ucb_b3": lambda: UCBSelector(name="bo_ucb_b3", beta=3.0),
    "bo_ucb_nodiv": lambda: UCBSelector(name="bo_ucb_nodiv", alpha=0.0),
}


#: The LLM agent and its ablations (M6, `selectors/agent/`). Kept out of SELECTORS, which lists the
#: numeric baselines only, and imported on first use so the baselines never load agent code.
AGENT_SELECTORS = ("agent", "agent_no_lit", "agent_single_hyp", "agent_masked")


#: Experiment-only selectors (`selectors/experimental.py`, for `experiments/endpoint.py`): gaming
#: strategies, a no-skill agent stand-in and per-pair caps. Not baselines; kept out of SELECTORS and
#: imported on first use.
EXPERIMENTAL_SELECTORS = ("spreader", "sweeper", "standin_k4", "standin_k8", "standin_k12", "standin_k0",
                          "bo_ucb_cap5", "greedy_cap5")


def is_agent(name: str) -> bool:
    return name in AGENT_SELECTORS


def make(name: str, /, **kwargs):
    """Build a selector. Only agent selectors take settings (`artifacts_dir`, AgentConfig overrides)."""
    if is_agent(name):
        from combo_agent.selectors.agent import make_agent

        return make_agent(name, **kwargs)
    if name in EXPERIMENTAL_SELECTORS:
        if kwargs:
            raise ValueError(f"{name} takes no settings, got {sorted(kwargs)}")
        from combo_agent.selectors.experimental import make_experimental

        return make_experimental(name)
    if name not in SELECTORS:
        raise ValueError(f"unknown selector {name!r}; known: {', '.join([*SELECTORS, *AGENT_SELECTORS, *EXPERIMENTAL_SELECTORS])}")
    if kwargs:
        raise ValueError(f"{name} takes no settings, got {sorted(kwargs)}")
    return SELECTORS[name]()
