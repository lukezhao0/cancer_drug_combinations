"""Runner and base changes made after the capped baseline grid (H14, H26, H36). Synthetic world.

- every selector is told the paid experiments left before its batch (`SelectionContext.budget_left`,
  H26), and baselines ignore it, so their campaigns are unchanged;
- the pilot grid refuses an agent config that isn't `mode: llm` (H14); the skeleton gate has its own
  grid (`agent_gate`);
- `LeakScanner.add_terms` (H36) gives a copy that also recognises extra drug terms.
"""

from __future__ import annotations

import pandas as pd
import pytest

from combo_agent.eval import runner as rn
from combo_agent.eval.leak_scan import LeakScanner
from combo_agent.selectors import make as make_selector
from test_m4 import GP_TINY, world  # noqa: F401  (world is a pytest fixture)


def test_selectors_are_told_the_budget_left_and_baselines_ignore_it(world, monkeypatch):  # noqa: F811
    seen: list[tuple[int | None, int]] = []

    def recording(name, **kw):
        sel = make_selector(name, **kw)
        inner = sel.select

        def select(ctx, batch_size, target, rng):
            seen.append((ctx.budget_left, batch_size))
            return inner(ctx, batch_size, target, rng)

        sel.select = select
        return sel

    spec = rn.CampaignSpec("bo_ucb", "syn", 0, budget=40, batch_size=16)
    ref_rounds, ref = rn.run_campaign(spec, world["gfs"], GP_TINY, world["factory"], surrogate="gp")
    monkeypatch.setattr(rn, "make", recording)
    rounds, rev = rn.run_campaign(spec, world["gfs"], GP_TINY, world["factory"], surrogate="gp")
    assert seen == [(40, 16), (24, 16), (8, 8)]  # the last batch is the remainder
    pd.testing.assert_frame_equal(rev, ref)


@pytest.mark.parametrize("grid", ["agent_pilot", "agent_main"])
@pytest.mark.parametrize("config", [None, "mode: ucb\n", "min_model_slots: 4\n"])
def test_the_pilot_grid_refuses_the_skeleton(tmp_path, config, grid):
    argv = ["--grid", grid, "--out", str(tmp_path / "out")]
    if config is not None:
        (tmp_path / "agent.yaml").write_text(config)
        argv += ["--agent-config", str(tmp_path / "agent.yaml")]
    with pytest.raises(SystemExit) as e:
        rn.main(argv)
    assert e.value.code == 2
    assert not (tmp_path / "out").exists()  # refused before anything is written


def test_the_skeleton_gate_has_its_own_grid():
    assert rn.GRIDS["agent_gate"]["selectors"] == ("agent",)
    assert rn.GRIDS["agent_gate"]["targets"] == ("syn",) and rn.GRIDS["agent_gate"]["seeds"] == (0,)
    assert "agent_gate" not in rn.LLM_GRIDS and "agent_pilot" in rn.LLM_GRIDS


def test_add_terms_recognises_extra_drug_terms_in_a_copy():
    labels = pd.DataFrame({"drug_a": ["CHEMBL01"], "drug_b": ["CHEMBL02"], "cellosaurus_ac": ["CVCL_0031"],
                           "y_syn": [12.345], "y_inh": [55.5]})
    base = LeakScanner({"CHEMBL01": ["alpha-drug"], "CHEMBL02": ["beta-drug"]}, {"CVCL_0031": "MCF-7"}, labels)
    text = "D001 + D002 in MCF-7: 12.345"
    assert base.scan_window(text) == []  # codes aren't drug names to the plain scanner
    coded = base.add_terms({"CHEMBL01": ["D001"], "CHEMBL02": "D002", "CHEMBL99": ["D099"]})
    found = coded.scan_window(text)
    assert [(k, o) for k, o, *_ in found] == [(("CHEMBL01", "CHEMBL02", "CVCL_0031"), "y_syn")]
    assert base.scan_window(text) == []  # the original scanner is unchanged
    assert coded.scan_window("alpha-drug + beta-drug in MCF-7: 12.345")  # real names still work
    assert coded.scan_window("D0011 + D002 in MCF-7: 12.345") == []  # a code is matched whole


def test_the_full_agent_grid_runs_every_variant():
    from combo_agent.selectors.agent.config import VARIANTS

    g = rn.GRIDS["agent_main"]
    assert set(g["selectors"]) == set(VARIANTS) and g["seeds"] == tuple(range(10)) and "agent_main" in rn.LLM_GRIDS


def _fake_grid(root, run_ids, cap):
    import json

    (root / "runs").mkdir(parents=True)
    (root / "manifest.json").write_text(json.dumps({"grid": {"max_lines_per_pair": cap}}))
    for rid in run_ids:
        pd.DataFrame({"run_id": [rid], "where": [root.name]}).to_parquet(root / "runs" / f"{rid}.parquet")
        pd.DataFrame({"run_id": [rid]}).to_parquet(root / "runs" / f"{rid}.reveals.parquet")


def test_metrics_pools_a_reference_grid_under_the_same_rule(tmp_path):
    from combo_agent.eval import metrics

    _fake_grid(tmp_path / "agent", ["agent__syn__s0", "bo_ucb__syn__s0"], 5)
    _fake_grid(tmp_path / "ref", ["bo_ucb__syn__s0", "bo_ucb__syn__s1"], 5)
    rounds, reveals = metrics.load_with(tmp_path / "agent", [tmp_path / "ref"])
    assert sorted(rounds.run_id) == ["agent__syn__s0", "bo_ucb__syn__s0", "bo_ucb__syn__s1"]
    assert rounds.set_index("run_id").loc["bo_ucb__syn__s0", "where"] == "agent"  # the grid's own copy wins
    assert sorted(reveals.run_id) == sorted(rounds.run_id)
    _fake_grid(tmp_path / "plain", ["bo_ucb__syn__s2"], None)
    with pytest.raises(ValueError, match="run under"):
        metrics.load_with(tmp_path / "agent", [tmp_path / "plain"])
