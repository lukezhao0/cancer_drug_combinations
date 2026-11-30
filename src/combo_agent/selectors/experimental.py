"""Experiment-only selectors for the endpoint experiments (`experiments/endpoint.py`).

They are not baselines and never enter the main grids: `baselines.make` builds them by name
(`EXPERIMENTAL_SELECTORS`), but they are kept out of `SELECTORS`. Like every selector they see only
the runner's `SelectionContext` (candidates, revealed history, the GP and its predictions, the
public thresholds), never the oracle.

| name          | rule                                                                              | question |
|---------------|-----------------------------------------------------------------------------------|----------|
| spreader      | one random line on each of 16 never-tested pairs (no model)                       | does a metric reward thin spreading? |
| sweeper       | every untested line of the pairs that already hit, most hits first (no model)     | does a metric reward sweeping? |
| standin_k4/k8 | bo_ucb's first k picks, the rest uniform from the M6 shortlist                     | how noisy is agent vs bo_ucb? |
| bo_ucb_cap5   | bo_ucb, at most 5 tested lines per drug pair over the campaign                    | what does sweeping contribute? |
| greedy_cap5   | greedy, same cap                                                                  | idem |

The stand-in is a "no-skill agent": it keeps the agent's safety-net slots (bo_ucb's own top picks,
`AgentConfig.min_model_slots`) and fills the slots the LLM would fill at random from the shortlist
the LLM will be shown. Its spread against bo_ucb estimates the noise of the real comparison.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from combo_agent.lab.oracle import Result, Triplet
from combo_agent.models.prediction import cosine_similarity
from combo_agent.selectors.base import TARGETS, SelectionContext, top_k
from combo_agent.selectors.baselines import SHORTLIST, UCBSelector


def pair_codes(cand: pd.DataFrame) -> tuple[np.ndarray, list[tuple[str, str]]]:
    """Per candidate row, an integer code of its drug pair, and the pairs (sorted, so codes don't
    depend on row order)."""
    idx = pd.MultiIndex.from_arrays([cand["drug_a"].astype(str).to_numpy(), cand["drug_b"].astype(str).to_numpy()])
    code, uniques = pd.factorize(idx, sort=True)
    return code, list(uniques)


def tested_per_pair(history: Sequence[Result], pairs: list[tuple[str, str]]) -> np.ndarray:
    """How many experiments of each pair (in `pairs` order) are already revealed."""
    n = Counter((r.triplet.drug_a, r.triplet.drug_b) for r in history)
    return np.array([n.get(p, 0) for p in pairs], dtype=int)


def _fill_random(chosen: list[int], n_rows: int, k: int, rng: np.random.Generator) -> list[int]:
    """Top up `chosen` (row positions) to k distinct rows, uniformly from the rest."""
    need = min(k, n_rows) - len(chosen)
    if need <= 0:
        return chosen[:k]
    rest = np.setdiff1d(np.arange(n_rows), np.asarray(chosen, dtype=int), assume_unique=False)
    return chosen + rng.choice(rest, size=need, replace=False).tolist()


def _check(ctx: SelectionContext, target: str, needs_pred: bool) -> None:
    if target not in TARGETS:
        raise ValueError(f"target must be one of {TARGETS}")
    if needs_pred and (ctx.pred is None or len(ctx.pred.mean(target)) != len(ctx.candidates)):
        raise ValueError("this selector needs model predictions for every candidate")


# -- gaming strategies (no model) ------------------------------------------------------------------

@dataclass
class SpreaderSelector:
    """One random line on each of `batch_size` pairs, least-tested pairs first (never-tested ones
    while any remain), ties broken at random."""

    name: str = "spreader"
    needs_model: bool = False

    def select(self, ctx, batch_size, target, rng) -> list[Triplet]:
        _check(ctx, target, needs_pred=False)
        n = len(ctx.candidates)
        code, pairs = pair_codes(ctx.candidates)
        tested = tested_per_pair(ctx.history, pairs)
        order = rng.permutation(len(pairs))
        order = order[np.argsort(tested[order], kind="stable")]      # least tested first, random ties
        perm = rng.permutation(n)
        one_row = pd.Series(perm).groupby(code[perm], sort=False).first()  # a random row of each pair
        chosen = [int(one_row[p]) for p in order[:min(batch_size, len(pairs))]]
        return ctx.triplets(np.array(_fill_random(chosen, n, batch_size, rng)))


@dataclass
class SweeperSelector:
    """Untested lines of the pairs that already have a hit for the target (most hits first, then
    the earliest first hit), in random order within a pair; the rest of the batch at random."""

    name: str = "sweeper"
    needs_model: bool = False

    def select(self, ctx, batch_size, target, rng) -> list[Triplet]:
        _check(ctx, target, needs_pred=False)
        if not ctx.thresholds or f"y_{target}" not in ctx.thresholds:
            raise ValueError(f"the sweeper needs the public hit threshold for {target!r}")
        thr = float(ctx.thresholds[f"y_{target}"])
        hits: dict[tuple[str, str], list[int]] = {}
        for r in ctx.history:
            value = r.y_syn if target == "syn" else r.y_inh
            if value >= thr:
                hits.setdefault((r.triplet.drug_a, r.triplet.drug_b), []).append(r.round)
        ranked = sorted(hits, key=lambda p: (-len(hits[p]), min(hits[p]), p))
        n = len(ctx.candidates)
        code, pairs = pair_codes(ctx.candidates)
        where = {p: i for i, p in enumerate(pairs)}
        chosen: list[int] = []
        for p in ranked:
            if p not in where:
                continue  # every line of this pair is already tested
            rows = np.flatnonzero(code == where[p])
            chosen += rng.permutation(rows)[:batch_size - len(chosen)].tolist()
            if len(chosen) >= batch_size:
                break
        return ctx.triplets(np.array(_fill_random(chosen, n, batch_size, rng)))


# -- the no-skill stand-in for the agent -------------------------------------------------------------

@dataclass
class StandInSelector:
    """bo_ucb's first `k_model` picks (the agent's safety-net slots), then the remaining slots
    uniformly from this round's M6 shortlist (`selectors/agent/shortlist.py`, default settings),
    excluding rows already picked."""

    name: str = "standin_k4"
    k_model: int = 4
    needs_model: bool = True

    def select(self, ctx, batch_size, target, rng) -> list[Triplet]:
        from combo_agent.selectors.agent.shortlist import build_shortlist, positions

        _check(ctx, target, needs_pred=True)
        n_model = min(self.k_model, batch_size)
        model_picks = UCBSelector().select(ctx, n_model, target, rng) if n_model else []
        if n_model >= batch_size:
            return model_picks
        taken = set(positions(ctx, model_picks).tolist()) if model_picks else set()
        sl = build_shortlist(ctx, target, rng)
        free = np.array([r for r in sl.rows.tolist() if r not in taken], dtype=int)
        need = batch_size - len(model_picks)
        if len(free) >= need:
            extra = rng.choice(free, size=need, replace=False).tolist()
        else:  # tiny pools only: the shortlist is short, top up at random
            extra = _fill_random(free.tolist(), len(ctx.candidates), need + len(taken), rng)
            extra = [r for r in extra if r not in taken][:need]
        return model_picks + ctx.triplets(np.array(extra, dtype=int))


# -- per-pair caps -----------------------------------------------------------------------------------

def capped_diverse_greedy(scores: np.ndarray, sim, k: int, alpha: float, code: np.ndarray,
                          allowance: np.ndarray) -> np.ndarray:
    """`baselines.diverse_greedy` with a per-pair allowance: once a pair has used its allowance,
    its remaining rows can't be picked. `code` is each row's pair code; `allowance[code]` the picks
    left for that pair. With unlimited allowances it returns exactly what `diverse_greedy` returns."""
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


def _allowance(ctx: SelectionContext, cap: int | None) -> tuple[np.ndarray, np.ndarray]:
    """Per candidate row its pair code, and per pair code the picks left under the cap."""
    code, pairs = pair_codes(ctx.candidates)
    if cap is None:
        return code, np.full(len(pairs), np.iinfo(np.int64).max // 2, dtype=np.int64)
    return code, np.maximum(cap - tested_per_pair(ctx.history, pairs), 0).astype(np.int64)


@dataclass
class CappedUCBSelector:
    """bo_ucb with at most `cap` tested lines per drug pair over the campaign (seed set included).
    Pairs already at the cap are removed before the UCB shortlist; within the batch,
    `capped_diverse_greedy` stops a pair at its allowance. `cap=None` is exactly bo_ucb."""

    name: str = "bo_ucb_cap5"
    cap: int | None = 5
    beta: float = 2.0
    alpha: float = 0.5
    shortlist: int = SHORTLIST
    needs_model: bool = True

    def select(self, ctx, batch_size, target, rng) -> list[Triplet]:
        _check(ctx, target, needs_pred=True)
        code, allowance = _allowance(ctx, self.cap)
        ucb = ctx.pred.ucb(target, self.beta)
        open_row = allowance[code] > 0
        masked = np.where(open_row, ucb, -np.inf)
        short = top_k(masked, max(self.shortlist, batch_size))
        short = short[np.isfinite(masked[short])]
        if self.alpha == 0:
            picks = capped_diverse_greedy(ucb[short], None, batch_size, 0.0, code[short], allowance)
        else:
            if ctx.model is None:
                raise ValueError("a capped bo_ucb with a diversity penalty needs the model's similarity")
            sim = ctx.model.similarity(ctx.candidates.iloc[short], target)
            picks = capped_diverse_greedy(ucb[short], sim, batch_size, self.alpha, code[short], allowance)
        return ctx.triplets(short[picks])


@dataclass
class CappedGreedySelector:
    """greedy (highest predicted mean) with the same per-pair cap. `cap=None` is exactly greedy."""

    name: str = "greedy_cap5"
    cap: int | None = 5
    needs_model: bool = True

    def select(self, ctx, batch_size, target, rng) -> list[Triplet]:
        _check(ctx, target, needs_pred=True)
        code, allowance = _allowance(ctx, self.cap)
        picks = capped_diverse_greedy(np.asarray(ctx.pred.mean(target), float), None, batch_size, 0.0, code, allowance)
        return ctx.triplets(picks)


EXPERIMENTAL = {
    "spreader": SpreaderSelector,
    "sweeper": SweeperSelector,
    "standin_k4": lambda: StandInSelector(name="standin_k4", k_model=4),
    "standin_k8": lambda: StandInSelector(name="standin_k8", k_model=8),
    "bo_ucb_cap5": lambda: CappedUCBSelector(name="bo_ucb_cap5", cap=5),
    "greedy_cap5": lambda: CappedGreedySelector(name="greedy_cap5", cap=5),
}


def make_experimental(name: str):
    if name not in EXPERIMENTAL:
        raise ValueError(f"unknown experimental selector {name!r}; known: {', '.join(EXPERIMENTAL)}")
    return EXPERIMENTAL[name]()
