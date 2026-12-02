"""The k0-hydrogen experiment (2026-12-01): the LLM chooses all slots of every batch
(`min_model_slots: 0`), with the fixes behind `AgentConfig.fill_slots` that let it fill them. No data,
no key.

- scope IDs: up to 5 lines per pair and 6 pairs per hypothesis, also for pairs that already hold an ID,
  never past a pair's lines left;
- explore is told the round's need, and one `explore_retry` call is made when the live set can supply
  fewer picks than there are slots;
- the assemble repair call also fills free slots when nothing was refused;
- the system prompt says the LLM chooses the whole batch when `model_slots` is 0;
- with the flag off, none of this happens (v3 renders exactly as before);
- the runner's `--seed-file` (seeds 10-19) and the `standin_k0` no-skill reference.
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from sheldon.core.llm import FakeLLM

from combo_agent.eval import runner as rn
from combo_agent.selectors import make
from combo_agent.selectors.agent import schemas as S
from combo_agent.selectors.agent.config import make_config
from test_agent_plumbing_fixes import scope_index
from test_agent_round import HYPS, _campaign, _jsonl, llm_world, responder, tool_responder, toy_store  # noqa: F401
from test_m4 import world  # noqa: F401

FLAGS = dict(plumbing_fixes=True, capacity_fixes=True)
THIN = "## Not enough live hypotheses to fill this round's picks"
#: explore proposes only the 2-pair hypothesis: at most 6 picks a round, fewer than 8 slots
NARROW = [HYPS[1]]
#: a one-row shortlist: the pairs get IDs only from resolve or the scope IDs
TINY = dict(shortlist_ucb=1, shortlist_std=0, shortlist_wild=0)
NEED = "keep at least"


class Recorder:
    """Records the prompts; assemble picks `n_first` IDs from the scope index on its first call of a
    round and every listed ID on the repair call."""

    def __init__(self, n_first: int | None = None, hyps: list[dict] | None = None) -> None:
        self.prompts: dict[str, list[str]] = {}
        self.n_first = n_first
        self.hyps = hyps

    def __call__(self, prompt, schema):
        self.prompts.setdefault(schema.__name__, []).append(prompt)
        if schema is S.AssembleOutV1:
            picks = [{"candidate_id": c, "hypothesis_id": h, "expected": "hit"}
                     for h, cids in scope_index(prompt).items() for c in cids]
            if "## Your picks so far" not in prompt and self.n_first is not None:
                picks = picks[:self.n_first]
            return {"picks": picks}
        if schema is S.ExploreOutV1 and self.hyps is not None:
            return {"hypotheses": self.hyps, "revive": []}
        return responder(prompt, schema)


def _run(llm_world, tmp_path, on: bool, rec: Recorder | None = None, **kw):  # noqa: F811
    rec = rec or Recorder()
    llm_world["holder"]["make"] = lambda: FakeLLM(responder=rec, tool_responder=tool_responder,
                                                  model="gemini-3.5-flash-lite")
    kw = {"rule": 5, "min_model_slots": 0, **FLAGS, **kw}
    _campaign(llm_world, tmp_path, fill_slots=on, **kw)
    rounds = [r for r in _jsonl(tmp_path / "rounds.jsonl") if "events" in r]
    return rec, rounds


def _ops(rounds):
    return [e for r in rounds for e in r["events"]]


def test_the_flag_needs_capacity_fixes():
    with pytest.raises(ValueError, match="capacity_fixes"):
        make_config("agent", mode="llm", plumbing_fixes=True, fill_slots=True)
    assert make_config("agent", mode="llm", fill_slots=True, **FLAGS).fill_slots


def test_flag_off_renders_nothing_new(llm_world, tmp_path):  # noqa: F811
    rec, rounds = _run(llm_world, tmp_path, on=False, min_model_slots=2)
    text = "\n".join(p for ps in rec.prompts.values() for p in ps)
    text += "\n".join(p["system"] for p in _jsonl(tmp_path / "prompts.jsonl"))
    assert THIN not in text and NEED not in text and "You choose all" not in text
    assert not any(e["op"] == "explore_retry" for e in _ops(rounds))


def test_the_system_prompt_says_the_llm_chooses_the_whole_batch_at_zero(llm_world, tmp_path):  # noqa: F811
    _run(llm_world, tmp_path, on=True)
    systems = [p["system"] for p in _jsonl(tmp_path / "prompts.jsonl")]
    assert systems and all("You choose all 8 experiments of every batch" in s for s in systems)
    assert not any("0 slots of every batch" in s for s in systems)


def test_the_system_prompt_is_unchanged_with_model_slots(llm_world, tmp_path):  # noqa: F811
    _run(llm_world, tmp_path, on=False, min_model_slots=2)
    systems = [p["system"] for p in _jsonl(tmp_path / "prompts.jsonl")]
    assert systems and all("2 slots of every batch are the model's own top picks. You fill up to 6 more; "
                           "the model fills any slot you leave." in s for s in systems)


def test_explore_is_told_the_rounds_need(llm_world, tmp_path):  # noqa: F811
    rec, _ = _run(llm_world, tmp_path, on=True)
    first = [p for p in rec.prompts["ExploreOutV1"] if THIN not in p]
    assert first and all(NEED in p and "can supply about" in p for p in first)


def test_a_thin_pool_gets_one_explore_retry(llm_world, tmp_path):  # noqa: F811
    rec, rounds = _run(llm_world, tmp_path, on=True, rec=Recorder(hyps=NARROW))
    retries = [e for e in _ops(rounds) if e["op"] == "explore_retry"]
    assert retries
    for e in retries:
        assert e["capacity_before"] < e["slots"]
    # at most one retry per round, and each retry prompt lists open pairs no live hypothesis covers
    assert len({e["round"] for e in retries}) == len(retries)
    thin = [p for p in rec.prompts["ExploreOutV1"] if THIN in p]
    assert len(thin) == len(retries)
    assert all("Open drug pairs no live hypothesis covers" in p for p in thin)


def test_no_retry_when_the_pool_can_fill_the_slots(llm_world, tmp_path):  # noqa: F811
    # one LLM slot: any live hypothesis with an open pair fills it
    _, rounds = _run(llm_world, tmp_path, on=True, min_model_slots=7)
    for e in _ops(rounds):
        if e["op"] == "explore_retry":
            assert e["capacity_before"] < e["slots"]
    live_rounds = [r for r in rounds if r["llm_capacity"] >= 1]
    assert live_rounds


def test_repair_fills_free_slots_without_refusals(llm_world, tmp_path):  # noqa: F811
    rec, rounds = _run(llm_world, tmp_path, on=True, rec=Recorder(n_first=1))
    repairs = [p for p in rec.prompts["AssembleOutV1"] if "## Your picks so far" in p]
    assert repairs
    assert any("(none: every pick was accepted" in p for p in repairs)
    assert any(e["op"] == "repair" and e["n_refused_first"] == 0 for e in _ops(rounds))


def test_no_repair_without_refusals_when_the_flag_is_off(llm_world, tmp_path):  # noqa: F811
    rec, _ = _run(llm_world, tmp_path, on=False, rec=Recorder(n_first=1), min_model_slots=2)
    assert not any("(none: every pick was accepted" in p for p in rec.prompts["AssembleOutV1"])


def test_scope_ids_supply_more_picks_with_the_flag(llm_world, tmp_path):  # noqa: F811
    # 2 pairs, at most 10 picks per hypothesis: 3 IDs per pair without the flag, up to 5 with it
    kw = dict(max_picks_per_hypothesis=10, batch=16, budget=32, **TINY)
    _, on = _run(llm_world, tmp_path / "on", on=True, rec=Recorder(hyps=NARROW), **kw)
    _, off = _run(llm_world, tmp_path / "off", on=False, rec=Recorder(hyps=NARROW), **kw)
    # round 1: 5 lines of each pair with the flag (10), 3 without (6); the pairs' 10 lines are then
    # used up in round 1 with the flag and spread over two rounds without, so the totals tie
    assert on[0]["llm_capacity"] == on[0]["n_llm"] == 10
    assert off[0]["llm_capacity"] == 6


def test_scope_ids_never_exceed_a_pairs_lines_left(llm_world, tmp_path):  # noqa: F811
    _, rounds = _run(llm_world, tmp_path, on=True, rule=2, budget=32)
    picks = [json.loads(x) for x in (tmp_path / "picks.jsonl").read_text().splitlines()]
    assert picks
    # the oracle refuses a batch past the rule, so a finished campaign with LLM picks is the check
    assert sum(r["n_llm"] for r in rounds) > 0


# -- the runner's seed file ------------------------------------------------------------------------

def _seed_body(sets: dict) -> dict:
    return {"size": 2, "seeds": sorted(int(s) for s in sets), "seed_sets": sets}


def test_a_seed_file_must_keep_the_published_seeds(tmp_path):
    published = {"0": [["A", "B", "L1"]], "1": [["A", "C", "L2"]]}
    good = tmp_path / "good.json"
    good.write_text(json.dumps(_seed_body({**published, "10": [["B", "C", "L3"]]})))
    assert set(rn.load_seed_file(good, published)) == {"0", "1", "10"}
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(_seed_body({**published, "0": [["X", "Y", "L9"]]})))
    with pytest.raises(ValueError, match="seed 0"):
        rn.load_seed_file(bad, published)


def test_a_grid_folder_cannot_mix_seed_files(tmp_path):
    out = tmp_path / "grid"
    out.mkdir()
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps(_seed_body({"0": [["A", "B", "L1"]]})))
    b.write_text(json.dumps(_seed_body({"0": [["A", "B", "L1"]], "10": [["B", "C", "L3"]]})))
    rn.check_seed_file(out, a)  # no manifest yet
    (out / "manifest.json").write_text(json.dumps({"grid": {}, "seed_file": rn.seed_file_record(a)}))
    rn.check_seed_file(out, a)
    with pytest.raises(ValueError, match="seed file"):
        rn.check_seed_file(out, b)
    with pytest.raises(ValueError, match="seed file"):
        rn.check_seed_file(out, None)
    (out / "manifest.json").write_text(json.dumps({"grid": {}}))  # made without a seed file
    rn.check_seed_file(out, None)
    with pytest.raises(ValueError, match="seed file"):
        rn.check_seed_file(out, a)


def test_cli_passes_the_seed_file_and_the_k0_grid(monkeypatch, tmp_path):
    called = {}
    monkeypatch.setattr(rn, "run_grid", lambda *a, **kw: called.update(kw, args=a))
    f = tmp_path / "s.json"
    f.write_text(json.dumps(_seed_body({"0": [["A", "B", "L1"]]})))
    rn.main(["--grid", "pilot", "--out", str(tmp_path / "a"), "--seed-file", str(f)])
    assert called["seed_file"] == f
    rn.main(["--grid", "pilot", "--out", str(tmp_path / "b")])
    assert called["seed_file"] is None
    g = rn.GRIDS["agent_k0"]
    assert g["selectors"] == ("agent",) and g["targets"] == ("syn",) and g["seeds"] == tuple(range(20))
    assert "agent_k0" in rn.LLM_GRIDS


# -- the no-skill reference ------------------------------------------------------------------------

def test_standin_k0_picks_the_whole_batch_from_the_shortlist(world):  # noqa: F811
    from combo_agent.models.gp import GPModel
    from combo_agent.selectors import SelectionContext
    from test_m4 import GP_TINY

    o = world["factory"](seed=0, max_lines_per_pair=3)
    cand = o.candidate_frame()
    m = GPModel(world["gfs"], seed=1, **GP_TINY).fit(o.history())
    ctx = SelectionContext(cand, o.history(), m, m.predict(cand), dict(o.thresholds), max_lines_per_pair=3)
    sel = make("standin_k0")
    assert sel.k_model == 0
    picks = sel.select(ctx, 12, "syn", np.random.default_rng(0))
    assert len(set(picks)) == 12
    pairs = {}
    for t in picks:
        pairs[(t.drug_a, t.drug_b)] = pairs.get((t.drug_a, t.drug_b), 0) + 1
    assert max(pairs.values()) <= 3
