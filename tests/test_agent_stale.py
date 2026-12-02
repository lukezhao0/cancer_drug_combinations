"""H81: a live hypothesis no LLM pick has cited for `stale_rounds` rounds is set aside by code and may
be revived after the cooldown (20-round check, 2026-12-01: the live set filled to 20 by rounds 10-13
with hypotheses never picked, and every later registration was refused). No data, no key.

- the idle clock starts at registration or revival and restarts after every pick in the batch;
- fallback rounds (bo_ucb) don't count as idle;
- a stale hypothesis comes back only by revival, after the cooldown, with a fresh clock;
- with `stale_rounds: 0` nothing changes, and the explore prompt is as before.
"""

from __future__ import annotations

import re

import pytest

from sheldon.core.llm import FakeLLM, LLMResult
from sheldon.core.types import Usage

from combo_agent.selectors.agent import schemas as S
from combo_agent.selectors.agent.memory import AgentMemory, ScopeResolver
from test_agent_capacity_fixes import POOL, STAT
from test_agent_plumbing_fixes import scope_index
from test_agent_round import HYPS, _campaign, _jsonl, llm_world, responder, tool_responder, toy_store  # noqa: F401
from test_m4 import world  # noqa: F401

HID = re.compile(r"\b(h\d+)\b")
ELIGIBLE = "## Set-aside hypotheses you may revive this round"
RULE_TEXT = "rounds in a row is set aside by code"


def only_h1(prompt, schema):
    """Assemble cites only h1 (two of its IDs a round), so h2 is never picked; explore revives every
    hypothesis it is offered."""
    if schema is S.AssembleOutV1:
        ids = scope_index(prompt).get("h1", [])
        return {"picks": [{"candidate_id": c, "hypothesis_id": "h1", "expected": "hit"} for c in ids[:2]]}
    if schema is S.ExploreOutV1:
        offered = prompt.split(ELIGIBLE, 1)[1].split("\n## ", 1)[0] if ELIGIBLE in prompt else ""
        return {"hypotheses": HYPS, "revive": sorted(set(HID.findall(offered)))}
    return responder(prompt, schema)


class Recording(FakeLLM):
    """`only_h1`, recording the prompts; explore can't be parsed in `broken_round` (a fallback round)."""

    def __init__(self, broken_round: int | None = None, **kw):
        self.recorded: dict[str, list[str]] = {}
        self.broken_round = broken_round

        def rec(prompt, schema):
            self.recorded.setdefault(schema.__name__, []).append(prompt)
            return only_h1(prompt, schema)

        super().__init__(responder=rec, tool_responder=tool_responder, model="gemini-3.5-flash-lite", **kw)

    async def _api_call(self, req, schema):
        if (self.broken_round is not None and schema is S.ExploreOutV1
                and f"# Round {self.broken_round}: explore" in str(req["messages"][-1]["content"])):
            return LLMResult(text="not json", usage=Usage(calls=1, input_tokens=10, output_tokens=2),
                             model=self.model, parsed=None, stop_reason="end_turn",
                             content=[{"type": "text", "text": "not json"}])
        return await super()._api_call(req, schema)


def _run(llm_world, tmp_path, stale: int, broken_round: int | None = None, budget: int = 48):
    llms: list[Recording] = []

    def make():
        llms.append(Recording(broken_round))
        return llms[-1]

    llm_world["holder"]["make"] = make
    _campaign(llm_world, tmp_path, budget=budget, plumbing_fixes=True, capacity_fixes=True,
              stale_rounds=stale, cooldown_rounds=1)
    rounds = [r for r in _jsonl(tmp_path / "rounds.jsonl") if "events" in r]
    return llms[-1], rounds


def events(rounds, op, hid=None):
    return [(r["round"], e) for r in rounds for e in r["events"]
            if e["op"] == op and (hid is None or e.get("hid") == hid)]


def test_a_never_picked_hypothesis_is_set_aside_then_revived(llm_world, tmp_path):
    llm, rounds = _run(llm_world, tmp_path, stale=2)
    assert [r["round"] for r in rounds] == [1, 2, 3, 4, 5, 6]
    # h1 and h2 registered in round 1; only h1 is ever picked
    stale = events(rounds, "stale_set_aside")
    assert [(rd, e["hid"], e["idle_rounds"]) for rd, e in stale] == [(3, "h2", 2), (6, "h2", 2)]
    revived = [(rd, e["hid"]) for rd, e in events(rounds, "revive") if e["status"] == "ok"]
    assert revived == [(4, "h2")]  # cooldown 1: offered the round after, with a fresh clock
    # while set aside (round 3) it is not offered to assemble; after its revival it is again
    asm = {int(re.search(r"# Round (\d+)", p).group(1)): p for p in llm.recorded["AssembleOutV1"]
           if "## Your picks so far" not in p}
    assert "h2" not in scope_index(asm[3]) and "h2" in scope_index(asm[4])
    assert "h1" in scope_index(asm[6])  # the picked hypothesis is never set aside
    assert all(RULE_TEXT in p and "2 rounds in a row" in p for p in llm.recorded["ExploreOutV1"])


def test_every_stale_set_aside_follows_n_rounds_without_a_pick(llm_world, tmp_path):
    _, rounds = _run(llm_world, tmp_path, stale=2)
    picked: dict[str, set[int]] = {}
    for p in _jsonl(tmp_path / "picks.jsonl"):
        if p["source"] == "llm":
            picked.setdefault(p["hypothesis_id"], set()).add(p["round"])
    for rd, e in events(rounds, "stale_set_aside"):
        assert not picked.get(e["hid"], set()) & {rd - 1, rd - 2}


def test_fallback_rounds_do_not_count_as_idle(llm_world, tmp_path):
    _, rounds = _run(llm_world, tmp_path, stale=2, broken_round=2)
    fallbacks = _jsonl(tmp_path / "fallbacks.jsonl")
    assert [f["round"] for f in fallbacks] == [2]
    # h2 idle in rounds 1 and 3 (round 2 was bo_ucb): set aside at the start of round 4, not 3
    assert [(rd, e["hid"]) for rd, e in events(rounds, "stale_set_aside")][:1] == [(4, "h2")]


def test_off_by_default_and_prompt_unchanged(llm_world, tmp_path):
    llm, rounds = _run(llm_world, tmp_path, stale=0)
    assert not events(rounds, "stale_set_aside")
    assert not any(RULE_TEXT in p for p in llm.recorded["ExploreOutV1"])
    assert rounds[-1]["n_live"] == 2  # h2 stays live although never picked


# -- the idle clock (memory) -----------------------------------------------------------------------

@pytest.fixture
def memory(toy_store):  # noqa: F811
    return AgentMemory("syn", 9.0, resolver=ScopeResolver.from_store(toy_store.view()))


def test_idle_clock(memory):
    hid = memory.register(STAT, 2, POOL).hid
    assert memory.idle_rounds(hid, 2) == 0 and memory.idle_rounds(hid, 5) == 3
    memory.note_picks(4, [hid, "h999"])  # an unknown id is ignored
    assert memory.idle_rounds(hid, 5) == 0 and memory.idle_rounds(hid, 7) == 2
    memory.note_picks(3, [hid])  # an older pick never moves the clock back
    assert memory.idle_rounds(hid, 7) == 2
    memory.hold_idle()  # a fallback round
    assert memory.idle_rounds(hid, 7) == 1
    memory.set_aside(hid, "idle", 7)
    memory.hold_idle()  # set-aside hypotheses are not live: untouched
    assert memory.activity[hid] == 6
    assert memory.revive(hid, 10).status == "ok" and memory.idle_rounds(hid, 10) == 0


def test_idle_clock_survives_snapshot_and_restore(memory):
    hid = memory.register(STAT, 1, POOL).hid
    memory.note_picks(3, [hid])
    back = AgentMemory.restore(memory.snapshot(), resolver=memory.resolver)
    assert back.activity == {hid: 4} and back.idle_rounds(hid, 6) == 2
    old = memory.snapshot()
    old.pop("activity")  # a snapshot from before H81: the clock starts at registration
    assert AgentMemory.restore(old, resolver=memory.resolver).idle_rounds(hid, 6) == 5
