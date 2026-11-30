"""Endpoint experiments: the experiment-only selectors, the optional GP kernel terms, the candidate
metrics and power, and the orchestrator end to end. Synthetic world (from test_m4), no real data,
except the last test (COMBO_INTEGRATION=1)."""

from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import torch

from combo_agent.eval import runner as rn
from combo_agent.experiments import endpoint as ep
from combo_agent.experiments import endpoint_metrics as em
from combo_agent.experiments import kernel_variants as kv
from combo_agent.lab.oracle import KEY, Oracle, Result, Triplet
from combo_agent.models.gp import EXTRA_TERMS, GPModel, _gp_classes
from combo_agent.selectors import SELECTORS, SelectionContext, make
from combo_agent.selectors import experimental as ex
from combo_agent.selectors.baselines import EXPERIMENTAL_SELECTORS, GreedySelector, UCBSelector, diverse_greedy
from test_m4 import GP_TINY, world  # noqa: F401  (world is a pytest fixture)

ROOT = Path(__file__).resolve().parents[1]


# -- a picklable synthetic environment built from test_m4's world ------------------------------------

@pytest.fixture(scope="module")
def synth(world):  # noqa: F811
    pool, tmp = world["pool"], world["tmp"]
    labels = pd.read_parquet(tmp / "labels.parquet")
    thresholds = {"y_syn": float(np.quantile(labels.y_syn, 0.8)), "y_inh": float(np.quantile(labels.y_inh, 0.8))}
    sel = pool[pool.split == "selectable"][KEY].sort_values(KEY).values.tolist()
    seed_sets = {str(s): [sel[i] for i in np.random.default_rng(s).choice(len(sel), 8, replace=False)] for s in range(6)}
    df = pool[pool.split == "selectable"].merge(labels, on=KEY)
    df = df.assign(is_hit_syn=(df.y_syn >= thresholds["y_syn"]).astype(int),
                   is_hit_inh=(df.y_inh >= thresholds["y_inh"]).astype(int), syn_hit_low_kill=0)
    df["is_hit_syn_strict"] = df["is_hit_syn"]
    df = df.sort_values(KEY).reset_index(drop=True)
    env = ep.Env(pool=pool, labels_path=str(tmp / "labels.parquet"), thresholds=thresholds, seed_sets=seed_sets,
                 features=world["gfs"], calib_df=df, calib_sizes=(8, 16), calib_repeats=2, calib_refit_repeats=1,
                 model_kw=dict(GP_TINY), budget=16, batch=8)
    return {"env": env, "df": df, "thresholds": thresholds, "world": world}


def _ctx(synth, seed=0, model=True):
    o = synth["env"].oracle_factory()(seed=seed)
    cand = o.candidate_frame()
    if not model:
        return o, SelectionContext(cand, o.history(), thresholds=dict(o.thresholds))
    m = GPModel(synth["world"]["gfs"], seed=1, **GP_TINY).fit(o.history())
    return o, SelectionContext(cand, o.history(), m, m.predict(cand), dict(o.thresholds))


# -- selectors ------------------------------------------------------------------------------------------

def test_experimental_selectors_are_registered_outside_the_baselines():
    assert set(EXPERIMENTAL_SELECTORS) == set(ex.EXPERIMENTAL)
    assert not set(EXPERIMENTAL_SELECTORS) & set(SELECTORS)
    for name in EXPERIMENTAL_SELECTORS:
        assert make(name).name == name
    with pytest.raises(ValueError):
        make("spreader", cap=3)


@pytest.mark.parametrize("name", EXPERIMENTAL_SELECTORS)
def test_every_experimental_selector_returns_unique_untested_selectable_and_is_deterministic(synth, name):
    o, ctx = _ctx(synth, model=make(name).needs_model)
    picks = [make(name).select(ctx, 8, "syn", np.random.default_rng(3)) for _ in range(2)]
    assert picks[0] == picks[1]
    assert len(picks[0]) == 8 and len(set(picks[0])) == 8
    cand = set(map(tuple, ctx.candidates[KEY].astype(str).values.tolist()))
    assert all(tuple(t) in cand for t in picks[0])  # untested and selectable


def test_spreader_picks_one_line_on_each_of_untested_pairs(synth):
    o, ctx = _ctx(synth, model=False)
    picks = ex.SpreaderSelector().select(ctx, 16, "syn", np.random.default_rng(0))
    pairs = [(t.drug_a, t.drug_b) for t in picks]
    tested = {(r.triplet.drug_a, r.triplet.drug_b) for r in ctx.history}
    assert len(set(pairs)) == 16 and not set(pairs) & tested


def test_sweeper_takes_the_hit_pairs_lines_first(synth):
    o, ctx = _ctx(synth, model=False)
    thr = ctx.thresholds["y_syn"]
    cand = ctx.candidates
    a, b = cand.iloc[0]["drug_a"], cand.iloc[0]["drug_b"]
    lines = cand[(cand.drug_a == a) & (cand.drug_b == b)]["cellosaurus_ac"].tolist()
    planted = Result(Triplet(a, b, "CVCL_XX"), thr + 1.0, 0.0, np.nan, np.nan, 1, 1)
    miss = Result(Triplet("X", "Y", "CVCL_XX"), thr - 5.0, 0.0, np.nan, np.nan, 1, 1)
    ctx2 = SelectionContext(cand, [miss, planted], thresholds=ctx.thresholds)  # the only hit is the planted one
    picks = ex.SweeperSelector().select(ctx2, 8, "syn", np.random.default_rng(0))
    first = picks[:len(lines)]
    assert {(t.drug_a, t.drug_b) for t in first} == {(a, b)} and {t.cellosaurus_ac for t in first} == set(lines)
    # with two hit pairs, the one with more hits goes first
    other = Result(Triplet(cand.iloc[-1]["drug_a"], cand.iloc[-1]["drug_b"], "CVCL_XX"), thr + 1, 0.0, np.nan, np.nan, 1, 0)
    ctx3 = SelectionContext(cand, [other, planted, planted], thresholds=ctx.thresholds)
    assert (ex.SweeperSelector().select(ctx3, 8, "syn", np.random.default_rng(0))[0].drug_a,) == (a,)


@pytest.mark.parametrize("alpha", [0.0, 0.5])
@pytest.mark.parametrize("k", [1, 5, 16])
def test_capped_diverse_greedy_without_a_cap_is_diverse_greedy(alpha, k):
    rng = np.random.default_rng(k)
    scores, emb = rng.normal(size=60), rng.normal(size=(60, 4))
    code = rng.integers(0, 12, 60)
    big = np.full(12, 10**9)
    want = diverse_greedy(scores, emb, k, alpha)
    got = ex.capped_diverse_greedy(scores, None if alpha == 0 else emb, k, alpha, code, big)
    assert np.array_equal(want, got)
    capped = ex.capped_diverse_greedy(scores, None if alpha == 0 else emb, 16, alpha, code, np.full(12, 1))
    assert len(set(code[capped])) == len(capped)  # at most one per pair


def test_uncapped_selectors_equal_bo_ucb_and_greedy(synth):
    o, ctx = _ctx(synth)
    rng = np.random.default_rng(0)
    assert ex.CappedUCBSelector(cap=None).select(ctx, 8, "syn", rng) == UCBSelector().select(ctx, 8, "syn", rng)
    assert ex.CappedGreedySelector(cap=None).select(ctx, 8, "syn", rng) == GreedySelector().select(ctx, 8, "syn", rng)


@pytest.mark.parametrize("name,cls", [("bo_ucb_cap5", ex.CappedUCBSelector), ("greedy_cap5", ex.CappedGreedySelector)])
def test_cap_holds_over_a_whole_campaign(synth, monkeypatch, name, cls):
    monkeypatch.setitem(ex.EXPERIMENTAL, name, lambda: cls(name=name, cap=2))
    env = synth["env"]
    _, rv = rn.run_campaign(rn.CampaignSpec(name, "syn", 0, 48, 8), env.features, dict(GP_TINY), env.oracle_factory())
    per_pair = Counter(zip(rv.drug_a, rv.drug_b))
    seeded = Counter(zip(rv[rv["round"] == 0].drug_a, rv[rv["round"] == 0].drug_b))
    assert len(rv) == 8 + 48
    assert all(n <= max(2, seeded[p]) for p, n in per_pair.items())  # the seed set may already exceed it
    assert all(per_pair[p] == seeded[p] for p in seeded if seeded[p] >= 2)  # no pick on a pair at the cap


def test_standin_keeps_bo_ucbs_first_picks(synth):
    o, ctx = _ctx(synth)
    rng = np.random.default_rng(0)
    ucb = UCBSelector().select(ctx, 8, "syn", rng)
    k4 = ex.StandInSelector(k_model=4).select(ctx, 8, "syn", np.random.default_rng(1))
    assert k4[:4] == ucb[:4] and len(set(k4)) == 8
    assert ex.StandInSelector(k_model=8).select(ctx, 8, "syn", np.random.default_rng(1)) == ucb


# -- the optional kernel terms ----------------------------------------------------------------------------

def test_default_kernel_has_no_extra_parameters_and_unknown_terms_are_refused(synth):
    gfs = synth["world"]["gfs"]
    ComboKernel, _, _ = _gp_classes()
    k = ComboKernel(gfs.t_fp, gfs.t_tg, gfs.cell_unit, False)
    assert not any("main" in n for n, _ in k.named_parameters())
    with pytest.raises(ValueError):
        ComboKernel(gfs.t_fp, gfs.t_tg, gfs.cell_unit, False, ("cell",))
    with pytest.raises(ValueError):
        GPModel(gfs, extra_terms={"syn": ("bogus",)})
    with pytest.raises(ValueError):
        GPModel(gfs, extra_terms={"tox": ("pair",)})
    o, _ = _ctx(synth, model=False)
    m0 = GPModel(gfs, seed=1, **GP_TINY).fit(o.history())
    m1 = GPModel(gfs, seed=1, extra_terms={}, **GP_TINY).fit(o.history())
    assert set(m0.fits["syn"].hypers) == {"mix_fp", "s_int", "s_single", "noise", "const", "cell_lengthscales"}
    q = synth["world"]["pool"]
    assert np.array_equal(m0.predict(q).mean_syn, m1.predict(q).mean_syn)
    assert m0.fits["syn"].s_pair_main == 0.0 and m0.fits["syn"].s_drug_main == 0.0


@pytest.mark.parametrize("terms", [("pair",), ("drug",), EXTRA_TERMS])
def test_extra_terms_kernel_is_symmetric_psd_and_matches_gpytorch(synth, terms):
    import gpytorch

    gfs, pool = synth["world"]["gfs"], synth["world"]["pool"]
    o, _ = _ctx(synth, model=False)
    rng = np.random.default_rng(0)
    lab = pd.read_parquet(synth["env"].labels_path)
    frame = pool.merge(lab, on=KEY)
    train = frame.iloc[rng.choice(len(frame), 60, replace=False)]
    test = frame.drop(train.index).iloc[:80]
    m = GPModel(gfs, seed=0, extra_terms={"syn": terms}, **GP_TINY).fit_frame(train)
    fit = m.fits["syn"]
    for t in terms:
        assert fit.hypers[f"s_{t}_main"] > 0
    q = gfs.encode(pool[:120])
    k1 = fit.cross(q, q)
    assert np.allclose(k1, fit.cross(q[:, [1, 0, 2]], q), atol=1e-12)
    assert np.allclose(k1, k1.T, atol=1e-12) and np.linalg.eigvalsh(k1).min() >= -1e-8
    assert np.allclose(np.diag(k1), fit.prior_diag(q))
    # our closed form equals GPyTorch's exact posterior with the same hyperparameters
    ComboKernel, RepLikelihood, ExactComboGP = _gp_classes()
    X = torch.as_tensor(np.column_stack([gfs.encode(train), np.ones(len(train))]), dtype=torch.float64)
    y = torch.as_tensor((train.y_syn.to_numpy() - fit.y_mu) / fit.y_sd)
    k = ComboKernel(gfs.t_fp, gfs.t_tg, gfs.cell_unit, False, terms).double()
    k._set("raw_mix", fit.hypers["mix_fp"]); k._set("raw_s_int", fit.s_int)
    for t in terms:
        k._set(f"raw_s_{t}_main", fit.hypers[f"s_{t}_main"])
    k.cell.lengthscale = torch.as_tensor(fit.hypers["cell_lengthscales"], dtype=torch.float64).reshape(1, -1)
    with torch.no_grad():
        assert np.allclose(k(X[:, :3].contiguous(), X[:, :3].contiguous()).to_dense().numpy()[:30, :30],
                           fit.cross(gfs.encode(train))[:30, :30], atol=1e-10)
    lik = RepLikelihood().double(); lik.noise_covar._set(fit.noise)
    gp = ExactComboGP(X, y, lik, k).double()
    gp.mean_module.constant.data.fill_(fit.const)
    gp.eval(); lik.eval()
    Xs = torch.as_tensor(np.column_stack([gfs.encode(test), np.ones(len(test))]), dtype=torch.float64)
    with torch.no_grad(), gpytorch.settings.fast_pred_var(False), gpytorch.settings.cholesky_jitter(double_value=1e-6):
        post = gp(Xs)
    pred = m.predict(test)
    assert np.allclose(pred.mean_syn, post.mean.numpy() * fit.y_sd + fit.y_mu, atol=1e-4 * fit.y_sd)
    assert np.allclose(pred.latent_std_syn, np.sqrt(post.variance.numpy()) * fit.y_sd, rtol=1e-3, atol=1e-4)


def test_kernel_variant_settings_and_selection_rule():
    assert kv.model_kw("base") == {} and kv.model_kw("pair+drug") == {"extra_terms": {"syn": ["pair", "drug"]}}
    with pytest.raises(ValueError):
        kv.model_kw("nope")

    def r(pr, ok, enr=1.0):
        return {"syn_pearson": pr, "syn_enrichment": enr, "gate": {"pass": ok}}

    best, why = kv.select_variant({"base": r(0.9, True), "pair": r(0.2, True), "drug": r(0.5, False), "pair+drug": r(0.3, True)})
    assert best == "pair+drug" and why["gate_passed"]  # base and gate failures never chosen
    best, why = kv.select_variant({"base": r(0.1, True), "pair": r(0.2, False), "drug": r(0.4, False), "pair+drug": r(0.3, False)})
    assert best == "drug" and not why["gate_passed"]


# -- metrics and power ---------------------------------------------------------------------------------------

def test_campaign_metrics_by_hand():
    truth = em.Truth(real=frozenset({("A", "B"), ("C", "D")}), broad=frozenset({("A", "B")}),
                     top=frozenset({("A", "B"), ("E", "F")}), n_pairs=10)
    rows = [(0, "A", "B", "L1", True),                                   # seed set: never counted
            *[(1, "A", "B", f"L{i}", True) for i in range(5)],            # 5 hits on a broad, real, top pair
            (2, "C", "D", "L1", True), (2, "C", "D", "L2", False),        # 1 hit on a real pair
            (3, "G", "H", "L9", True), (3, "G", "H", "L8", True),         # 2 hits, neither real nor top
            (3, "I", "J", "L1", False)]
    rv = pd.DataFrame(rows, columns=["round", "drug_a", "drug_b", "cellosaurus_ac", "hit_syn"])
    m = em.campaign_metrics(rv, truth)
    assert m["hits"] == 8 and m["log_hits"] == pytest.approx(np.log(9))
    assert m["capped3"] == 3 + 1 + 2 and m["distinct"] == 3 and m["confirmed"] == 2
    assert m["real_pairs"] == 2 and m["recall_top100"] == pytest.approx(0.5)
    assert m["lines"] == 7 and m["top_pair_share"] == pytest.approx(5 / 8)
    assert m["broad_hits"] == 5 and m["first_broad_round"] == 1 and m["n_paid"] == 10
    assert em.campaign_metrics(rv, truth, budget=5)["hits"] == 5


def test_truth_from_the_pool():
    rows = [("A", "B", f"L{i}", 20.0, int(i < 3)) for i in range(10)]  # 30% of lines hit: real
    rows += [("C", "D", f"L{i}", 1.0, int(i < 1)) for i in range(10)]  # 10%: not real
    df = pd.DataFrame(rows, columns=["drug_a", "drug_b", "cellosaurus_ac", "y_syn", "is_hit_syn"])
    t = em.truth_from(df)
    assert t.real == {("A", "B")} and t.broad == frozenset() and ("A", "B") in t.top and t.n_pairs == 2


def test_power_has_the_right_size_and_grows_with_gain_and_seeds():
    d = np.random.default_rng(0).normal(0, 10, 40)
    pw = em.power(d, base_mean=50.0, gains=(0.0, 0.2, 0.5), n_seeds=(10, 40), draws=2000)
    p = {(r.gain, r.n): r.power for r in pw.itertuples()}
    assert 0.02 <= p[(0.0, 40)] <= 0.09 and 0.02 <= p[(0.0, 10)] <= 0.09
    assert p[(0.2, 10)] < p[(0.5, 10)] and p[(0.2, 10)] < p[(0.2, 40)]
    assert em.seeds_for(pw, 0.5) <= 40
    lg = em.power(d / 50, base_mean=4.0, gains=(0.0, 0.2), n_seeds=(20,), draws=500, metric="log_hits")
    assert em.shift_for("log_hits", 0.2, 4.0) == pytest.approx(np.log(1.2)) and em.shift_for("hits", 0.2, 50.0) == 10.0
    assert lg.power.iloc[1] > lg.power.iloc[0]


# -- the orchestrator end to end -------------------------------------------------------------------------

def _reference(synth, path: Path) -> Path:
    env = synth["env"]
    for s in (0, 1):
        for sel in ("bo_ucb", "greedy", "bo_qei", "random"):
            rn.run_one(rn.CampaignSpec(sel, "syn", s, env.budget, env.batch), path, "full", dict(GP_TINY),
                       features=env.features, oracle_factory=env.oracle_factory(), diagnostics=False)
    return path


def _run(synth, out: Path, ref: Path, workers: int) -> int:
    return ep.run(out, workers=workers, ext_seeds=(2, 3), base_seeds=(0, 1), short_seeds=(0, 1), reference=ref,
                  draws=200, env=synth["env"], truth=em.truth_from(synth["df"]))


def test_pipeline_runs_every_experiment_resumes_and_reports(synth, tmp_path):
    ref = _reference(synth, tmp_path / "ref")
    out = tmp_path / "exp"
    assert _run(synth, out, ref, workers=1) == 0
    st = json.loads((out / "status.json").read_text())["jobs"]
    assert all(j["state"] == "done" for j in st.values())
    assert {j["exp"] for j in st.values()} == {"exp1", "exp2", "exp3", "exp4", "exp5"}
    chosen = json.loads((out / "exp3_calibration" / "chosen.json").read_text())
    assert chosen["variant"] in ("pair", "drug", "pair+drug")
    assert len(list((out / f"exp3_kernel_{chosen['variant'].replace('+', '_')}" / "runs").glob("bo_ucb__syn__s*.parquet"))) >= 2
    report = (out / "analysis" / "report.md").read_text()
    for section in ("## 1.", "## 2.", "## 3.", "## 4.", "## 5.", "spreader", "standin_k4", "bo_ucb_cap5"):
        assert section in report
    runs = pd.read_parquet(out / "analysis" / "per_run_metrics.parquet")
    assert set(runs.arm) >= {"bo_ucb", "greedy", "spreader", "sweeper", "standin_k4", "bo_ucb_cap5"}
    assert runs.groupby("arm").seed.nunique()["bo_ucb"] == 4  # reference 0-1 + exp1 2-3
    assert "Done" in ep.status_text(out)
    # a rerun skips every finished job
    before = (out / "run.log").read_text().count("done   ")
    assert _run(synth, out, ref, workers=1) == 0
    log = (out / "run.log").read_text()
    assert log.count("done   ") == before and f"{len(st)} of {len(st)} jobs already done" in log


def _process_pool_available() -> bool:
    try:  # ProcessPoolExecutor needs POSIX semaphores; some sandboxes refuse this call
        os.sysconf("SC_SEM_NSEMS_MAX")
        return True
    except (PermissionError, ValueError, OSError):
        return False


@pytest.mark.skipif(not _process_pool_available(), reason="worker processes are not allowed here (sandbox)")
def test_pipeline_with_worker_processes(synth, tmp_path):
    ref = _reference(synth, tmp_path / "ref")
    out = tmp_path / "exp"
    assert ep.run(out, workers=2, ext_seeds=(2,), base_seeds=(0,), short_seeds=(0,), reference=ref, draws=100,
                  env=synth["env"], truth=em.truth_from(synth["df"]), only=("exp2", "exp3", "exp4")) == 0
    st = json.loads((out / "status.json").read_text())["jobs"]
    assert st and all(j["state"] == "done" for j in st.values())
    assert any(k.startswith("exp3B") for k in st)


def test_a_failed_job_is_recorded_and_the_rest_still_run(synth, tmp_path, monkeypatch):
    real = ep.execute

    def flaky(job, out, env):
        if job.key == "exp2__sweeper__s0":
            raise RuntimeError("planted failure")
        return real(job, out, env)

    monkeypatch.setattr(ep, "execute", flaky)
    out = tmp_path / "exp"
    code = ep.run(out, workers=1, ext_seeds=(2,), base_seeds=(0,), short_seeds=(0,), reference=tmp_path / "none",
                  draws=50, env=synth["env"], truth=em.truth_from(synth["df"]), only=("exp2", "exp5"))
    assert code == 1
    st = json.loads((out / "status.json").read_text())["jobs"]
    assert st["exp2__sweeper__s0"]["state"] == "failed" and "planted failure" in st["exp2__sweeper__s0"]["error"]
    assert sum(j["state"] == "done" for j in st.values()) == len(st) - 1
    assert "planted failure" in (out / "errors" / "exp2__sweeper__s0.txt").read_text()
    assert "Failed: exp2__sweeper__s0" in ep.status_text(out)


def test_job_plan_order_and_counts():
    jobs = ep.plan_jobs(tuple(range(10, 40)))
    assert len(jobs) == 4 + 80 + 120 + 20 + 20
    assert [j.priority for j in jobs] == sorted(j.priority for j in jobs)
    model = [j for j in jobs if j.model_based]
    assert len(model) == 90 + 20 + 20 and len(ep.kernel_jobs("pair")) == 10
    assert len({j.key for j in jobs}) == len(jobs)


# -- real data -----------------------------------------------------------------------------------------------

@pytest.mark.skipif(os.environ.get("COMBO_INTEGRATION") != "1", reason="needs the real data; set COMBO_INTEGRATION=1")
def test_real_seed_file_extends_without_touching_the_published_seeds(tmp_path):
    path = ep.build_seed_file(tmp_path, tuple(range(10, 13)))
    body = json.loads(path.read_text())
    pub = json.loads((ROOT / "data_cache/processed/m2/seed_sets.json").read_text())["seed_sets"]
    assert all(body["seed_sets"][s] == pub[s] for s in pub)
    assert sorted(map(int, body["seed_sets"])) == list(range(13))
    pool = pd.read_parquet(ROOT / "data_cache/processed/pool.parquet", columns=[*KEY, "split"])
    sel = set(map(tuple, pool[pool.split == "selectable"][KEY].values.tolist()))
    for s in ("10", "11", "12"):
        assert len(body["seed_sets"][s]) == 32 and all(tuple(t) in sel for t in body["seed_sets"][s])
    with pytest.raises(ValueError):
        ep.build_seed_file(tmp_path, (5,))
