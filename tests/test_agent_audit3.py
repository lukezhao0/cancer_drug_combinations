"""Fixes from audit 3 of the M6 agent (2026-12-01; known issues H48-H51). No data, no key.

- a critic revision may keep, drop or re-cite the assembled picks, never bring in an ID it wasn't
  shown (H49); an unreadable critic answer keeps the assembled picks instead of the whole round
  falling back (H49, O-14);
- what chance gives is stated per pick (H48; unit tests in tests/test_agent_memory.py);
- the settings digest covers the modules that write LLM-facing text (H51).
"""

from __future__ import annotations

import re

from sheldon.core.llm import FakeLLM, LLMResult
from sheldon.core.types import Usage

from combo_agent.selectors.agent import config as agent_config
from combo_agent.selectors.agent import schemas as S
from test_agent_round import _campaign, _jsonl, llm_world, responder, tool_responder, toy_store  # noqa: F401
from test_m4 import world  # noqa: F401

IDS = re.compile(r"\bC\d{3,}\b")


def test_a_critic_revision_cannot_bring_in_ids_it_was_not_shown(llm_world, tmp_path):
    seen: dict[str, list[str]] = {}

    def critic_swaps(prompt, schema):
        if schema is S.AssembleOutV1:
            out = responder(prompt, schema)
            seen["shortlist"] = IDS.findall(prompt.split("## The shortlist", 1)[-1])
            seen["proposed"] = [p["candidate_id"] for p in out["picks"]]
            return out
        if schema is S.CriticOutV1:
            shown = IDS.findall(prompt)
            new = [c for c in seen["shortlist"] if c not in shown and c not in seen["proposed"]][:3]
            keep = [{"candidate_id": c, "hypothesis_id": "h1", "expected": "hit"} for c in shown[:1]]
            return {"flags": [], "revise": True,
                    "picks": keep + [{"candidate_id": c, "hypothesis_id": "h1", "expected": "hit"} for c in new]}
        return responder(prompt, schema)

    llm_world["holder"]["make"] = lambda: FakeLLM(responder=critic_swaps, tool_responder=tool_responder,
                                                  model="gemini-3.5-flash-lite")
    _campaign(llm_world, tmp_path)
    rounds = [r for r in _jsonl(tmp_path / "rounds.jsonl") if r.get("refusals") is not None]
    reasons = [x["reason"] for r in rounds for x in r["refusals"]]
    assert any("not one of the proposed picks" in x for x in reasons)
    assert not _jsonl(tmp_path / "fallbacks.jsonl")


class CriticUnreadable(FakeLLM):
    async def _api_call(self, req, schema):
        if schema is S.CriticOutV1:
            return LLMResult(text="not json", usage=Usage(calls=1, input_tokens=10, output_tokens=2),
                             model=self.model, parsed=None, stop_reason="end_turn",
                             content=[{"type": "text", "text": "not json"}])
        return await super()._api_call(req, schema)


def test_an_unreadable_critic_keeps_the_assembled_picks(llm_world, tmp_path):
    llm_world["holder"]["make"] = lambda: CriticUnreadable(responder=responder, tool_responder=tool_responder,
                                                           model="gemini-3.5-flash-lite")
    _campaign(llm_world, tmp_path)
    assert not _jsonl(tmp_path / "fallbacks.jsonl")  # no bo_ucb round for an unreadable review
    rounds = [r for r in _jsonl(tmp_path / "rounds.jsonl") if "events" in r]
    assert any(e.get("op") == "critic_failed" for r in rounds for e in r["events"])
    assert any(r.get("n_llm", 0) > 0 for r in rounds)  # the assembled picks were kept


def test_digest_covers_the_text_writing_modules(monkeypatch, tmp_path):
    (tmp_path / "prompts").mkdir()
    monkeypatch.setattr(agent_config, "PROMPT_DIR", tmp_path / "prompts")
    monkeypatch.setattr(agent_config, "AGENT_DIR", tmp_path)
    before = agent_config.prompt_sources_digest()
    (tmp_path / "round.py").write_text("STATUS = 'a'\n")
    after = agent_config.prompt_sources_digest()
    (tmp_path / "round.py").write_text("STATUS = 'b'\n")
    assert len({before, after, agent_config.prompt_sources_digest()}) == 3
