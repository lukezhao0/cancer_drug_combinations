"""The selector interface (target_design.md §7)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import pandas as pd

from combo_agent.lab.oracle import KEY, Result, Triplet
from combo_agent.models.prediction import Prediction
from combo_agent.models.surrogate import Surrogate

TARGETS = ("syn", "inh")


@dataclass(frozen=True)
class SelectionContext:
    """What a selector may see in one round.

    candidates  untested, selectable experiments (pool rows: keys and metadata, no outcomes)
    history     every revealed result so far (seed set first)
    model       the shared surrogate (the GP by default; the legacy ensemble on request), refit on `history` this round (None for
                model-free selectors)
    pred        the model's prediction for every row of `candidates`, in the same order (or None)
    thresholds  the oracle's public hit thresholds, {"y_syn": ..., "y_inh": ...} (or None)
    max_lines_per_pair
                the campaign's game rule: at most this many lines tested per drug pair, seed set
                included (None: no rule). `candidates` already leaves out pairs at the limit; within
                one batch a selector must not exceed each pair's allowance (`pair_allowance`), or
                the oracle refuses the batch.
    budget_left paid experiments left in the campaign before this batch is run (None: not given).
                Informational: no baseline reads it; the agent shows it as "round r of R" (H26)
    """

    candidates: pd.DataFrame
    history: Sequence[Result]
    model: Surrogate | None = None
    pred: Prediction | None = None
    thresholds: Mapping[str, float] | None = None
    max_lines_per_pair: int | None = None
    budget_left: int | None = None

    def triplets(self, rows: np.ndarray) -> list[Triplet]:
        """Candidate rows (positional) as Triplets, in the given order."""
        keys = self.candidates[KEY].to_numpy()[np.asarray(rows, dtype=int)]
        return [Triplet(*map(str, k)) for k in keys]


class Selector(Protocol):
    name: str
    needs_model: bool

    def select(self, ctx: SelectionContext, batch_size: int, target: str,
               rng: np.random.Generator) -> list[Triplet]:
        """Exactly `batch_size` distinct candidates (fewer only if fewer candidates remain)."""
        ...


def top_k(scores: np.ndarray, k: int) -> np.ndarray:
    """Indices of the k largest scores, best first; ties go to the earlier row (deterministic)."""
    k = min(k, len(scores))
    order = np.argsort(-np.asarray(scores, dtype=float), kind="stable")
    return order[:k]


# -- the per-pair rule (team decision 2026-11-30) ------------------------------------------------------

#: allowance standing in for "no limit"
UNLIMITED = np.iinfo(np.int64).max // 2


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


def allowance_for(ctx: SelectionContext, cap: int | None) -> tuple[np.ndarray, np.ndarray]:
    """Per candidate row its pair code, and per pair code the picks left under `cap` lines per pair
    (seed set included). `cap=None`: unlimited."""
    code, pairs = pair_codes(ctx.candidates)
    if cap is None:
        return code, np.full(len(pairs), UNLIMITED, dtype=np.int64)
    return code, np.maximum(cap - tested_per_pair(ctx.history, pairs), 0).astype(np.int64)


def pair_allowance(ctx: SelectionContext) -> tuple[np.ndarray, np.ndarray] | None:
    """`allowance_for` under the campaign's rule (`ctx.max_lines_per_pair`), or None without a rule."""
    if ctx.max_lines_per_pair is None:
        return None
    return allowance_for(ctx, ctx.max_lines_per_pair)


def capped_order(order: np.ndarray, k: int, code: np.ndarray, allowance: np.ndarray) -> np.ndarray:
    """The first k rows of `order` (row positions, best first) that keep every pair within its
    allowance, in order."""
    left = np.array(allowance, dtype=np.int64, copy=True)
    picks: list[int] = []
    for j in np.asarray(order, dtype=int):
        if len(picks) >= k:
            break
        c = code[j]
        if left[c] > 0:
            picks.append(int(j))
            left[c] -= 1
    return np.array(picks, dtype=int)
