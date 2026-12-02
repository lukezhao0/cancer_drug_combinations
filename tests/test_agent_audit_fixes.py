"""Fixes from the M6 audit of 2026-12-01 (known issues H39-H43; O-6, O-10, H26, H38). No data, no key.

- per-expectation verdict basis (O-6, H24) and per-expectation chance rates (H30);
- tallies keep code verdicts on results apart from the LLM's own evidence (H39);
- an LLM observation can't fold into a code-filed result and overwrite its verdict (H40);
- a schema retry is a different request, so the cache can't replay the failure (H41);
- the memory snapshot is a deep copy, so a fallback round's events don't survive the restore (H42);
- empty stage answers are counted (H38); "round r of R" (H26); literature needs a retrieved PMID (O-10);
- a critic revision with no valid pick is rejected; pick refusals are shown next round (H43).
"""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest
from sheldon.core.llm import FakeLLM, LLMResult
from sheldon.core.types import Usage

from combo_agent.lab.oracle import Result, Triplet
from combo_agent.selectors.agent import schemas as S
from combo_agent.selectors.agent.config import make_config
from combo_agent.selectors.agent.records import SavedPrediction
from combo_agent.selectors.agent.round import RETRY_NOTE, LLMRound, pmids_in
from combo_agent.selectors.agent.verdicts import file_relation, verdict
from test_agent_memory import POOL, THR, _draft, _memory
from test_agent_round import (FakeLiterature, _campaign, _jsonl, llm_world, responder,  # noqa: F401
                              tool_responder, toy_store)
from test_m4 import GP_TINY, world  # noqa: F401


# -- O-6: the per-expectation basis --------------------------------------------------------------------

def test_per_expectation_is_agree_for_hit_and_residual_for_the_medians():
    for ab in ("supports", "refutes", "neutral"):
        for rs in ("supports", "refutes", "neutral"):
            assert file_relation(ab, rs, "per_expectation", "hit") == file_relation(ab, rs, "agree")
            for e in ("above_median", "below_median"):
                assert file_relation(ab, rs, "per_expectation", e) == rs
    with pytest.raises(ValueError):
        file_relation("supports", "supports", "per_expectation")


def test_per_expectation_no_longer_refutes_a_real_hit_the_model_rated_higher():
    saved = SavedPrediction(mean=20.0, std=6.0, noise_std=5.0)  # predicted 20 +/- 6, measured 12: a hit
    assert verdict("h", "hit", 12.0, saved, 9.3, 0.0, 1.0, "residual").filed == "refutes"  # H24
    assert verdict("h", "hit", 12.0, saved, 9.3, 0.0, 1.0, "per_expectation").filed == "neutral"
    low = SavedPrediction(mean=-5.0, std=6.0, noise_std=5.0)  # predicted -5, measured 2: not a hit
    assert verdict("h", "hit", 2.0, low, 9.3, 0.0, 1.0, "per_expectation").filed == "neutral"
    assert verdict("h", "above_median", 2.0, low, 9.3, 0.0, 1.0, "per_expectation").filed == "supports"


def test_chance_rates_per_expectation_with_a_single_rate_fallback():
    cfg = make_config("agent")
    assert cfg.chance("hit") == (0.17, 0.17)
    at = {"no_skill_basis": "per_expectation", "no_skill_z": 1.0}
    cfg = make_config("agent", verdict_basis="per_expectation", **at,
                      no_skill_rates={"hit": {"supports": 0.169, "refutes": 0.156},
                                      "above_median": {"supports": 0.182, "refutes": 0.171}})
    assert cfg.chance("hit") == (0.169, 0.156) and cfg.chance("above_median") == (0.182, 0.171)
    assert cfg.chance("below_median") == (0.17, 0.17)  # not given: the single rate
    with pytest.raises(ValueError):
        make_config("agent", verdict_basis="per_expectation", **at,
                    no_skill_rates={"hit": {"supports": 1.5, "refutes": 0.1}})
    with pytest.raises(ValueError):
        make_config("agent", verdict_basis="per_expectation", **at,
                    no_skill_rates={"best": {"supports": 0.1, "refutes": 0.1}})


def test_no_skill_rates_are_tied_to_their_basis_and_margin():
    """H52: rates measured at one basis and z0 are refused under another, and need their record."""
    rates = {"hit": {"supports": 0.176, "refutes": 0.148}}
    with pytest.raises(ValueError, match="no_skill_basis"):
        make_config("agent", verdict_basis="per_expectation", no_skill_rates=rates)
    with pytest.raises(ValueError, match="measured at"):
        make_config("agent", verdict_basis="per_expectation", verdict_z=2.0, no_skill_rates=rates,
                    no_skill_basis="per_expectation", no_skill_z=1.0)
    with pytest.raises(ValueError, match="measured at"):
        make_config("agent", verdict_basis="residual", no_skill_rates=rates,
                    no_skill_basis="per_expectation", no_skill_z=1.0)
    cfg = make_config("agent", verdict_basis="per_expectation", no_skill_rates=rates,
                      no_skill_basis="per_expectation", no_skill_z=1.0)
    assert cfg.chance("hit") == (0.176, 0.148)


# -- H39 / H40: results apart from the LLM's evidence; no overwrite of a code verdict -------------------

def _with_result(**kw):
    m = _memory(**kw)
    m.register(_draft(), 1, POOL)
    r = Result(Triplet("CHEMBL2", "CHEMBL1", "CVCL_9"), 22.0, 70.0, math.nan, math.nan, 1, 1)
    oid, v = m.record_result(r, "h1", "above_median", SavedPrediction(mean=6.0, std=5.0, noise_std=4.0))
    return m, oid, v


def test_tally_split_keeps_results_apart_from_the_llms_evidence():
    m, oid, v = _with_result()
    m.add_observation("CHEMBL1 targets MAP2K1", "database", 1,
                      verdicts=[{"hypothesis": "h1", "relation": "supports"}])
    m.add_observation("a review reports MEK/PI3K synergy", "literature", 1,
                      verdicts=[{"hypothesis": "h1", "relation": "supports"}])
    t = m.tally_split("h1")
    assert t["results"] == {"supports": 1, "refutes": 0, "neutral": 0}
    assert t["evidence"] == {"supports": 2, "refutes": 0, "neutral": 0}
    assert m.result_verdicts("h1") == [("above_median", "supports")]
    assert m.tally("h1")["supports"] == 3  # the old mixed count, kept for compatibility


def test_single_hyp_result_verdicts_carry_the_expectation_from_the_notes():
    m, oid, v = _with_result(observation_space=False)
    assert oid == "" and m.result_verdicts("h1") == [("above_median", "supports")]
    assert m.tally_split("h1")["results"]["supports"] == 1 and not any(m.tally_split("h1")["evidence"].values())


def test_an_llm_observation_cannot_fold_into_a_result_and_overwrite_its_verdict():
    m, oid, v = _with_result()
    content = m.state.observations[oid].content  # "round 1: CHEMBL1 + CHEMBL2 in CVCL_9: syn 22.0"
    for text in (content, content.upper() + "!"):  # SHELDON folds on normalised text
        filed = m.add_observation(text, "database", 2, verdicts=[{"hypothesis": "h1", "relation": "refutes"}])
        assert filed.oid == "" and "revealed result" in filed.notes[0]
    assert m.state.observations[oid].verdicts["h1"]["relation"] == "supports"
    assert m.obs_meta[oid].kind == "result" and len(m.state.observations) == 1


# -- H42: the snapshot is a deep copy -------------------------------------------------------------------

def test_restore_drops_events_made_after_the_snapshot():
    m = _memory()
    m.register(_draft(), 1, POOL)
    snap = m.snapshot()
    m.revive("h9", 2)  # refused: an event
    m.add_observation("", "database", 2)  # refused: an event
    assert len(m.events) > len(snap["events"])
    back = type(m).restore(snap, resolver=m.resolver)
    assert back.events == snap["events"] and back.snapshot() == snap


# -- H26 and the literature PMID check: small helpers ----------------------------------------------------

@pytest.mark.parametrize("r, left, batch, text", [
    (1, 320, 16, "Round 1 of 20 (304 paid experiments left after this batch)"),
    (18, 48, 16, "Round 18 of 20 (32 paid experiments left after this batch)"),
    (20, 16, 16, "Round 20 of 20 (the last round)"),
    (3, None, 16, "Round 3"),
])
def test_rounds_text(r, left, batch, text):
    stub = SimpleNamespace(r=r, ctx=SimpleNamespace(budget_left=left), inp=SimpleNamespace(batch_size=batch))
    assert LLMRound.rounds_text(stub) == text


def test_pmids_in_sources():
    assert pmids_in(["PMID 123", "pmid:456", "789", "get_drug"]) == {"123", "456", "789"}


# -- campaigns on FakeLLM ---------------------------------------------------------------------------------

class FailsOnce(FakeLLM):
    """Explore's first answer in every round can't be parsed; the retry (a different request) can."""

    def __init__(self, **kw):
        super().__init__(responder=responder, tool_responder=tool_responder, model="gemini-3.5-flash-lite", **kw)
        self.explore_prompts: list[str] = []

    async def _api_call(self, req, schema):
        text = str(req["messages"][-1]["content"])
        if schema is S.ExploreOutV1:
            self.explore_prompts.append(text)
            if RETRY_NOTE.strip() not in text:
                return LLMResult(text="not json", usage=Usage(calls=1, input_tokens=10, output_tokens=2),
                                 model=self.model, parsed=None, stop_reason="end_turn",
                                 content=[{"type": "text", "text": "not json"}])
        return await super()._api_call(req, schema)


def test_a_schema_retry_is_a_different_request_and_recovers_the_round(llm_world, tmp_path):
    fake = FailsOnce()
    llm_world["holder"]["make"] = lambda: fake
    _campaign(llm_world, tmp_path)
    assert not _jsonl(tmp_path / "fallbacks.jsonl")  # the retry recovered every round
    calls = [c for c in _jsonl(tmp_path / "llm_calls.jsonl") if c["stage"] == "explore"]
    first, second = [c for c in calls if c["attempt"] == 1], [c for c in calls if c["attempt"] == 2]
    assert first and len(first) == len(second) and not any(c["ok"] for c in first) and all(c["ok"] for c in second)
    assert all(a["user_sha"] != b["user_sha"] for a, b in zip(first, second))  # a new cache key


def test_rounds_log_empty_answers(llm_world, tmp_path):
    def quiet(prompt, schema):
        return {} if schema is S.SelectOutV1 else responder(prompt, schema)

    llm_world["holder"]["make"] = lambda: FakeLLM(responder=quiet, tool_responder=tool_responder,
                                                  model="gemini-3.5-flash-lite")
    _campaign(llm_world, tmp_path)
    rounds = [r for r in _jsonl(tmp_path / "rounds.jsonl") if "empty_answers" in r]
    assert rounds and all("select" in r["empty_answers"] for r in rounds)


def _literature_submit(sources):
    def tools(prompt, defs):
        if "candidate analysis of" in prompt and "tool calls used" not in prompt:
            return {"name": "search_literature", "input": {"query": "MEK PI3K"}}
        if "tool calls used" in prompt:
            return {"name": "submit_analysis", "input": {
                "observations": [{"content": f"paper says MEK+PI3K works ({sources})", "kind": "literature",
                                  "sources": sources, "verdicts": [{"hypothesis": "h1", "relation": "supports"}]}],
                "candidates": [], "summary": "lit"}}
        return None
    return tools


@pytest.mark.parametrize("sources, needs, filed", [
    (["PMID 1"], True, True),     # FakeLiterature returns PMID 1
    (["PMID 999"], True, False),  # not retrieved in this analysis
    ([], True, False),
    (["PMID 999"], False, True),  # the check off: as built in Step 5
])
def test_literature_observations_need_a_retrieved_pmid(llm_world, tmp_path, sources, needs, filed):
    llm_world["holder"]["make"] = lambda: FakeLLM(responder=responder, tool_responder=_literature_submit(sources),
                                                  model="gemini-3.5-flash-lite")
    _campaign(llm_world, tmp_path, literature_needs_pmid=needs)
    rounds = _jsonl(tmp_path / "rounds.jsonl")
    events = [e for r in rounds for e in r.get("events", [])]
    refused = [e for e in events if e.get("op") == "observation_refused"
               and any("PMID" in n for n in e.get("notes", []))]
    assert bool(refused) is (not filed)
