"""The per-pair game rule (team decision 2026-11-30): at most N cell lines tested per drug pair,
seed set included, for every strategy. Oracle refusals, every selector, the runner, the new scores
(`capped3`, confirmed pairs) and the agent's shortlist and tools. Synthetic data only."""

from __future__ import annotations

import itertools
import json
from collections import Counter

import numpy as np
import pandas as pd
import pytest

from combo_agent.eval import metrics as mx
from combo_agent.eval import runner as rn
from combo_agent.lab.oracle import CAMPAIGN_MAX_LINES_PER_PAIR, KEY, Oracle, OracleError, is_hit_value
from combo_agent.models.gp import GPFeatures, GPModel
from combo_agent.selectors import SELECTORS, SelectionContext, make
from combo_agent.selectors import experimental as ex
from combo_agent.selectors.agent import config as agent_config
from combo_agent.selectors.agent.shortlist import build_shortlist, render_shortlist
from combo_agent.selectors.base import pair_allowance
from combo_agent.tools.campaign import IssuedIds

GP_TINY = {"n_restarts": 2, "maxiter": 50}


# -- a small world: 10 drugs (45 pairs) x 8 lines, 2 held out ------------------------------------------

@pytest.fixture(scope="module")
def world(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("rule")
    rng = np.random.default_rng(0)
    drugs = pd.DataFrame({"drug_id": [f"CHEMBL{i:02d}" for i in range(10)]})
    for j in range(24):
        drugs[f"fp_{j}"] = rng.integers(0, 2, len(drugs))
    drugs["target_X"] = rng.integers(0, 2, len(drugs))
    cells = pd.DataFrame({"cellosaurus_ac": [f"CVCL_{i:02d}" for i in range(8)]})
    for j in range(12):
        cells[f"expr_G{j}"] = rng.normal(size=len(cells))
    cells["mut_KRAS"] = rng.integers(0, 2, len(cells))
    rows = [(a, b, c) for a, b in itertools.combinations(sorted(drugs.drug_id), 2) for c in cells.cellosaurus_ac]
    pool = pd.DataFrame(rows, columns=KEY)
    pool["split"] = np.where(pool.cellosaurus_ac.isin(["CVCL_06", "CVCL_07"]), "heldout", "selectable")
    pool["n_reps"] = 1
    # a strong pair effect, so uncapped strategies sweep a few pairs across many lines
    pair_effect = {p: rng.normal() * 3 for p in itertools.combinations(sorted(drugs.drug_id), 2)}
    effect = np.array([pair_effect[(a, b)] for a, b in zip(pool.drug_a, pool.drug_b)])
    line = pool.cellosaurus_ac.str[-2:].astype(int).to_numpy()
    labels = pool[KEY].assign(y_syn=effect + 0.3 * line + rng.normal(size=len(pool)) * 0.5,
                              y_inh=10 * effect + 30 + rng.normal(size=len(pool)),
                              bliss_sd=np.nan, css_sd=np.nan)
    path = tmp / "labels.parquet"
    labels.to_parquet(path, index=False)
    sel = pool[pool.split == "selectable"][KEY].sort_values(KEY).values.tolist()
    seed_sets = {str(s): [sel[i] for i in np.random.default_rng(s).choice(len(sel), 8, replace=False)] for s in range(3)}
    thresholds = {"y_syn": float(np.quantile(labels.y_syn, 0.8)), "y_inh": float(np.quantile(labels.y_inh, 0.8))}

    def factory(**kw):
        return Oracle(pool, labels_path=path, seed_sets=seed_sets, thresholds=thresholds, **kw)

    gfs = GPFeatures.build(drugs, cells, pool[["drug_a", "drug_b"]].drop_duplicates(), n_pcs=4)
    return {"gfs": gfs, "factory": factory, "pool": pool}


def _pairs(reveals: pd.DataFrame) -> Counter:
    return Counter(zip(reveals.drug_a, reveals.drug_b))


def _campaign(world, name, cap, budget=48, target="syn", seed=0):
    spec = rn.CampaignSpec(name, target, seed, budget=budget, batch_size=8, max_lines_per_pair=cap)
    return rn.run_campaign(spec, world["gfs"], dict(GP_TINY), world["factory"], surrogate="gp")


# -- the oracle --------------------------------------------------------------------------------------

def test_hit_rule_is_at_or_above_the_threshold():
    assert is_hit_value(10.0, 10.0) and is_hit_value(10.1, 10.0)
    assert not is_hit_value(9.99, 10.0) and not is_hit_value(float("nan"), 10.0)


def test_oracle_refuses_batches_past_the_limit_and_counts_the_seed_set(world):
    o = world["factory"](seed=0, budget=48, batch_size=8, max_lines_per_pair=2)
    seen = Counter((r.triplet.drug_a, r.triplet.drug_b) for r in o.history())
    a, b = next(p for p, n in seen.items() if n == 1) if 1 in seen.values() else next(iter(seen))
    left = o.lines_left(a, b)
    assert left == 2 - seen[(a, b)]
    lines = [c for c in o.candidate_frame().query("drug_a == @a and drug_b == @b").cellosaurus_ac]
    with pytest.raises(OracleError, match="past the limit of 2"):
        o.run([(a, b, c) for c in lines[:left + 1]])
    assert o.budget_left() == 48 and o.round == 0  # a refused batch changes nothing
    o.run([(a, b, c) for c in lines[:left]])
    assert o.lines_left(a, b) == 0
    assert o.candidate_frame().query("drug_a == @a and drug_b == @b").empty
    assert all(t[:2] != (a, b) for t in o.candidates())
    with pytest.raises(OracleError, match="past the limit"):
        o.run([(a, b, lines[left])])


def test_oracle_without_a_rule_is_unchanged(world):
    o = world["factory"](seed=0, budget=48, batch_size=8)
    assert o.max_lines_per_pair is None and o.lines_left("CHEMBL00", "CHEMBL01") is None
    assert len(o.candidate_frame()) == 45 * 6 - 8
    with pytest.raises(ValueError, match="max_lines_per_pair"):
        world["factory"](seed=0, max_lines_per_pair=0)


# -- every selector plays by the rule ----------------------------------------------------------------

@pytest.mark.parametrize("name", [*SELECTORS, "agent", *ex.EXPERIMENTAL])
def test_every_selector_keeps_every_pair_within_the_limit(world, name):
    rounds, reveals = _campaign(world, name, cap=2)
    assert len(reveals) == 8 + 48  # the whole budget was spent
    assert max(_pairs(reveals).values()) <= 2
    assert not reveals[KEY].duplicated().any()


def test_the_rule_binds_in_this_world(world):
    """Otherwise the equivalence tests below would compare two uncapped campaigns."""
    _, rv = _campaign(world, "bo_ucb", cap=None)
    assert max(_pairs(rv).values()) > 2


@pytest.mark.parametrize("name, experimental", [("bo_ucb", "bo_ucb_cap5"), ("greedy", "greedy_cap5")])
def test_rule_selectors_equal_the_endpoint_experiments_capped_selectors(world, monkeypatch, name, experimental):
    """`bo_ucb`/`greedy` under the campaign rule pick exactly what the endpoint experiments' capped
    selectors picked without one (same cap, here 2 so that it binds)."""
    cls = ex.CappedUCBSelector if name == "bo_ucb" else ex.CappedGreedySelector
    monkeypatch.setitem(ex.EXPERIMENTAL, experimental, lambda: cls(name=experimental, cap=2))
    _, ours = _campaign(world, name, cap=2)
    _, theirs = _campaign(world, experimental, cap=None)
    cols = [*KEY, "round", "y_syn", "y_inh"]
    pd.testing.assert_frame_equal(ours[cols].reset_index(drop=True), theirs[cols].reset_index(drop=True))


def test_selectors_without_a_rule_are_unchanged(world):
    o = world["factory"](seed=0)
    cand = o.candidate_frame()
    m = GPModel(world["gfs"], seed=1, **GP_TINY).fit(o.history())
    pred = m.predict(cand)
    plain = SelectionContext(cand, o.history(), m, pred, dict(o.thresholds))
    loose = SelectionContext(cand, o.history(), m, pred, dict(o.thresholds), max_lines_per_pair=99)
    assert pair_allowance(plain) is None
    for name in ("random", "greedy", "uncertainty", "bo_ucb", "bo_qei"):
        a = make(name).select(plain, 8, "syn", np.random.default_rng(3))
        b = make(name).select(loose, 8, "syn", np.random.default_rng(3))
        if name != "random":  # random walks a permutation under a rule: same law, other draws
            assert a == b, name


# -- the runner ---------------------------------------------------------------------------------------

def test_cli_default_is_the_campaign_rule_and_zero_turns_it_off(monkeypatch, tmp_path):
    called = {}
    monkeypatch.setattr(rn, "run_grid", lambda *a, **kw: called.update(kw))
    rn.main(["--grid", "pilot", "--out", str(tmp_path / "a")])
    assert called["max_lines_per_pair"] == CAMPAIGN_MAX_LINES_PER_PAIR == 5
    rn.main(["--grid", "pilot", "--out", str(tmp_path / "b"), "--max-lines-per-pair", "0"])
    assert called["max_lines_per_pair"] is None


def test_a_grid_folder_cannot_mix_rules(tmp_path):
    out = tmp_path / "grid"
    out.mkdir()
    (out / "manifest.json").write_text(json.dumps({"grid": {"selectors": ["bo_ucb"]}}))  # made before the rule
    rn.check_rule(out, None)
    with pytest.raises(ValueError, match="max_lines_per_pair=None"):
        rn.check_rule(out, 5)
    (out / "manifest.json").write_text(json.dumps({"grid": {"max_lines_per_pair": 5}}))
    rn.check_rule(out, 5)
    with pytest.raises(ValueError, match="own --out"):
        rn.check_rule(out, None)
    rn.check_rule(tmp_path / "new", 5)  # no manifest yet


def test_a_campaign_stops_cleanly_when_the_rule_leaves_nothing(world):
    """With 1 line per pair, only pairs the seed set missed can be run, one line each; the budget
    (80) asks for more than that, so the campaign must stop early instead of failing."""
    rounds, reveals = _campaign(world, "random", cap=1, budget=80)
    seed_pairs = set(_pairs(reveals[reveals["round"] == 0]))
    paid = reveals[reveals["round"] > 0]
    assert set(_pairs(paid)).isdisjoint(seed_pairs) and max(_pairs(paid).values()) == 1
    assert len(set(_pairs(reveals))) == 45                      # every pair got its one line
    assert rounds["n_charged"].iloc[-1] == 45 - len(seed_pairs) < 80


# -- the scores ----------------------------------------------------------------------------------------

def test_capped3_and_confirmed_by_hand():
    rows = [("A", "B", f"L{i}", 1, True) for i in range(5)]        # 5 hits on one pair -> 3, confirmed
    rows += [("A", "C", "L0", 1, True), ("A", "C", "L1", 2, False)]  # 1 hit -> 1, not confirmed
    rows += [("B", "C", "L0", 2, True), ("B", "C", "L1", 2, True)]   # 2 hits -> 2, confirmed
    rows += [("C", "D", "L0", 0, True)]                              # seed set: not counted
    rv = pd.DataFrame(rows, columns=[*KEY, "round", "hit_syn"])
    assert mx.pair_scores(rv, "hit_syn") == {"capped3": 6.0, "confirmed": 2.0}


def test_metrics_report_the_pre_registered_scores(world, tmp_path):
    out = tmp_path / "grid"
    for sel in ("random", "bo_ucb"):
        for seed in (0, 1):
            rn.run_one(rn.CampaignSpec(sel, "syn", seed, 16, 8, max_lines_per_pair=2), out, "full", dict(GP_TINY),
                       surrogate="gp", features=world["gfs"], oracle_factory=world["factory"], diagnostics=False)
    (out / "manifest.json").write_text(json.dumps({"grid": {"max_lines_per_pair": 2}}))
    rounds, reveals = mx.load(out)
    runs = mx.per_run(rounds, reveals, None)
    assert {"capped3_at_320", "confirmed_at_320", "strict_capped3_at_320"} <= set(runs.columns)
    assert (runs["capped3_at_320"] <= runs["hits_at_320"]).all()
    text = mx.report(mx.summarize(runs), mx.gate(mx.summarize(runs)), len(runs), mx.rule_of(out))
    assert "## Pre-registered scores" in text and "at most 2 lines per drug pair" in text
    assert "p capped3 vs bo_ucb" in text
    only = runs[runs.selector == "bo_ucb"]  # a partial grid, before any random campaign has finished
    assert mx.report(mx.summarize(only), mx.gate(mx.summarize(only)), len(only)).count("bo_ucb") >= 1


# -- the agent's shortlist and tools -------------------------------------------------------------------

def test_shortlist_and_tools_respect_each_pairs_allowance(world):
    from combo_agent.tools import campaign

    _, rv = _campaign(world, "bo_ucb", cap=3, budget=24)
    o = world["factory"](seed=0, budget=48, batch_size=8, max_lines_per_pair=3)
    by_round = rv[rv["round"] > 0].groupby("round")
    for _, g in by_round:
        o.run(list(map(tuple, g[KEY].to_numpy())))
    cand = o.candidate_frame()
    m = GPModel(world["gfs"], seed=1, **GP_TINY).fit(o.history())
    ctx = SelectionContext(cand, o.history(), m, m.predict(cand), dict(o.thresholds), max_lines_per_pair=3)
    sl = build_shortlist(ctx, "syn", np.random.default_rng(0), n_ucb=60, n_std=20, n_wild=5, max_lines_per_pair=10)
    shown = Counter(zip(sl.frame(ctx).drug_a, sl.frame(ctx).drug_b))
    tested = _pairs(rv)
    assert all(n + tested.get(p, 0) <= 3 for p, n in shown.items())
    text = render_shortlist(sl, ctx, IssuedIds(4))
    assert "at most 3 cell lines can be tested per drug pair" in text and "at or above" in text

    class Store:  # the minimum RoundView needs for these two tools
        cells = pd.DataFrame({"lineage": []})

        def resolve_drug(self, x):
            return x

        def drug_name(self, x):
            return x

        def line_name(self, x):
            return x

    view = campaign.RoundView(ctx, Store(), IssuedIds(4), "syn")
    full = next(p for p, n in tested.items() if n == 3)
    assert "at the limit" in campaign.resolve(view, *full)["summary"]
    open_pair = next(p for p, n in tested.items() if n == 1)
    assert "2 more of this pair's lines can be run" in campaign.query_model(view, *open_pair)["summary"]


def test_prompt_and_schema_edits_change_the_agent_settings(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_config, "PROMPT_DIR", tmp_path / "prompts")
    monkeypatch.setattr(agent_config, "AGENT_DIR", tmp_path)
    before = agent_config.make_config("agent").digest()
    (tmp_path / "prompts").mkdir()
    (tmp_path / "prompts" / "explore_v1.prompt").write_text("[system]\nA\n")
    after = agent_config.make_config("agent").digest()
    (tmp_path / "prompts" / "explore_v1.prompt").write_text("[system]\nB\n")
    edited = agent_config.make_config("agent").digest()
    (tmp_path / "records.py").write_text("class Pick: ...\n")
    with_schema = agent_config.make_config("agent").digest()
    assert len({before, after, edited, with_schema}) == 4
    assert "prompt_sources_sha256" in agent_config.make_config("agent").settings()
