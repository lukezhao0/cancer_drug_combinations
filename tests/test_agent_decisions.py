"""Pre-pilot decisions of 2026-12-01 that needed code (m6-decisions.md O-13). No data, no key.

O-13 (H44): an observation's evidence label must match a tool its analysis called without error:
`literature` only after search_literature, `database` only after a drug or cell-line tool. The
campaign tools (query_model, resolve, get_history) are not evidence.
"""

from __future__ import annotations

import pytest
from sheldon.core.llm import FakeLLM

from combo_agent.selectors.agent.config import make_config
from combo_agent.selectors.agent.round import EVIDENCE_TOOLS, kind_refusal
from test_agent_round import (FakeLiterature, _campaign, _jsonl, llm_world, responder,  # noqa: F401
                              toy_store)
from test_m4 import GP_TINY, world  # noqa: F401

KIND_NOTE = "needs a successful call"


def test_evidence_tools_by_kind():
    assert EVIDENCE_TOOLS["literature"] == {"search_literature"}
    assert {"get_drug", "get_cell", "find_lines", "gene_expression", "drug_targets_in_line",
            "shared_targets"} == EVIDENCE_TOOLS["database"]
    for campaign_tool in ("query_model", "resolve", "get_history"):
        assert all(campaign_tool not in v for v in EVIDENCE_TOOLS.values())


@pytest.mark.parametrize("kind, called, ok", [
    ("database", {"get_drug"}, True),
    ("database", {"resolve", "query_model", "get_history"}, False),
    ("database", {"search_literature"}, False),
    ("database", set(), False),
    ("literature", {"search_literature"}, True),
    ("literature", {"get_drug", "shared_targets"}, False),
])
def test_kind_refusal(kind, called, ok):
    why = kind_refusal(kind, called)
    assert (why is None) is ok
    if not ok:
        assert KIND_NOTE in why and kind in why


def test_off_by_default_and_on_in_the_pilot_config():
    assert make_config("agent").kind_matches_tools is False
    import yaml
    from pathlib import Path

    pilot = yaml.safe_load((Path(__file__).parents[1] / "configs" / "agent_pilot.yaml").read_text())
    assert pilot["kind_matches_tools"] is True and pilot["literature_needs_pmid"] is True


def _submit_after(first_tool: str, first_input: dict):
    """An analysis that calls `first_tool` once, then files one database and one literature observation."""
    def tools(prompt, defs):
        if "candidate analysis of" in prompt and "tool calls used" not in prompt:
            return {"name": first_tool, "input": first_input}
        if "tool calls used" in prompt:
            return {"name": "submit_analysis", "input": {
                "observations": [
                    {"content": "DRUG00 targets MAP2K1", "kind": "database", "sources": [first_tool],
                     "verdicts": [{"hypothesis": "h1", "relation": "supports"}]},
                    {"content": "a paper reports MEK + PI3K feedback", "kind": "literature", "sources": ["PMID 1"],
                     "verdicts": [{"hypothesis": "h1", "relation": "supports"}]}],
                "candidates": [], "summary": "two observations"}}
        return None
    return tools


@pytest.mark.parametrize("first_tool, first_input, on, refused_kinds", [
    ("resolve", {"drug_a": "DRUG00", "drug_b": "DRUG03"}, True, {"database", "literature"}),
    ("get_drug", {"drug": "DRUG00"}, True, {"literature"}),
    ("search_literature", {"query": "MEK PI3K"}, True, {"database"}),
    ("resolve", {"drug_a": "DRUG00", "drug_b": "DRUG03"}, False, set()),  # off: as built in Step 5
])
def test_observation_kind_must_match_a_tool_the_analysis_called(llm_world, tmp_path, first_tool, first_input,  # noqa: F811
                                                                on, refused_kinds):
    llm_world["holder"]["make"] = lambda: FakeLLM(responder=responder, tool_responder=_submit_after(first_tool, first_input),
                                                  model="gemini-3.5-flash-lite")
    _campaign(llm_world, tmp_path, kind_matches_tools=on)
    events = [e for r in _jsonl(tmp_path / "rounds.jsonl") for e in r.get("events", [])]
    notes = [n for e in events if e.get("op") == "observation_refused" for n in e.get("notes", []) if KIND_NOTE in n]
    seen = {k for k in ("database", "literature") if any(n.startswith(f"a {k} observation") for n in notes)}
    assert seen == refused_kinds
    assert not _jsonl(tmp_path / "fallbacks.jsonl")


# -- H45: a tool error other than ToolError is logged (the scan must see what the model sees) ------------

def test_unexpected_tool_errors_are_logged(tmp_path):
    import asyncio
    import json
    from dataclasses import replace

    from combo_agent.lab.outcomes import OutcomeAccessError
    from combo_agent.selectors.agent import masking
    from combo_agent.tools import probes, registry
    from combo_agent.tools.probes import ToolCallLog

    def boom(backend, **kw):
        raise KeyError("CVCL_XXXX")

    def guarded(backend, **kw):
        raise OutcomeAccessError("labels")

    spec = registry.TOOLS[0]
    for wrap in (probes._probe, masking._probe):
        log_path = tmp_path / f"{wrap.__module__}.jsonl"
        log = ToolCallLog(log_path)
        with pytest.raises(KeyError):
            asyncio.run(wrap(replace(spec, fn=boom), None, log).run(drug="x"))
        rows = [json.loads(x) for x in log_path.read_text().splitlines()]
        assert len(rows) == 1 and "KeyError" in json.dumps(rows[0]) and "CVCL_XXXX" in json.dumps(rows[0])
        with pytest.raises(OutcomeAccessError):
            asyncio.run(wrap(replace(spec, fn=guarded), None, log).run(drug="x"))
        assert len(log_path.read_text().splitlines()) == 1  # an outcome-access error is not logged as tool text


def test_analysis_prompt_offers_literature_only_with_a_search():
    from combo_agent.selectors.agent.round import render

    common = dict(batch_size=16, target_label="synergy", threshold="9.30", rule=5, model_slots=4, llm_slots=12,
                  median="0.4", basis="residual", z="1", no_skill_pct=17, round=3, masked=False, chance="c",
                  needs_pmid=True, kind_matches_tools=True, observation_space=True)
    ctx = dict(hid="h1", hypothesis="- [h1] x", rows="(none)", calls=3, live_ids="h1")
    with_lit = render("analysis_v1", **common, literature=True, **ctx).user
    no_lit = render("analysis_v1", **common, literature=False, **ctx).user
    assert "`literature` from search_literature" in with_lit and "PMID" in with_lit
    assert "search_literature" not in no_lit and "PMID" not in no_lit and "no literature search" in no_lit
