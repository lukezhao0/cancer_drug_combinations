"""The agent selector (target_design.md §8): one more `Selector`, built once per campaign.

It sees only the runner's `SelectionContext` (candidates, revealed history, the shared GP and its
predictions, the public thresholds), never the oracle (agent-builder rule 3). The runner builds it
once per campaign and calls `select` every round, so state carried between rounds (hypotheses, the
predictions behind last round's picks) lives on the instance.

Status (M6 Step 2): the skeleton. Every pick is `bo_ucb`'s pick, so a campaign must reproduce a
`bo_ucb` campaign with the same seed exactly; that equality is the plumbing test for everything
after it. Each pick is still written to `picks.jsonl` with its source, the record later steps
extend with the hypothesis it cites. Each round the agent also builds the shortlist the LLM will be
shown and flags last round's surprises, and logs both; neither changes a pick yet. The shortlist's
wildcard draw is the only use of the selection rng, and bo_ucb draws none, so the picks are
unaffected.

Artifacts, when the runner passes `artifacts_dir` (`<out>/runs/<run_id>.agent/`):

    config.json      the settings (AgentConfig) and their digest
    picks.jsonl      one line per pick: round, slot, triplet, source, hypothesis_id
    shortlist.jsonl  one line per shortlisted row: round, rank, triplet, source, GP mean/std, P(hit)
    surprises.jsonl  one line per surprise: the result, the prediction saved when it was picked, z
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from combo_agent.lab.oracle import Result, Triplet
from combo_agent.selectors.agent.config import AgentConfig
from combo_agent.selectors.agent.shortlist import Shortlist, build_shortlist, positions
from combo_agent.selectors.agent.surprises import BatchPredictions, Surprise, flag_surprises
from combo_agent.selectors.base import SelectionContext
from combo_agent.selectors.baselines import UCBSelector


def next_round(history: Sequence[Result]) -> int:
    """The round the batch being chosen will be revealed in (the seed set is round 0)."""
    return max((r.round for r in history), default=0) + 1


class AgentSelector:
    needs_model = True

    def __init__(self, config: AgentConfig | None = None, artifacts_dir: Path | str | None = None) -> None:
        self.config = config or AgentConfig()
        self.name = self.config.name
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir is not None else None
        #: the numeric fallback and the safety-net slots: exactly the bo_ucb baseline
        self._ucb = UCBSelector()
        #: the GP's prediction for each pick, saved when it was picked (for next round's surprises)
        self.saved = BatchPredictions()
        self.surprises: list[Surprise] = []
        self.closed = False
        if self.artifacts_dir is not None:
            self.artifacts_dir.mkdir(parents=True, exist_ok=True)
            record = {"settings": self.config.settings(), "digest": self.config.digest()}
            (self.artifacts_dir / "config.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")

    def select(self, ctx: SelectionContext, batch_size: int, target: str,
               rng: np.random.Generator) -> list[Triplet]:
        round_idx = next_round(ctx.history)
        cfg = self.config
        new = flag_surprises(ctx.history, self.saved.get(round_idx - 1), round_idx - 1, target, cfg.surprise_z)
        self.surprises.extend(new)
        shortlist = build_shortlist(ctx, target, rng, n_ucb=cfg.shortlist_ucb, n_std=cfg.shortlist_std,
                                    n_wild=cfg.shortlist_wild, beta=self._ucb.beta,
                                    max_lines_per_pair=cfg.shortlist_max_lines_per_pair)
        self._log_round(round_idx, ctx, shortlist, new)
        batch = self._ucb.select(ctx, batch_size, target, rng)
        rows = positions(ctx, batch)
        self.saved.record(round_idx, batch, ctx.pred.mean(target)[rows], ctx.pred.std(target)[rows])
        self._log_picks(round_idx, batch, source="model")
        return batch

    def close(self) -> None:
        """End of campaign. Idempotent."""
        self.closed = True

    def _append(self, name: str, records: list[dict]) -> None:
        if self.artifacts_dir is None or not records:
            return
        with (self.artifacts_dir / name).open("a") as f:
            for rec in records:
                f.write(json.dumps(rec, sort_keys=True) + "\n")

    def _log_round(self, round_idx: int, ctx: SelectionContext, shortlist: Shortlist, new: list[Surprise]) -> None:
        if self.artifacts_dir is None:
            return
        df = shortlist.frame(ctx)
        self._append("shortlist.jsonl", [
            {"round": round_idx, "rank": i, "drug_a": r.drug_a, "drug_b": r.drug_b, "cellosaurus_ac": r.cellosaurus_ac,
             "source": r.source, "mean": round(float(r.mean), 4), "std": round(float(r.std), 4),
             "p_hit": round(float(r.p_hit), 4)} for i, r in enumerate(df.itertuples())])
        self._append("surprises.jsonl", [{"flagged_in_round": round_idx, **s.to_dict()} for s in new])

    def _log_picks(self, round_idx: int, batch: list[Triplet], source: str) -> None:
        if self.artifacts_dir is None:
            return
        with (self.artifacts_dir / "picks.jsonl").open("a") as f:
            for slot, t in enumerate(batch):
                rec = {"round": round_idx, "slot": slot, "drug_a": t.drug_a, "drug_b": t.drug_b,
                       "cellosaurus_ac": t.cellosaurus_ac, "source": source, "hypothesis_id": None}
                f.write(json.dumps(rec, sort_keys=True) + "\n")
