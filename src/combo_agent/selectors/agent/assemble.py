"""Turning the LLM's choices into a batch (target_design.md §8 step 8; m6-agent.md Step 5).

A batch of k is built in three parts, in this order:

    model   the first `min_model_slots` (4) of bo_ucb's own batch. bo_ucb's diverse greedy pick is
            sequential, so its first 4 picks of 16 are exactly its pick of 4: these slots are bo_ucb
            whatever the LLM does
    llm     the LLM's valid picks, in its order, up to k minus the model slots (`validate_picks`)
    topup   whatever is left: bo_ucb's diverse greedy pick *continued from the picks already made*
            (`ucb_topup`; known issue H7), so a top-up never piles onto a pair or line the LLM
            already chose. With no LLM pick the batch is exactly bo_ucb's batch

A pick is valid when its ID was issued this round, the experiment is still an untested candidate,
it is not already in the batch, it cites a hypothesis live at assembly, its drug pair is in that
hypothesis' frozen scope (otherwise its verdict would credit a claim the experiment says nothing
about; lines outside the hypothesis' rule are allowed, since rule-false lines are how a rule is
tested), that hypothesis has fewer than `max_per_hypothesis` (6) picks so far, its expectation is one of hit / above_median /
below_median, and its drug pair still has room under the campaign's per-pair rule (counting picks
already in the batch). Every refusal carries a reason, logged and shown to the model next round.

The issued-ID registry lives with the campaign tools (`tools/campaign.py`, since `resolve` issues
IDs too) and is re-exported here.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

import numpy as np

from combo_agent.lab.oracle import Triplet
from combo_agent.models.prediction import cosine_similarity
from combo_agent.selectors.agent.records import Pick
from combo_agent.selectors.base import SelectionContext, allowance_for, top_k
from combo_agent.selectors.baselines import UCBSelector
from combo_agent.tools.campaign import IssuedIds

__all__ = ["IssuedIds", "Refusal", "ucb_topup", "validate_picks", "positions_of"]

EXPECTATIONS = ("hit", "above_median", "below_median")


@dataclass(frozen=True)
class Refusal:
    candidate_id: str
    hypothesis_id: str
    reason: str

    def to_dict(self) -> dict:
        return {"candidate_id": self.candidate_id, "hypothesis_id": self.hypothesis_id, "reason": self.reason}


def positions_of(ctx: SelectionContext) -> dict[Triplet, int]:
    """Triplet (canonical) -> row position in `ctx.candidates`."""
    keys = ctx.candidates[["drug_a", "drug_b", "cellosaurus_ac"]].astype(str).to_numpy()
    return {Triplet(*k).canonical(): i for i, k in enumerate(map(tuple, keys))}


def validate_picks(proposals: Iterable[object], *, ids: IssuedIds, ctx: SelectionContext, taken: Sequence[Triplet],
                   is_live: Callable[[str], bool], slots: int, max_per_hypothesis: int,
                   in_scope: Callable[[str, Triplet], bool] | None = None,
                   ) -> tuple[list[tuple[Pick, Triplet]], list[Refusal]]:
    """The valid picks among the LLM's proposals (in order, at most `slots`) and a refusal per
    invalid one. `taken` are the experiments already in the batch (the model slots).

    `proposals` are objects with candidate_id, hypothesis_id, expected and reason (`PickProposal`).
    `in_scope(hid, triplet)`: whether the experiment's drug pair is in the hypothesis' scope (None:
    no check)."""
    pos = positions_of(ctx)
    code, allowance = allowance_for(ctx, ctx.max_lines_per_pair)
    left = allowance.copy()
    in_batch = {Triplet(*map(str, t)).canonical() for t in taken}
    for t in in_batch:
        if t in pos:
            left[code[pos[t]]] -= 1
    per_hyp: Counter[str] = Counter()
    out: list[tuple[Pick, Triplet]] = []
    refused: list[Refusal] = []
    for p in proposals:
        cid = str(getattr(p, "candidate_id", "") or "").strip().upper()
        hid = str(getattr(p, "hypothesis_id", "") or "").strip()
        expected = str(getattr(p, "expected", "") or "").strip().lower().replace(" ", "_")

        def refuse(reason: str) -> None:
            refused.append(Refusal(cid, hid, reason))

        if len(out) >= slots:
            refuse(f"the batch has only {slots} LLM slots")
            continue
        t = ids.get(cid)
        if t is None:
            refuse("ID not issued this round")
            continue
        if t not in pos:
            refuse("not an untested candidate")
            continue
        if t in in_batch:
            refuse("already in the batch")
            continue
        if not is_live(hid):
            refuse(f"hypothesis {hid or '(none)'} is not live")
            continue
        if in_scope is not None and not in_scope(hid, t):
            refuse(f"its drug pair is not in the scope of {hid}")
            continue
        if per_hyp[hid] >= max_per_hypothesis:
            refuse(f"{hid} already has {max_per_hypothesis} picks this round")
            continue
        if expected not in EXPECTATIONS:
            refuse(f"expected must be one of {', '.join(EXPECTATIONS)}")
            continue
        c = code[pos[t]]
        if left[c] <= 0:
            refuse("its drug pair has no lines left under the per-pair rule")
            continue
        pick = Pick(candidate_id=cid, hypothesis_id=hid, expected=expected,  # type: ignore[arg-type]
                    reason=str(getattr(p, "reason", "") or "")[:600])
        out.append((pick, t))
        in_batch.add(t)
        left[c] -= 1
        per_hyp[hid] += 1
    return out, refused


def ucb_topup(ctx: SelectionContext, target: str, fixed: Sequence[Triplet], k: int,
              ucb: UCBSelector | None = None) -> list[Triplet]:
    """bo_ucb's diverse greedy pick, continued from the experiments already in the batch (`fixed`),
    until the batch holds `k`; returns only the new experiments.

    Exactly `UCBSelector.select` continued: the same UCB score, the same shortlist (top
    `ucb.shortlist` within each pair's allowance at the start of the round), the same [0, 1]
    rescaling over that shortlist, the same similarity. The fixed experiments count against their
    pairs' allowances and their similarity enters the diversity penalty, as if bo_ucb had picked
    them. With `fixed` = bo_ucb's own first picks the result is the rest of bo_ucb's batch."""
    ucb = ucb or UCBSelector()
    n_new = k - len(fixed)
    if n_new <= 0:
        return []
    scores = ctx.pred.ucb(target, ucb.beta)
    code, allowance = allowance_for(ctx, ctx.max_lines_per_pair)
    if ctx.max_lines_per_pair is None:
        short = top_k(scores, max(ucb.shortlist, k))
    else:
        masked = np.where(allowance[code] > 0, scores, -np.inf)
        short = top_k(masked, max(ucb.shortlist, k))
        short = short[np.isfinite(masked[short])]
    if not len(short):
        return []
    pos = positions_of(ctx)
    fixed_rows = [pos[t] for t in (Triplet(*map(str, f)).canonical() for f in fixed) if t in pos]
    s = scores[short]
    span = s.max() - s.min()
    z = (s - s.min()) / (span if span > 0 else 1.0)
    left = allowance.copy()
    for r in fixed_rows:
        left[code[r]] -= 1
    in_short = {int(r): i for i, r in enumerate(short)}
    taken = left[code[short]] <= 0
    for r in fixed_rows:
        if r in in_short:
            taken[in_short[r]] = True
    picks: list[int] = []

    def take(i: int) -> None:
        picks.append(i)
        taken[i] = True
        c = code[short[i]]
        left[c] -= 1
        if left[c] <= 0:
            taken[code[short] == c] = True

    if ucb.alpha == 0:
        for i in np.argsort(-z, kind="stable"):
            if len(picks) >= n_new:
                break
            if not taken[i]:
                take(int(i))
        return ctx.triplets(short[picks])
    if ctx.model is None:
        raise ValueError("the bo_ucb top-up needs the model's similarity")
    # rows for the similarity: the shortlist, then any fixed experiment outside it
    extra = [r for r in fixed_rows if r not in in_short]
    frame_rows = np.concatenate([short, np.asarray(extra, dtype=int)])
    sim = ctx.model.similarity(ctx.candidates.iloc[frame_rows], target)
    sim_to = sim if callable(sim) else cosine_similarity(sim)
    n_short = len(short)
    maxsim = np.full(n_short, -np.inf)
    frame_pos = {int(r): i for i, r in enumerate(frame_rows)}
    for r in fixed_rows:
        maxsim = np.maximum(maxsim, np.asarray(sim_to(frame_pos[r]))[:n_short])
    for _ in range(n_new):
        if taken.all():
            break
        penalty = np.where(np.isfinite(maxsim), maxsim, 0.0)
        score = np.where(taken, -np.inf, (1 - ucb.alpha) * z - ucb.alpha * penalty)
        i = int(np.argmax(score))
        take(i)
        maxsim = np.maximum(maxsim, np.asarray(sim_to(i))[:n_short])
    return ctx.triplets(short[picks])
