"""The agent selector (target_design.md §8): one more `Selector`, built once per campaign.

It sees only the runner's `SelectionContext` (candidates, revealed history, the shared GP and its
predictions, the public thresholds), never the oracle (agent-builder rule 3). The runner builds it
once per campaign and calls `select` every round, so state carried between rounds (hypotheses, the
predictions behind last round's picks) lives on the instance.

Two modes (`AgentConfig.mode`):

`ucb` (Steps 1-4), the skeleton. Every pick is `bo_ucb`'s pick, so a campaign must reproduce a
`bo_ucb` campaign with the same seed exactly; that equality is the plumbing test for everything
after it. Each pick is still written to `picks.jsonl` with its source, the record later steps
extend with the hypothesis it cites. Each round the agent also builds the shortlist the LLM will be
shown and flags last round's surprises, and logs both; neither changes a pick yet. The shortlist's
wildcard draw is the only use of the selection rng, and bo_ucb draws none, so the picks are
unaffected. Since Step 4 the agent also keeps its memory (`memory.py`): the seed-set median is
fixed at round 1, each surprise is filed as an observation, and the memory is written every round.
With no LLM there are no hypotheses yet, so this too changes no pick.

`llm` (Step 5). The same bookkeeping, then one LLM round (`round.py`) on a persistent event loop:
bo_ucb's first `min_model_slots` picks, the LLM's valid picks, a bo_ucb top-up continued from them.
Each LLM pick's result is filed the next round as an observation with its code verdict (both bases,
`verdicts.py`), using the prediction saved when it was picked (mean, std and noise std). A round
that fails (two unparsable answers in a stage, a cap, any exception) is a bo_ucb round, logged to
`fallbacks.jsonl`, and the memory is restored to how it was before that round. The LLM, the
FeatureStore view and the literature backend can be injected (tests pass FakeLLM, a toy store and a
fake search); otherwise the store is the real data cache's view, the LLM is `llm.AgentLLM` (temperature
0 in every request and cache key, the cache outside every run folder; Step 6) and literature is the
leakage-filtered PubMed search with its audit log in the run folder (H29).

Safety (Step 6). An attempt to read an outcome file during the round (`OutcomeAccessError`) is never
turned into a bo_ucb round: it stops the campaign. A variant with literature on refuses to run without
a literature backend (H29: it would silently be `agent_no_lit`). In `agent_masked` the store is a
`masking.MaskedView` (drug codes for names) and the code map is written to `mask.json` (Step 7).

Artifacts, when the runner passes `artifacts_dir` (`<out>/runs/<run_id>.agent/`):

    config.json      the settings (AgentConfig) and their digest
    picks.jsonl      one line per pick: round, slot, triplet, source, hypothesis_id
    shortlist.jsonl  one line per shortlisted row: round, rank, triplet, source, GP mean/std, P(hit)
    surprises.jsonl  one line per surprise: the result, the prediction saved when it was picked, z
    state_rNN.json   the memory as the agent goes into choosing round NN (hypotheses, observations,
                     specs, frozen predictions; `AgentMemory.snapshot()`); `state_final.json` at close
    llm mode only:
    rounds.jsonl     one line per round: slots by source, refusals, expected hits vs bo_ucb's batch,
                     spend, events
    llm_calls.jsonl  one line per model call: round, stage, attempt, tokens, cost, cached
    prompts.jsonl    every prompt sent, in full (the Step 6 leak scan reads it)
    tool_calls.jsonl every tool call and what it returned (`ToolCallLog`, stamped with the round)
    fallbacks.jsonl  one line per round that fell back to bo_ucb, with the reason
    llm.json         the provider: class, model, temperature, cache file (never credentials)
    literature_audit.jsonl  every literature search: PMIDs retrieved, shown and withheld (M5)
    mask.json        agent_masked only: drug ID -> code
"""

from __future__ import annotations

import asyncio
import json
import math
import traceback
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from combo_agent.lab.oracle import Result, Triplet
from combo_agent.lab.outcomes import OutcomeAccessError
from combo_agent.selectors.agent.config import AgentConfig
from combo_agent.selectors.agent.llm import CapReached, CostMeter
from combo_agent.selectors.agent.memory import AgentMemory, ScopeResolver
from combo_agent.selectors.agent.records import Pick, SavedPrediction
from combo_agent.selectors.agent.shortlist import Shortlist, build_shortlist, positions
from combo_agent.selectors.agent.surprises import BatchPredictions, Surprise, flag_surprises
from combo_agent.selectors.base import SelectionContext
from combo_agent.selectors.baselines import UCBSelector


def next_round(history: Sequence[Result]) -> int:
    """The round the batch being chosen will be revealed in (the seed set is round 0)."""
    return max((r.round for r in history), default=0) + 1


def build_llm(config: AgentConfig) -> Any:
    """The provider-backed LLM for `mode: llm` (`llm.build_llm`: temperature in the request and the
    cache key, E4; schema content in the cache key and the cache outside any `*.agent/` folder, H13;
    a model in our price table; credentials from `.env`)."""
    from combo_agent.selectors.agent import llm as agent_llm

    return agent_llm.build_llm(config.model, config.temperature, config.reasoning_effort, config.max_tokens)


def default_literature(artifacts_dir: Path | None) -> Any:
    """The leakage-filtered PubMed search (M5), auditing every call into the run folder."""
    if artifacts_dir is None:
        raise ValueError("literature search needs a run folder for its audit log (pass artifacts_dir)")
    from combo_agent.literature.retrieval import LiteratureSearch

    return LiteratureSearch.default(Path(artifacts_dir) / "literature_audit.jsonl")


def mask_store(view: Any, artifacts_dir: Path | None) -> Any:
    """agent_masked: the store view with drug codes for names (`masking.py`); the code map is written
    to the run folder."""
    from combo_agent.selectors.agent.masking import MaskedView, NameMask

    mask = NameMask.build(view.drugs["drug_id"].astype(str))
    if artifacts_dir is not None:
        mask.write(Path(artifacts_dir) / "mask.json")
    return MaskedView(view, mask)


def default_store() -> Any:
    """The agent's FeatureStore view of the real data cache (selectable lines only; A5)."""
    from combo_agent.tools.store import FeatureStore

    return FeatureStore().view()


class AgentSelector:
    needs_model = True

    def __init__(self, config: AgentConfig | None = None, artifacts_dir: Path | str | None = None, *,
                 llm: Any = None, store: Any = None, literature: Any = None) -> None:
        self.config = config or AgentConfig()
        self.name = self.config.name
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir is not None else None
        #: the numeric fallback and the safety-net slots: exactly the bo_ucb baseline
        self._ucb = UCBSelector()
        #: the GP's prediction for each pick, saved when it was picked (for next round's surprises)
        self.saved = BatchPredictions()
        self.surprises: list[Surprise] = []
        #: hypotheses and observations; built at the first round (it needs the target and threshold)
        self.memory: AgentMemory | None = None
        self.closed = False
        # llm mode: the model, the store view, the literature backend, the event loop, the meter
        self._llm = llm
        self._store = store
        self.literature = literature
        #: agent_masked: True once the store view is the masked one
        self._masked = False
        self._runner: asyncio.Runner | None = None
        self.meter = CostMeter(self.config.caps, self.config.model)
        #: round -> {triplet: Pick} for the LLM picks of that round's batch (filed when revealed)
        self.pending: dict[int, dict[Triplet, Pick]] = {}
        self.fallbacks: list[dict[str, Any]] = []
        #: the campaign's literature searches: query words -> (round, papers returned) (H79)
        self.searches: dict[str, tuple[int, int]] = {}
        if self.artifacts_dir is not None:
            self.artifacts_dir.mkdir(parents=True, exist_ok=True)
            record = {"settings": self.config.settings(), "digest": self.config.digest()}
            (self.artifacts_dir / "config.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")

    def select(self, ctx: SelectionContext, batch_size: int, target: str,
               rng: np.random.Generator) -> list[Triplet]:
        round_idx = next_round(ctx.history)
        cfg = self.config
        llm_mode = cfg.mode == "llm"
        new = flag_surprises(ctx.history, self.saved.get(round_idx - 1), round_idx - 1, target, cfg.surprise_z)
        self.surprises.extend(new)
        memory = self._memory(ctx, target)
        if llm_mode and memory is None:
            raise ValueError("mode: llm needs the public hit thresholds and a seed set")
        if memory is not None:
            for s in new:
                memory.record_surprise(s, label=self._label(s.triplet) if llm_mode else None)
            if llm_mode:
                self._file_results(ctx, round_idx - 1, memory)
            if self.artifacts_dir is not None:
                memory.write(self.artifacts_dir / f"state_r{round_idx:02d}.json", round_idx)
        shortlist = build_shortlist(ctx, target, rng, n_ucb=cfg.shortlist_ucb, n_std=cfg.shortlist_std,
                                    n_wild=cfg.shortlist_wild, beta=self._ucb.beta,
                                    max_lines_per_pair=cfg.shortlist_max_lines_per_pair)
        self._log_round(round_idx, ctx, shortlist, new)
        batch = self._ucb.select(ctx, batch_size, target, rng)
        sources = ["model"] * len(batch)
        picks: dict[Triplet, Pick] = {}
        if llm_mode:
            batch, sources, picks = self._llm_round(ctx, batch_size, target, round_idx, shortlist, batch)
        rows = positions(ctx, batch)
        noise = ctx.pred.noise_std(target) if hasattr(ctx.pred, "noise_std") else None
        self.saved.record(round_idx, batch, ctx.pred.mean(target)[rows], ctx.pred.std(target)[rows],
                          None if noise is None else np.asarray(noise)[rows])
        self.pending[round_idx] = picks
        self._log_picks(round_idx, batch, sources, picks)
        return batch

    # -- llm mode -----------------------------------------------------------------------------------

    @property
    def store(self) -> Any:
        if self._store is None:
            self._store = default_store()
        if self.config.mask_names and not self._masked:
            self._store, self._masked = mask_store(self._store, self.artifacts_dir), True
        return self._store

    @property
    def llm(self) -> Any:
        if self._llm is None:
            self._llm = build_llm(self.config)
            self._write_llm_record()
        return self._llm

    def _literature(self) -> Any:
        """The literature backend, or None when the variant turns literature off. Built outside the
        fallback net: a variant with literature must not run without it (H29)."""
        if not self.config.use_literature:
            return None
        if self.literature is None:
            self.literature = default_literature(self.artifacts_dir)
        return self.literature

    def _write_llm_record(self) -> None:
        if self.artifacts_dir is None:
            return
        llm, cache = self._llm, getattr(self._llm, "cache", None)
        rec = {"class": f"{type(llm).__module__}.{type(llm).__qualname__}", "model": getattr(llm, "model", None),
               "temperature": getattr(llm, "temperature", None),
               "reasoning_effort": getattr(llm, "reasoning_effort", None),
               "cache": str(getattr(cache, "path", None)) if cache is not None and getattr(cache, "enabled", True) else None}
        (self.artifacts_dir / "llm.json").write_text(json.dumps(rec, indent=2, sort_keys=True) + "\n")

    def _run(self, coro: Any) -> Any:
        if self._runner is None:
            self._runner = asyncio.Runner()
        return self._runner.run(coro)

    def _label(self, t: Triplet) -> str:
        st = self.store
        try:
            return f"{st.drug_name(t.drug_a)} + {st.drug_name(t.drug_b)} in {st.line_name(t.cellosaurus_ac)}"
        except KeyError:
            return f"{t.drug_a} + {t.drug_b} in {t.cellosaurus_ac}"

    def _file_results(self, ctx: SelectionContext, round_idx: int, memory: AgentMemory) -> None:
        """File each revealed result of round `round_idx`'s LLM picks with its code verdict."""
        picks = self.pending.get(round_idx) or {}
        if not picks:
            return
        saved = self.saved.get(round_idx)
        for r in ctx.history:
            if r.round != round_idx:
                continue
            t = r.triplet.canonical()
            pick = picks.get(t)
            y = r.y_syn if memory.target == "syn" else r.y_inh
            if pick is None or t not in saved or y is None or math.isnan(float(y)):
                continue
            if pick.hypothesis_id not in memory.state.hypotheses:
                continue
            mean, std = saved[t]
            sp = SavedPrediction(mean=mean, std=std, noise_std=self.saved.noise(round_idx, t))
            memory.record_result(r, pick.hypothesis_id, pick.expected, sp, label=self._label(t))

    def _llm_round(self, ctx: SelectionContext, batch_size: int, target: str, round_idx: int,
                   shortlist: Shortlist, ucb_batch: list[Triplet]) -> tuple[list[Triplet], list[str], dict]:
        from combo_agent.selectors.agent.round import RoundInputs, StageFailed, run_round

        memory = self.memory
        assert memory is not None
        fallback = ucb_batch, ["fallback"] * len(ucb_batch), {}
        if self.meter.campaign_capped:
            self._fallback(round_idx, "campaign_cap", "the campaign cap was reached earlier")
            return fallback
        # outside the fallback: a missing provider or data cache must stop the campaign, not turn it
        # silently into bo_ucb rounds
        llm, store, literature = self.llm, self.store, self._literature()
        snap = memory.snapshot()
        try:
            out = run_round(RoundInputs(ctx=ctx, target=target, round_idx=round_idx, batch_size=batch_size,
                                        shortlist=shortlist, ucb_batch=ucb_batch, memory=memory, store=store,
                                        llm=llm, meter=self.meter, config=self.config,
                                        literature=literature, artifacts_dir=self.artifacts_dir,
                                        searches=self.searches), self._run)
        except OutcomeAccessError:
            # a label read was attempted (and refused): never a quiet bo_ucb round; stop the campaign
            self._append("fallbacks.jsonl", [{"round": round_idx, "kind": "outcome_access", "reason": "campaign stopped"}])
            raise
        except (CapReached, StageFailed, Exception) as e:  # noqa: BLE001 - any failure is a bo_ucb round
            self.memory = AgentMemory.restore(snap, resolver=memory.resolver)
            self.memory.hold_idle()  # H81: a bo_ucb round is no hypothesis' idle round
            kind = ("campaign_cap" if isinstance(e, CapReached) and e.scope == "campaign" else
                    "round_cap" if isinstance(e, CapReached) else
                    "stage_failed" if isinstance(e, StageFailed) else "exception")
            self._fallback(round_idx, kind, f"{type(e).__name__}: {e}",
                           traceback.format_exc(limit=8) if kind == "exception" else None)
            return fallback
        self._append("rounds.jsonl", [{**out.summary, "events": out.events,
                                       "refusals": [x.to_dict() for x in out.refusals]}])
        return out.batch, out.sources, out.picks

    def _fallback(self, round_idx: int, kind: str, reason: str, tb: str | None = None) -> None:
        rec = {"round": round_idx, "kind": kind, "reason": reason, "spend_campaign": self.meter.campaign.to_dict()}
        if tb:
            rec["traceback"] = tb
        self.fallbacks.append(rec)
        self._append("fallbacks.jsonl", [rec])

    def _memory(self, ctx: SelectionContext, target: str) -> AgentMemory | None:
        """The campaign's memory, built at the first round. None without public thresholds (some
        synthetic tests) or without a seed set to fix the median reference."""
        if self.memory is None and ctx.thresholds is not None:
            cfg = self.config
            memory = AgentMemory(target, ctx.thresholds["y_syn" if target == "syn" else "y_inh"],
                                 max_live=cfg.max_live_hypotheses, cooldown=cfg.cooldown_rounds,
                                 verdict_z=cfg.verdict_z, verdict_basis=cfg.verdict_basis,
                                 max_pairs=cfg.max_pairs_per_hypothesis, observation_space=cfg.observation_space,
                                 chance_inflation=cfg.chance_inflation)
            try:
                memory.set_reference(ctx.history)
            except ValueError:
                return None
            if cfg.mode == "llm":
                memory.resolver = ScopeResolver.from_store(self.store)
            self.memory = memory
        return self.memory

    def close(self) -> None:
        """End of campaign: write the final memory, close the LLM and the event loop. Idempotent."""
        if self.closed:
            return
        self.closed = True
        if self.memory is not None and self.artifacts_dir is not None:
            self.memory.write(self.artifacts_dir / "state_final.json", -1)
        if self._runner is not None:
            try:
                if self._llm is not None and hasattr(self._llm, "aclose"):
                    self._runner.run(self._llm.aclose())
            finally:
                self._runner.close()
                self._runner = None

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

    def _log_picks(self, round_idx: int, batch: list[Triplet], sources: Sequence[str] | str,
                   picks: dict[Triplet, Pick] | None = None) -> None:
        if self.artifacts_dir is None:
            return
        if isinstance(sources, str):
            sources = [sources] * len(batch)
        picks = picks or {}
        with (self.artifacts_dir / "picks.jsonl").open("a") as f:
            for slot, (t, src) in enumerate(zip(batch, sources)):
                p = picks.get(Triplet(*map(str, t)).canonical())
                rec = {"round": round_idx, "slot": slot, "drug_a": t.drug_a, "drug_b": t.drug_b,
                       "cellosaurus_ac": t.cellosaurus_ac, "source": src,
                       "hypothesis_id": p.hypothesis_id if p else None}
                if p is not None:
                    rec.update(candidate_id=p.candidate_id, expected=p.expected, reason=p.reason)
                f.write(json.dumps(rec, sort_keys=True) + "\n")
