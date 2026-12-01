"""The campaign tools: what the model predicts, which experiments are left, and what was revealed.

    query_model  the shared GP's predictions for a drug pair's untested lines (both outcomes)
    resolve      a drug pair (and an optional cell-line rule) -> the untested experiments, each issued
                 an ID the LLM can pick
    get_history  results revealed so far in this campaign

All three read one `RoundView`: the round's `SelectionContext` (candidates, revealed history, the
GP's predictions, the public thresholds) plus the agent's FeatureStore view. They never hold the
oracle (agent-builder rule 3), never refit the model (`query_model` only looks up the predictions
the runner already made this round), and never see a held-out line (the store view and the
candidates contain only selectable lines; known issue A5).

**What is printed.** Predictions are integers and hit probabilities integer percents, as in the
shortlist: the GP is not precise enough for decimals to mean anything, and a two-decimal prediction
could match a hidden label by chance in the leak scan. Revealed values are printed to one decimal
with the round they came back in. No replicate counts and no replicate SDs: a result with one
replicate has no SD, so printing SDs would reveal `n_reps`, a property of the hidden data.

**One experiment, one window.** The leak scan ties a number to the experiment named in the same
text window, and its windows end at a line break, at `.`, `;`, `!` or `?` followed by a space, and
at any bracket. So every line that names an experiment keeps all of its values before any of those:
"synergy 12.3 (hit), killing 70.0", never "synergy 12.3 [hit]; killing 70.0", where the killing
value would sit in a window of its own and escape the scan.

**The per-pair rule.** Under the campaign's rule (`ctx.max_lines_per_pair`: at most 5 tested lines
per drug pair, seed set included), `query_model` and `resolve` say how many more lines of the pair
may be run; a pair at the limit has no candidates left. A hit is a value at or above the threshold
(`lab.oracle.is_hit_value`, the oracle's rule).

Each tool returns `{"summary": str, "evidence": list[dict]}` like the omics tools; SHELDON shows the
model the summary and the first five evidence records, so evidence follows the same rules.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import norm

from combo_agent.lab.oracle import Result, Triplet, is_hit_value
from combo_agent.tools import ToolError, rules
from combo_agent.tools.store import FeatureStore

OUTCOME_LABEL = {"syn": "synergy", "inh": "killing"}
#: get_history lists results one by one up to this many; beyond it, one line per drug pair
HISTORY_ROWS = 60
HISTORY_PAIRS = 40


# -- number formatting (shared with the shortlist) --------------------------------------------------

def hit_probability(mean: np.ndarray, std: np.ndarray, threshold: float) -> np.ndarray:
    """P(measured value >= threshold) for y ~ Normal(mean, std^2): 1 - Phi((threshold - mean) / std).
    A zero std gives 0 or 1."""
    mean, std = np.asarray(mean, dtype=float), np.asarray(std, dtype=float)
    safe = np.where(std > 0, std, 1.0)
    return np.where(std > 0, norm.sf((threshold - mean) / safe), (mean >= threshold).astype(float))


def fmt_int(x: float) -> str:
    return str(int(np.rint(x)))


def fmt_pct(p: float) -> str:
    """An integer percent; '<1%' and '>99%' rather than a misleading 0% or 100%."""
    if p <= 0:
        return "0%"
    if p >= 1:
        return "100%"
    v = int(np.rint(100 * p))
    return "<1%" if v < 1 else ">99%" if v > 99 else f"{v}%"


# -- issued IDs ------------------------------------------------------------------------------------

class IssuedIds:
    """Per-round registry: candidate ID <-> experiment. Issuing the same experiment twice returns
    its existing ID.

    The LLM never names an experiment by its drugs and line; it cites an ID it was shown this round
    (`C017`), from the shortlist or a `resolve` call. A pick citing an ID not issued this round is
    invalid, which stops the model from inventing or mistyping experiments. A new registry is made
    every round, so an ID from an earlier prompt cannot be reused."""

    def __init__(self, round_idx: int, prefix: str = "C") -> None:
        self.round = int(round_idx)
        self.prefix = prefix
        self._by_id: dict[str, Triplet] = {}
        self._by_triplet: dict[Triplet, str] = {}

    def issue(self, triplet: Triplet) -> str:
        t = Triplet(*map(str, triplet)).canonical()
        cid = self._by_triplet.get(t)
        if cid is None:
            cid = f"{self.prefix}{len(self._by_id) + 1:03d}"
            self._by_id[cid] = t
            self._by_triplet[t] = cid
        return cid

    def get(self, cid: str) -> Triplet | None:
        """The experiment behind an ID, or None when it was not issued this round."""
        return self._by_id.get(str(cid).strip().upper())

    def id_of(self, triplet: Triplet) -> str | None:
        return self._by_triplet.get(Triplet(*map(str, triplet)).canonical())

    def __contains__(self, cid: object) -> bool:
        return isinstance(cid, str) and self.get(cid) is not None

    def __len__(self) -> int:
        return len(self._by_id)

    def __iter__(self) -> Iterator[tuple[str, Triplet]]:
        return iter(self._by_id.items())

    def to_dict(self) -> dict:
        return {"round": self.round, "ids": {cid: list(t) for cid, t in self._by_id.items()}}


# -- the round's view --------------------------------------------------------------------------------

@dataclass
class RoundView:
    """Everything the campaign tools may read in one round. Build a new one every round.

    `ctx` is the runner's SelectionContext (duck-typed: candidates, history, pred, thresholds);
    `store` the agent's FeatureStore view (`FeatureStore.view()`); `issued` this round's IDs."""

    ctx: Any
    store: FeatureStore
    issued: IssuedIds
    target: str

    def __post_init__(self) -> None:
        if self.target not in OUTCOME_LABEL:
            raise ValueError(f"target must be one of {tuple(OUTCOME_LABEL)}")
        if self.ctx.pred is None or len(self.ctx.pred.mean_syn) != len(self.ctx.candidates):
            raise ValueError("the campaign tools need this round's predictions for every candidate")
        if not self.ctx.thresholds or not {"y_syn", "y_inh"} <= set(self.ctx.thresholds):
            raise ValueError("the campaign tools need both public hit thresholds")

    @cached_property
    def _rows_by_pair(self) -> dict[tuple[str, str], np.ndarray]:
        cand = self.ctx.candidates
        groups = pd.Series(np.arange(len(cand))).groupby([cand["drug_a"].astype(str).to_numpy(),
                                                          cand["drug_b"].astype(str).to_numpy()]).indices
        return {k: np.asarray(v, dtype=int) for k, v in groups.items()}

    @cached_property
    def _tested_by_pair(self) -> dict[tuple[str, str], int]:
        out: dict[tuple[str, str], int] = {}
        for r in self.ctx.history:
            k = (r.triplet.drug_a, r.triplet.drug_b)
            out[k] = out.get(k, 0) + 1
        return out

    def threshold(self, target: str) -> float:
        return float(self.ctx.thresholds[f"y_{target}"])

    def pair(self, drug_a: str, drug_b: str) -> tuple[str, str]:
        a, b = self.store.resolve_drug(drug_a), self.store.resolve_drug(drug_b)
        if a == b:
            raise ToolError("drug_a and drug_b resolve to the same drug")
        a, b = sorted((a, b))
        if (a, b) not in self._rows_by_pair and (a, b) not in self._tested_by_pair:
            raise ToolError(f"{self.store.drug_name(a)} + {self.store.drug_name(b)} is not a pair in this screen")
        return a, b

    def rule_lines(self, rule: str | None) -> tuple[rules.Rule | None, set[str] | None]:
        """The parsed rule and the lines where it is true (None: no rule, every line)."""
        if not rule:
            return None, None
        parsed = rules.parse(rule)
        mask = parsed.evaluate(self.store)
        return parsed, set(mask.index[mask.fillna(False).astype(bool)])

    def pair_rows(self, pair: tuple[str, str], lines: set[str] | None) -> np.ndarray:
        """Untested candidate rows of a pair (optionally only these lines), best predicted first for
        the campaign's target."""
        rows = self._rows_by_pair.get(pair, np.array([], dtype=int))
        if lines is not None and len(rows):
            acs = self.ctx.candidates["cellosaurus_ac"].to_numpy()[rows]
            rows = rows[np.isin(acs, list(lines))]
        mean = np.asarray(self.ctx.pred.mean(self.target))[rows]
        return rows[np.argsort(-mean, kind="stable")]

    def n_tested(self, pair: tuple[str, str]) -> int:
        return self._tested_by_pair.get(pair, 0)

    @property
    def max_lines_per_pair(self) -> int | None:
        return getattr(self.ctx, "max_lines_per_pair", None)

    def lines_left(self, pair: tuple[str, str]) -> int | None:
        """Lines of this pair that may still be run under the campaign's rule (None: no rule)."""
        cap = self.max_lines_per_pair
        return None if cap is None else max(int(cap) - self.n_tested(pair), 0)

    def line_label(self, ac: str) -> str:
        lineage = self.store.cells["lineage"].get(ac)
        return f"{self.store.line_name(ac)} ({lineage})" if isinstance(lineage, str) else self.store.line_name(ac)

    def pair_label(self, pair: tuple[str, str]) -> str:
        return f"{self.store.drug_name(pair[0])} + {self.store.drug_name(pair[1])}"

    def public_pair(self, pair: tuple[str, str]) -> list[str]:
        """The pair's drug IDs as tools print them (codes in a masked run; `store.public_drug_id`)."""
        pub = getattr(self.store, "public_drug_id", str)
        return [pub(pair[0]), pub(pair[1])]

    def prediction(self, row: int, target: str) -> tuple[float, float, float]:
        mean = float(self.ctx.pred.mean(target)[row])
        std = float(self.ctx.pred.std(target)[row])
        return mean, std, float(hit_probability(mean, std, self.threshold(target)))


def _scope(parsed: rules.Rule | None) -> str:
    return f" where `{parsed}`" if parsed is not None else ""


def _tested_note(view: RoundView, pair: tuple[str, str]) -> str:
    n = view.n_tested(pair)
    note = f" {n} line(s) of this pair already have results (see get_history)." if n else ""
    left = view.lines_left(pair)
    if left is not None:
        cap = view.max_lines_per_pair
        note += (f" Rule: at most {cap} lines per drug pair; this pair is at the limit, so no more of its lines "
                 f"can be run." if left == 0 else
                 f" Rule: at most {cap} lines per drug pair; {left} more of this pair's lines can be run.")
    return note


# -- the tools -------------------------------------------------------------------------------------

def query_model(view: RoundView, drug_a: str, drug_b: str, rule: str | None = None) -> dict[str, Any]:
    """The GP's predictions (both outcomes) for a pair's untested lines, best first for the target."""
    pair = view.pair(drug_a, drug_b)
    parsed, lines = view.rule_lines(rule)
    rows = view.pair_rows(pair, lines)
    head = (f"Model predictions for {view.pair_label(pair)}{_scope(parsed)}: {len(rows)} untested line(s)."
            f"{_tested_note(view, pair)}")
    if not len(rows):
        return {"summary": head, "evidence": [{"pair": view.public_pair(pair), "rule": str(parsed) if parsed else None,
                                               "n_lines": 0}]}
    text = [head, f"Mean ± std of one measurement; P(hit) is the chance the measured value reaches the hit "
                  f"threshold (synergy ≥ {view.threshold('syn'):.2f}, killing ≥ {view.threshold('inh'):.2f})."]
    acs = view.ctx.candidates["cellosaurus_ac"].to_numpy()
    for r in rows:
        parts = []
        for t in ("syn", "inh"):
            m, s, p = view.prediction(int(r), t)
            parts.append(f"{OUTCOME_LABEL[t]} {fmt_int(m)} ± {fmt_int(s)} (P(hit) {fmt_pct(p)})")
        text.append(f"- {view.line_label(acs[r])}: " + ", ".join(parts))
    best = int(rows[0])
    m, s, p = view.prediction(best, view.target)
    evidence = [{"pair": view.public_pair(pair), "rule": str(parsed) if parsed else None, "n_lines": int(len(rows)),
                 "target": OUTCOME_LABEL[view.target], "best_line": view.store.line_name(acs[best]),
                 "best_mean": int(np.rint(m)), "best_std": int(np.rint(s)), "best_p_hit": fmt_pct(p)}]
    return {"summary": "\n".join(text), "evidence": evidence}


def resolve(view: RoundView, drug_a: str, drug_b: str, rule: str | None = None) -> dict[str, Any]:
    """A pair (and optional rule) -> its untested experiments, each issued an ID to pick by."""
    pair = view.pair(drug_a, drug_b)
    parsed, lines = view.rule_lines(rule)
    rows = view.pair_rows(pair, lines)
    label = OUTCOME_LABEL[view.target]
    head = (f"{view.pair_label(pair)}{_scope(parsed)}: {len(rows)} untested experiment(s)."
            f"{_tested_note(view, pair)}")
    if not len(rows):
        return {"summary": head, "evidence": [{"pair": view.public_pair(pair), "rule": str(parsed) if parsed else None,
                                               "ids": []}]}
    text = [head + f" Pick by ID. Predicted {label} (mean ± std) and P(hit) for each:"]
    ids = []
    for r, t in zip(rows, view.ctx.triplets(rows)):
        cid = view.issued.issue(t)
        ids.append(cid)
        m, s, p = view.prediction(int(r), view.target)
        text.append(f"  {cid}  {view.line_label(t.cellosaurus_ac)}: predicted {fmt_int(m)} ± {fmt_int(s)}, "
                    f"P(hit) {fmt_pct(p)}")
    return {"summary": "\n".join(text),
            "evidence": [{"pair": view.public_pair(pair), "rule": str(parsed) if parsed else None, "ids": ids}]}


def _value(r: Result, target: str) -> float:
    return float(r.y_syn if target == "syn" else r.y_inh)


def _hit(r: Result, target: str, view: RoundView) -> bool:
    v = _value(r, target)
    return bool(np.isfinite(v) and is_hit_value(v, view.threshold(target)))


def _fmt_value(r: Result, target: str, view: RoundView) -> str:
    v = _value(r, target)
    if not np.isfinite(v):
        return f"{OUTCOME_LABEL[target]} n/a"
    # "(hit)", not "[hit]": see "One experiment, one window" in the module docstring
    return f"{OUTCOME_LABEL[target]} {v:.1f}" + (" (hit)" if _hit(r, target, view) else "")


def get_history(view: RoundView, drug: str | None = None, rule: str | None = None) -> dict[str, Any]:
    """Revealed results so far (optionally those with one drug, or in lines matching a rule)."""
    results: Sequence[Result] = view.ctx.history
    scope = []
    if drug:
        d = view.store.resolve_drug(drug)
        results = [r for r in results if d in (r.triplet.drug_a, r.triplet.drug_b)]
        scope.append(f"with {view.store.drug_name(d)}")
    parsed, lines = view.rule_lines(rule)
    if parsed is not None:
        results = [r for r in results if r.triplet.cellosaurus_ac in lines]
        scope.append(f"in lines where `{parsed}`")
    target = view.target
    hits = sum(_hit(r, target, view) for r in results)
    pairs = {(r.triplet.drug_a, r.triplet.drug_b) for r in results}
    head = (f"{len(results)} revealed result(s){' ' + ' '.join(scope) if scope else ''}, over {len(pairs)} "
            f"drug pair(s): {hits} {OUTCOME_LABEL[target]} hit(s) (hit = at or above {view.threshold(target):.2f}). "
            f"Round 0 is the seed set.")
    evidence = [{"n_results": len(results), "n_pairs": len(pairs), "n_hits": int(hits),
                 "target": OUTCOME_LABEL[target]}]
    if not results:
        return {"summary": head, "evidence": evidence}
    other = "inh" if target == "syn" else "syn"
    text = [head]
    if len(results) <= HISTORY_ROWS:
        order = sorted(results, key=lambda r: (-r.round, -np.nan_to_num(_value(r, target), nan=-np.inf),
                                               tuple(r.triplet)))
        for r in order:
            text.append(f"- round {r.round}: {view.pair_label((r.triplet.drug_a, r.triplet.drug_b))} in "
                        f"{view.line_label(r.triplet.cellosaurus_ac)}: {_fmt_value(r, target, view)}, "
                        f"{_fmt_value(r, other, view)}")
        return {"summary": "\n".join(text), "evidence": evidence}
    # too many to list: one line per pair, most hits first
    by_pair: dict[tuple[str, str], list[Result]] = {}
    for r in results:
        by_pair.setdefault((r.triplet.drug_a, r.triplet.drug_b), []).append(r)

    def best(rs: list[Result], t: str) -> float:
        vals = [_value(r, t) for r in rs if np.isfinite(_value(r, t))]
        return max(vals) if vals else float("nan")

    ranked = sorted(by_pair.items(), key=lambda kv: (-sum(_hit(r, target, view) for r in kv[1]),
                                                     -np.nan_to_num(best(kv[1], target), nan=-np.inf), kv[0]))
    text.append(f"Too many to list one by one; per drug pair (top {min(HISTORY_PAIRS, len(ranked))} by "
                f"{OUTCOME_LABEL[target]} hits). Filter by drug or rule for line-level results.")
    for p, rs in ranked[:HISTORY_PAIRS]:
        n_hit = sum(_hit(r, target, view) for r in rs)
        text.append(f"- {view.pair_label(p)}: {len(rs)} line(s) tested, {n_hit} hit(s); best "
                    f"{OUTCOME_LABEL[target]} {best(rs, target):.1f}, best {OUTCOME_LABEL[other]} "
                    f"{best(rs, other):.1f}; rounds {min(r.round for r in rs)}-{max(r.round for r in rs)}")
    return {"summary": "\n".join(text), "evidence": evidence}


__all__ = ["IssuedIds", "RoundView", "fmt_int", "fmt_pct", "get_history", "hit_probability",
           "query_model", "resolve"]
