"""Fixes from the seed-0 rounds of the first full grid (2026-12-01; known issues H77-H79), behind
`AgentConfig.capacity_fixes`. No data, no key.

In `runs/m8_agent` the LLM filled only 24-45% of its slots: its live hypotheses had open pairs but no
candidate ID to cite (H77), the live set filled with hypotheses whose pairs were full and every new
one was refused (H78), and one PubMed query returning 0 papers was run 16 times (H79).

- before assemble, code issues IDs for the open pairs of every live hypothesis (H77);
- a hypothesis with no open pair is set aside by code, not offered for revival, and a new one with no
  open pair, or with the scope and rule of a live one, is refused (H78);
- a query whose words already returned 0 papers in this campaign is not run again (H79);
- with the flag off, none of this happens.
"""

from __future__ import annotations

import pytest

from sheldon.core.llm import FakeLLM

from combo_agent.selectors.agent import schemas as S
from combo_agent.selectors.agent.config import make_config
from combo_agent.selectors.agent.memory import AgentMemory, ScopeResolver, canonical_pair
from combo_agent.selectors.agent.round import query_words
from test_agent_plumbing_fixes import IDS, scope_index
from test_agent_round import HYPS, _campaign, _jsonl, llm_world, responder, tool_responder, toy_store  # noqa: F401
from test_m4 import world  # noqa: F401

#: a shortlist of one row: the hypotheses' pairs get IDs only from resolve, or from the H77 fix
TINY = dict(shortlist_ucb=1, shortlist_std=0, shortlist_wild=0, plumbing_fixes=True)
NEW_SECTION = "## More candidates in the live hypotheses' scopes"


class InScope:
    """Records the prompts; assemble picks the IDs the scope index lists, citing their hypothesis."""

    def __init__(self) -> None:
        self.prompts: dict[str, list[str]] = {}

    def __call__(self, prompt, schema):
        self.prompts.setdefault(schema.__name__, []).append(prompt)
        if schema is S.AssembleOutV1:
            return {"picks": [{"candidate_id": c, "hypothesis_id": h, "expected": "hit"}
                              for h, cids in scope_index(prompt).items() for c in cids[:2]]}
        return responder(prompt, schema)


def _run(llm_world, tmp_path, on: bool, rule=5, **kw):
    rec = InScope()
    tools = kw.pop("tools", tool_responder)
    llm_world["holder"]["make"] = lambda: FakeLLM(responder=rec, tool_responder=tools,
                                                  model="gemini-3.5-flash-lite")
    _campaign(llm_world, tmp_path, rule=rule, capacity_fixes=on, **{**TINY, **kw})
    rounds = [r for r in _jsonl(tmp_path / "rounds.jsonl") if "events" in r]
    return rec, rounds


def test_the_flag_needs_plumbing_fixes():
    with pytest.raises(ValueError, match="plumbing_fixes"):
        make_config("agent", mode="llm", capacity_fixes=True)
    assert make_config("agent", mode="llm", capacity_fixes=True, plumbing_fixes=True).capacity_fixes


def test_open_scope_pairs_get_ids_before_assemble(llm_world, tmp_path):
    rec, rounds = _run(llm_world, tmp_path, on=True)
    asm = [p for p in rec.prompts["AssembleOutV1"] if "## Your picks so far" not in p]
    with_new = [p for p in asm if NEW_SECTION in p]
    assert with_new
    for p in with_new:
        block = p.split(NEW_SECTION, 1)[1].split("\n## ", 1)[0]
        new_ids = set(IDS.findall(block))
        listed = {c for cids in scope_index(p).values() for c in cids}
        assert new_ids and new_ids <= listed  # each new ID is citable under its hypothesis
        taken = set(IDS.findall(p.split("## Already in the batch", 1)[1].split("\n## ", 1)[0]))
        assert not new_ids & taken  # never a reserved slot
        assert "predicted" in block and "P(hit)" in block
    assert any("scope" in r["llm_pick_sources"] for r in rounds)


def test_capacity_is_higher_with_the_fix(llm_world, tmp_path):
    _, on = _run(llm_world, tmp_path / "on", on=True)
    _, off = _run(llm_world, tmp_path / "off", on=False)
    assert sum(r["llm_capacity"] for r in on) > sum(r["llm_capacity"] for r in off)
    assert sum(r["n_llm"] for r in on) >= sum(r["n_llm"] for r in off)


def test_flag_off_renders_nothing_new(llm_world, tmp_path):
    rec, rounds = _run(llm_world, tmp_path, on=False)
    text = "\n".join(p for ps in rec.prompts.values() for p in ps)
    assert NEW_SECTION not in text and "open pairs (can still run a line)" not in text
    assert "code sets aside one with none left" not in text
    ops = {e["op"] for r in rounds for e in r["events"]}
    assert "exhausted_set_aside" not in ops
    assert not any("scope" in r["llm_pick_sources"] for r in rounds)


def test_hypotheses_state_their_open_pairs_with_the_flag(llm_world, tmp_path):
    rec, _ = _run(llm_world, tmp_path, on=True)
    assert all("open pairs (can still run a line)" in p for p in rec.prompts["AssembleOutV1"])
    assert all("code sets aside one with none left" in p for p in rec.prompts["ExploreOutV1"])


def test_exhausted_hypotheses_are_set_aside_by_code(llm_world, tmp_path):
    # one line per pair: a hypothesis' pairs fill after one pick each
    rec, rounds = _run(llm_world, tmp_path, on=True, rule=1, budget=32)
    aside = [e for r in rounds for e in r["events"] if e["op"] == "exhausted_set_aside"]
    assert aside  # the refusal of a new exhausted scope is tested on memory below
    for e in aside:
        later = [p for p in rec.prompts["AssembleOutV1"] if f"# Round {e['round']}:" in p]
        for p in later:  # set aside before assemble: never offered as a live hypothesis that round
            assert e["hid"] not in scope_index(p)


# -- registration (memory) -------------------------------------------------------------------------

@pytest.fixture
def memory(toy_store):  # noqa: F811
    return AgentMemory("syn", 9.0, resolver=ScopeResolver.from_store(toy_store.view()))


POOL = {canonical_pair(f"CHEMBL{i:02d}", f"CHEMBL{j:02d}") for i in range(10) for j in range(i + 1, 10)}
STAT = HYPS[1]  # DRUG06 x (DRUG07, DRUG09), no rule


def test_a_scope_with_no_open_pair_is_refused(memory):
    o = memory.register(STAT, 1, POOL, open_pairs=set(), max_lines=5)
    assert o.status == "invalid" and "can run another line (at most 5 lines per drug pair)" in o.message
    assert memory.register(STAT, 1, POOL, open_pairs=POOL).status == "added"


def test_a_reworded_copy_of_a_live_scope_is_refused(memory):
    first = memory.register(STAT, 1, POOL, open_pairs=POOL)
    copy = {**STAT, "statement": "DRUG06 combined with DRUG07 or DRUG09 is synergistic"}
    o = memory.register(copy, 2, POOL, open_pairs=POOL)
    assert o.status == "duplicate" and o.hid == first.hid and "which is live" in o.message
    # without the flag (no open_pairs), as before: registered
    assert memory.register(copy, 2, POOL).status == "added"


# -- literature (H79) ------------------------------------------------------------------------------

class NoPapers:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def search(self, query: str, k: int = 8) -> dict:
        self.queries.append(query)
        return {"summary": f"0 abstract(s) for {query!r}.", "evidence": []}


def _searching(queries):
    it = iter(queries * 50)

    def tools(prompt, defs):
        if "candidate analysis of" in prompt and "tool calls used" not in prompt:
            return {"name": "search_literature", "input": {"query": next(it)}}
        return tool_responder(prompt, defs)
    return tools


def test_query_words_ignore_order_and_case():
    assert query_words("Topotecan carmustine LUNG") == query_words("lung topotecan  carmustine")
    assert query_words("MEK KRAS") != query_words("MEK KRAS lung")


@pytest.mark.parametrize("on", [True, False])
def test_a_zero_paper_query_is_not_repeated(llm_world, tmp_path, on):
    backends: list[NoPapers] = []

    def make():
        backends.append(NoPapers())
        return backends[-1]

    llm_world["holder"]["literature"] = make
    _, rounds = _run(llm_world, tmp_path, on=on, tools=_searching(["MEK PI3K synergy", "synergy pi3k MEK"]))
    queries = [q for b in backends for q in b.queries]
    logged = [r for r in _jsonl(tmp_path / "tool_calls.jsonl") if r["tool"] == "search_literature"]
    if on:
        assert len(queries) == 1  # every later search with the same words is answered by code
        assert len(logged) > 1 and all("repeat_of_round" in r["args"] for r in logged[1:])
    else:
        assert len(queries) == len(logged) > 1


def test_a_query_that_found_papers_runs_again(llm_world, tmp_path):
    from test_agent_round import FakeLiterature

    backends: list[FakeLiterature] = []

    def make():
        backends.append(FakeLiterature())
        return backends[-1]

    llm_world["holder"]["literature"] = make
    _run(llm_world, tmp_path, on=True, tools=_searching(["MEK PI3K"]))
    assert len([q for b in backends for q in b.queries]) > 1
