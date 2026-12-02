"""The agent's memory across rounds (M6 Step 4; target_design.md §8): hypotheses and observations.

Built on SHELDON's `State` (regions, add / shelve / revive, observations with per-hypothesis
verdicts, snapshot / restore), plus what our domain adds:

    specs        hid -> HypothesisSpec: resolved drugs, the pool drug pairs in scope, the rule
    obs_meta     oid -> ObsMeta: kind (result / surprise / literature / database), provisional,
                 the experiments it is about, the saved prediction and code verdicts for results
    predictions  design §9 Prediction records, one per pair in scope of every hypothesis with a
                 rule, written at registration (H6) and never changed

Status mapping (design §8 -> SHELDON): retained = pending or tested ("live"); set aside = shelved.

Rules enforced here in code, never left to the prompt:
- at most `max_live` (20) live hypotheses: registering or reviving past it is refused;
- a set-aside hypothesis returns only after `cooldown` (3) rounds untouched. SHELDON's
  `eligible(..., stagnating=True)` would revive any of them at once (H5), so it is always called
  with `stagnating=False`; `ranked()` / `lineage_best()` are not used (our hypotheses have no score);
- results and surprises are filed by code only, and only code computes verdicts on results;
- a provisional (literature) observation can't refute: such a verdict is filed as neutral, with a
  note (design §8);
- an observation the LLM files can't fold into a code-filed result (SHELDON folds observations with
  the same normalised text, whatever their origin, and would overwrite the code's verdict: H40);
- "unresolved" is the absence of a verdict;
- a statement already held comes back as `duplicate` with the existing id, not as an error
  (`State.add` returns None for it).

In the `single_hyp` ablation (`observation_space=False`) there is no observation space: results
reach the cited hypothesis only as a line in its notes, and no observation is filed. Those lines are
the variant's only feedback, so `result_notes` reads them back (round, verdict, text) and `tally`
counts them; the round shows them in place of observations (Step 7 fix: before it, single_hyp saw no
verdicts at all and its exploit stage never ran).

Nothing here calls a model or reads an outcome file. Everything is plain data and round-trips
through `snapshot()` / `restore()` exactly.
"""

from __future__ import annotations

import copy
import math
import json
import re
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from sheldon.methods.sheldon.state import PENDING, SHELVED, TESTED, Hypothesis, State

from combo_agent.lab.oracle import Result
from combo_agent.selectors.agent.records import (
    CLASS_PREFIX, LLM_OBS_KINDS, PROVISIONAL_KINDS, Expected, HypothesisDraft, HypothesisSpec, ObsMeta,
    Prediction, SavedPrediction, Verdict,
)
from combo_agent.selectors.agent.surprises import Surprise
from combo_agent.selectors.agent.verdicts import BASES, Basis, verdict
from combo_agent.tools import ToolError

LIVE = (PENDING, TESTED)
#: a result line in a single_hyp hypothesis' notes (written by `record_result`)
_NOTE_RESULT = re.compile(r"^round (\d+): .* \((supports|refutes|neutral): .*\)$")
#: the expectation in such a line (`verdicts.verdict` writes "expected <expectation>; ...")
_NOTE_EXPECTED = re.compile(r"\((?:supports|refutes|neutral): expected (hit|above median|below median);")


def _text_key(text: str) -> str:
    """The normalised text SHELDON's `State.observe` folds observations on (`state._key`)."""
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()
SNAPSHOT_VERSION = 1

Pair = tuple[str, str]


def canonical_pair(a: str, b: str) -> Pair:
    x, y = sorted((str(a), str(b)))
    return x, y


def pool_pairs(candidates_pairs: Iterable[Pair], history: Sequence[Result]) -> set[Pair]:
    """Every drug pair the agent can see: untested candidates plus revealed experiments. Pairs at the
    5-line limit have left the candidates but are in the history, so the union is complete."""
    out = {canonical_pair(a, b) for a, b in candidates_pairs}
    out |= {canonical_pair(r.triplet.drug_a, r.triplet.drug_b) for r in history}
    return out


# -- resolving a hypothesis' scope and rule ---------------------------------------------------------

@dataclass(frozen=True)
class ScopeResolver:
    """Turns what the LLM wrote into checked, concrete terms.

    resolve_drug  name or ID -> drug ID (raises ToolError for an unknown drug)
    drug_genes    drug ID -> the class keys of its ChEMBL targets: gene symbols, or the target name
                  of a non-protein target such as DNA (drug classes `target:GENE`, `target:DNA`)
    check_rule    rule text -> canonical rule text (raises ToolError for a rule that does not parse,
                  names an unknown feature or lineage, or can't separate the lines it is checked on)
    """

    resolve_drug: Callable[[str], str]
    drug_genes: Mapping[str, frozenset[str]]
    check_rule: Callable[[str], str]

    @classmethod
    def from_store(cls, store: Any) -> ScopeResolver:
        """From a `FeatureStore` (pass the agent's `view()`: rules are then checked on the selectable
        lines only, as everything else the agent sees)."""
        from combo_agent.tools import rules

        genes = {str(d): {g for g in str(t or "").split("|") if g and g != "nan"}
                 for d, t in store.drugs["target_genes"].items()}
        # non-protein ChEMBL targets have no gene symbol (DNA for the alkylators and platinums):
        # their target name is the class key, so `target:DNA` names them
        dt = store.drug_targets
        no_gene = dt["gene_symbols"].isna() | (dt["gene_symbols"].astype(str).str.strip() == "")
        for d, name in dt.loc[no_gene, ["drug_id", "target_pref_name"]].itertuples(index=False):
            if str(d) in genes and isinstance(name, str) and name.strip():
                genes[str(d)].add(name.strip().upper())
        frozen = {d: frozenset(g) for d, g in genes.items()}

        def check_rule(text: str) -> str:
            rule = rules.parse(text)
            truth = rule.evaluate(store).dropna()
            n_true = int(truth.sum())
            if n_true == 0 or n_true == len(truth):
                raise ToolError(f"rule {rule} is true for {n_true} of {len(truth)} measured lines: "
                                "it can't separate lines")
            return str(rule)

        return cls(resolve_drug=store.resolve_drug, drug_genes=frozen, check_rule=check_rule)

    def resolve_item(self, item: str) -> str:
        """A drug -> its ID; `target:GENE` -> `target:GENE` (upper-cased) if any drug has that target."""
        if item.lower().startswith(CLASS_PREFIX):
            gene = item[len(CLASS_PREFIX):].strip().upper()
            if not gene or not any(gene in g for g in self.drug_genes.values()):
                raise ToolError(f"no drug in the screen targets {gene or '(empty)'!r}")
            return CLASS_PREFIX + gene
        return self.resolve_drug(item)

    def members(self, item: str) -> set[str]:
        if item.startswith(CLASS_PREFIX):
            gene = item[len(CLASS_PREFIX):]
            return {d for d, g in self.drug_genes.items() if gene in g}
        return {item}

    def expand(self, side_a: Sequence[str], side_b: Sequence[str], pool: Collection[Pair]) -> list[Pair]:
        """Every pool pair with one drug from each side, canonical and sorted."""
        a = set().union(*(self.members(x) for x in side_a))
        b = set().union(*(self.members(x) for x in side_b))
        out = {canonical_pair(x, y) for x in a for y in b if x != y}
        return sorted(p for p in out if p in pool)


# -- outcomes of memory operations (what the LLM is told) -------------------------------------------

@dataclass(frozen=True)
class Outcome:
    """What happened to a request. `status` is one of: added, duplicate, full, invalid, ok, refused."""

    status: str
    hid: str = ""
    message: str = ""
    predictions: tuple[Prediction, ...] = ()

    @property
    def ok(self) -> bool:
        return self.status in ("added", "ok")


@dataclass(frozen=True)
class Filed:
    """An observation filed by the LLM: its id (empty if refused) and any changes code made."""

    oid: str
    notes: tuple[str, ...] = field(default_factory=tuple)


class AgentMemory:
    def __init__(self, target: str, threshold: float, *, max_live: int = 20, cooldown: int = 3,
                 verdict_z: float = 1.0, verdict_basis: Basis = "residual", max_pairs: int = 30,
                 observation_space: bool = True, resolver: ScopeResolver | None = None,
                 chance_inflation: float = 1.0) -> None:
        if target not in ("syn", "inh"):
            raise ValueError(f"unknown target {target!r}")
        if verdict_basis not in BASES:
            raise ValueError(f"unknown verdict basis {verdict_basis!r}; known: {', '.join(BASES)}")
        self.target = target
        self.threshold = float(threshold)
        self.max_live = int(max_live)
        self.cooldown = int(cooldown)
        self.verdict_z = float(verdict_z)
        self.verdict_basis: Basis = verdict_basis
        self.max_pairs = int(max_pairs)
        self.observation_space = bool(observation_space)
        self.resolver = resolver
        self.state = State()
        self.specs: dict[str, HypothesisSpec] = {}
        self.obs_meta: dict[str, ObsMeta] = {}
        self.predictions: list[Prediction] = []
        #: what chance alone gives each code-filed result of a hypothesis' picks, per pick:
        #: hid -> [[P(supports), P(refutes)], ...], from the pick's saved prediction (H48)
        self.chance_inflation = float(chance_inflation)
        self.chances: dict[str, list[list[float]]] = {}
        #: the seed set's median for the target: the fixed reference of median verdicts (H2)
        self.reference_median: float | None = None
        #: refusals and code changes, in order (for the round logs)
        self.events: list[dict[str, Any]] = []
        #: hid -> the first round from which it counts as idle: its registration or revival round, or
        #: the round after its latest LLM pick (H81, `stale_rounds`); fallback rounds don't count
        self.activity: dict[str, int] = {}

    # -- hypotheses -----------------------------------------------------------------------------

    def live(self) -> list[Hypothesis]:
        return [h for h in self.state.hypotheses.values() if h.status in LIVE]

    def is_live(self, hid: str) -> bool:
        h = self.state.hypotheses.get(hid)
        return h is not None and h.status in LIVE

    def eligible(self, round_i: int) -> list[Hypothesis]:
        """Set-aside hypotheses that may be revived this round (cooldown passed; H5)."""
        return self.state.eligible(round_i, self.cooldown, stagnating=False)

    def register(self, draft: HypothesisDraft | Mapping[str, Any], round_i: int, pool: Collection[Pair],
                 open_pairs: Collection[Pair] | None = None, max_lines: int | None = None) -> Outcome:
        """Check, resolve and register a hypothesis; freeze its predictions (H6).

        With `open_pairs` (the drug pairs that can still run a line; `capacity_fixes`, H78), a scope
        with none of them is refused, and so is the scope and rule of a live hypothesis (a reworded
        copy: in the first full grid, four live hypotheses shared one scope whose pairs were full)."""
        try:
            d = draft if isinstance(draft, HypothesisDraft) else HypothesisDraft.model_validate(draft)
        except ValidationError as e:
            return self._refuse("invalid", "", round_i, "; ".join(err["msg"] for err in e.errors()))
        held = self.state.find(d.statement)
        if held is not None:
            return Outcome("duplicate", held.id, f"already held as {held.id} ({self.status_label(held)})")
        if len(self.live()) >= self.max_live:
            return self._refuse("full", "", round_i, f"{self.max_live} hypotheses are live; set one aside first")
        if self.resolver is None:
            raise RuntimeError("AgentMemory.register needs a ScopeResolver")
        try:
            side_a = list(dict.fromkeys(self.resolver.resolve_item(x) for x in d.drugs_a))
            side_b = list(dict.fromkeys(self.resolver.resolve_item(x) for x in d.drugs_b))
            rule = self.resolver.check_rule(d.context_rule) if d.context_rule else None
        except ToolError as e:
            return self._refuse("invalid", "", round_i, str(e))
        pairs = self.resolver.expand(side_a, side_b, pool)
        if not pairs:
            return self._refuse("invalid", "", round_i, "no drug pair in the screen matches this scope")
        if len(pairs) > self.max_pairs:
            return self._refuse("invalid", "", round_i,
                                f"the scope covers {len(pairs)} drug pairs; at most {self.max_pairs}: narrow it")
        for oid, other in self.specs.items():
            # a set-aside hypothesis reworded is the same claim: registering it would skip its cooldown
            # and wipe its refutes (audit 3, H50); it comes back only by revival
            o = self.state.hypotheses.get(oid)
            if (o is not None and o.status == SHELVED and other.pairs == pairs and other.context_rule == rule):
                return self._refuse("duplicate", oid, round_i,
                                    f"same scope and rule as {oid}, which is set aside: revive {oid} instead "
                                    "once its cooldown has passed")
            if (open_pairs is not None and o is not None and o.status in LIVE and other.pairs == pairs
                    and other.context_rule == rule):
                return self._refuse("duplicate", oid, round_i,
                                    f"same scope and rule as {oid}, which is live: cite {oid} instead")
        if open_pairs is not None and not set(pairs) & set(open_pairs):
            limit = f" (at most {max_lines} lines per drug pair)" if max_lines else ""
            return self._refuse("invalid", "", round_i,
                                f"none of its {len(pairs)} drug pair(s) can run another line{limit}: "
                                "choose pairs with lines left")
        h = self.state.add(d.statement, d.rationale, d.region, round_i)
        if h is None:  # unreachable after find(); kept so a SHELDON change can't create a ghost id
            return self._refuse("invalid", "", round_i, "empty statement")
        spec = HypothesisSpec(hid=h.id, statement=h.statement, side_a=side_a, side_b=side_b, pairs=pairs,
                              context_rule=rule, mechanism=d.mechanism, level=d.level, outcome=self.target,
                              registered_round=round_i)
        self.specs[h.id] = spec
        self.activity[h.id] = int(round_i)
        preds = tuple(Prediction(pair=p, outcome=self.target, rule=rule, registered_round=round_i,
                                 hypothesis_id=h.id) for p in pairs) if rule else ()
        self.predictions.extend(preds)
        return Outcome("added", h.id, f"registered {h.id}: {len(pairs)} drug pairs"
                       + (f", {len(preds)} predictions frozen" if preds else ""), preds)

    def retain(self, hid: str, round_i: int) -> Outcome:
        h = self.state.hypotheses.get(hid)
        if h is None or h.status not in LIVE:
            return self._refuse("refused", hid, round_i, f"{hid} is not live")
        self.state.tested(h, round_i)
        return Outcome("ok", hid)

    def set_aside(self, hid: str, reason: str, round_i: int) -> Outcome:
        h = self.state.hypotheses.get(hid)
        if h is None or h.status not in LIVE:
            return self._refuse("refused", hid, round_i, f"{hid} is not live")
        self.state.shelve(h, reason.strip(), round_i)
        return Outcome("ok", hid)

    def revive(self, hid: str, round_i: int) -> Outcome:
        h = self.state.hypotheses.get(hid)
        if h is None or h.status != SHELVED:
            return self._refuse("refused", hid, round_i, f"{hid} is not set aside")
        if h.id not in {e.id for e in self.eligible(round_i)}:
            back = h.touched + self.cooldown
            return self._refuse("refused", hid, round_i, f"{hid} is cooling down until round {back}")
        if len(self.live()) >= self.max_live:
            return self._refuse("full", hid, round_i, f"{self.max_live} hypotheses are live; set one aside first")
        self.state.revive(h, round_i)
        self.activity[h.id] = int(round_i)  # a revived hypothesis gets a fresh idle clock (H81)
        return Outcome("ok", hid)

    # -- idle hypotheses (H81) ------------------------------------------------------------------

    def note_picks(self, round_i: int, hids: Iterable[str]) -> None:
        """LLM picks citing these hypotheses went into round `round_i`'s batch: they are idle again
        only from the next round."""
        for hid in hids:
            if hid in self.state.hypotheses:
                self.activity[hid] = max(self.activity.get(hid, 0), int(round_i) + 1)

    def idle_rounds(self, hid: str, round_i: int) -> int:
        """LLM rounds before `round_i` in which this hypothesis was live and no pick cited it."""
        h = self.state.hypotheses[hid]
        return max(int(round_i) - self.activity.get(hid, int(h.born)), 0)

    def hold_idle(self) -> None:
        """A fallback round (bo_ucb, no LLM picks) doesn't count as idle for any live hypothesis."""
        for h in self.live():
            self.activity[h.id] = self.activity.get(h.id, int(h.born)) + 1

    @staticmethod
    def status_label(h: Hypothesis) -> str:
        return "set aside" if h.status == SHELVED else "retained"

    # -- observations ---------------------------------------------------------------------------

    def set_reference(self, history: Sequence[Result]) -> float:
        """Fix the median reference from the seed set (round 0); idempotent."""
        from combo_agent.selectors.agent.verdicts import seed_median

        if self.reference_median is None:
            self.reference_median = seed_median(history, self.target)
        return self.reference_median

    def record_result(self, result: Result, hypothesis_id: str, expected: Expected, saved: SavedPrediction,
                      label: str | None = None) -> tuple[str, Verdict]:
        """File a revealed result of a pick that cited `hypothesis_id`, with its code verdict.

        `label` is the LLM-facing name of the experiment (default: the IDs). Returns the observation
        id ("" in the single_hyp ablation, which files no observation) and the verdict."""
        if self.reference_median is None:
            raise RuntimeError("set_reference(seed set) before filing results")
        h = self.state.hypotheses.get(hypothesis_id)
        if h is None:
            raise KeyError(f"unknown hypothesis {hypothesis_id!r}")
        y = result.y_syn if self.target == "syn" else result.y_inh
        v = verdict(hypothesis_id, expected, float(y), saved, self.threshold, self.reference_median,
                    self.verdict_z, self.verdict_basis)
        from combo_agent.selectors.agent.verdicts import chance_of

        cs, cr = chance_of(expected, saved, self.threshold, self.reference_median, self.verdict_z,
                           self.verdict_basis, self.chance_inflation)
        self.chances.setdefault(hypothesis_id, []).append([round(cs, 6), round(cr, 6)])
        t = result.triplet.canonical()
        name = label or f"{t.drug_a} + {t.drug_b} in {t.cellosaurus_ac}"
        content = f"round {result.round}: {name}: {self.target} {float(y):.1f}"
        if h.status in LIVE:
            self.state.tested(h, result.round)
        if not self.observation_space:
            h.notes = (h.notes + "\n" if h.notes else "") + f"{content} ({v.filed}: {v.why})"
            return "", v
        o = self.state.observe(content, "revealed results", [], result.round, "result",
                               [{"hypothesis": hypothesis_id, "relation": v.filed, "why": v.why}])
        assert o is not None
        self.obs_meta[o.id] = ObsMeta(kind="result", provisional=False, round=result.round,
                                      triplets=[tuple(t)], measured=float(y), saved=saved, verdicts=[v])
        return o.id, v

    def record_surprise(self, s: Surprise, label: str | None = None) -> str:
        """File a surprise (design §8 step 2): an observation no hypothesis explains until one claims it."""
        if not self.observation_space:
            return ""
        name = label or f"{s.drug_a} + {s.drug_b} in {s.cellosaurus_ac}"
        content = (f"surprise, round {s.round}: {name}: {s.target} {s.measured:.1f}, far {s.direction} "
                   f"the model's {s.mean:.0f} +/- {s.std:.0f} (z {s.z:+.1f})")
        o = self.state.observe(content, "surprises", [], s.round, "surprise")
        assert o is not None
        saved = SavedPrediction(mean=s.mean, std=s.std)
        self.obs_meta[o.id] = ObsMeta(kind="surprise", provisional=False, round=s.round,
                                      triplets=[tuple(s.triplet)], measured=s.measured, saved=saved)
        return o.id

    def add_observation(self, content: str, kind: str, round_i: int, *, region: str = "",
                        sources: Sequence[str] = (), verdicts: Sequence[Mapping[str, str]] = (),
                        triplets: Sequence[Sequence[str]] = ()) -> Filed:
        """File an observation the LLM gathered (literature or database), with its verdicts.

        Verdicts naming an unknown hypothesis or relation are dropped; a refutes verdict from a
        provisional observation is filed as neutral. Each change is returned as a note."""
        if not self.observation_space:
            return self._refuse_obs(round_i, "this agent has no observation space")
        if kind not in LLM_OBS_KINDS:
            return self._refuse_obs(round_i, f"kind must be one of {', '.join(LLM_OBS_KINDS)}; results are filed by code")
        if not content.strip():
            return self._refuse_obs(round_i, "empty observation")
        key = _text_key(content)
        for oid, o in self.state.observations.items():
            m = self.obs_meta.get(oid)
            if m is not None and m.kind == "result" and _text_key(o.content) == key:
                # it would fold into the result and overwrite the code's verdict (H40)
                return self._refuse_obs(round_i, f"{oid} is a revealed result: code files results and their "
                                                 "verdicts; cite its id in another observation instead")
        provisional = kind in PROVISIONAL_KINDS
        notes, clean = [], []
        for v in verdicts:
            hid, rel, why = str(v.get("hypothesis", "")), str(v.get("relation", "")), str(v.get("why", ""))
            if hid not in self.state.hypotheses:
                notes.append(f"verdict on unknown hypothesis {hid!r} dropped")
                continue
            if rel not in ("supports", "refutes", "neutral"):
                notes.append(f"verdict {rel!r} on {hid} dropped (supports, refutes or neutral)")
                continue
            if rel == "refutes" and provisional:
                notes.append(f"{hid}: a provisional ({kind}) observation can't refute; filed as neutral")
                rel, why = "neutral", f"[provisional, can't refute] {why}".strip()
            clean.append({"hypothesis": hid, "relation": rel, "why": why})
        o = self.state.observe(content, region, list(sources), round_i, kind, clean)
        assert o is not None
        prev = self.obs_meta.get(o.id)
        trip = [tuple(map(str, t)) for t in triplets]
        meta = ObsMeta(kind=kind, provisional=provisional, round=round_i, triplets=trip, notes=notes)
        if prev is not None:  # SHELDON folds an exact repeat into the existing observation
            meta = prev.model_copy(update={"triplets": list(dict.fromkeys([*prev.triplets, *trip])),
                                           "notes": [*prev.notes, *notes]})
        self.obs_meta[o.id] = meta
        for n in notes:
            self.events.append({"round": round_i, "op": "verdict_changed", "oid": o.id, "note": n})
        return Filed(o.id, tuple(notes))

    def result_notes(self, hid: str) -> list[tuple[int, str, str]]:
        """single_hyp: (round, relation, line) for each result filed into `hid`'s notes."""
        h = self.state.hypotheses.get(hid)
        out = []
        for line in (h.notes if h is not None and h.notes else "").splitlines():
            m = _NOTE_RESULT.match(line)
            if m:
                out.append((int(m.group(1)), m.group(2), line))
        return out

    def result_verdicts(self, hid: str) -> list[tuple[str, str]]:
        """(expectation, filed relation) for every code-filed result of a pick that cited `hid`
        (single_hyp: read from its notes). Only these have a known chance rate (H19, H30)."""
        if not self.observation_space:
            out = []
            for _, rel, line in self.result_notes(hid):
                m = _NOTE_EXPECTED.search(line)
                out.append((m.group(1).replace(" ", "_") if m else "hit", rel))
            return out
        out = []
        for oid, meta in self.obs_meta.items():
            if meta.kind != "result":
                continue
            o = self.state.observations.get(oid)
            rel = o.verdicts.get(hid, {}).get("relation") if o is not None else None
            for v in meta.verdicts:
                if v.hypothesis_id == hid and rel is not None:
                    out.append((v.expected, rel))
        return out

    def result_chance(self, hid: str) -> tuple[float, float, float] | None:
        """What chance alone gives the code-filed results of `hid`'s picks: expected supports,
        expected refutes, and the sd of supports - refutes (picks taken as independent; results on
        lines of one pair are correlated, so the true spread is wider). None before any result."""
        rows = self.chances.get(hid)
        if not rows:
            return None
        s = sum(r[0] for r in rows)
        f = sum(r[1] for r in rows)
        var = sum(r[0] + r[1] - (r[0] - r[1]) ** 2 for r in rows)
        return s, f, math.sqrt(max(var, 0.0))

    def tally_split(self, hid: str) -> dict[str, dict[str, int]]:
        """Filed verdicts on `hid`, by relation, kept apart by who judged them (H39):
        `results` (code verdicts on revealed results of its picks) and `evidence` (every other
        observation: the LLM's literature and database observations, surprises it claimed)."""
        res = {"supports": 0, "refutes": 0, "neutral": 0}
        for _, rel in self.result_verdicts(hid):
            if rel in res:
                res[rel] += 1
        ev = {"supports": 0, "refutes": 0, "neutral": 0}
        if self.observation_space:
            for oid, o in self.state.observations.items():
                m = self.obs_meta.get(oid)
                if m is not None and m.kind == "result":
                    continue
                rel = o.verdicts.get(hid, {}).get("relation")
                if rel in ev:
                    ev[rel] += 1
        return {"results": res, "evidence": ev}

    def tally(self, hid: str) -> dict[str, int]:
        """Filed verdicts on `hid`, by relation, over every observation (single_hyp: over its notes)."""
        out = {"supports": 0, "refutes": 0, "neutral": 0}
        if not self.observation_space:
            for _, rel, _ in self.result_notes(hid):
                out[rel] += 1
            return out
        for o in self.state.observations.values():
            rel = o.verdicts.get(hid, {}).get("relation")
            if rel in out:
                out[rel] += 1
        return out

    # -- persistence ----------------------------------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        """A deep copy: the selector restores it after a fallback round, so nothing the round did may
        reach it through a shared list (the events, SHELDON's region log and aliases)."""
        return copy.deepcopy({
            "version": SNAPSHOT_VERSION,
            "settings": {"target": self.target, "threshold": self.threshold, "max_live": self.max_live,
                         "cooldown": self.cooldown, "verdict_z": self.verdict_z,
                         "verdict_basis": self.verdict_basis, "max_pairs": self.max_pairs,
                         "observation_space": self.observation_space,
                         "chance_inflation": self.chance_inflation},
            "reference_median": self.reference_median,
            "state": self.state.snapshot(),
            "specs": [s.model_dump(mode="json") for s in self.specs.values()],
            "obs_meta": {k: m.model_dump(mode="json") for k, m in self.obs_meta.items()},
            "predictions": [p.model_dump(mode="json") for p in self.predictions],
            "events": self.events,
            "chances": self.chances,
            "activity": self.activity,
        })

    @classmethod
    def restore(cls, snap: Mapping[str, Any], resolver: ScopeResolver | None = None) -> AgentMemory:
        if snap.get("version") != SNAPSHOT_VERSION:
            raise ValueError(f"memory snapshot version {snap.get('version')!r}; this code reads {SNAPSHOT_VERSION}")
        m = cls(**snap["settings"], resolver=resolver)
        m.reference_median = snap.get("reference_median")
        m.state = State.restore(snap["state"])
        m.specs = {s["hid"]: HypothesisSpec.model_validate(s) for s in snap.get("specs", [])}
        m.obs_meta = {k: ObsMeta.model_validate(v) for k, v in (snap.get("obs_meta") or {}).items()}
        m.predictions = [Prediction.model_validate(p) for p in snap.get("predictions", [])]
        m.events = [dict(e) for e in snap.get("events", [])]
        m.chances = {k: [list(map(float, x)) for x in v] for k, v in (snap.get("chances") or {}).items()}
        m.activity = {k: int(v) for k, v in (snap.get("activity") or {}).items()}
        return m

    def write(self, path: Path | str, round_i: int) -> Path:
        """Write the snapshot (with the round it closes) as JSON; returns the path."""
        path = Path(path)
        path.write_text(json.dumps({"round": round_i, **self.snapshot()}, indent=1, sort_keys=True) + "\n")
        return path

    # -- internals ------------------------------------------------------------------------------

    def _refuse(self, status: str, hid: str, round_i: int, message: str) -> Outcome:
        self.events.append({"round": round_i, "op": status, "hid": hid, "message": message})
        return Outcome(status, hid, message)

    def _refuse_obs(self, round_i: int, message: str) -> Filed:
        self.events.append({"round": round_i, "op": "refused_observation", "message": message})
        return Filed("", (message,))
