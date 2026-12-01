"""Experiment 6 of the endpoint experiments (2026-12-01): the no-skill stand-ins under the 5-line rule.

Baseline-only evidence for F-1 (seed count under the rule) and O-12 (how many slots the agent gives
bo_ucb). Synthetic world, as `tests/test_endpoint_experiments.py`.
"""

from __future__ import annotations

import json
import tarfile
from pathlib import Path

import pandas as pd
import pytest

from combo_agent.eval import runner as rn
from combo_agent.experiments import endpoint as ep
from combo_agent.experiments import endpoint_metrics as em
from combo_agent.lab.oracle import KEY
from combo_agent.selectors import make
from test_endpoint_experiments import synth  # noqa: F401  (pytest fixture)
from test_m4 import GP_TINY, world  # noqa: F401  (pytest fixture)


def test_exp6_plan_runs_under_the_rule_in_priority_order():
    jobs = ep.plan_jobs(tuple(range(10, 40)), only=("exp6",))
    assert len(jobs) == 3 * 10 + 2 * 30 + 2 * 30
    assert all(j.rule == ep.CAPPED_RULE == 5 and j.folder == "exp6_capped" for j in jobs)
    assert [j.priority for j in jobs] == sorted(j.priority for j in jobs)
    first = [j for j in jobs if j.priority == 0]
    assert {j.selector for j in first} == {"standin_k4", "standin_k8", "standin_k12"}
    assert {j.seed for j in first} == set(range(10))
    # bo_ucb seeds 0-9 come from the capped grid, so they are not rerun
    assert {j.seed for j in jobs if j.selector == "bo_ucb"} == set(range(10, 40))
    assert len({j.key for j in jobs}) == len(jobs)
    # the default run is unchanged and has no rule
    assert all(j.rule is None for j in ep.plan_jobs(tuple(range(10, 40))))


def test_exp6_is_refused_with_the_other_experiments(tmp_path):
    with pytest.raises(ValueError, match="on its own"):
        ep.plan_jobs((10,), only=("exp1", "exp6"))
    with pytest.raises(SystemExit):
        ep.main(["run", "--only", "exp1,exp6", "--out", str(tmp_path / "x")])
    # a folder made by exp1-exp5 refuses exp6, and the other way round
    (tmp_path / "old").mkdir()
    (tmp_path / "old" / "experiment.json").write_text(json.dumps({"max_lines_per_pair": None}))
    with pytest.raises(ValueError, match="own --out"):
        ep._check_out(tmp_path / "old", capped=True)
    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "experiment.json").write_text(json.dumps({"max_lines_per_pair": 5}))
    with pytest.raises(ValueError, match="own --out"):
        ep._check_out(tmp_path / "new", capped=False)
    ep._check_out(tmp_path / "new", capped=True)


def test_standin_k12_keeps_twelve_bo_ucb_picks(synth):  # noqa: F811
    o = synth["env"].oracle_factory()(seed=0)
    from combo_agent.models.gp import GPModel
    from combo_agent.selectors import SelectionContext
    import numpy as np

    cand = o.candidate_frame()
    m = GPModel(synth["world"]["gfs"], seed=1, **GP_TINY).fit(o.history())
    ctx = SelectionContext(cand, o.history(), m, m.predict(cand), dict(o.thresholds))
    ucb = make("bo_ucb").select(ctx, 12, "syn", np.random.default_rng(3))
    k12 = make("standin_k12").select(ctx, 16, "syn", np.random.default_rng(3))
    assert k12[:12] == ucb and len(set(k12)) == 16


def _capped_reference(synth, path: Path) -> Path:  # noqa: F811
    env = synth["env"]
    for s in (0, 1):
        for sel in ("bo_ucb", "greedy"):
            rn.run_one(rn.CampaignSpec(sel, "syn", s, env.budget, env.batch, max_lines_per_pair=2), path, "full",
                       dict(GP_TINY), features=env.features, oracle_factory=env.oracle_factory(), diagnostics=False)
    return path


def test_exp6_pipeline_runs_under_the_rule_and_reports_the_standins(synth, tmp_path, monkeypatch):  # noqa: F811
    # a rule of 2 lines per pair, so that it binds in the small synthetic world
    monkeypatch.setattr(ep, "CAPPED_RULE", 2)
    ref = _capped_reference(synth, tmp_path / "ref")
    out = tmp_path / "exp6"
    code = ep.run(out, workers=1, ext_seeds=(2, 3), base_seeds=(0, 1), short_seeds=(0, 1), reference=ref,
                  draws=100, env=synth["env"], truth=em.truth_from(synth["df"]), only=("exp6",))
    assert code == 0
    st = json.loads((out / "status.json").read_text())["jobs"]
    assert len(st) == 3 * 2 + 2 * 2 + 2 * 2 and all(j["state"] == "done" for j in st.values())
    manifest = json.loads((out / "exp6_capped" / "manifest.json").read_text())
    assert manifest["grid"]["max_lines_per_pair"] == 2
    assert json.loads((out / "experiment.json").read_text())["max_lines_per_pair"] == 2
    # the rule holds in every campaign, seed set included
    for f in (out / "exp6_capped" / "runs").glob("*.reveals.parquet"):
        rv = pd.read_parquet(f)
        a, b = rv[KEY[0]].astype(str), rv[KEY[1]].astype(str)
        pair = pd.Series([tuple(sorted(x)) for x in zip(a, b)])
        assert pair.value_counts().max() <= 2, f.name
    runs = pd.read_parquet(out / "analysis" / "per_run_metrics.parquet")
    assert runs.groupby("arm").seed.nunique().to_dict() == {
        "bo_ucb": 4, "greedy": 2, "standin_k4": 4, "standin_k8": 4, "standin_k12": 4}
    report = (out / "analysis" / "report.md").read_text()
    assert "## 6. No-skill stand-ins" in report and "| standin_k12 | capped3 | 4 |" in report
    # the code snapshot includes untracked files (H16)
    with tarfile.open(out / "code.untracked.tgz") as tar:
        tar.getnames()  # readable (may be empty on a clean tree)
    # a rerun skips everything
    assert ep.run(out, workers=1, ext_seeds=(2, 3), base_seeds=(0, 1), short_seeds=(0, 1), reference=ref,
                  draws=100, env=synth["env"], truth=em.truth_from(synth["df"]), only=("exp6",)) == 0
