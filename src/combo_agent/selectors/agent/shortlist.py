"""The shortlist: the few hundred candidates the LLM is shown each round (target_design.md §8).

The GP scores all ~219k untested experiments; the LLM can read only a few hundred. Each round's
shortlist is built from three sources, in this order, with no row taken twice:

    ucb   the top `n_ucb` by UCB (mean + beta * std, beta = 2, bo_ucb's score), at most
          `max_lines_per_pair` (10) lines per drug pair
    std   the next `n_std` by predictive std alone: where the model knows least (same cap,
          counting the pair's ucb rows)
    wild  `n_wild` drug pairs with no revealed experiment and no row in the shortlist yet, drawn
          uniformly over pairs (so pairs with many lines are not favoured); each contributes its
          highest-UCB line. They give the LLM pairs the model has no reason to rank yet.

Under the campaign's per-pair rule (`ctx.max_lines_per_pair`, at most 5 tested lines per drug pair,
seed set included), a pair's limit in the ucb and std sections is the smaller of
`max_lines_per_pair` and the lines it may still run; pairs at the rule's limit are not candidates at
all.

Only the wildcard draw uses the rng (the selection rng the runner passes), so a shortlist is a
deterministic function of the context and the rng state.

`render_shortlist` writes it as text for a prompt, grouped by drug pair. Values are integers and the
hit probability an integer percent: the GP's numbers are not precise enough for decimals to mean
anything, and integers keep the leak scanner's value matching meaningful (a printed prediction to
two decimals could match a hidden label by chance). Every row shown gets a per-round ID (`C017`);
the LLM picks by ID only, and IDs it was not issued are rejected.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from combo_agent.lab.oracle import KEY, Result, Triplet
from combo_agent.selectors.base import TARGETS, SelectionContext, tested_per_pair
from combo_agent.tools.campaign import IssuedIds, fmt_int, fmt_pct, hit_probability  # noqa: F401

SOURCES = ("ucb", "std", "wild")
TARGET_LABEL = {"syn": "synergy (Bliss)", "inh": "combined killing (CSS)"}


def positions(ctx: SelectionContext, triplets: Sequence[Triplet]) -> np.ndarray:
    """Row positions in `ctx.candidates` of the given triplets; raises if one is not a candidate."""
    index = pd.MultiIndex.from_frame(ctx.candidates[KEY].astype(str))
    pos = index.get_indexer(pd.MultiIndex.from_tuples([tuple(t) for t in triplets], names=KEY))
    if (pos < 0).any():
        missing = [tuple(t) for t, p in zip(triplets, pos) if p < 0]
        raise ValueError(f"not untested candidates: {missing[:3]}")
    return pos


def revealed_pairs(history: Sequence[Result]) -> set[tuple[str, str]]:
    return {(r.triplet.drug_a, r.triplet.drug_b) for r in history}


@dataclass(frozen=True)
class Shortlist:
    """Rows of `ctx.candidates` (positional) with their source and the GP's view of each, for `target`."""

    target: str
    threshold: float
    rows: np.ndarray
    source: np.ndarray
    mean: np.ndarray
    std: np.ndarray
    p_hit: np.ndarray

    def __len__(self) -> int:
        return len(self.rows)

    def frame(self, ctx: SelectionContext) -> pd.DataFrame:
        """One row per shortlisted experiment: keys, lineage (when known), source and predictions."""
        cols = [c for c in (*KEY, "lineage") if c in ctx.candidates.columns]
        df = ctx.candidates.iloc[self.rows][cols].reset_index(drop=True)
        return df.assign(row=self.rows, source=self.source, mean=self.mean, std=self.std, p_hit=self.p_hit)


def _capped(order: np.ndarray, code: np.ndarray, k: int, cap: np.ndarray | None, counts: np.ndarray) -> np.ndarray:
    """The first k rows of `order` whose pair has fewer than `cap[pair]` rows so far (`counts` per
    pair, updated in place). No cap: the first k."""
    if cap is None:
        out = order[:k]
    else:
        seen = pd.Series(code[order]).groupby(code[order]).cumcount().to_numpy() + counts[code[order]]
        out = order[seen < cap[code[order]]][:k]
    np.add.at(counts, code[out], 1)
    return out


def build_shortlist(ctx: SelectionContext, target: str, rng: np.random.Generator, n_ucb: int = 200,
                    n_std: int = 50, n_wild: int = 50, beta: float = 2.0,
                    max_lines_per_pair: int | None = 10) -> Shortlist:
    """The shortlist for this round (module docstring). Fewer rows only when the pool runs short.

    `max_lines_per_pair` caps how many lines one drug pair may fill in the ucb and std sections
    together (None or 0: no cap). Without it, right after the seed set the top 200 by UCB on real
    data cover only ~7 pairs (one pair's predictions barely differ across lines), which leaves the
    LLM nothing to choose between. More lines of a pair are one `resolve` call away."""
    if target not in TARGETS:
        raise ValueError(f"target must be one of {TARGETS}")
    if ctx.pred is None or len(ctx.pred.mean(target)) != len(ctx.candidates):
        raise ValueError("the shortlist needs model predictions for every candidate")
    if not ctx.thresholds or f"y_{target}" not in ctx.thresholds:
        raise ValueError(f"the shortlist needs the public hit threshold for {target!r}")
    mean, std = np.asarray(ctx.pred.mean(target), float), np.asarray(ctx.pred.std(target), float)
    ucb = mean + beta * std
    n = len(ctx.candidates)
    pair = pd.MultiIndex.from_frame(ctx.candidates[["drug_a", "drug_b"]].astype(str))
    code, uniques = pd.factorize(pair, sort=True)  # sorted: the wildcard draw does not depend on row order
    counts = np.zeros(len(uniques), dtype=int)
    # each pair's limit: the shortlist's own, and under the campaign rule the lines it may still run
    cap = np.full(len(uniques), max_lines_per_pair, dtype=np.int64) if max_lines_per_pair else None
    rule = getattr(ctx, "max_lines_per_pair", None)
    if rule is not None:
        left = np.maximum(int(rule) - tested_per_pair(ctx.history, list(uniques)), 0).astype(np.int64)
        cap = left if cap is None else np.minimum(cap, left)

    taken = np.zeros(n, dtype=bool)
    by_ucb = np.argsort(-ucb, kind="stable")
    top = _capped(by_ucb, code, n_ucb, cap, counts)
    taken[top] = True
    by_std = np.argsort(-std, kind="stable")
    spread = _capped(by_std[~taken[by_std]], code, n_std, cap, counts)
    taken[spread] = True

    wild = np.array([], dtype=int)
    if n_wild > 0:
        blocked = np.zeros(len(uniques), dtype=bool)
        blocked[np.unique(code[taken])] = True
        done = revealed_pairs(ctx.history)
        blocked |= np.fromiter((p in done for p in uniques), dtype=bool, count=len(uniques))
        eligible = np.flatnonzero(~blocked)
        chosen = np.sort(rng.choice(eligible, size=min(n_wild, len(eligible)), replace=False)) if len(eligible) else eligible
        # each chosen pair's highest-UCB line (ties: the earlier row)
        best = pd.Series(by_ucb).groupby(code[by_ucb], sort=False).first()
        wild = best.loc[chosen].to_numpy(dtype=int)

    rows = np.concatenate([top, spread, wild]).astype(int)
    source = np.array(["ucb"] * len(top) + ["std"] * len(spread) + ["wild"] * len(wild), dtype=object)
    thr = float(ctx.thresholds[f"y_{target}"])
    return Shortlist(target=target, threshold=thr, rows=rows, source=source, mean=mean[rows], std=std[rows],
                     p_hit=hit_probability(mean[rows], std[rows], thr))


def render_shortlist(sl: Shortlist, ctx: SelectionContext, ids: IssuedIds,
                     drug_name: Callable[[str], str] | None = None,
                     line_name: Callable[[str], str] | None = None) -> str:
    """The shortlist as prompt text, grouped by drug pair; issues an ID for every row shown.

    Pairs appear in order of their best-ranked row; rows within a pair keep shortlist order.
    `drug_name` and `line_name` map IDs to what the LLM sees (identity by default; the masked variant
    passes codes)."""
    drug_name = drug_name or str
    line_name = line_name or str
    df = sl.frame(ctx)
    df["rank"] = np.arange(len(df))
    rule = getattr(ctx, "max_lines_per_pair", None)
    rule_text = (f" Rule: at most {rule} cell lines can be tested per drug pair in this campaign "
                 f"(seed set included)." if rule else "")
    lines = [f"Shortlist for {TARGET_LABEL[sl.target]}: {len(df)} untested experiments. "
             f"A hit is a measured value at or above {sl.threshold:.2f}.{rule_text} Predictions are the model's mean ± std "
             f"for one measurement; P(hit) is its probability of a hit. Source: ucb = top by mean + 2 std "
             f"(at most a few lines per pair), std = most uncertain, wild = a drug pair never tested.", ""]
    for i, ((a, b), g) in enumerate(df.groupby(["drug_a", "drug_b"], sort=False), start=1):
        lines.append(f"Pair {i}: {drug_name(a)} + {drug_name(b)}")
        for r in g.itertuples():
            cid = ids.issue(Triplet(r.drug_a, r.drug_b, r.cellosaurus_ac))
            where = line_name(r.cellosaurus_ac)
            if isinstance(getattr(r, "lineage", None), str):
                where += f" ({r.lineage})"
            lines.append(f"  {cid}  {where}: predicted {fmt_int(r.mean)} ± {fmt_int(r.std)}, "
                         f"P(hit) {fmt_pct(r.p_hit)}, {r.source}")
    return "\n".join(lines) + "\n"
