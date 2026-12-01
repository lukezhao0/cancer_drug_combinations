"""M6 Step 1: the skeleton agent picks exactly what bo_ucb picks, and the runner wiring around it
(settings, artifacts folder, oracle log, resume check, close hook, config files). Synthetic world,
no real data, no LLM."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from combo_agent.eval import runner as rn
from combo_agent.lab.outcomes import is_outcome_path
from combo_agent.selectors import AGENT_SELECTORS, SELECTORS, is_agent, make
from combo_agent.selectors.agent import AgentSelector, load_config_file, make_config
from combo_agent.selectors.agent.config import VARIANTS
from combo_agent.selectors.agent.selector import next_round
from test_m4 import GP_TINY, TINY, world  # noqa: F401  (world is a pytest fixture)

ROOT = Path(__file__).resolve().parents[1]


def _drop_ids(df: pd.DataFrame) -> pd.DataFrame:
    return df.drop(columns=[c for c in ("run_id", "selector") if c in df.columns]).reset_index(drop=True)


@pytest.mark.parametrize("surrogate", ["gp", "ensemble"])
@pytest.mark.parametrize("target", ["syn", "inh"])
def test_skeleton_campaign_equals_bo_ucb(world, surrogate, target):  # noqa: F811
    fs, kw = (world["gfs"], GP_TINY) if surrogate == "gp" else (world["fs"], TINY)
    out = {}
    for name in ("bo_ucb", "agent"):
        spec = rn.CampaignSpec(name, target, 1, budget=24, batch_size=8)
        out[name] = rn.run_campaign(spec, fs, kw, world["factory"], surrogate=surrogate)
    (r_ucb, v_ucb), (r_agent, v_agent) = out["bo_ucb"], out["agent"]
    pd.testing.assert_frame_equal(_drop_ids(v_agent), _drop_ids(v_ucb))
    timing = ["fit_s", "predict_s", "select_s"]
    pd.testing.assert_frame_equal(_drop_ids(r_agent).drop(columns=timing), _drop_ids(r_ucb).drop(columns=timing))


def test_run_one_writes_settings_artifacts_and_oracle_log(world, tmp_path):  # noqa: F811
    spec = rn.CampaignSpec("agent", "syn", 0, budget=24, batch_size=8)
    msg = rn.run_one(spec, tmp_path, "compact", GP_TINY, world["gfs"], world["factory"], surrogate="gp",
                     diagnostics=False, selector_kw={"min_model_slots": 3})
    assert msg.startswith("done"), msg
    runs = tmp_path / "runs"
    settings = json.loads((runs / "agent__syn__s0.settings.json").read_text())
    assert settings["agent"]["min_model_slots"] == 3 and settings["agent"]["name"] == "agent"
    assert settings["spec"]["budget"] == 24 and len(settings["digest"]) == 64
    art = runs / "agent__syn__s0.agent"
    config = json.loads((art / "config.json").read_text())
    assert config["digest"] == make_config("agent", min_model_slots=3).digest()
    picks = [json.loads(line) for line in (art / "picks.jsonl").read_text().splitlines()]
    reveals = pd.read_parquet(runs / "agent__syn__s0.reveals.parquet")
    paid = reveals[reveals["round"] > 0]
    assert [(p["drug_a"], p["drug_b"], p["cellosaurus_ac"]) for p in picks] == list(
        paid[["drug_a", "drug_b", "cellosaurus_ac"]].itertuples(index=False, name=None))
    assert [p["round"] for p in picks] == paid["round"].tolist()
    assert {p["source"] for p in picks} == {"model"}
    log = [json.loads(line) for line in (art / "oracle_log.jsonl").read_text().splitlines()]
    assert [e["round"] for e in log] == [0, 1, 2, 3] and [e["charged"] for e in log] == [False, True, True, True]
    # metrics read only the campaign files, never the artifacts folder
    assert sorted(p.name for p in runs.glob("*.parquet")) == ["agent__syn__s0.parquet", "agent__syn__s0.reveals.parquet"]


def test_resume_skips_same_settings_and_refuses_different_ones(world, tmp_path):  # noqa: F811
    spec = rn.CampaignSpec("agent", "inh", 0, budget=16, batch_size=8)
    args = (spec, tmp_path, "compact", GP_TINY, world["gfs"], world["factory"])
    assert rn.run_one(*args, surrogate="gp", diagnostics=False).startswith("done")
    assert rn.run_one(*args, surrogate="gp", diagnostics=False).startswith("skip")
    with pytest.raises(ValueError, match="different settings"):
        rn.run_one(*args, surrogate="gp", diagnostics=False, selector_kw={"min_model_slots": 2})


def test_interrupted_artifacts_are_cleared_before_a_rerun(world, tmp_path):  # noqa: F811
    stale = tmp_path / "runs" / "agent__syn__s1.agent"
    stale.mkdir(parents=True)
    (stale / "picks.jsonl").write_text('{"stale": true}\n')
    spec = rn.CampaignSpec("agent", "syn", 1, budget=8, batch_size=8)
    rn.run_one(spec, tmp_path, "compact", GP_TINY, world["gfs"], world["factory"], surrogate="gp", diagnostics=False)
    lines = (stale / "picks.jsonl").read_text().splitlines()
    assert len(lines) == 8 and "stale" not in lines[0]


def test_close_is_called_even_when_selection_fails(world, monkeypatch):  # noqa: F811
    closed = []
    monkeypatch.setattr(AgentSelector, "close", lambda self: closed.append(self.name))

    def boom(self, *a, **k):
        raise RuntimeError("selection failed")

    spec = rn.CampaignSpec("agent", "syn", 0, budget=8, batch_size=8)
    rn.run_campaign(spec, world["gfs"], GP_TINY, world["factory"], surrogate="gp")
    assert closed == ["agent"]
    monkeypatch.setattr(AgentSelector, "select", boom)
    with pytest.raises(RuntimeError):
        rn.run_campaign(spec, world["gfs"], GP_TINY, world["factory"], surrogate="gp")
    assert closed == ["agent", "agent"]


def test_baselines_ignore_agent_settings_in_a_mixed_grid(world, tmp_path):  # noqa: F811
    spec = rn.CampaignSpec("bo_ucb", "syn", 0, budget=8, batch_size=8)
    msg = rn.run_one(spec, tmp_path, "compact", GP_TINY, world["gfs"], world["factory"], surrogate="gp",
                     diagnostics=False, selector_kw={"min_model_slots": 2})
    assert msg.startswith("done")
    assert sorted(p.name for p in (tmp_path / "runs").iterdir()) == ["bo_ucb__syn__s0.parquet",
                                                                     "bo_ucb__syn__s0.reveals.parquet"]


# -- registry and config ----------------------------------------------------------------------------

def test_agent_variants_are_registered_outside_the_baseline_list():
    assert set(AGENT_SELECTORS) == set(VARIANTS)
    assert not set(SELECTORS) & set(AGENT_SELECTORS)
    for name in AGENT_SELECTORS:
        sel = make(name)
        assert is_agent(name) and sel.name == name and sel.needs_model
    assert make("agent_no_lit").config.use_literature is False
    assert make("agent_single_hyp").config.observation_space is False
    masked = make("agent_masked").config
    assert masked.mask_names and not masked.use_literature
    with pytest.raises(ValueError, match="takes no settings"):
        make("bo_ucb", min_model_slots=2)
    with pytest.raises(ValueError, match="unknown selector"):
        make("agent_typo")


def test_config_rejects_flag_overrides_unknown_keys_and_bad_caps():
    with pytest.raises(ValueError, match="set by the variant name"):
        make_config("agent", use_literature=False)
    with pytest.raises(ValueError):
        make_config("agent", min_model_slot=4)  # typo: extra keys are forbidden
    with pytest.raises(ValueError, match="names variant"):
        make_config("agent", name="agent_no_lit")
    with pytest.raises(ValueError, match="usd_round"):
        make_config("agent", caps={"usd_campaign": 1.0, "usd_round": 2.0})
    a, b = make_config("agent"), make_config("agent", min_model_slots=4)
    assert a.digest() == b.digest() and a.digest() != make_config("agent", min_model_slots=5).digest()


@pytest.mark.parametrize("name, model, cap", [("agent_dev.yaml", "gemini-3.5-flash-lite", 6.0),
                                              ("agent_report.yaml", "gemini-3.5-flash-lite", 6.0)])  # flash-lite for full runs (2026-11-30)
def test_shipped_config_files_validate_for_every_variant(name, model, cap):
    overrides = load_config_file(ROOT / "configs" / name)
    for variant in AGENT_SELECTORS:
        cfg = make_config(variant, **overrides)
        assert cfg.model == model and cfg.caps.usd_campaign == cap and cfg.temperature == 0.0


def test_cli_passes_and_copies_the_agent_config(tmp_path, monkeypatch):
    called = {}
    monkeypatch.setattr(rn, "run_grid", lambda *a, **kw: called.update(kw, selectors=a[1], seeds=a[3]))
    # the pilot grid runs the LLM round (run_grid is replaced, so nothing is called)
    rn.main(["--grid", "agent_pilot", "--out", str(tmp_path / "out"),
             "--agent-config", str(ROOT / "configs" / "agent_pilot.yaml")])
    assert called["selector_kw"]["model"] == "gemini-3.5-flash-lite" and called["selector_kw"]["mode"] == "llm"
    assert called["selectors"] == ("agent",) and called["seeds"] == (0, 1, 2)
    assert (tmp_path / "out" / "agent_config.yaml").read_text() == (ROOT / "configs" / "agent_pilot.yaml").read_text()
    # the skeleton gate: its own grid, the dev config in mode: ucb
    rn.main(["--grid", "agent_gate", "--out", str(tmp_path / "gate"),
             "--agent-config", str(ROOT / "configs" / "agent_dev.yaml")])
    assert called["selector_kw"]["mode"] == "ucb" and called["seeds"] == (0,)


def test_agent_artifacts_are_guarded_during_selection(tmp_path):
    assert is_outcome_path(tmp_path / "runs" / "agent__syn__s0.agent" / "oracle_log.jsonl")
    assert is_outcome_path("runs/x/agent_masked__inh__s3.agent/state_r02.json")
    assert not is_outcome_path(tmp_path / "runs" / "agent__syn__s0.settings.json")
    assert not is_outcome_path("configs/agent_dev.yaml")


def test_next_round_counts_from_the_seed_set():
    assert next_round([]) == 1
