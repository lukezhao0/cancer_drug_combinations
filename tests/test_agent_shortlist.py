"""M6 Step 2: the shortlist, issued IDs and surprise flags (no LLM).

Unit tests use a synthetic context (candidates + a hand-made Prediction), so they need no model fit.
The integration test fits the GP on a real seed set: COMBO_INTEGRATION=1.
"""

from __future__ import annotations

import itertools
import json
import os

import numpy as np
import pandas as pd
import pytest

from combo_agent.lab.oracle import KEY, Result, Triplet
from combo_agent.models.prediction import Prediction
from combo_agent.selectors.agent import make_agent
from combo_agent.selectors.agent.assemble import IssuedIds
from combo_agent.selectors.agent.shortlist import (
    build_shortlist, fmt_pct, hit_probability, positions, render_shortlist, revealed_pairs,
)
from combo_agent.selectors.agent.surprises import BatchPredictions, flag_surprises
from combo_agent.selectors.base import SelectionContext
from test_m4 import GP_TINY, _ctx, world  # noqa: F401  (world is a pytest fixture)

THR = {"y_syn": 10.0, "y_inh": 60.0}


def _result(t, y_syn=0.0, y_inh=0.0, rnd=0):
    return Result(Triplet(*t), y_syn, y_inh, float("nan"), float("nan"), 1, rnd)


def synthetic_ctx(n_drugs=30, n_lines=12, tested=(), seed=0):
    """All pairs of n_drugs x n_lines lines, minus `tested` (which become history)."""
    rng = np.random.default_rng(seed)
    drugs = [f"CHEMBL{i:03d}" for i in range(n_drugs)]
    lines = [f"CVCL_{i:03d}" for i in range(n_lines)]
    rows = [(a, b, c) for a, b in itertools.combinations(drugs, 2) for c in lines]
    tested = {tuple(t) for t in tested}
    cand = pd.DataFrame([r for r in rows if r not in tested], columns=KEY)
    cand["split"] = "selectable"
    cand["lineage"] = ["Lung" if int(c[-3:]) % 2 else "Breast" for c in cand.cellosaurus_ac]
    n = len(cand)
    pred = Prediction(mean_syn=rng.normal(0, 5, n), std_syn=rng.uniform(1, 8, n),
                      mean_inh=rng.normal(40, 10, n), std_inh=rng.uniform(2, 15, n))
    hist = [_result(t) for t in sorted(tested)]
    return SelectionContext(candidates=cand, history=hist, model=None, pred=pred, thresholds=THR)


def _tested(n_pairs=20, n_lines=12):
    drugs = [f"CHEMBL{i:03d}" for i in range(30)]
    pairs = list(itertools.combinations(drugs, 2))[:n_pairs]
    return [(a, b, f"CVCL_{(i * 5) % n_lines:03d}") for i, (a, b) in enumerate(pairs)]


# -- the shortlist ----------------------------------------------------------------------------------

def test_shortlist_is_300_distinct_untested_rows_with_the_right_sources():
    ctx = synthetic_ctx(tested=_tested())
    sl = build_shortlist(ctx, "syn", np.random.default_rng(0), max_lines_per_pair=None)
    assert len(sl) == 300 and len(set(sl.rows.tolist())) == 300
    assert list(pd.Series(sl.source).value_counts().reindex(["ucb", "std", "wild"])) == [200, 50, 50]
    # rows are positions into ctx.candidates, which holds only untested experiments
    hist = {tuple(r.triplet) for r in ctx.history}
    assert not {tuple(t) for t in ctx.triplets(sl.rows)} & hist
    # ucb rows are exactly the top 200 by mean + 2 std; std rows the next most uncertain
    ucb = ctx.pred.ucb("syn", 2.0)
    assert set(sl.rows[sl.source == "ucb"]) == set(np.argsort(-ucb, kind="stable")[:200])
    rest = np.setdiff1d(np.arange(len(ucb)), sl.rows[sl.source == "ucb"])
    std = ctx.pred.std("syn")
    assert std[sl.rows[sl.source == "std"]].min() >= np.sort(std[rest])[::-1][49] - 1e-12


def test_per_pair_cap_spreads_the_ucb_and_std_sections_over_more_pairs():
    ctx = synthetic_ctx(n_drugs=30, n_lines=40)
    mean = ctx.pred.mean_syn.copy()
    hot = ctx.candidates.drug_a.isin(["CHEMBL000", "CHEMBL001"]).to_numpy()  # 57 pairs dominate UCB
    mean[hot] += 300  # above everything, including the high-std pairs below
    std = ctx.pred.std_syn.copy()
    std[ctx.candidates.drug_a.eq("CHEMBL002").to_numpy()] += 50  # 27 pairs dominate std
    ctx = SelectionContext(ctx.candidates, ctx.history, None, Prediction(mean, std, ctx.pred.mean_inh,
                                                                         ctx.pred.std_inh), THR)
    free = build_shortlist(ctx, "syn", np.random.default_rng(0), max_lines_per_pair=None).frame(ctx)
    cap = build_shortlist(ctx, "syn", np.random.default_rng(0), max_lines_per_pair=3).frame(ctx)
    capped = cap[cap.source != "wild"]
    assert capped.groupby(["drug_a", "drug_b"]).size().max() <= 3
    n_pairs = lambda df, src: df[df.source == src].groupby(["drug_a", "drug_b"]).ngroups  # noqa: E731
    assert n_pairs(cap, "ucb") > n_pairs(free, "ucb") and n_pairs(cap, "ucb") >= 57
    assert len(cap) == len(free) == 300
    # within a pair the cap keeps that pair's best rows
    ucb = ctx.pred.ucb("syn", 2.0)
    g = cap[cap.source == "ucb"].groupby(["drug_a", "drug_b"])
    a, b = "CHEMBL000", "CHEMBL001"  # a dominant pair, so the cap binds
    in_pair = np.flatnonzero((ctx.candidates.drug_a == a).to_numpy() & (ctx.candidates.drug_b == b).to_numpy())
    best3 = set(in_pair[np.argsort(-ucb[in_pair], kind="stable")[:3]])
    assert set(g.get_group((a, b)).row) == best3


def test_wildcards_are_one_line_each_of_distinct_unrevealed_pairs_not_otherwise_shortlisted():
    ctx = synthetic_ctx(tested=_tested())
    sl = build_shortlist(ctx, "syn", np.random.default_rng(1))
    df = sl.frame(ctx)
    wild = df[df.source == "wild"]
    pairs = list(zip(wild.drug_a, wild.drug_b))
    assert len(set(pairs)) == len(pairs) == 50
    assert not set(pairs) & revealed_pairs(ctx.history)
    assert not set(pairs) & set(zip(df[df.source != "wild"].drug_a, df[df.source != "wild"].drug_b))
    # each wildcard is its pair's highest-UCB line
    ucb = ctx.pred.ucb("syn", 2.0)
    frame = ctx.candidates.assign(ucb=ucb)
    best = frame.groupby(["drug_a", "drug_b"]).ucb.max()
    assert np.allclose(ucb[wild.row.to_numpy()], best.loc[pairs].to_numpy())


def test_shortlist_is_deterministic_under_a_fixed_rng_and_varies_with_it():
    ctx = synthetic_ctx(tested=_tested())
    a = build_shortlist(ctx, "inh", np.random.default_rng(7))
    b = build_shortlist(ctx, "inh", np.random.default_rng(7))
    c = build_shortlist(ctx, "inh", np.random.default_rng(8))
    assert np.array_equal(a.rows, b.rows) and list(a.source) == list(b.source)
    assert not np.array_equal(a.rows[a.source == "wild"], c.rows[c.source == "wild"])
    assert np.array_equal(a.rows[a.source != "wild"], c.rows[c.source != "wild"])


def test_wildcard_draw_does_not_depend_on_candidate_row_order():
    ctx = synthetic_ctx(tested=_tested())
    perm = np.random.default_rng(3).permutation(len(ctx.candidates))
    shuffled = SelectionContext(ctx.candidates.iloc[perm].reset_index(drop=True), ctx.history, None,
                                Prediction(*(np.asarray(v)[perm] for v in (ctx.pred.mean_syn, ctx.pred.std_syn,
                                                                           ctx.pred.mean_inh, ctx.pred.std_inh))),
                                THR)
    keys = lambda c, sl: {tuple(t) for t in c.triplets(sl.rows[sl.source == "wild"])}  # noqa: E731
    assert keys(ctx, build_shortlist(ctx, "syn", np.random.default_rng(5))) == \
        keys(shuffled, build_shortlist(shuffled, "syn", np.random.default_rng(5)))


def test_shortlist_shrinks_gracefully_when_the_pool_is_small():
    ctx = synthetic_ctx(n_drugs=6, n_lines=4)  # 15 pairs x 4 lines = 60 rows
    sl = build_shortlist(ctx, "syn", np.random.default_rng(0), n_ucb=40, n_std=15, n_wild=50)
    assert len(set(sl.rows.tolist())) == len(sl) <= 60
    assert (sl.source == "ucb").sum() == 40 and (sl.source == "std").sum() == 15


def test_shortlist_needs_predictions_and_thresholds():
    ctx = synthetic_ctx()
    with pytest.raises(ValueError, match="threshold"):
        build_shortlist(SelectionContext(ctx.candidates, ctx.history, None, ctx.pred, None), "syn",
                        np.random.default_rng(0))
    with pytest.raises(ValueError, match="predictions"):
        build_shortlist(SelectionContext(ctx.candidates, ctx.history), "syn", np.random.default_rng(0))
    with pytest.raises(ValueError, match="target"):
        build_shortlist(ctx, "auc", np.random.default_rng(0))


def test_hit_probability():
    p = hit_probability(np.array([10.0, 12.0, 8.0, 11.0, 9.0]), np.array([2.0, 2.0, 2.0, 0.0, 0.0]), 10.0)
    assert p[0] == pytest.approx(0.5) and p[1] == pytest.approx(0.8413, abs=1e-4)
    assert p[2] == pytest.approx(0.1587, abs=1e-4) and p[3] == 1.0 and p[4] == 0.0
    assert [fmt_pct(x) for x in (0.0, 0.003, 0.5, 0.996, 1.0)] == ["0%", "<1%", "50%", ">99%", "100%"]


# -- rendering and issued IDs -----------------------------------------------------------------------

def test_render_groups_by_pair_issues_ids_and_prints_only_integers():
    ctx = synthetic_ctx(tested=_tested())
    sl = build_shortlist(ctx, "syn", np.random.default_rng(0))
    ids = IssuedIds(round_idx=3)
    text = render_shortlist(sl, ctx, ids, drug_name=lambda d: f"drug-{d[-3:]}", line_name=lambda c: f"line-{c[-3:]}")
    assert len(ids) == 300
    df = sl.frame(ctx)
    for t in ctx.triplets(sl.rows):
        assert ids.id_of(t) is not None
    # every pair has one header, and its rows sit under it
    n_pairs = df.groupby(["drug_a", "drug_b"]).ngroups
    assert text.count("\nPair ") == n_pairs
    assert "CHEMBL" not in text and "CVCL" not in text  # names come from the callables
    body = [ln for ln in text.splitlines() if ln.startswith("  C")]
    assert len(body) == 300
    # no decimals anywhere except the public threshold in the header
    import re
    assert not re.search(r"\d\.\d", "\n".join(body))
    assert "(Lung)" in text or "(Breast)" in text
    first_pair = text.split("Pair 1: ")[1].splitlines()[0]
    top = df.iloc[0]
    assert first_pair == f"drug-{top.drug_a[-3:]} + drug-{top.drug_b[-3:]}"


def test_issued_ids_are_stable_within_a_round_and_reject_unknown_ids():
    ids = IssuedIds(round_idx=1)
    t = Triplet("CHEMBL002", "CHEMBL001", "CVCL_000")  # non-canonical order
    a = ids.issue(t)
    assert a == "C001" and ids.issue(Triplet("CHEMBL001", "CHEMBL002", "CVCL_000")) == a
    assert ids.get("c001 ") == t.canonical() and "C001" in ids
    assert ids.get("C002") is None and "C999" not in ids and 17 not in ids
    assert ids.issue(Triplet("CHEMBL001", "CHEMBL003", "CVCL_000")) == "C002"
    assert ids.to_dict() == {"round": 1, "ids": {"C001": ["CHEMBL001", "CHEMBL002", "CVCL_000"],
                                                 "C002": ["CHEMBL001", "CHEMBL003", "CVCL_000"]}}


def test_positions_finds_candidates_and_refuses_others():
    ctx = synthetic_ctx(tested=_tested())
    rows = np.array([5, 0, 77])
    assert positions(ctx, ctx.triplets(rows)).tolist() == rows.tolist()
    with pytest.raises(ValueError, match="not untested"):
        positions(ctx, [Triplet(*_tested()[0])])


# -- surprises --------------------------------------------------------------------------------------

def _planted(target="syn"):
    picks = [Triplet("CHEMBL001", "CHEMBL002", f"CVCL_00{i}") for i in range(4)]
    saved = BatchPredictions()
    saved.record(4, picks, mean=[5.0, 5.0, 5.0, 5.0], std=[2.0, 2.0, 2.0, 2.0])
    ys = [11.0, 7.0, -1.5, 9.1]  # z = +3, +1, -3.25, +2.05
    hist = [_result(("CHEMBL009", "CHEMBL010", "CVCL_000"), 50.0, 50.0, rnd=0)]  # seed result: no prediction
    hist += [_result(t, y_syn=y if target == "syn" else 0.0, y_inh=y if target == "inh" else 0.0, rnd=4)
             for t, y in zip(picks, ys)]
    hist += [_result(("CHEMBL001", "CHEMBL003", "CVCL_000"), 99.0, 99.0, rnd=5)]  # a later round
    return picks, saved, hist


@pytest.mark.parametrize("target", ["syn", "inh"])
def test_a_3_sigma_miss_is_flagged_and_a_1_sigma_miss_is_not(target):
    picks, saved, hist = _planted(target)
    out = flag_surprises(hist, saved.get(4), 4, target)
    assert [s.triplet for s in out] == [picks[0], picks[2], picks[3]]
    assert [s.direction for s in out] == ["above", "below", "above"]
    assert out[0].z == pytest.approx(3.0) and out[1].z == pytest.approx(-3.25)
    assert all(s.round == 4 and s.target == target for s in out)
    assert [s.triplet for s in flag_surprises(hist, saved.get(4), 4, target, z_threshold=2.5)] == [picks[0], picks[2]]


def test_surprises_skip_rounds_without_saved_predictions_and_bad_values():
    picks, saved, hist = _planted()
    assert flag_surprises(hist, saved.get(0), 0, "syn") == []      # seed set
    assert flag_surprises(hist, saved.get(5), 5, "syn") == []      # nothing saved for round 5
    nan = [_result(picks[0], y_syn=float("nan"), rnd=4)]
    assert flag_surprises(nan, saved.get(4), 4, "syn") == []
    zero = BatchPredictions()
    zero.record(4, picks[:1], [5.0], [0.0])
    assert flag_surprises(hist, zero.get(4), 4, "syn") == []


def test_batch_predictions_round_trip_through_json():
    _, saved, _ = _planted()
    back = BatchPredictions.from_dict(json.loads(json.dumps(saved.to_dict())))
    assert back.rounds() == [4] and back.get(4) == saved.get(4)
    with pytest.raises(ValueError):
        saved.record(5, [Triplet("a", "b", "c")], [1.0, 2.0], [1.0])


# -- the selector logs both and still picks exactly bo_ucb's batch ----------------------------------

def test_selector_logs_shortlist_and_surprises_without_changing_picks(world, tmp_path):
    from combo_agent.eval.runner import CampaignSpec, run_campaign

    spec = CampaignSpec("agent", "syn", 0, budget=64, batch_size=8)
    ref = CampaignSpec("bo_ucb", "syn", 0, budget=64, batch_size=8)
    kw = dict(features=world["gfs"], oracle_factory=world["factory"], surrogate="gp", model_kw=GP_TINY)
    art = tmp_path / "a.agent"
    _, rev_a = run_campaign(spec, artifacts_dir=art, selector_kw={"shortlist_ucb": 20, "shortlist_std": 10,
                                                                  "shortlist_wild": 5}, **kw)
    _, rev_b = run_campaign(ref, **kw)
    cols = ["round", "drug_a", "drug_b", "cellosaurus_ac", "y_syn"]
    pd.testing.assert_frame_equal(rev_a[cols], rev_b[cols])
    sl = pd.read_json(art / "shortlist.jsonl", lines=True)
    assert sorted(sl["round"].unique()) == list(range(1, 9))
    assert (sl.groupby("round").size() <= 35).all()
    assert set(sl.source) <= {"ucb", "std", "wild"}
    # every shortlisted row was untested when it was shortlisted
    for rnd, g in sl.groupby("round"):
        before = set(map(tuple, rev_a[rev_a["round"] < rnd][KEY].values.tolist()))
        assert not set(map(tuple, g[KEY].values.tolist())) & before
    # surprises, if any, refer to the previous round's picks and clear the z threshold
    path = art / "surprises.jsonl"
    if path.exists():
        sp = pd.read_json(path, lines=True)
        assert (sp.flagged_in_round == sp["round"] + 1).all() and (sp.z.abs() > 2).all()
        picks = pd.read_json(art / "picks.jsonl", lines=True)
        for s in sp.itertuples():
            assert ((picks["round"] == s.round) & (picks.drug_a == s.drug_a) & (picks.drug_b == s.drug_b)
                    & (picks.cellosaurus_ac == s.cellosaurus_ac)).any()


def test_selector_saves_each_batch_prediction(world):
    _, ctx = _ctx(world, surrogate="gp")
    sel = make_agent("agent", shortlist_ucb=20, shortlist_std=5, shortlist_wild=5)
    batch = sel.select(ctx, 6, "syn", np.random.default_rng(0))
    saved = sel.saved.get(1)
    rows = positions(ctx, batch)
    assert list(saved) == [t.canonical() for t in batch]
    assert [m for m, _ in saved.values()] == pytest.approx(ctx.pred.mean_syn[rows].tolist())
    assert [s for _, s in saved.values()] == pytest.approx(ctx.pred.std_syn[rows].tolist())


# -- real data --------------------------------------------------------------------------------------

@pytest.mark.skipif(os.environ.get("COMBO_INTEGRATION") != "1",
                    reason="needs the data bundle and a GP fit on a real seed set; set COMBO_INTEGRATION=1")
def test_real_data_shortlist_after_the_seed_set():
    from combo_agent.lab.oracle import Oracle
    from combo_agent.lab.outcomes import outcome_guard
    from combo_agent.models.gp import GPFeatures, GPModel
    from combo_agent.tools.store import FeatureStore

    oracle = Oracle.from_cache(seed=0, selector="agent")
    cand = oracle.candidate_frame()
    store = FeatureStore()
    features = GPFeatures.from_cache()  # as in the runner: loaded before the campaign's guard opens
    with outcome_guard():
        model = GPModel(features, seed=1).fit(oracle.history())
        ctx = SelectionContext(cand, oracle.history(), model, model.predict(cand), dict(oracle.thresholds))
        a = build_shortlist(ctx, "syn", np.random.default_rng(0))
        b = build_shortlist(ctx, "syn", np.random.default_rng(0))
        ids = IssuedIds(1)
        text = render_shortlist(a, ctx, ids, drug_name=store.drug_name, line_name=store.line_name)
    assert np.array_equal(a.rows, b.rows)
    assert len(a) == 300 and len(set(a.rows.tolist())) == 300 and len(ids) == 300
    keys = {tuple(t) for t in ctx.triplets(a.rows)}
    assert not keys & {tuple(r.triplet) for r in oracle.history()}
    assert (ctx.candidates.iloc[a.rows]["split"] == "selectable").all()
    df = a.frame(ctx)
    wild = df[df.source == "wild"]
    assert len(wild) == 50 and not set(zip(wild.drug_a, wild.drug_b)) & revealed_pairs(oracle.history())
    assert "CHEMBL" not in text and "CVCL_" not in text
