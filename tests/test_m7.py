"""M7 gate (design §12, decision D-23): the held-out scorer on a synthetic world with a planted rule.

No data bundle, no key. A tiny feature store (40 lines: 30 selectable, 10 held out) and outcome table
are written to a temp folder; synergy is driven by KRAS mutation, nothing else.
"""

from __future__ import annotations

import itertools
import json
from math import comb
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from combo_agent.eval import m7
from combo_agent.tools import ToolError
from combo_agent.tools import rules as R
from combo_agent.tools.store import FeatureStore

PAIRS = [("D1", "D2"), ("D1", "D3"), ("D2", "D4"), ("D3", "D5"), ("D4", "D5"), ("D2", "D5")]


def _world(tmp_path: Path):
    rng = np.random.default_rng(0)
    n, n_ho = 40, 10
    acs = [f"CVCL_{i:04d}" for i in range(n)]
    split = ["selectable"] * (n - n_ho) + ["heldout"] * n_ho
    kras = np.array([i % 2 for i in range(n)])                       # 5 of 10 held-out lines mutated
    lineage = np.array(["Lung" if (i // 2) % 2 == 0 else "Skin" for i in range(n)])  # independent of KRAS
    cells = pd.DataFrame({
        "cellosaurus_ac": acs, "cellosaurus_name": [f"L{i}" for i in range(n)], "lineage": lineage,
        "split": split, "mut_KRAS": kras, "mut_TP53": rng.integers(0, 2, n),
        "cn_MYC": rng.normal(0, 1, n), "cn_source": "x",
        "expr_G1": rng.normal(5, 1, n), "expr_G2": rng.normal(5, 1, n),
    })
    (tmp_path / "data" / "processed").mkdir(parents=True)
    cells.to_parquet(tmp_path / "data" / "processed" / "cells.parquet")
    rows = []
    for a, b in PAIRS:
        for i, ac in enumerate(acs):
            y = 10.0 * kras[i] + rng.normal(0, 1)
            rows.append({"drug_a": a, "drug_b": b, "cellosaurus_ac": ac, "y_syn": y, "y_inh": rng.normal(50, 5)})
    labels = pd.DataFrame(rows)
    labels.to_parquet(tmp_path / "labels.parquet")
    fame = pd.DataFrame([{"drug_a": a, "drug_b": b, "fame": "famous" if i < 3 else "obscure"}
                         for i, (a, b) in enumerate(PAIRS)])
    fame.to_parquet(tmp_path / "fame.parquet")
    return FeatureStore(tmp_path / "data"), labels, cells


def _campaign(tmp_path: Path, labels: pd.DataFrame, cells: pd.DataFrame, hyps: list[dict]):
    run = tmp_path / "grid" / "runs" / "agent__syn__s0.agent"
    run.mkdir(parents=True)
    specs, preds = [], []
    for h in hyps:
        specs.append({"hid": h["hid"], "level": h["level"], "outcome": "syn", "pairs": h["pairs"],
                      "context_rule": h["rule"], "statement": "s", "registered_round": 1})
        preds += [{"pair": list(p), "outcome": "syn", "rule": h["rule"], "direction": "rule_true_higher",
                   "registered_round": 1, "hypothesis_id": h["hid"]} for p in h["pairs"]]
    (run / "state_final.json").write_text(json.dumps({"specs": specs, "predictions": preds}))
    sel = set(cells.loc[cells["split"] == "selectable", "cellosaurus_ac"])
    rev = labels[labels["cellosaurus_ac"].isin(sel)].groupby(["drug_a", "drug_b"]).head(15).copy()
    rev["hit_syn"] = rev["y_syn"] >= 9.0
    rev["hit_inh"] = False
    rev.to_parquet(run.parent / "agent__syn__s0.reveals.parquet")
    picks = [{"drug_a": r.drug_a, "drug_b": r.drug_b, "cellosaurus_ac": r.cellosaurus_ac,
              "source": "llm" if i % 2 else "model", "hypothesis_id": "h1" if i % 2 else None}
             for i, r in enumerate(rev.itertuples())]
    (run / "picks.jsonl").write_text("\n".join(json.dumps(p) for p in picks))
    return tmp_path / "grid"


@pytest.fixture
def world(tmp_path):
    return (tmp_path, *_world(tmp_path))


def test_planted_rule_confirmed_and_null_rule_not(world):
    tmp, store, labels, cells = world
    grid = _campaign(tmp, labels, cells, [
        {"hid": "h1", "level": "mechanistic", "rule": "KRAS_mut == 1", "pairs": PAIRS[:3]},
        {"hid": "h2", "level": "cross_cancer", "rule": "lineage == Lung", "pairs": PAIRS[3:]},
    ])
    res = m7.score_grid(grid, store=store, labels_path=tmp / "labels.parquet",
                        fame_path=tmp / "fame.parquet", n_random=50)
    H = res.hypotheses.set_index("hypothesis_id")
    assert H.loc["h1", "testable"] and H.loc["h1", "confirmed"]
    assert H.loc["h1", "auroc"] > 0.95
    assert H.loc["h1", "p"] == pytest.approx(1 / comb(10, 5))
    # beats null (a); the tiny vocabulary lets a few random rules equal the true one, so not every one
    assert H.loc["h1", "null_a_mean"] < 0.8 and H.loc["h1", "null_a_pct"] > 0.5
    assert H.loc["h1", "null_b_rule"] == "KRAS_mut == 1"               # null (b) mines the truth here
    assert not H.loc["h2", "confirmed"]
    P = res.predictions
    p1 = P[P["hypothesis_id"] == "h1"]
    assert p1["testable"].all() and p1["confirmed"].all()
    assert (p1["null_a_pct"] > 0.5).all()
    assert set(p1["fame"]) == {"famous"}
    assert set(P.loc[P["hypothesis_id"] == "h2", "level"]) == {"cross_cancer"}  # level joined from specs
    assert not P.loc[P["hypothesis_id"] == "h2", "confirmed"].any()
    hits = res.hits.set_index(["source", "level"])
    assert ("llm", "mechanistic") in hits.index and ("model", "none") in hits.index
    files = m7.write(res, grid)
    assert "Pooled score per hypothesis" in files["report"].read_text()


def test_out_of_vocabulary_rules_are_rejected_and_reported_invalid(world):
    tmp, store, labels, cells = world
    ev = m7.RuleEvaluator(store)
    for bad in ("FOO_mut == 1", "KRAS_mut == 1 or TP53_mut == 1", "a == 1 and b == 1 and c == 1",
                "KRAS_expr == 7", "lineage == Atlantis"):
        with pytest.raises(ToolError):
            ev.evaluate(bad)
    grid = _campaign(tmp, labels, cells, [
        {"hid": "h1", "level": "mechanistic", "rule": "FOO_mut == 1", "pairs": PAIRS[:2]}])
    res = m7.score_grid(grid, store=store, labels_path=tmp / "labels.parquet",
                        fame_path=tmp / "fame.parquet", n_random=10)
    assert set(res.predictions["reason"]) == {"invalid rule"}
    assert res.hypotheses.loc[0, "reason"] == "invalid rule"


def test_exact_permutation_p_matches_brute_force():
    rng = np.random.default_rng(3)
    vals = rng.normal(size=(3, 7))
    vals[1, 2] = np.nan
    lines = [f"L{i}" for i in range(7)]
    is_true = np.array([1, 1, 0, 1, 0, 0, 0], bool)
    data = m7.PooledData(lines, is_true, vals, [("a", "b"), ("a", "c"), ("b", "c")])

    def stat(s):
        aucs = []
        for row in vals:
            t, f = row[s & ~np.isnan(row)], row[~s & ~np.isnan(row)]
            if len(t) and len(f):
                aucs.append(m7.auroc(t, f))
        return np.mean(aucs)

    obs = stat(is_true)
    null = [stat(np.isin(np.arange(7), idx)) for idx in itertools.combinations(range(7), 3)]
    res = m7.score_pooled(data)
    assert res["auroc"] == pytest.approx(obs)
    assert res["p"] == pytest.approx(np.mean(np.array(null) >= obs - 1e-12))
    assert res["n_subsets"] == 35


def test_testability_bars():
    y = pd.Series(np.arange(7.0), index=[f"L{i}" for i in range(7)])
    mask = pd.Series([True] * 3 + [False] * 4, index=y.index, dtype="boolean")
    assert m7.score_prediction(y, mask)["reason"] == "fewer than 8 lines"
    y8 = pd.Series(np.arange(9.0), index=[f"L{i}" for i in range(9)])
    m8 = pd.Series([True] * 2 + [False] * 7, index=y8.index, dtype="boolean")
    assert m7.score_prediction(y8, m8)["reason"] == "fewer than 3 lines on a side"
    small = m7.PooledData([f"L{i}" for i in range(5)], np.array([1, 0, 0, 0, 0], bool),
                          np.arange(5.0)[None, :], [("a", "b")])
    assert m7.score_pooled(small)["reason"] == "fewer than 20 line subsets"         # C(5,1) = 5
    none_true = m7.PooledData([f"L{i}" for i in range(5)], np.zeros(5, bool), np.arange(5.0)[None, :], [("a", "b")])
    assert m7.score_pooled(none_true)["reason"] == "no held-out line on one side"


def test_expression_tertiles_cut_on_selectable_lines_only(world):
    tmp, store, labels, cells = world
    ev = m7.RuleEvaluator(store)
    view_labels = R.tertiles(store.view().expression("G1"))
    for t in R.TERTILES:
        mask = ev.evaluate(f"G1_expr == {t}")
        sel = mask.reindex(ev.selectable)
        assert (sel == (view_labels == t)).all()                       # = what the agent saw
    # held-out lines are classed by the selectable cut points, not re-ranked among themselves
    values = store.expression("G1")
    low_max = values.loc[view_labels.index[view_labels == "low"]].max()
    high = ev.evaluate("G1_expr == high").reindex(ev.heldout)
    low = ev.evaluate("G1_expr == low").reindex(ev.heldout)
    assert (low == (values.reindex(ev.heldout) <= low_max)).all()
    assert not (low & high).any()
