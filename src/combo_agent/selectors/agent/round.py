"""One LLM round of the agent (M6 Step 5; target_design.md §8 steps 4-8; m6-agent.md Step 5).

`LLMRound.run()` is one round's reasoning, given what the selector has already done this round
(surprises flagged, last round's results filed with code verdicts, shortlist built, bo_ucb's batch
computed). It returns the batch; it never touches the oracle and never refits the model.

    stage        call                          what it changes
    exploit      complete (round >= 2)         keep / set aside each live hypothesis that has results
    explore      complete                      registers new hypotheses (code checks each), revivals
    select       complete                      at most `select_k` hypotheses to analyse
    analysis     converse per hypothesis,      literature / database observations with verdicts;
                 one after another (H3)        candidate IDs (via `resolve`) that test it
    comparative  complete                      discriminating requests; code resolves each to IDs
    assemble     complete                      at most k - min_model_slots picks, each citing a live
                                               hypothesis with an expectation
    critic       complete (if any pick)        flags; one optional revision of the pick list

Then code builds the batch (`assemble.py`): bo_ucb's first `min_model_slots` picks, the valid LLM
picks, and a bo_ucb top-up continued from them.

**Failure rules.** A single-call stage whose answer can't be parsed is asked once more; a second
failure raises `StageFailed`. A cap raises `CapReached`. The selector turns either, or any other
exception, into a bo_ucb round (logged to `fallbacks.jsonl`) and restores the memory to how it was
before the round. One candidate analysis that ends without its submit call gets one recovery call
(the stage prompt plus its tool results, H12); if that fails too, that analysis contributes nothing
and the round goes on (one of up to five analyses; logged as an event, not a fallback).

**Label access stops the campaign.** A tool that tries to open an outcome file while the guard is
armed (`lab/outcomes.py`, `OutcomeAccessError`) ends the analysis at once (no further model call)
and the error is raised out of the round: the selector never turns it into a bo_ucb round, so the
campaign stops instead of continuing as if nothing happened (Step 6).

**Masked runs** (`agent_masked`, Step 7): the store view prints drug codes, the tools are the masked
probes (neutral schemas, `masking.py`), and a refused drug request is not echoed with the names the
LLM typed. No text is rewritten after the fact (that would confirm a guessed name; `masking.py`).

**Reproducibility.** Analyses run one after another, so `resolve` issues IDs in a fixed order and
every prompt (and so every cache key) is a function of the round's inputs (H3). Shortlist IDs are
issued before any stage runs.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pydantic import BaseModel
from sheldon.core.types import Usage
from sheldon.methods.stage import Prompt, from_call, split_source

from combo_agent.lab.oracle import Result, Triplet, is_hit_value
from combo_agent.lab.outcomes import OutcomeAccessError
from combo_agent.selectors.agent import schemas as S
from combo_agent.selectors.agent.assemble import Refusal, positions_of, ucb_topup, validate_picks
from combo_agent.selectors.agent.config import PROMPT_DIR, AgentConfig
from combo_agent.selectors.agent.llm import CostMeter
from combo_agent.selectors.agent.memory import LIVE, AgentMemory, canonical_pair, pool_pairs
from combo_agent.selectors.agent.records import Pick
from combo_agent.selectors.agent.shortlist import TARGET_LABEL, Shortlist, render_shortlist
from combo_agent.selectors.base import SelectionContext, pair_allowance
from combo_agent.tools import ToolError, campaign, registry, rules
from combo_agent.tools.campaign import IssuedIds, RoundView, fmt_int, fmt_pct, hit_probability
from combo_agent.tools.probes import RENDER_LIMIT, ToolCallLog, as_probes

#: surprises shown to explore (most recent first)
MAX_SURPRISES = 15
#: pairs listed in the campaign status (most paid hits first)
STATUS_PAIRS = 25
#: single_hyp: result lines shown per hypothesis (most recent last)
NOTE_LINES = 8
#: appended to a single-call stage's prompt when its first answer could not be parsed (H41)
RETRY_NOTE = ("\n\n---\n\nYour previous answer to this request could not be read as the required structure. "
              "Answer again, in exactly that structure.")
#: refused picks shown to the next round (most recent first)
MAX_PICK_REFUSALS = 12
#: fill_slots: the heading of the explore retry's added section (tests look for it)
THIN_POOL_HEADER = "## Not enough live hypotheses to fill this round's picks"
#: expectations, in the order the chance rates are stated
EXPECTATIONS = ("hit", "above_median", "below_median")


#: the tools whose output an observation of each kind may rest on (O-13, H44): the drug and
#: cell-line tools for `database`, PubMed for `literature`. The campaign tools (query_model, resolve,
#: get_history) return the model's predictions or revealed results, which are not evidence
EVIDENCE_TOOLS: dict[str, frozenset[str]] = {
    "database": frozenset(t.name for t in registry.TOOLS if t.needs == "features"),
    "literature": frozenset({"search_literature"}),
}


def kind_refusal(kind: str, called: set[str]) -> str | None:
    """Why an observation of `kind` can't be filed by an analysis that ran the tools `called`, or
    None when one of them is a tool of that kind (O-13)."""
    allowed = EVIDENCE_TOOLS.get(kind)
    if allowed is None or called & allowed:
        return None
    what = ("search_literature" if kind == "literature"
            else "a drug or cell-line tool (" + ", ".join(sorted(allowed)) + ")")
    return (f"a {kind} observation needs a successful call to {what} in the same analysis; "
            "query_model, resolve and get_history are not evidence; refused")


def pmids_in(sources: Sequence[str]) -> set[str]:
    """The PMIDs a list of sources names ("PMID 123", "123", "pmid:123")."""
    return {m for src in sources for m in re.findall(r"\d+", str(src))}


def _hid_order(hid: str) -> tuple[int, str]:
    """h2 before h10."""
    m = re.search(r"\d+", hid)
    return (int(m.group()) if m else 0, hid)


class StageFailed(RuntimeError):
    """A stage's answer could not be parsed twice in a row."""


# -- prompts --------------------------------------------------------------------------------------

_env = Environment(loader=FileSystemLoader(str(PROMPT_DIR)), undefined=StrictUndefined, autoescape=False,
                   trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=False)
_compiled: dict[str, dict[str, Any]] = {}


def render(name: str, **context: Any) -> Prompt:
    """Render `prompts/<name>.prompt` ([system] / [user] split on the source, as SHELDON does)."""
    if name not in _compiled:
        source = (PROMPT_DIR / f"{name}.prompt").read_text(encoding="utf-8")
        _compiled[name] = {k: _env.from_string(v) for k, v in split_source(source).items()}
    sections = _compiled[name]
    system = sections["system"].render(**context).strip() if "system" in sections else ""
    user = sections["user"].render(**context).strip()
    if not user:
        raise ValueError(f"{name}.prompt rendered an empty [user] section")
    return Prompt(system=system, user=user)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def template_sha(name: str) -> str:
    """sha256 (16 hex) of a stage template's source (the system include is hashed by the digest)."""
    return _sha((PROMPT_DIR / f"{name}.prompt").read_text(encoding="utf-8"))


# -- what the round is given and what it returns ---------------------------------------------------

@dataclass
class RoundInputs:
    ctx: SelectionContext
    target: str
    round_idx: int
    batch_size: int
    shortlist: Shortlist
    #: bo_ucb's full batch for this round: the model slots are its prefix, and the fallback
    ucb_batch: list[Triplet]
    memory: AgentMemory
    store: Any  # the agent's FeatureStore view
    llm: Any  # a SHELDON LLM (FakeLLM in tests)
    meter: CostMeter
    config: AgentConfig
    literature: Any = None
    artifacts_dir: Path | None = None
    #: the campaign's literature searches so far (`capacity_fixes`, H79): the query's words (lower
    #: case, sorted) -> (round, papers returned); kept by the selector across rounds
    searches: dict[str, tuple[int, int]] | None = None


def query_words(query: Any) -> str:
    """A literature query's words, lower case, deduplicated and sorted: the same search in another order."""
    return " ".join(sorted(set(re.findall(r"[a-z0-9]+", str(query or "").lower()))))


@dataclass
class RoundOutput:
    batch: list[Triplet]
    sources: list[str]
    #: the LLM picks in the batch: triplet -> Pick
    picks: dict[Triplet, Pick]
    refusals: list[Refusal]
    summary: dict[str, Any]
    events: list[dict[str, Any]] = field(default_factory=list)


# -- the round ------------------------------------------------------------------------------------

class LLMRound:
    def __init__(self, inp: RoundInputs) -> None:
        self.inp = inp
        self.cfg = inp.config
        self.ctx = inp.ctx
        self.memory = inp.memory
        self.store = inp.store
        self.r = inp.round_idx
        self.ids = IssuedIds(self.r)
        self.view = RoundView(inp.ctx, inp.store, self.ids, inp.target)
        self.events: list[dict[str, Any]] = []
        self.calls: list[dict[str, Any]] = []
        self.n_model = min(self.cfg.min_model_slots, inp.batch_size, len(inp.ucb_batch))
        self.slots = max(inp.batch_size - self.n_model, 0)
        #: H67: LLM picks the live hypotheses could supply at assembly (0 when nothing was assembled)
        self.capacity = 0
        self.threshold = float(inp.ctx.thresholds[f"y_{inp.target}"])
        self.pool = pool_pairs(map(tuple, inp.ctx.candidates[["drug_a", "drug_b"]].astype(str)
                                   .drop_duplicates().to_numpy()), inp.ctx.history)
        tools_log = ToolCallLog(inp.artifacts_dir / "tool_calls.jsonl", round=self.r) if inp.artifacts_dir else None
        self.tool_log = tools_log
        backends = {"features": inp.store, "model": self.view, "oracle": self.view,
                    "literature": inp.literature if self.cfg.use_literature else None}
        if self.cfg.mask_names:
            from combo_agent.selectors.agent.masking import MaskedView, masked_probes

            if not isinstance(inp.store, MaskedView):
                raise ValueError("a masked run needs the masked store view")
            probes = masked_probes(backends, tools_log, hide_args=registry.AGENT_HIDDEN_ARGS)
        else:
            probes = as_probes(backends, tools_log, hide_args=registry.AGENT_HIDDEN_ARGS)
        self.probes = {p.name: p for p in probes}
        if inp.artifacts_dir is not None and not (inp.artifacts_dir / "tools.json").exists():
            # the tool definitions the model is offered (names, descriptions, argument schemas): the
            # masked-run scan checks them too (H15)
            defs = [p.tool_definition() for p in probes] + [self.submit_tool()]
            (inp.artifacts_dir / "tools.json").write_text(json.dumps(defs, indent=2, sort_keys=True) + "\n")
        #: set when a tool tried to read an outcome file (raised after the analysis stops)
        self.guard_violation: OutcomeAccessError | None = None
        #: per analysed hypothesis, the PMIDs search_literature returned in its analysis (O-10)
        self.retrieved: dict[str, set[str]] = {}
        #: per analysed hypothesis, the tools that ran without error in its analysis (O-13)
        self.called: dict[str, set[str]] = {}
        #: H77: the experiments code issued IDs for in the live hypotheses' scopes (before assemble)
        self.scope_issued: set[Triplet] = set()
        self._open: set[tuple[str, str]] | None = None

    def submit_tool(self) -> dict[str, Any]:
        """The analysis' submit tool: with `plumbing_fixes`, the one whose schema marks the needed
        fields required (H64)."""
        return S.SUBMIT_ANALYSIS_REQUIRED if self.cfg.plumbing_fixes else S.SUBMIT_ANALYSIS

    def render(self, name: str, **context: Any) -> Prompt:
        return render(name, **self.common(), **context)

    # -- names, text blocks -----------------------------------------------------------------------

    def drug(self, d: str) -> str:
        if d.startswith("target:"):
            return d
        try:
            return self.store.drug_name(d)
        except KeyError:
            return d

    def line(self, ac: str) -> str:
        try:
            return self.view.line_label(ac)
        except KeyError:
            return ac

    def label(self, t: Triplet) -> str:
        return f"{self.drug(t.drug_a)} + {self.drug(t.drug_b)} in {self.line(t.cellosaurus_ac)}"

    def common(self) -> dict[str, Any]:
        cfg, mem = self.cfg, self.memory
        return dict(batch_size=self.inp.batch_size, target_label=TARGET_LABEL[self.inp.target].split(" (")[0],
                    threshold=f"{self.threshold:.2f}", rule=self.ctx.max_lines_per_pair,
                    model_slots=self.n_model, llm_slots=self.slots,
                    median=f"{mem.reference_median:.1f}", basis=cfg.verdict_basis, z=f"{cfg.verdict_z:g}",
                    no_skill_pct=int(round(100 * cfg.no_skill_rate)), chance=self.chance_text(), round=self.r,
                    masked=cfg.mask_names, needs_pmid=cfg.literature_needs_pmid,
                    kind_matches_tools=cfg.kind_matches_tools, literature=cfg.use_literature,
                    observation_space=self.memory.observation_space, plumbing_fixes=cfg.plumbing_fixes,
                    capacity_fixes=cfg.capacity_fixes, stale_rounds=cfg.stale_rounds, fill_slots=cfg.fill_slots)

    def chance_text(self) -> str:
        """What a hypothesis with no insight collects by chance, per expectation (H19, H30)."""
        rates = [(e, *self.cfg.chance(e)) for e in EXPECTATIONS]
        if len({(s, r) for _, s, r in rates}) == 1:
            _, s, r = rates[0]
            share = (f"about {int(round(100 * s))}% supporting and {int(round(100 * r))}% refuting results"
                     if s != r else f"about {int(round(100 * s))}% supporting and as many refuting results")
        else:
            share = "; ".join(f"`{e}` picks about {int(round(100 * s))}% supporting and {int(round(100 * r))}% "
                              f"refuting" for e, s, r in rates)
        return (f"A hypothesis with no real insight collects results by chance (on average {share}). Chance "
                "depends on the pick: a pick the model already rates far above the bar is supported by chance "
                "more often and hardly ever refuted. Each hypothesis shows what chance alone would give for its "
                "own picks, from the model's predictions made before them, with its spread: judge it by "
                "supports minus refutes against that, not by supports alone.")

    def rounds_text(self) -> str:
        """`Round r of R` when the runner tells the selector the budget left (H26), else `Round r`."""
        left = getattr(self.ctx, "budget_left", None)
        if left is None or self.inp.batch_size <= 0:
            return f"Round {self.r}"
        total = self.r - 1 + math.ceil(left / self.inp.batch_size)
        after = max(left - self.inp.batch_size, 0)
        return (f"Round {self.r} of {total}" + (" (the last round)" if after == 0 else
                                                f" ({after} paid experiments left after this batch)"))

    def status(self) -> str:
        """Campaign status: the scores so far (paid experiments only) and the pairs with hits."""
        hist: Sequence[Result] = self.ctx.history
        y = (lambda r: r.y_syn) if self.inp.target == "syn" else (lambda r: r.y_inh)
        paid = [r for r in hist if r.round > 0]
        tested = Counter((r.triplet.drug_a, r.triplet.drug_b) for r in hist)
        hits = Counter((r.triplet.drug_a, r.triplet.drug_b) for r in paid
                       if np.isfinite(y(r)) and is_hit_value(float(y(r)), self.threshold))
        c3 = sum(min(n, 3) for n in hits.values())
        conf = sum(1 for n in hits.values() if n >= 2)
        lines = [f"{self.rounds_text()}. Revealed so far: {len(paid)} paid results and {len(hist) - len(paid)} from the "
                 f"seed set. Paid hits: {sum(hits.values())}; capped3 {c3}; confirmed pairs {conf}."]
        if hits:
            cap = self.ctx.max_lines_per_pair
            lines.append("Pairs with paid hits (lines tested / hit lines" + (" / lines left" if cap else "") + "):")
            for p, n in sorted(hits.items(), key=lambda kv: (-kv[1], kv[0]))[:STATUS_PAIRS]:
                left = f" / {max(cap - tested[p], 0)}" if cap else ""
                lines.append(f"- {self.drug(p[0])} + {self.drug(p[1])}: {tested[p]} / {n}{left}")
            lines.append("A pair with 3 hit lines adds nothing more to capped3.")
        return "\n".join(lines)

    def describe(self, hid: str, with_tally: bool = True) -> str:
        h = self.memory.state.hypotheses[hid]
        spec = self.memory.specs.get(hid)
        status = self.memory.status_label(h)
        where = f", region `{h.region}`" if h.region else ""
        out = [f"- [{hid}] {h.statement}  ({status}{where}, since round {h.born})"]
        if spec is not None:
            a = ", ".join(self.drug(x) for x in spec.side_a)
            b = ", ".join(self.drug(x) for x in spec.side_b)
            rule = f"; rule `{spec.context_rule}`" if spec.context_rule else "; every line"
            out.append(f"  scope: [{a}] x [{b}] -> {len(spec.pairs)} drug pair(s){rule}; level {spec.level}")
            if self.cfg.capacity_fixes:
                # H78: what is left to test, so explore and exploit see a scope running out
                n_open = self.n_open(hid)
                out.append(f"  open pairs (can still run a line): {n_open} of {len(spec.pairs)}"
                           + ("" if n_open else ": nothing left to test"))
            if spec.mechanism:
                out.append(f"  mechanism: {spec.mechanism}")
        if with_tally:
            # code verdicts on its picks' results, against what chance gives for those picks; the
            # evidence filed in analyses (the LLM's own reading) kept apart and out of that comparison (H39)
            t = self.memory.tally_split(hid)
            rv = self.memory.result_verdicts(hid)
            res, ev = t["results"], t["evidence"]
            line = (f"  results of its picks (code verdicts): {res['supports']} supports, {res['refutes']} refutes, "
                    f"{res['neutral']} neutral")
            ch = self.memory.result_chance(hid) if rv else None
            if ch is not None:
                # per pick, from the model's prediction made before it (H48): sure-thing picks earn
                # supports by chance, so chance is stated for these picks, with its spread
                cs, cr, sd = ch
                line += (f"; chance alone, given the model's predictions for these picks: about {cs:.1f} "
                         f"supports and {cr:.1f} refutes (supports minus refutes {cs - cr:+.1f} +/- {sd:.1f})")
            elif rv:
                cs = sum(self.cfg.chance(e)[0] for e, _ in rv)
                cr = sum(self.cfg.chance(e)[1] for e, _ in rv)
                line += f"; chance alone would give about {cs:.1f} supports and {cr:.1f} refutes"
            out.append(line)
            if self.memory.observation_space and any(ev.values()):
                out.append(f"  evidence filed in analyses: {ev['supports']} supports, {ev['refutes']} refutes, "
                           f"{ev['neutral']} neutral (a reading of tools and papers, not a test)")
        if with_tally and not self.memory.observation_space:
            # single_hyp: the hypothesis' own results are its only feedback (no observation space)
            notes = self.memory.result_notes(hid)[-NOTE_LINES:]
            if notes:
                out.append("  its latest results:\n" + "\n".join(f"  - {line}" for _, _, line in notes))
        if h.status not in LIVE and h.reason:
            out.append(f"  set aside in round {h.touched}: {h.reason}")
        return "\n".join(out)

    def live_text(self) -> str:
        return "\n".join(self.describe(h.id) for h in self.memory.live()) or "(none yet)"

    # -- what is left to test (capacity_fixes, H77-H78) ---------------------------------------------

    def open_pairs(self) -> set[tuple[str, str]]:
        """Drug pairs with an untested candidate that may still run a line under the campaign's
        rule, at the start of this round (before any slot is reserved)."""
        if self._open is None:
            left = self.lines_left([])
            if self.ctx.max_lines_per_pair is None or not left:
                pairs = self.ctx.candidates[["drug_a", "drug_b"]].astype(str).drop_duplicates()
                self._open = {canonical_pair(a, b) for a, b in pairs.itertuples(index=False)}
            else:
                self._open = {p for p, n in left.items() if n > 0}
        return self._open

    def n_open(self, hid: str) -> int:
        spec = self.memory.specs.get(hid)
        if spec is None:
            return 0
        return len({canonical_pair(*x) for x in spec.pairs} & self.open_pairs())

    # -- filling every slot (fill_slots, the k0 experiment) ------------------------------------------

    def need_hypotheses(self) -> int:
        """Live hypotheses with open pairs needed to fill the LLM's slots at `max_picks_per_hypothesis`."""
        return math.ceil(self.slots / self.cfg.max_picks_per_hypothesis) if self.slots > 0 else 0

    def open_capacity(self) -> int:
        """What the live hypotheses could supply this round, before any ID is issued: per live
        hypothesis, the lines left on its open scope pairs, at most `max_picks_per_hypothesis`;
        summed, at most the LLM's slots. An upper bound (a rule or a shared pair can lower it)."""
        left = self.lines_left([])
        cap, total = self.cfg.max_picks_per_hypothesis, 0
        for h in self.memory.live():
            spec = self.memory.specs.get(h.id)
            if spec is None:
                continue
            pairs = {canonical_pair(*x) for x in spec.pairs} & self.open_pairs()
            total += min(sum(left.get(pr, cap) for pr in pairs), cap)
        return min(total, self.slots)

    def uncovered_pairs_text(self, n: int = 15) -> str:
        """Open drug pairs that no live hypothesis covers, best predicted untested line first: what a
        new hypothesis could cover. Names only (explore names drugs, not IDs), so no ID is issued."""
        covered: set[tuple[str, str]] = set()
        for h in self.memory.live():
            spec = self.memory.specs.get(h.id)
            if spec is not None:
                covered |= {canonical_pair(*x) for x in spec.pairs}
        mean = np.asarray(self.ctx.pred.mean(self.inp.target), dtype=float)
        left = self.lines_left([])
        ranked = []
        for pr in self.open_pairs() - covered:
            rows = self.view.pair_rows(pr, None)
            if len(rows):
                ranked.append((-float(mean[int(rows[0])]), pr, int(rows[0])))
        acs = self.ctx.candidates["cellosaurus_ac"].to_numpy()
        out = []
        for _, (a, b), j in sorted(ranked)[:n]:
            m, sd, p = self.view.prediction(j, self.inp.target)
            n_left = left.get((a, b))
            out.append(f"- {self.drug(a)} ({self.targets_text(a)}) + {self.drug(b)} ({self.targets_text(b)})"
                       + (f": {n_left} line(s) left" if n_left is not None else "")
                       + f"; best untested line {self.line(str(acs[j]))}: predicted {fmt_int(m)} ± {fmt_int(sd)}, "
                         f"P(hit) {fmt_pct(p)}")
        return "\n".join(out) or "(none)"

    def targets_text(self, drug: str) -> str:
        try:
            from combo_agent.tools.omics import _target_genes

            genes = _target_genes(self.store, drug)
        except Exception:  # a drug with no target table entry: say nothing rather than fail the round
            genes = []
        return ("targets " + ", ".join(genes[:4]) + (" ..." if len(genes) > 4 else "")) if genes else "no gene target"

    def apply_explore(self, out: S.ExploreOutV1) -> list[dict]:
        """Revive and register what an explore answer proposes; returns this answer's register events."""
        mem, cfg, r = self.memory, self.cfg, self.r
        for hid in out.revive:
            hid_s = str(hid).strip()
            if cfg.capacity_fixes and hid_s in mem.specs and self.n_open(hid_s) == 0:
                msg = f"revival of {hid_s} refused: none of its drug pairs can run another line"
                mem.events.append({"round": r, "op": "refused_revival", "message": msg})
                self.events.append({"round": r, "op": "revive", "hid": hid, "status": "refused", "message": msg})
                continue
            o = mem.revive(hid_s, r)
            self.events.append({"round": r, "op": "revive", "hid": hid, "status": o.status, "message": o.message})
        registered = []
        for prop in out.hypotheses[:cfg.max_new_hypotheses]:
            o = (mem.register(prop.model_dump(), r, self.pool, open_pairs=self.open_pairs(),
                              max_lines=self.ctx.max_lines_per_pair)
                 if cfg.capacity_fixes else mem.register(prop.model_dump(), r, self.pool))
            e = {"round": r, "op": "register", "status": o.status, "hid": o.hid,
                 "message": o.message, "statement": prop.statement[:200]}
            self.events.append(e)
            registered.append(e)
        if len(out.hypotheses) > cfg.max_new_hypotheses:
            self.events.append({"round": r, "op": "register_dropped", "n": len(out.hypotheses) - cfg.max_new_hypotheses})
        return registered

    async def explore_retry(self, ctx: dict[str, Any], registered: list[dict]) -> None:
        """fill_slots: when the live set can supply fewer picks than the LLM's slots after explore, one
        more explore call, shown the shortfall, what became of its proposals and the open pairs no live
        hypothesis covers. A failed retry changes nothing."""
        before = self.open_capacity()
        if before >= self.slots:
            return
        cap, need, rule = self.cfg.max_picks_per_hypothesis, self.need_hypotheses(), self.ctx.max_lines_per_pair
        text = [THIN_POOL_HEADER,
                f"After your answer, the live hypotheses can supply about {before} of this round's {self.slots} "
                f"picks (each at most {cap}" + (f"; a drug pair at most {rule} lines in the whole campaign" if rule else "")
                + f"). Propose more hypotheses now (at most {self.cfg.max_new_hypotheses}), or revive set-aside "
                f"ones, so that at least {need} live hypotheses have open pairs. Don't repeat a live hypothesis."]
        if registered:
            text += ["", "What became of your proposals:"]
            text += [f"- {e['statement'][:150]}: {e['message'] or e['status']}" for e in registered]
        text += ["", "Open drug pairs no live hypothesis covers (best predicted untested line first):",
                 self.uncovered_pairs_text()]
        try:
            out = await self.complete("explore_retry", "explore_v1", S.ExploreOutV1,
                                      **{**ctx, "n_live": len(self.memory.live()), "live": self.live_text(),
                                         "capacity": before, "thin_pool": "\n".join(text)})
        except StageFailed as e:
            self.events.append({"round": self.r, "op": "explore_retry_failed", "error": str(e)[:200]})
            return
        self.empty("explore_retry", not out.hypotheses and not out.revive)
        again = self.apply_explore(out)
        self.events.append({"round": self.r, "op": "explore_retry", "slots": self.slots, "capacity_before": before,
                            "capacity_after": self.open_capacity(),
                            "n_added": sum(1 for e in again if e["status"] == "added")})

    def set_aside_exhausted(self) -> None:
        """H78: a live hypothesis none of whose pairs can run another line can't be tested again; code
        sets it aside, so it stops holding one of the `max_live` places (in the first full grid the
        live set filled with them and every new hypothesis was refused as `full`)."""
        mem = self.memory
        for h in list(mem.live()):
            if h.id in mem.specs and self.n_open(h.id) == 0:
                o = mem.set_aside(h.id, "set aside by code: none of its drug pairs can run another line", self.r)
                self.events.append({"round": self.r, "op": "exhausted_set_aside", "hid": h.id, "status": o.status})

    def set_aside_stale(self) -> None:
        """H81: a live hypothesis no LLM pick has cited for `stale_rounds` rounds is set aside by code
        (it may be revived after the cooldown). Exploit reviews only hypotheses with results, so one
        never picked would otherwise hold a live place for the rest of the campaign."""
        mem, n = self.memory, self.cfg.stale_rounds
        for h in list(mem.live()):
            idle = mem.idle_rounds(h.id, self.r)
            if idle >= n:
                o = mem.set_aside(h.id, f"set aside by code: no pick cited it in {idle} rounds; it may be "
                                        "revived after the cooldown", self.r)
                self.events.append({"round": self.r, "op": "stale_set_aside", "hid": h.id, "idle_rounds": idle,
                                    "status": o.status})

    def issue_scope_ids(self, taken: Sequence[Triplet], per_pair: int = 3, max_pairs: int = 4) -> str:
        """H77: before assemble, issue IDs for the best untested lines of each live hypothesis' open
        pairs that have no ID yet this round, and list them with the model's predictions.

        In the first full grid most live hypotheses had open pairs but no ID to cite: IDs came only
        from the shortlist (top by UCB) and from `resolve` in the analyses, which mostly resolved full
        pairs. Per hypothesis (in id order), at most `max_pairs` such pairs, best predicted line
        first (ties by pair); per pair, the best `per_pair` lines, rule-true ones first and, when it
        has a rule, its best rule-false line too. Deterministic, so the prompt (and cache key) depends
        only on the round's inputs (H3).

        With `fill_slots` (the k0 experiment) a pair that already holds an ID is not skipped, and each
        pair gets its best lines up to `per_pair` and its lines left (IDs already issued are reused)."""
        fill = self.cfg.fill_slots
        in_batch = {Triplet(*map(str, t)).canonical() for t in taken}
        has_id = set() if fill else {canonical_pair(t.drug_a, t.drug_b) for _, t in self.ids if t not in in_batch}
        left = self.lines_left(taken)
        mean = np.asarray(self.ctx.pred.mean(self.inp.target), dtype=float)
        acs = self.ctx.candidates["cellosaurus_ac"].to_numpy()
        blocks, shown = [], set()
        for h in sorted(self.memory.live(), key=lambda x: _hid_order(x.id)):
            spec = self.memory.specs.get(h.id)
            if spec is None:
                continue
            _, rule_true = self.view.rule_lines(spec.context_rule) if spec.context_rule else (None, None)
            ranked = []
            for a, b in sorted({canonical_pair(*x) for x in spec.pairs} & self.open_pairs()):
                if (a, b) in has_id or left.get((a, b), 1) <= 0:
                    continue
                rows = [int(j) for j in self.view.pair_rows((a, b), None)
                        if Triplet(a, b, str(acs[j])).canonical() not in in_batch]
                if rows:
                    ranked.append((-float(mean[rows[0]]), (a, b), rows))
            rows_out = []
            for _, (a, b), rows in sorted(ranked)[:max_pairs]:
                k = min(per_pair, left.get((a, b), per_pair)) if fill else per_pair
                if rule_true is None:
                    chosen = rows[:k]
                else:
                    yes = [j for j in rows if acs[j] in rule_true]
                    no = [j for j in rows if acs[j] not in rule_true]
                    chosen = yes[:max(k - 1, 1)] + no[:1]
                    if fill and len(chosen) > k:  # one line left: the best rule-true line, else rule-false
                        chosen = chosen[:k]
                    chosen = sorted(chosen, key=rows.index)
                for j in chosen:
                    t = Triplet(a, b, str(acs[j])).canonical()
                    cid = self.ids.issue(t)
                    self.scope_issued.add(t)
                    if t in shown:
                        continue
                    shown.add(t)
                    m, s, p = self.view.prediction(j, self.inp.target)
                    flag = "" if rule_true is None else (", rule true" if acs[j] in rule_true else ", rule false")
                    rows_out.append(f"  {cid}  {self.label(t)}: predicted {fmt_int(m)} ± {fmt_int(s)}, "
                                    f"P(hit) {fmt_pct(p)}{flag}")
            if rows_out:
                blocks.append(f"- for {h.id}:\n" + "\n".join(rows_out))
        return "\n".join(blocks)

    def live_ids(self) -> str:
        return ", ".join(h.id for h in self.memory.live()) or "(none)"

    def evidence_text(self, hids: Sequence[str]) -> str:
        """For exploit: each hypothesis with its tally and last round's results with their verdicts."""
        blocks = []
        st = self.memory.state
        for hid in hids:
            if not self.memory.observation_space:  # single_hyp: describe() lists its results
                blocks.append(self.describe(hid))
                continue
            lines = [self.describe(hid)]
            for oid, o in st.observations.items():
                meta = self.memory.obs_meta.get(oid)
                v = o.verdicts.get(hid)
                if v and meta is not None and meta.kind == "result" and meta.round == self.r - 1:
                    lines.append(f"  - [{oid}] {o.content}: {v['relation']} ({v['why']})")
            blocks.append("\n".join(lines))
        return "\n".join(blocks) or "(none)"

    def surprises_text(self) -> str:
        st = self.memory.state
        rows = [(o.round, oid, o.content) for oid, o in st.observations.items()
                if (m := self.memory.obs_meta.get(oid)) is not None and m.kind == "surprise" and not o.verdicts]
        rows.sort(key=lambda x: (-x[0], x[1]))
        return "\n".join(f"- [{oid}] {c}" for _, oid, c in rows[:MAX_SURPRISES]) or "(none)"

    def refusals_text(self) -> str:
        ev = [e for e in self.memory.events if e.get("round") == self.r - 1]
        return "\n".join(f"- {e.get('op')}: {e.get('message') or e.get('note', '')}" for e in ev) or "(none)"

    # -- LLM calls --------------------------------------------------------------------------------

    def _log_call(self, stage: str, prompt: Prompt | None, usage: Usage, cached: bool | None, ok: bool,
                  attempt: int = 1, template: str | None = None) -> None:
        rec = {"round": self.r, "stage": stage, "attempt": attempt, "ok": ok, "cached": cached,
               "calls": int(usage.calls), "input_tokens": int(usage.input_tokens),
               "output_tokens": int(usage.output_tokens), "cache_read_tokens": int(usage.cache_read_tokens),
               "usd": round(float(self.inp.meter.charge(usage)), 6),
               "model": self.cfg.model, "temperature": self.cfg.temperature}
        key = getattr(self.inp.llm, "last_key", None)
        if key is not None:
            rec["cache_key"] = key
        if template is not None:
            rec["template"] = template
            rec["template_sha"] = template_sha(template)
        if prompt is not None:
            rec["system_sha"] = _sha(prompt.system)
            rec["user_sha"] = _sha(prompt.user)
        self.calls.append(rec)
        if self.inp.artifacts_dir is not None:
            with (self.inp.artifacts_dir / "llm_calls.jsonl").open("a") as f:
                f.write(json.dumps(rec, sort_keys=True) + "\n")
        if self.inp.artifacts_dir is not None and prompt is not None:
            with (self.inp.artifacts_dir / "prompts.jsonl").open("a") as f:
                f.write(json.dumps({"round": self.r, "stage": stage, "attempt": attempt, "system": prompt.system,
                                    "user": prompt.user}, sort_keys=True) + "\n")

    async def complete(self, stage: str, template: str, schema: type[BaseModel], **context: Any) -> BaseModel:
        first = self.render(template, **context)
        for attempt in (1, 2):
            # the retry must differ from the first request: the cache keys on the request and stores
            # unparsable answers too, so an identical retry would replay the failure (H41)
            prompt = first if attempt == 1 else Prompt(system=first.system, user=first.user + RETRY_NOTE)
            self.inp.meter.require()
            res = await self.inp.llm.complete(prompt.user, system=prompt.system, schema=schema,
                                              tag=f"agent.r{self.r:02d}.{stage}" + ("" if attempt == 1 else ".retry"))
            parsed = res.parsed if isinstance(res.parsed, schema) else None
            self._log_call(stage, prompt, res.usage, res.cached, parsed is not None, attempt, template)
            if parsed is not None:
                return parsed
            self.events.append({"round": self.r, "op": "schema_failure", "stage": stage, "attempt": attempt})
        raise StageFailed(f"{stage}: no parsable answer in two attempts")

    async def analyse(self, hid: str) -> S.AnalysisOutV1 | None:
        spec = self.memory.specs.get(hid)
        pairs = set(spec.pairs) if spec else set()
        df = self.inp.shortlist.frame(self.ctx)
        rows = []
        for r in df.itertuples():
            if canonical_pair(r.drug_a, r.drug_b) in pairs:
                t = Triplet(r.drug_a, r.drug_b, r.cellosaurus_ac)
                rows.append(f"  {self.ids.issue(t)}  {self.label(t)}: predicted {fmt_int(r.mean)} ± {fmt_int(r.std)}, "
                            f"P(hit) {fmt_pct(r.p_hit)}, {r.source}")
        prompt = self.render("analysis_v1", hid=hid, hypothesis=self.describe(hid),
                        rows="\n".join(rows) or "(none of its pairs is in the shortlist: use resolve)",
                        calls=self.cfg.analysis_tool_calls, live_ids=self.live_ids())
        tools = [p.tool_definition() for p in self.probes.values()] + [self.submit_tool()]
        budget = self.cfg.analysis_tool_calls
        used = 0
        transcript: list[str] = []

        async def execute(name: str, args: dict[str, Any]) -> str:
            nonlocal used
            used += 1
            probe = self.probes.get(name)
            searches = self.inp.searches if self.cfg.capacity_fixes else None
            words = query_words((args or {}).get("query")) if name == "search_literature" else ""
            before = searches.get(words) if searches is not None and words else None
            if probe is None:
                text = f"unknown tool {name!r}"
            elif used > budget:
                text = f"no tool calls left: call {S.SUBMIT_ANALYSIS['name']} now"
            elif before is not None and before[1] == 0:
                # H79: in the first full grid one query ran 16 times and returned 0 papers each time
                text = (f"Not run: a search with these words returned 0 papers in round {before[0]}. PubMed "
                        "returns only papers that match every word: search again with fewer or different terms "
                        "(2-3 key terms), or use another tool.")
                if self.tool_log is not None:
                    self.tool_log.write(name, {**(args or {}), "repeat_of_round": before[0]}, False, text, None)
            else:
                try:
                    res = await probe.run(**(args or {}))
                    text = res.render(RENDER_LIMIT)
                    if res.ok:
                        self.called.setdefault(hid, set()).add(name)
                    if name == "search_literature":
                        found = self.retrieved.setdefault(hid, set())
                        found.update(str(d.get("pmid")) for d in (res.evidence or []) if isinstance(d, dict)
                                     and d.get("pmid") is not None)
                        if searches is not None and words and res.ok:
                            papers = [d for d in (res.evidence or []) if isinstance(d, dict) and d.get("pmid")]
                            searches[words] = (self.r, len(papers))
                except OutcomeAccessError as e:
                    # SHELDON's loop would hand this to the model as tool text and carry on: record it,
                    # stop the loop (should_continue) and raise it once the conversation returns
                    self.guard_violation = e
                    raise
            left = max(budget - used, 0)
            transcript.append(f"{name}({json.dumps(args, sort_keys=True)}):\n{text}")
            return f"{text}\n\n[{min(used, budget)} of {budget} tool calls used; {left} left]"

        meter = self.inp.meter

        def on_usage(u: Usage) -> None:
            self._log_call("analysis", None, u, None, True, template="analysis_v1")

        self.inp.meter.require()
        self._save_prompt("analysis", prompt)  # before the call: a failure mid-conversation still leaves it scanned
        convo = await self.inp.llm.converse(
            prompt.user, tools=tools, execute=execute, system=prompt.system,
            max_iterations=self.cfg.max_calls_per_analysis, finish=None,
            stop_on={S.SUBMIT_ANALYSIS["name"]},
            should_continue=lambda _i: meter.ok() and self.guard_violation is None, on_usage=on_usage,
            tag=f"agent.r{self.r:02d}.analysis.{hid}")
        if self.guard_violation is not None:
            raise self.guard_violation
        meter.require()
        out = from_call(convo, S.SUBMIT_ANALYSIS["name"], S.AnalysisOutV1)
        if out is not None:
            return out
        # H12: the conversation ended without its submit call; ask for the structure once, with what
        # the tools returned (the transcript is not resent)
        notes = (convo.text or "").strip()
        found = "\n\n".join(transcript)
        recovery = Prompt(system=prompt.system, user=prompt.user + "\n\n---\n\n"
                          + (f"What your tool calls returned:\n{found}\n\n" if found else "")
                          + (f"Your notes so far:\n{notes}\n\n" if notes else "")
                          + "Give your analysis now in the required structure.")
        res = await self.inp.llm.complete(recovery.user, system=recovery.system, schema=S.AnalysisOutV1,
                                          tag=f"agent.r{self.r:02d}.analysis.{hid}.recovery")
        parsed = res.parsed if isinstance(res.parsed, S.AnalysisOutV1) else None
        self._log_call("analysis_recovery", recovery, res.usage, res.cached, parsed is not None,
                       template="analysis_v1")
        if parsed is None:
            self.events.append({"round": self.r, "op": "analysis_failed", "hid": hid,
                                "stopped_by": convo.stopped_by})
        return parsed

    def empty(self, stage: str, is_empty: bool, **extra: Any) -> None:
        """Log a stage answer that parsed but says nothing (H38): every schema field has a default, so
        `{}` is a valid answer and never triggers a retry or a fallback."""
        if is_empty:
            self.events.append({"round": self.r, "op": "empty_answer", "stage": stage, **extra})

    def _save_prompt(self, stage: str, prompt: Prompt) -> None:
        if self.inp.artifacts_dir is not None:
            with (self.inp.artifacts_dir / "prompts.jsonl").open("a") as f:
                f.write(json.dumps({"round": self.r, "stage": stage, "attempt": 1, "system": prompt.system,
                                    "user": prompt.user}, sort_keys=True) + "\n")

    # -- the stages -------------------------------------------------------------------------------

    async def run(self) -> RoundOutput:
        mem, cfg, r = self.memory, self.cfg, self.r
        self.inp.meter.start_round()
        shortlist_text = render_shortlist(self.inp.shortlist, self.ctx, self.ids, drug_name=self.drug,
                                          line_name=self.store.line_name)
        status = self.status()
        if cfg.capacity_fixes:
            self.set_aside_exhausted()
        if cfg.stale_rounds > 0:
            self.set_aside_stale()

        # exploit: hypotheses with results revealed last round
        if r >= 2:
            reviewed = sorted({v.hypothesis_id for oid, m in mem.obs_meta.items() if m.kind == "result"
                               and m.round == r - 1 for v in m.verdicts if mem.is_live(v.hypothesis_id)})
            if not mem.observation_space:  # single_hyp: results live in the hypotheses' notes
                reviewed = sorted(h.id for h in mem.live() if any(rd == r - 1 for rd, _, _ in mem.result_notes(h.id)))
            if reviewed:
                out = await self.complete("exploit", "exploit_v1", S.ExploitOutV1, status=status,
                                          evidence=self.evidence_text(reviewed), cooldown=cfg.cooldown_rounds,
                                          min_results=cfg.min_results_set_aside)
                self.empty("exploit", not out.decisions)
                for d in out.decisions:
                    if d.hypothesis not in reviewed:
                        self.events.append({"round": r, "op": "exploit_ignored", "hid": d.hypothesis})
                        continue
                    early = d.op == "set_aside" and self.too_early_to_set_aside(d.hypothesis)
                    if early:
                        # D-17 (H67 b): too few results for a fair test while its pairs still have lines
                        # left: kept, and the model is told why next round
                        n = len(mem.result_verdicts(d.hypothesis))
                        msg = (f"set-aside of {d.hypothesis} refused: {n} result(s), fewer than "
                               f"{cfg.min_results_set_aside}, and its pairs still have lines left; it stays live")
                        mem.events.append({"round": r, "op": "refused_set_aside", "message": msg})
                        self.events.append({"round": r, "op": "exploit_set_aside_too_early", "hid": d.hypothesis,
                                            "n_results": n})
                    o = (mem.set_aside(d.hypothesis, d.reason, r) if d.op == "set_aside" and not early
                         else mem.retain(d.hypothesis, r))
                    done = "keep" if early else d.op  # what was done, not what was asked
                    self.events.append({"round": r, "op": f"exploit_{done}", "hid": d.hypothesis, "status": o.status})

        # explore
        eligible = mem.eligible(r)
        if cfg.capacity_fixes:  # H78: a hypothesis with nothing left to test is not offered for revival
            eligible = [h for h in eligible if self.n_open(h.id) > 0]
        explore_ctx = dict(status=status, n_live=len(mem.live()),
                           max_live=cfg.max_live_hypotheses, live=self.live_text(),
                           eligible="\n".join(self.describe(h.id, False) for h in eligible) or "(none)",
                           surprises=self.surprises_text(), refusals=self.refusals_text(),
                           shortlist=shortlist_text, max_new=cfg.max_new_hypotheses,
                           max_pairs=cfg.max_pairs_per_hypothesis, grammar=rules.GRAMMAR,
                           slots=self.slots, max_per_hyp=cfg.max_picks_per_hypothesis)
        if cfg.fill_slots:  # the k0 experiment: explore is told what the live set can supply now
            explore_ctx.update(capacity=self.open_capacity(), need_hyp=self.need_hypotheses())
        out = await self.complete("explore", "explore_v1", S.ExploreOutV1, **explore_ctx)
        self.empty("explore", not out.hypotheses and not out.revive)
        registered = self.apply_explore(out)
        if cfg.fill_slots and self.slots > 0:
            await self.explore_retry(explore_ctx, registered)

        # select, then candidate analysis one hypothesis after another (H3)
        chosen: list[str] = []
        analyses: dict[str, S.AnalysisOutV1] = {}
        if mem.live():
            sel = await self.complete("select", "select_v1", S.SelectOutV1, status=status, live=self.live_text(),
                                      k=cfg.select_k)
            self.empty("select", not sel.chosen)
            for hid in sel.chosen:
                hid = str(hid).strip()
                if mem.is_live(hid) and hid not in chosen and len(chosen) < cfg.select_k:
                    chosen.append(hid)
            for hid in chosen:
                a = await self.analyse(hid)
                if a is None:
                    continue
                self.empty("analysis", not a.observations and not a.candidates and not a.summary.strip(), hid=hid)
                analyses[hid] = a
                for ob in a.observations:
                    content = ob.content
                    if cfg.plumbing_fixes and not content.strip():
                        # H64: flash-lite often writes the finding under another key, or only in its
                        # verdicts' reasons; file that text, and say so
                        content, where = ob.salvaged_content()
                        if content:
                            self.events.append({"round": r, "op": "observation_salvaged", "hid": hid, "from": where})
                    if cfg.plumbing_fixes and not content.strip():
                        # a blank entry is no observation, not a refused one (plumbing round, H61)
                        self.events.append({"round": r, "op": "observation_blank", "hid": hid})
                        continue
                    why = kind_refusal(ob.kind, self.called.get(hid, set())) if cfg.kind_matches_tools else None
                    if why is not None:
                        # O-13: the evidence label must match a tool this analysis used
                        mem.events.append({"round": r, "op": "refused_observation", "message": why})
                        self.events.append({"round": r, "op": "observation_refused", "hid": hid, "notes": [why]})
                        continue
                    if (cfg.literature_needs_pmid and ob.kind == "literature"
                            and not pmids_in(ob.sources) & self.retrieved.get(hid, set())):
                        # O-10: a literature observation must rest on a paper this analysis retrieved
                        msg = ("a literature observation must cite in its sources a PMID that search_literature "
                               "returned in the same analysis; refused")
                        mem.events.append({"round": r, "op": "refused_observation", "message": msg})
                        self.events.append({"round": r, "op": "observation_refused", "hid": hid, "notes": [msg]})
                        continue
                    filed = mem.add_observation(content, ob.kind, r, sources=ob.sources,
                                                verdicts=[v.model_dump() for v in ob.verdicts])
                    if not filed.oid:
                        self.events.append({"round": r, "op": "observation_refused", "hid": hid,
                                            "notes": list(filed.notes)})

        # comparative: discriminating requests, resolved by code
        request_text = "(none)"
        if analyses and cfg.max_requests > 0:
            comp = await self.complete("comparative", "comparative_v1", S.ComparativeOutV1, status=status,
                                       analysed=self.analyses_text(analyses), max_requests=cfg.max_requests,
                                       grammar=rules.GRAMMAR if cfg.plumbing_fixes else "")
            request_text = self.resolve_requests(comp.requests[:cfg.max_requests])

        # assemble, then the critic's one revision
        model_slots = self.inp.ucb_batch[:self.n_model]
        picks: list[tuple[Pick, Triplet]] = []
        refusals: list[Refusal] = []
        if self.slots > 0 and mem.live():
            repair = cfg.plumbing_fixes
            # H77: IDs for the live hypotheses' open pairs that have none yet (before the scope index)
            scope_candidates = ((self.issue_scope_ids(model_slots, per_pair=5, max_pairs=6) if cfg.fill_slots
                                 else self.issue_scope_ids(model_slots)) if cfg.capacity_fixes else "")
            asm_ctx = dict(status=status, taken=self.taken_text(model_slots, with_ids=repair), live=self.live_text(),
                           analyses=self.analyses_text(analyses), requests=request_text,
                           shortlist=shortlist_text, slots=self.slots, live_ids=self.live_ids(),
                           max_per_hyp=cfg.max_picks_per_hypothesis,
                           scope_index=self.scope_text(model_slots) if repair else "", refused="", accepted="",
                           **({"scope_candidates": scope_candidates} if cfg.capacity_fixes else {}))
            if repair:
                self.capacity = self.scope_capacity(model_slots)  # H67: what the live set could supply
            asm = await self.complete("assemble", "assemble_v1", S.AssembleOutV1, **asm_ctx)
            self.empty("assemble", not asm.picks)
            picks, refusals = self.validate(asm.picks, model_slots)
            # fill_slots: also when nothing was refused but slots the live set could fill are still free
            short = cfg.fill_slots and len(picks) < min(self.slots, self.capacity)
            if repair and (refusals or short) and len(picks) < self.slots:
                # H60: one repair call, shown why each pick was refused and which were accepted; it may
                # only add picks for the free slots. A failed repair keeps the accepted picks
                accepted = [pk for pk, _ in picks]  # a Pick carries the proposal's fields: revalidated as is
                try:
                    rep = await self.complete(
                        "assemble_repair", "assemble_v1", S.AssembleOutV1,
                        **{**asm_ctx, "refused": self.refused_text(refusals) or
                           "(none: every pick was accepted, but free slots remain that the live hypotheses can fill)",
                           # H63: the index again, after the accepted picks: their lines are used up
                           # H66: and each hypothesis' picks left under max_picks_per_hypothesis
                           "scope_index": self.scope_text([*model_slots, *(t for _, t in picks)],
                                                          used=Counter(pk.hypothesis_id for pk, _ in picks)),
                           "accepted": self.picks_text(picks, model_slots) if picks else "(none)",
                           "slots": self.slots - len(picks)})
                except StageFailed as e:
                    self.events.append({"round": r, "op": "repair_failed", "error": str(e)[:200]})
                    rep = None
                if rep is not None:
                    before = len(picks)
                    picks, ref2 = self.validate([*accepted, *rep.picks], model_slots)
                    self.events.append({"round": r, "op": "repair", "n_refused_first": len(refusals),
                                        "n_proposed": len(rep.picks), "n_added": len(picks) - before,
                                        "n_refused_repair": len(ref2)})
                    refusals = [Refusal(x.candidate_id, x.hypothesis_id, "first try: " + x.reason)
                                for x in refusals] + ref2
            if picks:
                try:
                    crit = await self.complete("critic", "critic_v1", S.CriticOutV1, status=status,
                                               live=self.live_text(), picks=self.picks_text(picks, model_slots))
                except StageFailed as e:
                    # the critic only reviews: an unreadable review keeps the assembled picks rather than
                    # turning the round into bo_ucb (audit 3, H49; O-14)
                    self.events.append({"round": r, "op": "critic_failed", "error": str(e)[:200]})
                    crit = None
                if crit is not None:
                    self.events.append({"round": r, "op": "critic", "flags": [f.model_dump() for f in crit.flags],
                                        "revise": bool(crit.revise)})
                if crit is not None and crit.revise:
                    # the critic is shown only the assembled picks, so a revision may keep, drop or re-cite
                    # them, never bring in an ID it was not shown this stage (audit 3, H49)
                    proposed = {pk.candidate_id.strip().upper() for pk, _ in picks}
                    kept = [x for x in crit.picks if x.candidate_id.strip().upper() in proposed]
                    refusals += [Refusal(x.candidate_id, x.hypothesis_id,
                                         "critic revision: not one of the proposed picks")
                                 for x in crit.picks if x.candidate_id.strip().upper() not in proposed]
                    revised, ref2 = self.validate(kept, model_slots)
                    refusals += [Refusal(x.candidate_id, x.hypothesis_id, "critic revision: " + x.reason) for x in ref2]
                    if revised:
                        picks = revised
                    else:  # a revision with no valid pick would hand every LLM slot to the top-up silently
                        self.events.append({"round": r, "op": "critic_revision_rejected", "n_proposed": len(crit.picks)})
        for x in refusals[:MAX_PICK_REFUSALS]:  # shown next round under "Requests refused last round"
            cid = x.candidate_id.strip().upper()
            what = self.label(self.ids.get(cid)) if cid in self.ids else f"ID {x.candidate_id!r}"
            mem.events.append({"round": r, "op": "pick_refused",
                               "message": f"{what} (citing {x.hypothesis_id or '-'}): {x.reason}"})
        # H81: the hypotheses these picks cite are active this round (kept even with stale_rounds off,
        # it changes no prompt)
        mem.note_picks(r, {pk.hypothesis_id for pk, _ in picks})
        return self.build(model_slots, picks, refusals, len(chosen), len(analyses))

    # -- helpers for the later stages ---------------------------------------------------------------

    def analyses_text(self, analyses: dict[str, S.AnalysisOutV1]) -> str:
        blocks = []
        for hid, a in analyses.items():
            cands = [c.strip().upper() for c in a.candidates if c.strip().upper() in self.ids]
            lines = [f"- [{hid}] {a.summary.strip() or '(no summary)'}"]
            if cands:
                lines.append("  suggested candidates: " + ", ".join(
                    f"{c} ({self.label(self.ids.get(c))})" for c in dict.fromkeys(cands)))
            blocks.append("\n".join(lines))
        return "\n".join(blocks) or "(none this round)"

    def resolve_requests(self, requests: Sequence[S.Request]) -> str:
        out = []
        for q in requests:
            args = {"drug_a": q.drug_a, "drug_b": q.drug_b, **({"rule": q.rule} if q.rule.strip() else {})}
            hyps = ", ".join(h for h in q.hypotheses if h) or "-"
            try:
                res = campaign.resolve(self.view, **args)
            except ToolError as e:
                if self.tool_log is not None:
                    self.tool_log.write("resolve", {**args, "by": "comparative"}, False, str(e), None)
                # masked runs: don't quote the names the LLM typed (they may be real ones)
                who = "a request" if self.cfg.mask_names else f"request {q.drug_a} + {q.drug_b}"
                out.append(f"- {who} ({hyps}) refused: {e}")
                continue
            if self.tool_log is not None:
                self.tool_log.write("resolve", {**args, "by": "comparative"}, True, res["summary"], res["evidence"])
            out.append(f"- separates {hyps}: {q.why.strip()}\n{res['summary']}")
        return "\n".join(out) or "(none)"

    def taken_text(self, taken: Sequence[Triplet], with_ids: bool = False) -> str:
        pos = positions_of(self.ctx)
        lines = []
        for t in taken:
            m, s, p = self.view.prediction(pos[t.canonical()], self.inp.target)
            cid = self.ids.id_of(t) if with_ids else None
            lines.append(f"- {cid + ' ' if cid else ''}{self.label(t)}: predicted {fmt_int(m)} ± {fmt_int(s)}, "
                         f"P(hit) {fmt_pct(p)}" + (" (taken: do not pick)" if with_ids else ""))
        return "\n".join(lines) or "(none)"

    def scope_text(self, taken: Sequence[Triplet], per_pair: int = 12, used: Counter | None = None) -> str:
        """Per live hypothesis, the IDs issued this round whose drug pair is in its frozen scope, by
        pair, with the pair's lines left (H59). The plumbing round showed flash-lite citing hypotheses
        for pairs outside their scope when it had to match the shortlist to the scopes itself: in one
        round all 12 LLM picks were refused."""
        in_batch = {Triplet(*map(str, t)).canonical() for t in taken}
        by_pair: dict[tuple[str, str], list[str]] = defaultdict(list)
        for cid, t in self.ids:
            if t not in in_batch:
                by_pair[canonical_pair(t.drug_a, t.drug_b)].append(cid)
        left = self.lines_left(taken)
        cap = self.cfg.max_picks_per_hypothesis
        out = []
        for h in self.memory.live():
            n_more = max(cap - (used or Counter())[h.id], 0)
            if n_more == 0:
                # H66: plumbing round v3 offered a hypothesis' IDs after it had its picks; all 3 refused
                out.append(f"- {h.id}: has its {cap} picks this round: cite another hypothesis")
                continue
            spec = self.memory.specs.get(h.id)
            pairs = [tuple(x) for x in (spec.pairs if spec is not None else [])]
            rows = []
            for a, b in pairs:
                cids = by_pair.get(canonical_pair(a, b), [])
                n_left = left.get(canonical_pair(a, b))
                if not cids or n_left == 0:
                    continue
                more = f" (+{len(cids) - per_pair} more)" if len(cids) > per_pair else ""
                rows.append(f"  {self.drug(a)} + {self.drug(b)}"
                            + (f", {n_left} line(s) left, so at most {n_left} of these" if n_left is not None else "")
                            + f": {', '.join(cids[:per_pair])}{more}")
            out.append(f"- {h.id} (at most {n_more} more pick(s) this round): "
                       + (f"{len(rows)} of its {len(pairs)} pair(s) have IDs this round\n" + "\n".join(rows)
                                       if rows else f"no ID this round for its {len(pairs)} pair(s): cite another "
                                                    "hypothesis, or leave the slots to the model"))
        return "\n".join(out) or "(none)"

    def too_early_to_set_aside(self, hid: str) -> bool:
        """D-17 (H67 b): fewer than `min_results_set_aside` code-filed results, and some drug pair of
        its scope can still run a line (so a fair test is still possible)."""
        need = self.cfg.min_results_set_aside
        if need <= 0 or len(self.memory.result_verdicts(hid)) >= need:
            return False
        spec = self.memory.specs.get(hid)
        pairs = {canonical_pair(*x) for x in (spec.pairs if spec is not None else [])}
        left = self.lines_left([])
        open_pairs = {canonical_pair(a, b) for a, b in self.ctx.candidates[["drug_a", "drug_b"]].astype(str)
                      .drop_duplicates().itertuples(index=False)}
        return any(pr in open_pairs and left.get(pr, 1) > 0 for pr in pairs)

    def scope_capacity(self, taken: Sequence[Triplet]) -> int:
        """How many LLM picks the live hypotheses could supply this round (H67): per hypothesis, the
        IDs issued for its in-scope pairs, at most each pair's lines left, at most
        max_picks_per_hypothesis; summed, at most the LLM's slots. An upper bound: two hypotheses
        sharing a pair are both counted."""
        in_batch = {Triplet(*map(str, t)).canonical() for t in taken}
        n_ids: Counter = Counter(canonical_pair(t.drug_a, t.drug_b) for _, t in self.ids if t not in in_batch)
        left = self.lines_left(taken)
        total = 0
        for h in self.memory.live():
            spec = self.memory.specs.get(h.id)
            pairs = {canonical_pair(*x) for x in (spec.pairs if spec is not None else [])}
            n = sum(min(n_ids[pr], left.get(pr, n_ids[pr])) for pr in pairs)
            total += min(n, self.cfg.max_picks_per_hypothesis)
        return min(total, self.slots)

    def lines_left(self, taken: Sequence[Triplet]) -> dict[tuple[str, str], int]:
        """Per drug pair with untested candidates, the lines it may still run this round under the
        campaign's rule, after the reserved slots (empty without a rule)."""
        rule = pair_allowance(self.ctx)
        if rule is None:
            return {}
        code, allowance = rule
        left = allowance.copy()
        pos = positions_of(self.ctx)
        for t in taken:
            j = pos.get(Triplet(*map(str, t)).canonical())
            if j is not None:
                left[code[j]] -= 1
        pairs = self.ctx.candidates[["drug_a", "drug_b"]].astype(str).to_numpy()
        out: dict[tuple[str, str], int] = {}
        for j, (a, b) in enumerate(map(tuple, pairs)):
            out.setdefault(canonical_pair(a, b), int(max(left[code[j]], 0)))
        return out

    def refused_text(self, refusals: Sequence[Refusal]) -> str:
        out = []
        for x in refusals:
            cid = x.candidate_id.strip().upper()
            what = self.label(self.ids.get(cid)) if cid in self.ids else "an ID not issued this round"
            out.append(f"- {x.candidate_id} ({what}) citing {x.hypothesis_id or '-'}: {x.reason}")
        return "\n".join(out)

    def validate(self, proposals, taken: Sequence[Triplet]) -> tuple[list[tuple[Pick, Triplet]], list[Refusal]]:
        return validate_picks(proposals, ids=self.ids, ctx=self.ctx, taken=taken, is_live=self.memory.is_live,
                              slots=self.slots, max_per_hypothesis=self.cfg.max_picks_per_hypothesis,
                              in_scope=self.in_scope)

    def in_scope(self, hid: str, t: Triplet) -> bool:
        spec = self.memory.specs.get(hid)
        return spec is not None and canonical_pair(t.drug_a, t.drug_b) in set(spec.pairs)

    def picks_text(self, picks: Sequence[tuple[Pick, Triplet]], taken: Sequence[Triplet]) -> str:
        pos = positions_of(self.ctx)
        batch = [*taken, *(t for _, t in picks)]
        rows = np.array([pos[t.canonical()] for t in batch], dtype=int)
        maxsim = np.full(len(batch), np.nan)
        if self.ctx.model is not None and len(batch) > 1:
            sim = self.ctx.model.similarity(self.ctx.candidates.iloc[rows], self.inp.target)
            if callable(sim):
                m = np.vstack([np.asarray(sim(j), dtype=float) for j in range(len(batch))])
                np.fill_diagonal(m, -np.inf)
                maxsim = m.max(axis=1)
        pairs = Counter((t.drug_a, t.drug_b) for t in batch)
        lines_ = Counter(t.cellosaurus_ac for t in batch)
        hyps = Counter(p.hypothesis_id for p, _ in picks)
        out = []
        for i, (p, t) in enumerate(picks, start=len(taken)):
            m, s, ph = self.view.prediction(int(rows[i]), self.inp.target)
            sim_txt = f"{maxsim[i]:.2f}" if np.isfinite(maxsim[i]) else "n/a"
            out.append(f"- {p.candidate_id} {self.label(t)}: tests {p.hypothesis_id}, expects {p.expected}; "
                       f"predicted {fmt_int(m)} ± {fmt_int(s)}, P(hit) {fmt_pct(ph)}; max similarity {sim_txt}; "
                       f"same pair {pairs[(t.drug_a, t.drug_b)]}, same line {lines_[t.cellosaurus_ac]}, "
                       f"same hypothesis {hyps[p.hypothesis_id]}")
        return "\n".join(out)

    def build(self, model_slots: list[Triplet], picks: list[tuple[Pick, Triplet]], refusals: list[Refusal],
              n_chosen: int, n_analysed: int) -> RoundOutput:
        k = self.inp.batch_size
        fixed = [*model_slots, *(t for _, t in picks)]
        topup = ucb_topup(self.ctx, self.inp.target, fixed, k)
        batch = [*fixed, *topup]
        sources = ["model"] * len(model_slots) + ["llm"] * len(picks) + ["topup"] * len(topup)
        pos = positions_of(self.ctx)
        mean, std = self.ctx.pred.mean(self.inp.target), self.ctx.pred.std(self.inp.target)

        def expected_hits(ts: Sequence[Triplet]) -> float:
            rows = np.array([pos[t.canonical()] for t in ts], dtype=int)
            return float(hit_probability(mean[rows], std[rows], self.threshold).sum()) if len(rows) else 0.0

        sl = self.inp.shortlist.frame(self.ctx)
        sl_source = {Triplet(a, b, c).canonical(): s for a, b, c, s in
                     sl[["drug_a", "drug_b", "cellosaurus_ac", "source"]].itertuples(index=False)}
        pick_sources = Counter(sl_source.get(t, "scope" if t in self.scope_issued else "resolve") for _, t in picks)
        summary = {"round": self.r, "n_model": len(model_slots), "n_llm": len(picks), "n_topup": len(topup),
                   "n_refused": len(refusals), "llm_slots": self.slots, "n_live": len(self.memory.live()),
                   "n_chosen": n_chosen, "n_analysed": n_analysed,
                   "empty_answers": sorted(e["stage"] for e in self.events if e.get("op") == "empty_answer"),
                   "expected_hits": round(expected_hits(batch), 4),
                   "expected_hits_bo_ucb": round(expected_hits(self.inp.ucb_batch), 4),
                   "llm_pick_sources": dict(sorted(pick_sources.items())),
                   "spend_round": self.inp.meter.round.to_dict(), "spend_campaign": self.inp.meter.campaign.to_dict(),
                   "tools_offered": sorted(self.probes)}
        if self.cfg.plumbing_fixes:
            summary["llm_capacity"] = self.capacity
        return RoundOutput(batch=batch, sources=sources, picks={t: p for p, t in picks}, refusals=refusals,
                           summary=summary, events=self.events)


def run_round(inp: RoundInputs, runner: Callable[[Any], Any]) -> RoundOutput:
    """Run one round on the selector's persistent event loop (`asyncio.Runner.run`; fact 6)."""
    return runner(LLMRound(inp).run())
