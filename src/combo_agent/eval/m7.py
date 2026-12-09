"""M7: score the agent's frozen predictions on the held-out lines (design §9; decisions D-7, D-23).

Post hoc only: this module reads the held-out outcomes in `labels.parquet`, so it must never run
inside a campaign (it is on the label-access allowlist for that reason, like `eval/metrics.py`).

What a finished agent campaign leaves behind (`<grid>/runs/<sel>__<target>__s<seed>.agent/`):

    state_final.json   `predictions` (one frozen per-pair prediction per pair in a hypothesis' scope,
                       registered with its rule) and `specs` (the hypotheses: level, outcome, pairs)
    picks.jsonl        every pick, with the hypothesis an LLM pick cited

Two scores, both pre-registered (m6-decisions.md D-23) before any held-out outcome was looked at:

1. **Per prediction** (design §9, primary). The pair's held-out lines where the rule is defined;
   untestable with fewer than 8 lines or fewer than 3 on either side; AUROC of the outcome in
   rule-true vs rule-false lines; one-sided Mann-Whitney; Benjamini-Hochberg at 10% across every
   testable prediction scored in one call.
2. **Pooled per hypothesis** (added, H82). All of the hypothesis' frozen pairs on the held-out
   lines; statistic = mean within-pair AUROC; exact one-sided permutation p over every subset of the
   measured held-out lines with the rule-true set's size (one subset shared by all pairs, so the
   correlation between pairs through shared lines is kept); testable with at least 1 line on each
   side and at least 20 subsets; BH at 10% across hypotheses.

Nulls, scored the same way: (a) random rules with the same number of terms from the rule vocabulary,
not constant on the selectable lines; (b) the best single-term rule mined by code from the campaign's
own revealed (selectable) rows for the same pairs. Expression tertiles are cut on the selectable lines
and the cut points applied to the held-out lines (D-7; `tools/store.py` `view()`).

    python -m combo_agent.eval.m7 runs/m8_agent_v3            # -> runs/m8_agent_v3/m7/
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import re
from dataclasses import dataclass, field
from functools import cached_property
from math import comb
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from combo_agent.data import paths
from combo_agent.data.build_features import CN_GENES, DRIVER_GENES
from combo_agent.tools import ToolError
from combo_agent.tools import rules as R
from combo_agent.tools.store import FeatureStore

# Pre-registered constants (D-23 / design §9). Never tune them from results.
MIN_LINES = 8          # per prediction: at least this many held-out lines with the rule defined
MIN_SIDE = 3           # per prediction: at least this many on each side
MIN_SUBSETS = 20       # pooled: at least this many same-size line subsets (p can reach 0.05)
FDR = 0.10
N_RANDOM_RULES = 200
MIN_MINED_SIDE = 2     # null (b): revealed rows needed on each side of a mined rule

RUN_RE = re.compile(r"^(?P<selector>.+)__(?P<target>syn|inh)__s(?P<seed>\d+)\.agent$")
OUTCOME_COL = {"syn": "y_syn", "inh": "y_inh"}
HIT_COL = {"syn": "hit_syn", "inh": "hit_inh"}


# -- rules on every line ---------------------------------------------------------------------------


class RuleEvaluator:
    """Evaluates rules over every line (selectable and held-out), as the agent's tools would on the
    selectable lines, with expression tertile cut points carried over to the held-out lines."""

    def __init__(self, store: FeatureStore | None = None) -> None:
        self.store = store or FeatureStore()
        self.view = self.store.view()
        cells = self.store.cells
        self.lines = pd.Index(cells.index)
        self.selectable = pd.Index(cells.index[cells["split"] == "selectable"])
        self.heldout = pd.Index(cells.index[cells["split"] == "heldout"])
        self._cache: dict[str, pd.Series] = {}
        self._labels: dict[str, pd.Series] = {}

    def term_mask(self, term: R.Term) -> pd.Series:
        key = str(term)
        if key not in self._cache:
            s = self._expr(term) if term.kind == "expr" else R._evaluate_term(term, self.store)
            self._cache[key] = s.reindex(self.lines).astype("boolean")
        return self._cache[key]

    def _expr(self, term: R.Term) -> pd.Series:
        lab = self._expr_labels(term.gene)
        return (lab == term.value).astype("boolean").where(lab.notna())

    def _expr_labels(self, gene: str) -> pd.Series:
        """low / mid / high on every line: the selectable lines exactly as the agent's tools label
        them (`rules.tertiles` over the view), every other line by the selectable cut points."""
        if gene not in self._labels:
            sel = R.tertiles(self.view.expression(gene))
            values = self.store.expression(gene).reindex(self.lines)
            low_max = values.loc[sel.index[sel == "low"]].max()
            mid_max = values.loc[sel.index[sel == "mid"]].max()
            v = values.to_numpy(float)
            lab = pd.Series(np.where(v <= low_max, "low", np.where(v <= mid_max, "mid", "high")),
                            index=self.lines, dtype="string").where(~np.isnan(v))
            lab.loc[sel.index] = sel
            self._labels[gene] = lab
        return self._labels[gene]

    def evaluate(self, text: str) -> pd.Series:
        """True / False / <NA> per line; raises ToolError for a rule outside the grammar."""
        return self.evaluate_rule(R.parse(text))

    def evaluate_rule(self, rule: R.Rule) -> pd.Series:
        out = pd.Series(True, index=self.lines, dtype="boolean")
        for term in rule.terms:
            out = out & self.term_mask(term)
        return out

    def constant_on_selectable(self, mask: pd.Series) -> bool:
        m = mask.reindex(self.selectable).dropna()
        return m.nunique() < 2

    @cached_property
    def term_matrix(self) -> tuple[list[R.Term], np.ndarray, np.ndarray]:
        """Every vocabulary term (kinds alphabetically) as rule-true and rule-false 0/1 rows over lines."""
        terms = [t for kind in sorted(self.vocabulary) for t in self.vocabulary[kind]]
        masks = [self.term_mask(t) for t in terms]
        true_m = np.array([m.fillna(False).to_numpy(bool) for m in masks], dtype=float)
        false_m = np.array([(~m).fillna(False).to_numpy(bool) for m in masks], dtype=float)
        return terms, true_m, false_m

    @cached_property
    def vocabulary(self) -> dict[str, list[R.Term]]:
        """Every single term, by kind, that is not constant on the selectable lines (the null pool)."""
        store = self.store
        kinds: dict[str, list[R.Term]] = {
            "lineage": [R.Term("lineage", None, x) for x in store.lineages],
            "mut": [R.Term("mut", g, "1") for g in DRIVER_GENES if g in store.mutation_genes],
            "loss": [R.Term("loss", g, "1") for g in CN_GENES if g in store.copy_number_genes],
            "gain": [R.Term("gain", g, "1") for g in CN_GENES if g in store.copy_number_genes],
            "expr": [R.Term("expr", g, t) for g in store.expression_feature_genes for t in R.TERTILES],
        }
        out = {}
        for kind, terms in kinds.items():
            keep = []
            for t in terms:
                try:
                    if not self.constant_on_selectable(self.term_mask(t)):
                        keep.append(t)
                except ToolError:
                    continue
            if keep:
                out[kind] = keep
        return out


# -- statistics ------------------------------------------------------------------------------------


def auroc(true_vals: np.ndarray, false_vals: np.ndarray) -> float:
    """P(rule-true value > rule-false value), ties counted half."""
    t = np.asarray(true_vals, float)
    f = np.asarray(false_vals, float)
    if len(t) == 0 or len(f) == 0:
        return float("nan")
    d = t[:, None] - f[None, :]
    return float(((d > 0) + 0.5 * (d == 0)).mean())


def bh(pvals: pd.Series) -> pd.Series:
    """Benjamini-Hochberg adjusted p-values; NaN stays NaN."""
    out = pd.Series(np.nan, index=pvals.index, dtype=float)
    ok = pvals.notna()
    if ok.any():
        out[ok] = stats.false_discovery_control(pvals[ok].to_numpy(float), method="bh")
    return out


def score_prediction(y: pd.Series, mask: pd.Series, with_p: bool = True) -> dict:
    """Design §9 score for one pair: `y` = outcome by held-out line, `mask` = rule by line."""
    m = mask.reindex(y.index)
    keep = m.notna() & y.notna()
    yt = y[keep & (m == True)].to_numpy(float)  # noqa: E712 (nullable boolean)
    yf = y[keep & (m == False)].to_numpy(float)  # noqa: E712
    row = {"n_lines": int(keep.sum()), "n_true": len(yt), "n_false": len(yf)}
    if row["n_lines"] < MIN_LINES:
        return {**row, "testable": False, "reason": f"fewer than {MIN_LINES} lines"}
    if min(len(yt), len(yf)) < MIN_SIDE:
        return {**row, "testable": False, "reason": f"fewer than {MIN_SIDE} lines on a side"}
    p = stats.mannwhitneyu(yt, yf, alternative="greater").pvalue if with_p else np.nan
    return {**row, "testable": True, "reason": "", "auroc": auroc(yt, yf), "p": float(p)}


@dataclass
class PooledData:
    """Outcomes of a hypothesis' pairs on the held-out lines where its rule is defined."""

    lines: list[str]                        # held-out lines (rule defined, measured for some pair)
    is_true: np.ndarray                     # rule value per line
    values: np.ndarray                      # pairs x lines, NaN where unmeasured
    pairs: list[tuple[str, str]] = field(default_factory=list)

    @cached_property
    def _cmp(self) -> tuple[np.ndarray, np.ndarray]:
        v = self.values
        d = v[:, :, None] - v[:, None, :]
        valid = ~np.isnan(d)
        c = np.where(valid, (d > 0) + 0.5 * (d == 0), 0.0)
        return c, valid.astype(float)

    def stat(self, subsets: np.ndarray) -> np.ndarray:
        """Mean within-pair AUROC for each row of `subsets` (bool, n_subsets x n_lines)."""
        c, valid = self._cmp
        s = subsets.astype(float)
        w = s[:, :, None] * (1.0 - s)[:, None, :]
        num = np.einsum("pij,sij->sp", c, w)
        den = np.einsum("pij,sij->sp", valid, w)
        with np.errstate(invalid="ignore", divide="ignore"):
            per_pair = np.where(den > 0, num / den, np.nan)
        out = np.full(len(subsets), np.nan)
        ok = ~np.all(np.isnan(per_pair), axis=1)
        out[ok] = np.nanmean(per_pair[ok], axis=1)
        return out


def pooled_data(y: pd.DataFrame, pairs: list[tuple[str, str]], mask: pd.Series) -> PooledData:
    """`y`: held-out outcomes indexed by (drug_a, drug_b) with columns = lines."""
    pairs = [p for p in pairs if p in y.index]
    lines = [ac for ac in y.columns if pd.notna(mask.get(ac, pd.NA))]
    if pairs and lines:
        vals = y.loc[pairs, lines].to_numpy(float)
        measured = ~np.all(np.isnan(vals), axis=0)
        lines = [ac for ac, m in zip(lines, measured) if m]
        vals = vals[:, measured]
    else:
        vals = np.zeros((len(pairs), 0))
        lines = []
    is_true = np.array([bool(mask[ac]) for ac in lines], dtype=bool)
    return PooledData(lines, is_true, vals, pairs)


def score_pooled(data: PooledData) -> dict:
    n, k = len(data.lines), int(data.is_true.sum())
    row = {"n_pairs": len(data.pairs), "n_lines": n, "n_true": k, "n_false": n - k,
           "n_subsets": comb(n, k) if n else 0}
    if k < 1 or n - k < 1:
        return {**row, "testable": False, "reason": "no held-out line on one side"}
    if row["n_subsets"] < MIN_SUBSETS:
        return {**row, "testable": False, "reason": f"fewer than {MIN_SUBSETS} line subsets"}
    observed = float(data.stat(data.is_true[None, :])[0])
    if np.isnan(observed):
        return {**row, "testable": False, "reason": "no pair measured on both sides"}
    subsets = np.zeros((row["n_subsets"], n), dtype=bool)
    for i, idx in enumerate(itertools.combinations(range(n), k)):
        subsets[i, list(idx)] = True
    null = data.stat(subsets)
    null = null[~np.isnan(null)]
    p = float(np.mean(null >= observed - 1e-12))
    return {**row, "testable": True, "reason": "", "auroc": observed, "p": p}


# -- the nulls -------------------------------------------------------------------------------------


def _seed(*parts: object) -> int:
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:8], 16)


def random_rules(ev: RuleEvaluator, n_terms: int, n: int, seed: int) -> list[R.Rule]:
    """`n` random rules with `n_terms` terms on distinct features, none constant on the selectable
    lines. A kind is drawn uniformly first, then a term within it (so 3,000 expression terms don't
    swamp the 11 lineages)."""
    rng = np.random.default_rng(seed)
    vocab = ev.vocabulary
    kinds = sorted(vocab)
    out: list[R.Rule] = []
    tries = 0
    while len(out) < n and tries < 50 * n:
        tries += 1
        terms = []
        for _ in range(n_terms):
            kind = kinds[rng.integers(len(kinds))]
            terms.append(vocab[kind][rng.integers(len(vocab[kind]))])
        feats = {(t.kind if t.kind == "lineage" else t.gene) for t in terms}
        if len(feats) < n_terms:
            continue
        rule = R.Rule(tuple(terms))
        if ev.constant_on_selectable(ev.evaluate_rule(rule)):
            continue
        out.append(rule)
    return out


def mine_rule(ev: RuleEvaluator, revealed: pd.DataFrame, outcome: str) -> tuple[R.Rule | None, float]:
    """Null (b): the single-term rule with the highest AUROC on the campaign's revealed rows
    (selectable lines only) of the hypothesis' pairs. Ties go to the first term in a fixed order
    (kinds alphabetically, then the vocabulary's order)."""
    rows = revealed[revealed["cellosaurus_ac"].isin(ev.selectable)]
    if len(rows) < 2 * MIN_MINED_SIDE:
        return None, float("nan")
    terms, true_m, false_m = ev.term_matrix
    pos = ev.lines.get_indexer(rows["cellosaurus_ac"])
    tm, fm = true_m[:, pos], false_m[:, pos]                     # terms x rows
    y = rows[OUTCOME_COL[outcome]].to_numpy(float)
    d = y[:, None] - y[None, :]
    g = (d > 0) + 0.5 * (d == 0)                                  # rows x rows
    nt, nf = tm.sum(1), fm.sum(1)
    ok = (nt >= MIN_MINED_SIDE) & (nf >= MIN_MINED_SIDE)
    if not ok.any():
        return None, float("nan")
    with np.errstate(invalid="ignore", divide="ignore"):
        a = np.einsum("ti,ij,tj->t", tm, g, fm) / (nt * nf)
    a = np.where(ok, a, -1.0)
    best = int(np.argmax(a))                                      # first maximum
    return R.Rule((terms[best],)), float(a[best])


# -- loading ---------------------------------------------------------------------------------------


def _pair(p) -> tuple[str, str]:
    a, b = p
    return (a, b) if a <= b else (b, a)


def load_heldout(ev: RuleEvaluator, labels_path: Path | None = None) -> dict[str, pd.DataFrame]:
    """Held-out outcomes per target: (drug_a, drug_b) x held-out line."""
    labels_path = labels_path or paths.processed_dir() / "labels.parquet"
    lab = pd.read_parquet(labels_path, columns=["drug_a", "drug_b", "cellosaurus_ac", "y_syn", "y_inh"])
    lab = lab[lab["cellosaurus_ac"].isin(ev.heldout)]
    out = {}
    for target, col in OUTCOME_COL.items():
        wide = lab.pivot_table(index=["drug_a", "drug_b"], columns="cellosaurus_ac", values=col, aggfunc="mean")
        out[target] = wide.reindex(columns=sorted(ev.heldout))
    return out


def campaigns(grid: Path, seeds: list[int] | None = None, selectors: list[str] | None = None) -> list[dict]:
    """Finished agent campaigns in a grid folder (`state_final.json` present)."""
    out = []
    for d in sorted((grid / "runs").glob("*.agent")):
        m = RUN_RE.match(d.name)
        if not m or not (d / "state_final.json").exists():
            continue
        c = {"run_id": d.name[: -len(".agent")], "selector": m["selector"], "target": m["target"],
             "seed": int(m["seed"]), "dir": d}
        if seeds is not None and c["seed"] not in seeds:
            continue
        if selectors is not None and c["selector"] not in selectors:
            continue
        out.append(c)
    return out


def _read_jsonl(p: Path) -> list[dict]:
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()] if p.exists() else []


# -- scoring a grid --------------------------------------------------------------------------------


@dataclass
class M7Result:
    predictions: pd.DataFrame
    hypotheses: pd.DataFrame
    hits: pd.DataFrame


def score_campaign(c: dict, ev: RuleEvaluator, heldout: dict[str, pd.DataFrame],
                   fame: dict[tuple[str, str], str], n_random: int = N_RANDOM_RULES) -> M7Result:
    state = json.loads((c["dir"] / "state_final.json").read_text())
    specs = {s["hid"]: s for s in state.get("specs", [])}
    preds = state.get("predictions", [])
    reveals_path = c["dir"].parent / f"{c['run_id']}.reveals.parquet"
    reveals = pd.read_parquet(reveals_path) if reveals_path.exists() else pd.DataFrame(
        columns=["drug_a", "drug_b", "cellosaurus_ac", "y_syn", "y_inh", "hit_syn", "hit_inh"])
    base = {k: c[k] for k in ("run_id", "selector", "target", "seed")}

    # rules: one evaluation per distinct text
    masks: dict[str, pd.Series | None] = {}
    rule_objs: dict[str, R.Rule | None] = {}
    for text in {p["rule"] for p in preds}:
        try:
            rule_objs[text] = R.parse(text)
            masks[text] = ev.evaluate_rule(rule_objs[text])
        except ToolError:
            rule_objs[text], masks[text] = None, None

    null_cache: dict[str, list[pd.Series]] = {}

    def null_masks(hid: str, n_terms: int) -> list[pd.Series]:
        """Null (a) rules of one hypothesis, shared by its per-prediction and pooled scores."""
        if hid not in null_cache:
            rr = random_rules(ev, n_terms, n_random, _seed(c["run_id"], hid))
            null_cache[hid] = [ev.evaluate_rule(r) for r in rr]
        return null_cache[hid]

    pred_rows = []
    by_hyp: dict[str, list[dict]] = {}
    for p in preds:
        by_hyp.setdefault(p["hypothesis_id"], []).append(p)
        spec = specs.get(p["hypothesis_id"], {})
        pair = _pair(p["pair"])
        row = {**base, "hypothesis_id": p["hypothesis_id"], "level": spec.get("level", "unknown"),
               "outcome": p["outcome"], "drug_a": pair[0], "drug_b": pair[1], "rule": p["rule"],
               "registered_round": p.get("registered_round"), "fame": fame.get(pair, "unknown")}
        mask = masks[p["rule"]]
        y_tab = heldout[p["outcome"]]
        if mask is None:
            pred_rows.append({**row, "testable": False, "reason": "invalid rule"})
            continue
        if pair not in y_tab.index:
            pred_rows.append({**row, "testable": False, "reason": "pair not measured on held-out lines"})
            continue
        y = y_tab.loc[pair]
        res = score_prediction(y, mask)
        if res["testable"]:
            null = [score_prediction(y, m, with_p=False)
                    for m in null_masks(p["hypothesis_id"], len(rule_objs[p["rule"]].terms))]
            null_a = np.array([n["auroc"] for n in null if n["testable"]])
            res["null_a_n"] = len(null_a)
            res["null_a_pct"] = float(np.mean(null_a < res["auroc"])) if len(null_a) else np.nan
        pred_rows.append({**row, **res})

    hyp_rows = []
    for hid, spec in specs.items():
        hp = by_hyp.get(hid, [])
        row = {**base, "hypothesis_id": hid, "level": spec.get("level", "unknown"),
               "outcome": spec.get("outcome"), "rule": spec.get("context_rule") or "",
               "n_predictions": len(hp), "registered_round": spec.get("registered_round"),
               "statement": spec.get("statement", "")}
        if not hp:
            hyp_rows.append({**row, "testable": False, "reason": "no frozen prediction"})
            continue
        text = hp[0]["rule"]
        mask = masks[text]
        if mask is None:
            hyp_rows.append({**row, "testable": False, "reason": "invalid rule"})
            continue
        outcome = hp[0]["outcome"]
        pairs = sorted({_pair(p["pair"]) for p in hp})
        groups = pd.Series([fame.get(pr, "unknown") for pr in pairs]).value_counts()
        row["fame"] = groups.index[0] if len(groups) == 1 else "mixed"
        data = pooled_data(heldout[outcome], pairs, mask)
        res = score_pooled(data)
        row.update(res)
        # null (a): random rules, same number of terms, pooled statistic on the same pairs
        null_a = []
        for m in null_masks(hid, len(rule_objs[text].terms)):
            d = pooled_data(heldout[outcome], pairs, m)
            n, k = len(d.lines), int(d.is_true.sum())
            if k >= 1 and n - k >= 1:
                v = float(d.stat(d.is_true[None, :])[0])
                if not np.isnan(v):
                    null_a.append(v)
        null_a = np.array(null_a)
        row["null_a_n"] = len(null_a)
        row["null_a_mean"] = float(null_a.mean()) if len(null_a) else np.nan
        row["null_a_q95"] = float(np.quantile(null_a, 0.95)) if len(null_a) else np.nan
        if res.get("testable") and len(null_a):
            row["null_a_pct"] = float(np.mean(null_a < res["auroc"]))
        # null (b): best single-term rule mined from this campaign's revealed rows of these pairs
        rev = reveals.merge(pd.DataFrame(pairs, columns=["drug_a", "drug_b"]), on=["drug_a", "drug_b"])
        mined, train_auc = mine_rule(ev, rev, outcome)
        row["null_b_rule"] = str(mined) if mined is not None else ""
        row["null_b_train_auroc"] = train_auc
        if mined is not None:
            mb = score_pooled(pooled_data(heldout[outcome], pairs, ev.evaluate_rule(mined)))
            row["null_b_testable"] = mb["testable"]
            row["null_b_auroc"] = mb.get("auroc", np.nan)
            row["null_b_p"] = mb.get("p", np.nan)
        hyp_rows.append(row)

    # hit attribution: each LLM pick's hit gets the level of the hypothesis it cited (H85)
    picks = pd.DataFrame(_read_jsonl(c["dir"] / "picks.jsonl"))
    hits = pd.DataFrame()
    if len(picks) and len(reveals):
        hit_col = HIT_COL[c["target"]]
        j = picks.merge(reveals[["drug_a", "drug_b", "cellosaurus_ac", hit_col]],
                        on=["drug_a", "drug_b", "cellosaurus_ac"], how="inner")
        hid = j["hypothesis_id"] if "hypothesis_id" in j else pd.Series(None, index=j.index)
        j["level"] = [specs.get(h, {}).get("level", "unknown") if isinstance(h, str) else "none" for h in hid]
        hits = (j.groupby(["source", "level"], dropna=False)[hit_col]
                 .agg(n_picks="size", n_hits="sum").reset_index())
        for k, v in base.items():
            hits[k] = v
    return M7Result(pd.DataFrame(pred_rows), pd.DataFrame(hyp_rows), hits)


def score_grid(grid: Path, seeds: list[int] | None = None, selectors: list[str] | None = None,
               store: FeatureStore | None = None, labels_path: Path | None = None,
               fame_path: Path | None = None, n_random: int = N_RANDOM_RULES) -> M7Result:
    ev = RuleEvaluator(store)
    heldout = load_heldout(ev, labels_path)
    fame_path = fame_path or paths.processed_dir() / "m2" / "pair_fame.parquet"
    fame = {}
    if fame_path.exists():
        f = pd.read_parquet(fame_path, columns=["drug_a", "drug_b", "fame"])
        fame = {_pair((a, b)): g for a, b, g in f.itertuples(index=False)}
    parts = [score_campaign(c, ev, heldout, fame, n_random) for c in campaigns(grid, seeds, selectors)]
    preds = pd.concat([p.predictions for p in parts], ignore_index=True) if parts else pd.DataFrame()
    hyps = pd.concat([p.hypotheses for p in parts], ignore_index=True) if parts else pd.DataFrame()
    hits = pd.concat([p.hits for p in parts], ignore_index=True) if parts else pd.DataFrame()
    for df in (preds, hyps):
        if len(df):
            if "p" not in df:
                df["p"] = np.nan
            df["p_bh"] = bh(df["p"].where(df["testable"].astype(bool)))
            df["confirmed"] = df["p_bh"] <= FDR
    return M7Result(preds, hyps, hits)


# -- report ----------------------------------------------------------------------------------------


def _fmt(x: float, nd: int = 2) -> str:
    return "–" if x is None or pd.isna(x) else f"{x:.{nd}f}"


def _summary(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    if not len(df):
        return pd.DataFrame()
    if "auroc" not in df:
        df = df.assign(auroc=np.nan)
    g = df.assign(testable=df["testable"].astype(bool),
                  confirmed=df.get("confirmed", pd.Series(False, index=df.index)).fillna(False).astype(bool))
    out = g.groupby(by, dropna=False).agg(
        n=("testable", "size"), testable=("testable", "sum"), confirmed=("confirmed", "sum"),
        auroc_median=("auroc", "median"))
    out["frac_testable"] = out["testable"] / out["n"]
    out["frac_confirmed_of_testable"] = out["confirmed"] / out["testable"].where(out["testable"] > 0)
    return out.reset_index()


def _table(df: pd.DataFrame) -> str:
    if not len(df):
        return "_none_\n"
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(":--" for _ in cols) + "|"]
    for row in df.itertuples(index=False):
        cells = [(_fmt(v) if isinstance(v, float) else str(v)) for v in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def report(res: M7Result, grid: Path) -> str:
    P, H = res.predictions, res.hypotheses
    out = [f"# M7: held-out tests of the agent's frozen predictions (`{grid}`)", "",
           "Pre-registered in `docs/project-notes/m6-decisions.md` D-23 (design §9). Held-out lines: 11, "
           f"never shown to the agent. Per prediction: at least {MIN_LINES} lines and {MIN_SIDE} per side, "
           f"one-sided Mann-Whitney, BH {int(FDR * 100)}%. Pooled per hypothesis: mean within-pair AUROC, "
           f"exact permutation over line subsets (at least {MIN_SUBSETS}), BH {int(FDR * 100)}%. "
           f"Null (a): {N_RANDOM_RULES} random rules with the same number of terms; null (b): the best "
           "single-term rule mined from the campaign's revealed rows for the same pairs.", ""]
    if not len(P) and not len(H):
        return "\n".join(out + ["No finished agent campaign with predictions.", ""])
    out += ["## 1. Per-prediction score (design §9, primary)", ""]
    if len(P):
        out += [_table(_summary(P, ["selector", "target"])), "",
                "Why predictions were untestable:", "",
                _table(P[~P["testable"].astype(bool)].groupby("reason").size().rename("n").reset_index()), "",
                "By rule (top 15):", "",
                _table(_summary(P, ["rule"]).sort_values("n", ascending=False).head(15)), "",
                "By explanation level:", "", _table(_summary(P, ["level"])), "",
                "By pair fame:", "", _table(_summary(P, ["fame"])), ""]
        t = P[P["testable"].astype(bool)]
        if len(t) and "null_a_pct" in t:
            out += [f"Testable predictions: median AUROC {_fmt(t['auroc'].median())}; median percentile "
                    f"among random rules {_fmt(t['null_a_pct'].median())} (0.5 = no better than a random rule).", ""]
    out += ["## 2. Pooled score per hypothesis (D-23)", ""]
    if len(H):
        out += [_table(_summary(H, ["selector", "target"])), "",
                "By explanation level:", "", _table(_summary(H, ["level"])), "",
                "By pair fame (`mixed` = pairs from several groups):", "",
                _table(_summary(H, ["fame"]) if "fame" in H else pd.DataFrame()), "",
                "Why hypotheses were untestable:", "",
                _table(H[~H["testable"].astype(bool)].groupby("reason").size().rename("n").reset_index()), ""]
        t = H[H["testable"].astype(bool)]
        if len(t):
            beats_b = (t["auroc"] > t["null_b_auroc"]).where(t["null_b_auroc"].notna())
            out += ["Against the nulls (testable hypotheses):", "",
                    f"- median AUROC {_fmt(t['auroc'].median())}; null (a) mean {_fmt(t['null_a_mean'].median())}, "
                    f"median percentile among random rules {_fmt(t.get('null_a_pct', pd.Series(dtype=float)).median())};",
                    f"- null (b) mined rule scored on held-out: median AUROC {_fmt(t['null_b_auroc'].median())}; "
                    f"hypothesis beats it in {int(beats_b.sum())} of {int(beats_b.notna().sum())} "
                    "(design §9: a mechanistic prediction is only interesting if it beats (b));",
                    f"- confirmed at BH {int(FDR * 100)}%: {int(t['confirmed'].sum())} of {len(t)}.", ""]
    if len(res.hits):
        hit_col_sum = res.hits.groupby(["selector", "source", "level"])[["n_picks", "n_hits"]].sum().reset_index()
        hit_col_sum["hit_rate"] = hit_col_sum["n_hits"] / hit_col_sum["n_picks"]
        out += ["## 3. Hits by the level of the hypothesis a pick cited (H85)", "",
                "`none` = a pick that cited no hypothesis (`bo_ucb` slots and top-ups).", "",
                _table(hit_col_sum), ""]
    return "\n".join(out)


def write(res: M7Result, grid: Path, out: Path | None = None) -> dict[str, Path]:
    out = out or grid / "m7"
    out.mkdir(parents=True, exist_ok=True)
    files = {"predictions": out / "predictions.parquet", "hypotheses": out / "hypotheses.parquet",
             "hits": out / "hits_by_level.parquet", "report": out / "report.md"}
    res.predictions.to_parquet(files["predictions"], index=False)
    res.hypotheses.to_parquet(files["hypotheses"], index=False)
    res.hits.to_parquet(files["hits"], index=False)
    files["report"].write_text(report(res, grid))
    return files


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("grid", type=Path)
    ap.add_argument("--seeds", type=int, nargs="*")
    ap.add_argument("--selectors", nargs="*")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    res = score_grid(a.grid, a.seeds, a.selectors)
    files = write(res, a.grid, a.out)
    print(f"{len(res.predictions)} predictions, {len(res.hypotheses)} hypotheses -> {files['report']}")


if __name__ == "__main__":
    main()
