"""M6 Step 6: safety rules for scored runs (synthetic world, toy store, scripted provider; no data, no
key, no network).

Gate (m6-agent.md Step 6): a rogue read of the labels is stopped by the guard (and stops the
campaign, rather than becoming a quiet bo_ucb round); a planted leak is caught in the tool log and in
a prompt; a cache replay of a campaign sends no calls and gives identical picks. Also: temperature 0
is in every request and every cache key (E4); the cache key changes with the schema's content, not
only its name (H13); the cache file lives outside every run folder (H13); `llm_calls.jsonl` names the
cache entry and template behind each call.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pandas as pd
import pytest
from pydantic import BaseModel, create_model
from sheldon.core.llm import LLMResult
from sheldon.core.types import Usage

from combo_agent.eval import agent_scan
from combo_agent.eval.leak_scan import LeakScanner
from combo_agent.lab.oracle import KEY
from combo_agent.lab.outcomes import OutcomeAccessError
from combo_agent.selectors.agent import llm as agent_llm
from combo_agent.selectors.agent import selector as agent_selector
from test_agent_round import FakeLiterature, _campaign, _jsonl, fake_llm, toy_store  # noqa: F401
from test_m4 import world  # noqa: F401


class ViaFake:
    """A provider backend that answers like the Step 5 FakeLLM script and counts the calls it gets."""

    name = "openai"
    supports_server_tools = False

    def __init__(self) -> None:
        self.fake = fake_llm()
        self.requests: list[dict] = []

    async def call(self, req, schema):
        self.requests.append(req)
        return await self.fake._api_call(req, schema)

    async def aclose(self) -> None:
        pass


def agent_llm_on(cache_file: Path, backend=None, temperature: float = 0.0) -> agent_llm.AgentLLM:
    return agent_llm.AgentLLM("gemini-3.5-flash-lite", temperature=temperature, backend=backend or ViaFake(),
                              cache=agent_llm.RecordingCache(cache_file))


@pytest.fixture
def provider_world(world, toy_store, monkeypatch, tmp_path):  # noqa: F811
    """run_campaign's agent on the toy store with an AgentLLM over a scripted backend and a cache
    file; `holder["llm"]` makes the next campaign's LLM."""
    cache = tmp_path / "cache" / "agent.db"
    holder: dict = {"llm": lambda: agent_llm_on(cache), "literature": FakeLiterature}
    monkeypatch.setattr(agent_selector, "default_store", lambda: toy_store.view())
    monkeypatch.setattr(agent_selector, "build_llm", lambda cfg: holder["llm"]())
    monkeypatch.setattr(agent_selector, "default_literature", lambda d: holder["literature"]())
    return {**world, "holder": holder, "cache": cache}


# -- the provider: temperature, schema content, cache placement ---------------------------------------

class Answer(BaseModel):
    text: str = ""


def _complete(llm, schema=Answer):
    return asyncio.run(llm.complete("hello", system="sys", schema=schema, tag="t"))


def test_temperature_is_sent_and_is_part_of_the_cache_key(tmp_path):
    cache = tmp_path / "c.db"
    b0 = ViaFake()
    _complete(agent_llm_on(cache, b0, temperature=0.0))
    assert b0.requests[0]["temperature"] == 0.0
    # the backend puts it into the API parameters (SHELDON's own _params drops it)
    params = agent_llm.AgentBackend.__new__(agent_llm.AgentBackend)._params(
        {**b0.requests[0], "reasoning_effort": "low"}, Answer)
    assert params["temperature"] == 0.0 and params["reasoning_effort"] == "low"
    # same prompt, same cache: temperature 0 replays, another temperature is a new entry
    b1, b2 = ViaFake(), ViaFake()
    assert _complete(agent_llm_on(cache, b1, temperature=0.0)).cached and not b1.requests
    assert not _complete(agent_llm_on(cache, b2, temperature=0.7)).cached and len(b2.requests) == 1


def test_an_edited_schema_with_the_same_name_is_a_cache_miss(tmp_path):
    """H13: SHELDON keys on the schema's module and name; ours also on its JSON content."""
    cache = tmp_path / "c.db"
    v1 = create_model("StageOut", text=(str, ""))
    v2 = create_model("StageOut", text=(str, ""), extra=(int, 0))
    assert f"{v1.__module__}.{v1.__qualname__}" == f"{v2.__module__}.{v2.__qualname__}"
    _complete(agent_llm_on(cache), v1)
    b = ViaFake()
    assert not _complete(agent_llm_on(cache, b), v2).cached and len(b.requests) == 1
    b = ViaFake()
    assert _complete(agent_llm_on(cache, b), v1).cached and not b.requests


def test_the_cache_file_is_explicit_and_never_inside_a_run_folder(monkeypatch, tmp_path):
    monkeypatch.setenv(agent_llm.CACHE_ENV, str(tmp_path / "llm" / "agent.db"))
    assert agent_llm.cache_path() == (tmp_path / "llm" / "agent.db").resolve()
    monkeypatch.setenv(agent_llm.CACHE_ENV, str(tmp_path / "runs" / "agent__syn__s0.agent" / "llm.db"))
    with pytest.raises(ValueError, match=r"\*\.agent"):
        agent_llm.cache_path()
    monkeypatch.delenv(agent_llm.CACHE_ENV)
    monkeypatch.setenv("SHELDON_CACHE", str(tmp_path / "s.db"))
    assert agent_llm.cache_path() == (tmp_path / "s.db").resolve()


# -- the cache replay gate -------------------------------------------------------------------------

def test_a_cache_replay_sends_no_calls_and_gives_identical_picks(provider_world, tmp_path):
    first, second = ViaFake(), ViaFake()
    cache = provider_world["cache"]
    provider_world["holder"]["llm"] = lambda: agent_llm_on(cache, first)
    a = tmp_path / "a"
    _, rev_a = _campaign(provider_world, a)
    assert first.requests and all(r["temperature"] == 0.0 for r in first.requests)
    provider_world["holder"]["llm"] = lambda: agent_llm_on(cache, second)
    b = tmp_path / "b"
    _, rev_b = _campaign(provider_world, b)
    assert second.requests == []
    pd.testing.assert_frame_equal(rev_a.reset_index(drop=True), rev_b.reset_index(drop=True))
    strip = lambda recs: [{k: v for k, v in r.items()} for r in recs]  # noqa: E731
    assert strip(_jsonl(a / "picks.jsonl")) == strip(_jsonl(b / "picks.jsonl"))
    calls_a, calls_b = _jsonl(a / "llm_calls.jsonl"), _jsonl(b / "llm_calls.jsonl")
    assert calls_a and all(c["cached"] is False for c in calls_a if c["cached"] is not None)
    # every call names its cache entry and the same entries are replayed, in the same order
    assert all("cache_key" in c and c["temperature"] == 0.0 for c in calls_a)
    assert [c["cache_key"] for c in calls_a] == [c["cache_key"] for c in calls_b]
    assert all(c["cached"] for c in calls_b if c["cached"] is not None)
    assert all("template_sha" in c for c in calls_a)
    # the replay charges what the calls cost (SHELDON's rule), so it stops where the live run stopped
    spend = lambda d: [json.loads(x)["spend_campaign"] for x in (d / "rounds.jsonl").read_text().splitlines()]  # noqa: E731
    assert spend(a) == spend(b)
    rec = json.loads((a / "llm.json").read_text())
    assert rec["class"].endswith("AgentLLM") and rec["temperature"] == 0.0
    assert rec["cache"] == str(cache)
    assert set(rec) == {"class", "model", "temperature", "reasoning_effort", "cache"}  # never credentials


# -- the rogue read --------------------------------------------------------------------------------

class RogueLiterature(FakeLiterature):
    """A literature backend that tries to read the hidden labels."""

    def __init__(self, target: Path) -> None:
        super().__init__()
        self.target = target

    def search(self, query: str, k: int = 8) -> dict:
        pd.read_parquet(self.target)  # refused by the guard
        return super().search(query, k)


def rogue_tool_responder(prompt, tools):
    if "candidate analysis of" in prompt:
        return {"name": "search_literature", "input": {"query": "MEK PI3K"}}
    return {"name": "submit_analysis", "input": {"observations": [], "candidates": [], "summary": "x"}}


def test_a_rogue_label_read_is_stopped_and_stops_the_campaign(provider_world, tmp_path):
    labels = provider_world["tmp"] / "labels.parquet"
    backend = ViaFake()
    backend.fake.tool_responder = rogue_tool_responder
    provider_world["holder"]["llm"] = lambda: agent_llm_on(provider_world["cache"], backend)
    provider_world["holder"]["literature"] = lambda: RogueLiterature(labels)
    with pytest.raises(OutcomeAccessError):
        _campaign(provider_world, tmp_path)
    falls = _jsonl(tmp_path / "fallbacks.jsonl")
    assert [f["kind"] for f in falls] == ["outcome_access"]
    # the analysis stopped at the refused call: no later stage of that round was asked
    stages = [c["stage"] for c in _jsonl(tmp_path / "llm_calls.jsonl")]
    assert stages[-1] == "analysis" and "assemble" not in stages
    assert not (tmp_path / "rounds.jsonl").exists()


# -- the prompt leak scan ----------------------------------------------------------------------------

def toy_scanner(world, toy_store) -> LeakScanner:  # noqa: F811
    labels = pd.read_parquet(world["tmp"] / "labels.parquet")
    drugs = toy_store.drugs
    terms = {d: [n, s] for d, n, s in drugs[["drug_id", "preferred_name", "source_ids"]].itertuples(index=False)}
    cells = toy_store.cells
    heldout = cells.loc[cells["split"] != "selectable", "cellosaurus_ac"]
    return LeakScanner(terms, dict(zip(cells.cellosaurus_ac, cells.cellosaurus_name)), labels, heldout)


def _unrevealed(world, reveals: pd.DataFrame):
    labels = pd.read_parquet(world["tmp"] / "labels.parquet")
    seen = set(map(tuple, reveals[KEY].astype(str).to_numpy()))
    selectable = world["pool"].loc[world["pool"].split == "selectable", KEY]
    row = next(r for r in selectable.itertuples(index=False) if tuple(r) not in seen)
    return row, float(labels.set_index(KEY).loc[tuple(row), "y_syn"])


def test_the_scan_passes_a_clean_run_and_catches_a_leak_planted_in_a_prompt_or_a_tool(provider_world, toy_store,
                                                                                     tmp_path):  # noqa: F811
    out = tmp_path / "run"
    _, reveals = _campaign(provider_world, out)
    revealed = {tuple(map(str, k)): int(r) for *k, r in reveals[[*KEY, "round"]].itertuples(index=False)}
    scanner = toy_scanner(provider_world, toy_store)
    clean = agent_scan.scan_folder(out, scanner, revealed=revealed)
    assert clean.n_prompts > 0 and clean.n_tool_calls > 0
    assert clean.flagged == 0, clean.lines()
    # the prompts do quote revealed values (results, surprises): the exemption is doing work
    strict = scanner.scan(agent_scan.prompt_records(out / "prompts.jsonl"), None)
    assert strict, "no revealed value in any prompt: the prompt scan would be testing nothing"

    (a, b, c), y = _unrevealed(provider_world, reveals)
    name = dict(zip(toy_store.drugs.drug_id, toy_store.drugs.preferred_name))
    line = toy_store.line_name(c)
    planted = f"{name[a]} + {name[b]} in {line}: measured {y:.2f}"
    with (out / "prompts.jsonl").open("a") as f:
        f.write(json.dumps({"round": 1, "stage": "explore", "attempt": 1, "system": "", "user": planted}) + "\n")
    hit = agent_scan.scan_folder(out, scanner, revealed=revealed)
    assert [(x.tool, x.drug_a, x.drug_b, x.cellosaurus_ac) for x in hit.findings] == [("prompt:explore", a, b, c)]
    with (out / "tool_calls.jsonl").open("a") as f:
        f.write(json.dumps({"tool": "get_history", "round": 1, "args": {}, "ok": True, "summary": planted,
                            "evidence": None}) + "\n")
    hit = agent_scan.scan_folder(out, scanner, revealed=revealed)
    assert {x.tool for x in hit.findings} == {"prompt:explore", "get_history"}


def test_a_heldout_line_in_a_prompt_is_flagged(provider_world, toy_store, tmp_path):  # noqa: F811
    out = tmp_path / "run"
    _, reveals = _campaign(provider_world, out, budget=16)
    with (out / "prompts.jsonl").open("a") as f:
        f.write(json.dumps({"round": 1, "stage": "assemble", "system": "", "user": "try LINE-6 next"}) + "\n")
    rep = agent_scan.scan_folder(out, toy_scanner(provider_world, toy_store), revealed={})
    assert [m.cellosaurus_ac for m in rep.heldout] == ["CVCL_06"]


def test_a_heldout_line_the_model_wrote_earlier_is_reported_not_flagged(provider_world, toy_store,
                                                                       tmp_path):  # noqa: F811
    """H55: a prompt echoing a held-out name from the model's own earlier text is not a leak; a name in
    a round's opening prompt with no earlier model text, or in a tool output, still is."""
    out = tmp_path / "run"
    _campaign(provider_world, out, budget=16)
    scanner = toy_scanner(provider_world, toy_store)
    with (out / "picks.jsonl").open("a") as f:  # the model's pick reason in round 1 names the line
        f.write(json.dumps({"round": 1, "source": "llm", "reason": "LINE-6 should respond"}) + "\n")
    with (out / "prompts.jsonl").open("a") as f:
        f.write(json.dumps({"round": 2, "stage": "explore", "system": "", "user": "h1 says LINE-6 responds"}) + "\n")
    rep = agent_scan.scan_folder(out, scanner, revealed={})
    assert rep.heldout == [] and [m.cellosaurus_ac for m in rep.heldout_model] == ["CVCL_06"]

    # the same name in round 1's opening prompt: nothing the model wrote before it -> flagged
    with (out / "prompts.jsonl").open("a") as f:
        f.write(json.dumps({"round": 1, "stage": "explore", "system": "", "user": "LINE-6 looks good"}) + "\n")
    rep = agent_scan.scan_folder(out, scanner, revealed={})
    assert [(m.tool, m.cellosaurus_ac) for m in rep.heldout] == [("prompt:explore", "CVCL_06")]

    # a tool output never counts as the model's echo
    with (out / "tool_calls.jsonl").open("a") as f:
        f.write(json.dumps({"tool": "get_history", "round": 2, "args": {}, "ok": True,
                            "summary": "LINE-6: 3 results", "evidence": None}) + "\n")
    rep = agent_scan.scan_folder(out, scanner, revealed={})
    assert {m.tool for m in rep.heldout} == {"prompt:explore", "get_history"}


def test_a_heldout_line_at_the_start_of_a_line_is_flagged(provider_world, toy_store, tmp_path):  # noqa: F811
    """The scan once matched names in `json.dumps` text, where a newline prints as `\\n`: a name at the
    start of a line followed an `n` and missed the word boundary. Prompts and tool outputs alike."""
    out = tmp_path / "run"
    _campaign(provider_world, out, budget=16)
    with (out / "prompts.jsonl").open("a") as f:
        f.write(json.dumps({"round": 1, "stage": "assemble", "system": "", "user": "rows:\nLINE-6 (x): 3"}) + "\n")
    with (out / "tool_calls.jsonl").open("a") as f:
        f.write(json.dumps({"tool": "get_history", "round": 1, "args": {}, "ok": True,
                            "summary": "results\nLINE-6: 2", "evidence": {"LINE-6": 1}}) + "\n")
    rep = agent_scan.scan_folder(out, toy_scanner(provider_world, toy_store), revealed={})
    assert sorted(m.tool for m in rep.heldout) == ["get_history", "prompt:assemble"]
