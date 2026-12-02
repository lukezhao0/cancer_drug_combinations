"""Fixes from the first real-provider round (plumbing round, 2026-12-01; known issues H59-H62), behind
`AgentConfig.plumbing_fixes`. No data, no key.

- the assemble prompt lists, per live hypothesis, the IDs whose drug pair is in its scope (H59) and
  shows the reserved slots by ID (H62);
- after refusals, one repair call is shown the reasons and may fill the free LLM slots (H60);
- a blank observation is skipped, not refused (H61);
- the comparative prompt states the rule grammar (H62);
- with the flag off, none of this happens (Step 5 behaviour).
"""

from __future__ import annotations

import json
import re

import pytest

from sheldon.core.llm import FakeLLM

from combo_agent.selectors.agent import schemas as S
from combo_agent.tools import rules
from test_agent_round import _campaign, _jsonl, llm_world, responder, tool_responder, toy_store  # noqa: F401
from test_m4 import world  # noqa: F401

IDS = re.compile(r"\bC\d{3,}\b")
SCOPE_LINE = re.compile(r"^- (h\d+)\b")


def scope_index(prompt: str) -> dict[str, list[str]]:
    """hypothesis id -> the IDs the assemble prompt lists for it."""
    if "## Which IDs each hypothesis can cite" not in prompt:
        return {}
    block = prompt.split("## Which IDs each hypothesis can cite", 1)[1].split("\n## ", 1)[0]
    out: dict[str, list[str]] = {}
    hid = None
    for line in block.splitlines():
        m = SCOPE_LINE.match(line)
        if m:
            hid = m.group(1)
            out[hid] = []
        elif hid and line.startswith("  "):
            out[hid] += IDS.findall(line.split(":", 1)[-1])
    return out


class Recorder:
    """A FakeLLM responder that records the prompts per schema. On the first assemble call every pick
    cites the wrong hypothesis (what flash-lite did in the plumbing round); on the repair call it
    picks from the scope index."""

    def __init__(self) -> None:
        self.prompts: dict[str, list[str]] = {}

    def __call__(self, prompt, schema):
        self.prompts.setdefault(schema.__name__, []).append(prompt)
        if schema is S.AssembleOutV1:
            index = scope_index(prompt)
            if "## Your picks so far this round" in prompt:
                return {"picks": [{"candidate_id": c, "hypothesis_id": h, "expected": "hit"}
                                  for h, cids in index.items() for c in cids[:2]]}
            wrong = {h: next((g for g in index if g != h), h) for h in index}
            return {"picks": [{"candidate_id": c, "hypothesis_id": wrong[h], "expected": "hit"}
                              for h, cids in index.items() for c in cids[:2]]}
        return responder(prompt, schema)


class MixedRecorder(Recorder):
    """First assemble call: one in-scope pick per hypothesis (accepted), the rest cite the wrong
    hypothesis (refused), so the repair call has accepted picks to account for (H63)."""

    def __call__(self, prompt, schema):
        if schema is S.AssembleOutV1 and "## Your picks so far this round" not in prompt:
            self.prompts.setdefault(schema.__name__, []).append(prompt)
            index = scope_index(prompt)
            wrong = {h: next((g for g in index if g != h), h) for h in index}
            picks = []
            for h, cids in index.items():
                picks += [{"candidate_id": c, "hypothesis_id": h if i == 0 else wrong[h], "expected": "hit"}
                          for i, c in enumerate(cids[:3])]
            return {"picks": picks}
        return super().__call__(prompt, schema)


def blank_observation_tools(prompt, tools):
    out = tool_responder(prompt, tools)
    if out and out.get("name") == "submit_analysis":
        out["input"]["observations"] = [{"content": "  ", "kind": "database", "sources": [], "verdicts": []},
                                        *out["input"]["observations"]]
    return out


def _run(llm_world, tmp_path, on: bool):
    rec = Recorder()
    llm_world["holder"]["make"] = lambda: FakeLLM(responder=rec, tool_responder=blank_observation_tools,
                                                  model="gemini-3.5-flash-lite")
    _campaign(llm_world, tmp_path, plumbing_fixes=on)
    rounds = [r for r in _jsonl(tmp_path / "rounds.jsonl") if "events" in r]
    return rec, rounds


def test_assemble_prompt_lists_ids_per_hypothesis_and_marks_reserved_slots(llm_world, tmp_path):
    rec, rounds = _run(llm_world, tmp_path, on=True)
    first = [p for p in rec.prompts["AssembleOutV1"] if "## Your picks so far" not in p]
    assert first and all("## Which IDs each hypothesis can cite" in p for p in first)
    for p in first:
        taken = p.split("## Already in the batch", 1)[1].split("\n## ", 1)[0]
        reserved = IDS.findall(taken)
        assert reserved and "(taken: do not pick)" in taken
        listed = {c for cids in scope_index(p).values() for c in cids}
        assert listed and not listed & set(reserved)  # reserved slots are never offered


def test_repair_call_fills_slots_after_scope_refusals(llm_world, tmp_path):
    rec, rounds = _run(llm_world, tmp_path, on=True)
    repairs = [e for r in rounds for e in r["events"] if e.get("op") == "repair"]
    assert repairs and sum(e["n_added"] for e in repairs) > 0
    assert any(r["n_llm"] > 0 for r in rounds)
    reasons = [x["reason"] for r in rounds for x in r.get("refusals", [])]
    assert any(x.startswith("first try: its drug pair is not in the scope") for x in reasons)
    stages = {c["stage"] for c in _jsonl(tmp_path / "llm_calls.jsonl")}
    assert "assemble_repair" in stages
    repair_prompts = [p for p in rec.prompts["AssembleOutV1"] if "## Your picks so far" in p]
    assert repair_prompts and all("Refused, with the reason:" in p for p in repair_prompts)
    assert not _jsonl(tmp_path / "fallbacks.jsonl")


def test_blank_observation_is_skipped_not_refused(llm_world, tmp_path):
    _, rounds = _run(llm_world, tmp_path, on=True)
    events = [e for r in rounds for e in r["events"]]
    assert any(e.get("op") == "observation_blank" for e in events)
    notes = [n for e in events if e.get("op") == "observation_refused" for n in e.get("notes", [])]
    assert "empty observation" not in notes


def test_comparative_prompt_states_the_rule_grammar(llm_world, tmp_path):
    rec, _ = _run(llm_world, tmp_path, on=True)
    assert all(rules.GRAMMAR in p for p in rec.prompts["ComparativeOutV1"])


def test_flag_off_is_step5_behaviour(llm_world, tmp_path):
    rec, rounds = _run(llm_world, tmp_path, on=False)
    assert not any("## Which IDs each hypothesis can cite" in p for p in rec.prompts["AssembleOutV1"])
    assert not any("(taken: do not pick)" in p for p in rec.prompts["AssembleOutV1"])
    assert not any(rules.GRAMMAR in p for p in rec.prompts["ComparativeOutV1"])
    assert "assemble_repair" not in {c["stage"] for c in _jsonl(tmp_path / "llm_calls.jsonl")}
    events = [e for r in rounds for e in r["events"]]
    assert not any(e.get("op") in ("repair", "observation_blank") for e in events)
    notes = [n for e in events if e.get("op") == "observation_refused" for n in e.get("notes", [])]
    assert "empty observation" in notes


# -- plumbing round v2 (2026-12-01): H63-H65 -------------------------------------------------------


def test_repair_index_counts_the_accepted_picks(llm_world, tmp_path):
    """H63: the repair call's index is rebuilt after the accepted picks, so a pair they used up is not
    offered again and a pair's 'lines left' is what is really left."""
    rec = MixedRecorder()
    llm_world["holder"]["make"] = lambda: FakeLLM(responder=rec, tool_responder=blank_observation_tools,
                                                  model="gemini-3.5-flash-lite")
    _campaign(llm_world, tmp_path, plumbing_fixes=True)
    repairs = [p for p in rec.prompts["AssembleOutV1"] if "## Your picks so far" in p]
    assert repairs and any(IDS.search(p.split("Accepted:", 1)[1].split("Refused", 1)[0]) for p in repairs)
    for p in repairs:
        accepted = p.split("Accepted:", 1)[1].split("Refused, with the reason:", 1)[0]
        listed = {c for cids in scope_index(p).values() for c in cids}
        assert not listed & set(IDS.findall(accepted))  # an accepted pick is never offered again


def test_scope_index_states_the_pick_limit_under_the_rule(llm_world, tmp_path):
    rec = Recorder()
    llm_world["holder"]["make"] = lambda: FakeLLM(responder=rec, tool_responder=blank_observation_tools,
                                                  model="gemini-3.5-flash-lite")
    _campaign(llm_world, tmp_path, rule=3, plumbing_fixes=True)
    blocks = [p.split("## Which IDs each hypothesis can cite", 1)[1].split("\n## ", 1)[0]
              for p in rec.prompts["AssembleOutV1"]]
    assert any("line(s) left" in b for b in blocks)
    for b in blocks:
        for n, m in re.findall(r"(\d+) line\(s\) left, so at most (\d+) of these", b):
            assert n == m and 0 < int(n) <= 3
        assert "line(s) left:" not in b  # every count carries its limit


def test_observation_content_under_another_key_is_salvaged():
    """H64: flash-lite wrote the finding under `title` or `why`, or only in a verdict's reason."""
    a = S.AnalysisOutV1.model_validate({"observations": [
        {"title": "EGFR is amplified in A431", "kind": "database", "sources": ["get_cell"], "verdicts": []},
        {"kind": "database", "sources": [], "verdicts": [
            {"hypothesis": "h1", "relation": "supports", "why": "5 PIK3CA-mutant lines in the panel"}]},
        {"kind": "database", "sources": [], "verdicts": []},
        {"content": "kept as written", "title": "ignored", "kind": "database"},
    ]})
    got = [ob.salvaged_content() for ob in a.observations]
    assert got[0] == ("EGFR is amplified in A431", "other_key")
    assert got[1] == ("5 PIK3CA-mutant lines in the panel", "verdict_why")
    assert got[2] == ("", "")
    assert a.observations[3].content == "kept as written"
    # the schema the model sees is unchanged by the private attribute
    assert "_alt_content" not in str(S.AnalysisOutV1.model_json_schema())


def test_required_submit_tool_marks_content_required():
    t = S.SUBMIT_ANALYSIS_REQUIRED["input_schema"]
    assert t["$defs"]["ObservationProposal"]["required"] == ["content", "kind", "sources", "verdicts"]
    assert "required" not in S.SUBMIT_ANALYSIS["input_schema"]["$defs"]["ObservationProposal"]
    assert S.SUBMIT_ANALYSIS_REQUIRED["name"] == S.SUBMIT_ANALYSIS["name"]


def verdict_only_observation_tools(prompt, tools):
    out = tool_responder(prompt, tools)
    if out and out.get("name") == "submit_analysis":
        hid = next((v.get("hypothesis") for ob in out["input"]["observations"] for v in ob.get("verdicts", [])), "h1")
        out["input"]["observations"] = [{"kind": "database", "sources": ["get_drug"], "verdicts": [
            {"hypothesis": hid, "relation": "neutral", "why": "both drugs are in the screen (salvage test)"}]}]
    return out


def test_verdict_only_observation_is_filed_with_the_flag(llm_world, tmp_path):
    rec = Recorder()
    llm_world["holder"]["make"] = lambda: FakeLLM(responder=rec, tool_responder=verdict_only_observation_tools,
                                                  model="gemini-3.5-flash-lite")
    _campaign(llm_world, tmp_path, plumbing_fixes=True)
    events = [e for r in _jsonl(tmp_path / "rounds.jsonl") if "events" in r for e in r["events"]]
    assert any(e.get("op") == "observation_salvaged" and e.get("from") == "verdict_why" for e in events)
    tools = (tmp_path / "tools.json").read_text()
    assert '"content"' in tools and '"required"' in tools


def test_explore_prompt_states_rule_limits_and_pick_capacity(llm_world, tmp_path):
    rec, _ = _run(llm_world, tmp_path, on=True)
    assert all("no `or` and no `!=`" in p for p in rec.prompts["ExploreOutV1"])
    assert all("LLM picks can only cite live hypotheses" in p for p in rec.prompts["ExploreOutV1"])
    assert all("no `or` and no `!=`" in p for p in rec.prompts["ComparativeOutV1"])
    rec2, _ = _run(llm_world, tmp_path / "off", on=False)
    assert not any("no `or`" in p or "can only cite live hypotheses" in p for p in rec2.prompts["ExploreOutV1"])


def test_repair_index_drops_hypotheses_at_their_pick_cap(llm_world, tmp_path):
    """H66 (plumbing round v3): the repair index offered h2's IDs after h2 had its 6 picks; all 3
    repair picks were refused. With a cap of 1, every hypothesis with an accepted pick is closed."""
    rec = MixedRecorder()
    llm_world["holder"]["make"] = lambda: FakeLLM(responder=rec, tool_responder=blank_observation_tools,
                                                  model="gemini-3.5-flash-lite")
    _campaign(llm_world, tmp_path, plumbing_fixes=True, max_picks_per_hypothesis=1)
    repairs = [p for p in rec.prompts["AssembleOutV1"] if "## Your picks so far" in p]
    assert repairs
    seen = 0
    for p in repairs:
        accepted = p.split("Accepted:", 1)[1].split("Refused, with the reason:", 1)[0]
        full = set(re.findall(r"tests (h\d+)", accepted))
        index = scope_index(p)
        for h in full:
            seen += 1
            assert f"- {h}: has its 1 picks this round" in p
            assert not index.get(h)
    assert seen
    first = [p for p in rec.prompts["AssembleOutV1"] if "## Your picks so far" not in p]
    assert all("more pick(s) this round" in p for p in first)


def test_rounds_record_llm_capacity_with_the_flag(llm_world, tmp_path):
    """H67: each round records how many LLM picks its live hypotheses could supply; never more than
    the LLM's slots, and the valid LLM picks never exceed it."""
    _, rounds = _run(llm_world, tmp_path, on=True)
    assert rounds and all("llm_capacity" in r for r in rounds)
    for r in rounds:
        assert 0 <= r["n_llm"] <= r["llm_capacity"] <= r["llm_slots"]
    _, off = _run(llm_world, tmp_path / "off", on=False)
    assert not any("llm_capacity" in r for r in off)


# -- D-17 (H67 b): no set-aside before a fair test ----------------------------------------------------

def _aside_responder(prompt, schema):
    if schema is S.ExploitOutV1:
        hids = list(dict.fromkeys(re.findall(r"\[(h\d+)\]", prompt)))
        return {"decisions": [{"hypothesis": h, "op": "set_aside", "reason": "not above chance"} for h in hids]}
    return responder(prompt, schema)


def _aside_llm():
    return FakeLLM(responder=_aside_responder, tool_responder=tool_responder, model="gemini-3.5-flash-lite")


@pytest.mark.parametrize("need", [0, 8, 1000])
def test_a_set_aside_waits_for_a_fair_test(llm_world, tmp_path, need):  # noqa: F811
    llm_world["holder"]["make"] = _aside_llm
    _campaign(llm_world, tmp_path, budget=24, batch=8, plumbing_fixes=True, min_results_set_aside=need)
    events = [e for s in _jsonl(tmp_path / "rounds.jsonl") for e in s["events"]]
    asides = [e for e in events if e["op"] == "exploit_set_aside"]
    early = [e for e in events if e["op"] == "exploit_set_aside_too_early"]
    assert asides or early, "exploit was never asked: the test tests nothing"
    if need == 0:
        assert asides and not early  # as built: the model's call stands
    if need == 1000:
        assert early and not asides  # in the toy world no hypothesis reaches 1000 results or runs dry
        assert all(e["n_results"] < 1000 for e in early)
        exploit = [json.loads(x) for x in (tmp_path / "prompts.jsonl").read_text().splitlines()
                   if json.loads(x)["stage"] == "exploit"]
        assert "fewer than 1000 results" in exploit[0]["user"]
    if early:  # refused set-asides are kept live, and shown to the model next round
        final = json.loads((tmp_path / "state_final.json").read_text())
        assert any(e["op"] == "refused_set_aside" for e in final["events"])
