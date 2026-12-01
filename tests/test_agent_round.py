"""M6 Step 5: the LLM round on FakeLLM (synthetic world, toy feature store, no data, no key).

Gate (m6-agent.md Step 5): a full toy campaign runs end to end in `mode: llm`; every LLM pick cites
a hypothesis live that round; a scripted broken answer causes exactly one fallback round; a replay
is identical. Also: the bo_ucb top-up continued from bo_ucb's own first picks is bo_ucb's batch
(H7), pick validation, results filed with code verdicts and the saved noise std (P4), the per-pair
rule, caps, the analysis recovery call (H12), and (since Step 6) the provider's refusals: an unknown
model, missing credentials, and a literature variant without a literature backend (H29).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sheldon.core.llm import FakeLLM, LLMResult
from sheldon.core.types import Usage

from combo_agent.eval import runner as rn
from combo_agent.lab.oracle import Triplet
from combo_agent.selectors.agent import config as agent_config
from combo_agent.selectors.agent import schemas as S
from combo_agent.selectors.agent import selector as agent_selector
from combo_agent.selectors.agent.assemble import ucb_topup, validate_picks
from combo_agent.selectors.agent.config import make_config
from combo_agent.selectors.agent.round import render
from combo_agent.selectors.base import SelectionContext
from combo_agent.selectors.baselines import UCBSelector
from combo_agent.tools.campaign import IssuedIds
from combo_agent.tools.store import ALLOWED_TABLES, FeatureStore
from test_m4 import GP_TINY, world  # noqa: F401  (world is a pytest fixture)
from combo_agent.models.gp import GPModel

DRUG_GENES = ["MAP2K1", "MAP2K1", "MAP2K1", "PIK3CA", "PIK3CA", "PIK3CA", "EGFR", "EGFR", "", "TOP2A"]
KRAS = [1, 0, 1, 0, 1, 0, 1, 0]
HELDOUT = {"CVCL_06", "CVCL_07"}


@pytest.fixture(scope="module")
def toy_store(tmp_path_factory) -> FeatureStore:
    """A feature store whose drugs and lines are the synthetic world's (test_m4.world)."""
    tmp = tmp_path_factory.mktemp("agent_store")
    acs = [f"CVCL_{i:02d}" for i in range(8)]
    cells = pd.DataFrame({
        "cellosaurus_ac": acs, "cellosaurus_name": [f"LINE-{i}" for i in range(8)],
        "depmap_id": [f"ACH-{i:06d}" for i in range(8)],
        "lineage": ["Lung", "Lung", "Bowel", "Bowel", "Breast", "Breast", "Lung", "Bowel"],
        "primary_disease": "disease", "subtype": "subtype",
        "split": ["heldout" if a in HELDOUT else "selectable" for a in acs], "problematic": None,
        "expression_imputed": 0, "mutation_from_parent": 0, "mut_KRAS": KRAS,
        "cn_MYC": np.linspace(-1, 1, 8), "cn_missing_MYC": 0, "cn_source": "cellminer",
        "expr_EGFR": np.arange(8.0),
    })
    ids = [f"CHEMBL{i:02d}" for i in range(10)]
    drugs = pd.DataFrame({"drug_id": ids, "preferred_name": [f"DRUG{i:02d}" for i in range(10)],
                          "source_ids": [f"Drug{i:02d}" for i in range(10)], "max_phase": 4.0,
                          "target_genes": DRUG_GENES})
    targets = pd.DataFrame({"drug_id": ids, "target_pref_name": [g or "DNA" for g in DRUG_GENES],
                            "target_type": ["SINGLE PROTEIN" if g else "NUCLEIC-ACID" for g in DRUG_GENES],
                            "gene_symbols": DRUG_GENES, "action_type": "INHIBITOR",
                            "mechanism_of_action": [f"{g or 'DNA'} inhibitor" for g in DRUG_GENES]})
    expression = pd.DataFrame({"cellosaurus_ac": acs, "EGFR": np.arange(8.0), "MAP2K1": np.arange(8.0)[::-1]})
    copy_number = pd.DataFrame({"cellosaurus_ac": acs, "MYC": np.linspace(-1, 1, 8)})
    for key, df in {"cells": cells, "drugs": drugs, "drug_targets": targets, "expression": expression,
                    "copy_number": copy_number}.items():
        p = tmp / ALLOWED_TABLES[key]
        p.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(p)
    return FeatureStore(tmp)


# -- a scripted FakeLLM ------------------------------------------------------------------------------

HYPS = [
    {"statement": "MEK plus PI3K inhibition synergizes in KRAS-mutant lines", "drugs_a": ["target:MAP2K1"],
     "drugs_b": ["target:PIK3CA"], "context_rule": "KRAS_mut == 1", "mechanism": "feedback reactivation",
     "level": "mechanistic", "region": "MAPK x PI3K"},
    {"statement": "EGFR inhibitors synergize with DRUG07 and DRUG09", "drugs_a": ["DRUG06"],
     "drugs_b": ["DRUG07", "DRUG09"], "level": "statistical", "region": "EGFR"},
    {"statement": "an invalid hypothesis", "drugs_a": ["NOT-A-DRUG"], "drugs_b": ["DRUG01"]},
]
IDS = re.compile(r"\bC\d{3}\b")
#: the scripted hypotheses' scopes by name (h1 and h2 are registered in this order)
SCOPES = {"h1": {(f"DRUG0{a}", f"DRUG0{b}") for a in (0, 1, 2) for b in (3, 4, 5)},
          "h2": {("DRUG06", "DRUG07"), ("DRUG06", "DRUG09")}}


def shortlist_pairs(text: str):
    """(candidate ID, (drug, drug)) for every row of a rendered shortlist."""
    pair = None
    for line in text.splitlines():
        m = re.match(r"Pair \d+: (\S+) \+ (\S+)", line)
        if m:
            pair = (m.group(1), m.group(2))
        elif (c := IDS.search(line)) and pair:
            yield c.group(0), pair
HIDS = re.compile(r"\[(h\d+)\]")


def responder(prompt: str, schema):
    hids = list(dict.fromkeys(HIDS.findall(prompt)))
    if schema is S.ExploreOutV1:
        return {"hypotheses": HYPS, "revive": []}
    if schema is S.SelectOutV1:
        return {"chosen": hids[:5]}
    if schema is S.ExploitOutV1:
        return {"decisions": [{"hypothesis": h, "op": "keep", "reason": "still testing"} for h in hids]}
    if schema is S.ComparativeOutV1:
        return {"requests": [{"drug_a": "DRUG00", "drug_b": "DRUG03", "rule": "KRAS_mut == 0",
                              "hypotheses": hids[:1], "why": "rule-false lines"}]}
    if schema is S.AssembleOutV1:
        picks = [{"candidate_id": "C999", "hypothesis_id": "h1", "expected": "hit"}]  # never issued
        for cid, (a, b) in shortlist_pairs(prompt.split("## The shortlist", 1)[-1]):
            hid = next((h for h, scope in SCOPES.items() if (a, b) in scope or (b, a) in scope), "h2")
            picks.append({"candidate_id": cid, "hypothesis_id": hid, "expected": "hit"})  # "h2": out of scope
            if len(picks) >= 16:
                break
        return {"picks": picks}
    if schema is S.CriticOutV1:
        return {"flags": [], "revise": False}
    if schema is S.AnalysisOutV1:  # the recovery call
        return {"observations": [], "candidates": IDS.findall(prompt)[:2], "summary": "recovered"}
    return {}


def tool_responder(prompt: str, tools):
    if "candidate analysis of" in prompt:
        return {"name": "resolve", "input": {"drug_a": "DRUG00", "drug_b": "DRUG03"}}
    if "tool calls used" in prompt:
        return {"name": "submit_analysis", "input": {
            "observations": [{"content": "DRUG00 targets MAP2K1 (get_drug)", "kind": "database",
                              "sources": ["get_drug"], "verdicts": [{"hypothesis": "h1", "relation": "supports"}]},
                             {"content": "a paper reports no benefit", "kind": "literature",
                              "verdicts": [{"hypothesis": "h1", "relation": "refutes"}]}],
            "candidates": IDS.findall(prompt)[:3], "summary": "resolved lines of DRUG00 + DRUG03"}}
    return None


def fake_llm(**kw) -> FakeLLM:
    return FakeLLM(responder=kw.pop("responder", responder), tool_responder=kw.pop("tool_responder", tool_responder),
                   model="gemini-3.5-flash-lite", **kw)


class BrokenExplore(FakeLLM):
    """Explore's answer can't be parsed in round `broken_round` (both attempts)."""

    def __init__(self, broken_round: int, **kw):
        super().__init__(responder=responder, tool_responder=tool_responder, model="gemini-3.5-flash-lite", **kw)
        self.broken_round = broken_round

    async def _api_call(self, req, schema):
        if schema is S.ExploreOutV1 and f"# Round {self.broken_round}: explore" in str(req["messages"][-1]["content"]):
            return LLMResult(text="not json", usage=Usage(calls=1, input_tokens=10, output_tokens=2),
                             model=self.model, parsed=None, stop_reason="end_turn",
                             content=[{"type": "text", "text": "not json"}])
        return await super()._api_call(req, schema)


class FakeLiterature:
    """A literature backend with one canned abstract (no network); records the queries."""

    def __init__(self) -> None:
        self.queries: list[str] = []

    def search(self, query: str, k: int = 8) -> dict:
        self.queries.append(query)
        doc = {"pmid": "1", "year": 2020, "journal": "J", "title": "MEK and PI3K", "abstract": "feedback"}
        return {"summary": f"1 abstract(s) for {query!r}.\n[PMID 1, 2020, J] MEK and PI3K\nfeedback", "evidence": [doc]}


@pytest.fixture
def llm_world(world, toy_store, monkeypatch):  # noqa: F811
    """Make run_campaign's agent use the toy store, a FakeLLM factory (`holder["make"]`) and a fake
    literature backend: no data, no key, no network."""
    holder: dict = {"make": fake_llm, "literature": FakeLiterature}
    monkeypatch.setattr(agent_selector, "default_store", lambda: toy_store.view())
    monkeypatch.setattr(agent_selector, "build_llm", lambda cfg: holder["make"]())
    monkeypatch.setattr(agent_selector, "default_literature", lambda d: holder["literature"]())
    return {**world, "holder": holder}


def _campaign(w, tmp: Path, target="syn", seed=0, budget=24, batch=8, rule=None, **overrides):
    spec = rn.CampaignSpec("agent", target, seed, budget=budget, batch_size=batch, max_lines_per_pair=rule)
    kw = {"mode": "llm", "min_model_slots": 2, **overrides}
    rounds, reveals = rn.run_campaign(spec, w["gfs"], GP_TINY, w["factory"], surrogate="gp", selector_kw=kw,
                                      artifacts_dir=tmp)
    return rounds, reveals


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


# -- the top-up (H7) ---------------------------------------------------------------------------------

@pytest.mark.parametrize("rule", [None, 3])
@pytest.mark.parametrize("n_fixed", [0, 2, 4])
def test_topup_from_bo_ucbs_own_first_picks_is_bo_ucbs_batch(world, rule, n_fixed):  # noqa: F811
    o = world["factory"](seed=0, **({"max_lines_per_pair": rule} if rule else {}))
    cand = o.candidate_frame()
    m = GPModel(world["gfs"], seed=1, **GP_TINY).fit(o.history())
    ctx = SelectionContext(cand, o.history(), m, m.predict(cand), dict(o.thresholds), max_lines_per_pair=rule)
    full = UCBSelector().select(ctx, 12, "syn", np.random.default_rng(0))
    assert full[:n_fixed] + ucb_topup(ctx, "syn", full[:n_fixed], 12) == full


def test_topup_avoids_the_pairs_the_llm_filled_under_the_rule(world):  # noqa: F811
    o = world["factory"](seed=0, max_lines_per_pair=3)
    cand = o.candidate_frame()
    m = GPModel(world["gfs"], seed=1, **GP_TINY).fit(o.history())
    ctx = SelectionContext(cand, o.history(), m, m.predict(cand), dict(o.thresholds), max_lines_per_pair=3)
    a, b = cand.iloc[0][["drug_a", "drug_b"]]
    rows = cand[(cand.drug_a == a) & (cand.drug_b == b)]
    tested = sum((r.triplet.drug_a, r.triplet.drug_b) == (a, b) for r in o.history())
    fixed = [Triplet(*x) for x in rows[["drug_a", "drug_b", "cellosaurus_ac"]].astype(str).to_numpy()[:3 - tested]]
    more = ucb_topup(ctx, "syn", fixed, 10)
    assert len(more) == 10 - len(fixed) and not set(more) & set(fixed)
    assert all((t.drug_a, t.drug_b) != (a, b) for t in more)  # the pair is full


# -- pick validation ---------------------------------------------------------------------------------

def test_validate_picks_refuses_each_bad_pick_with_a_reason(world):  # noqa: F811
    o = world["factory"](seed=0, max_lines_per_pair=3)
    cand = o.candidate_frame()
    ctx = SelectionContext(cand, o.history(), None, None, dict(o.thresholds), max_lines_per_pair=3)
    keys = cand[["drug_a", "drug_b", "cellosaurus_ac"]].astype(str)
    one_per_pair = [Triplet(*x) for x in keys.drop_duplicates(["drug_a", "drug_b"]).to_numpy()[:10]]
    tested = pd.Series([(r.triplet.drug_a, r.triplet.drug_b) for r in o.history()]).value_counts()
    # a pair with all 3 of its lines still free, and its untested lines
    free = next(p for p in keys.groupby(["drug_a", "drug_b"]).groups if tested.get(p, 0) == 0)
    free_lines = [Triplet(*x) for x in keys[(keys.drug_a == free[0]) & (keys.drug_b == free[1])].to_numpy()[:4]]
    ids = IssuedIds(1)
    cid = [ids.issue(t) for t in one_per_pair]
    fid = [ids.issue(t) for t in free_lines]
    P = S.PickProposal
    props = [P(candidate_id=cid[0], hypothesis_id="h1"), P(candidate_id=cid[0], hypothesis_id="h1"),
             P(candidate_id="C777", hypothesis_id="h1"), P(candidate_id=cid[1], hypothesis_id="h9"),
             P(candidate_id=cid[2], hypothesis_id="h1", expected="maybe"),
             P(candidate_id=cid[9], hypothesis_id="h1"),  # already in the batch (taken)
             *[P(candidate_id=c, hypothesis_id="h2") for c in cid[3:9]],  # 6 picks for h2, cap 4
             *[P(candidate_id=c, hypothesis_id="h3") for c in fid]]  # 4 lines of a pair allowed 3
    ok, bad = validate_picks(props, ids=ids, ctx=ctx, taken=[one_per_pair[9]],
                             is_live=lambda h: h in ("h1", "h2", "h3"), slots=12, max_per_hypothesis=4)
    reasons = [r.reason for r in bad]
    assert ok[0][1] == one_per_pair[0]
    assert reasons[:5] == ["already in the batch", "ID not issued this round", "hypothesis h9 is not live",
                           "expected must be one of hit, above_median, below_median", "already in the batch"]
    assert sum(p.hypothesis_id == "h2" for p, _ in ok) == 4
    assert reasons.count("h2 already has 4 picks this round") == 2
    assert [t for p, t in ok if p.hypothesis_id == "h3"] == free_lines[:3]
    assert reasons[-1] == "its drug pair has no lines left under the per-pair rule"
    # scope: a pick whose pair the cited hypothesis does not cover is refused
    in_h1 = {(one_per_pair[0].drug_a, one_per_pair[0].drug_b)}
    ok3, bad3 = validate_picks(props[:1] + [P(candidate_id=cid[3], hypothesis_id="h1")], ids=ids, ctx=ctx,
                               taken=[], is_live=lambda h: True, slots=12, max_per_hypothesis=4,
                               in_scope=lambda h, t: (t.drug_a, t.drug_b) in in_h1)
    assert len(ok3) == 1 and bad3[0].reason == "its drug pair is not in the scope of h1"
    # slots: the 9th valid pick is refused
    ok2, bad2 = validate_picks(props, ids=ids, ctx=ctx, taken=[], is_live=lambda h: True, slots=2,
                               max_per_hypothesis=4)
    assert len(ok2) == 2 and any("only 2 LLM slots" in r.reason for r in bad2)


# -- prompts -----------------------------------------------------------------------------------------

def test_prompts_render_and_state_the_scores_the_rule_and_the_no_skill_rate():
    common = dict(batch_size=16, target_label="synergy", threshold="9.30", rule=5, model_slots=4, llm_slots=12,
                  median="0.4", basis="residual", z="1", no_skill_pct=17, round=3, masked=False,
                  chance="A hypothesis with no real insight collects results by chance (about 17% supporting and "
                         "as many refuting results).", needs_pmid=False, kind_matches_tools=False, literature=True,
                  observation_space=True)
    p = render("select_v1", **common, status="s", live="l", k=5)
    assert "codes" not in p.system
    assert "Drugs are named by codes" in render("select_v1", **{**common, "masked": True}, status="s", live="l", k=5).system
    assert "capped3" in p.system and "Confirmed pairs" in p.system and "at most 5 cell lines" in p.system
    assert "17% supporting" in p.system and "at or above 9.30" in p.system
    for basis in ("absolute", "agree", "per_expectation"):
        assert "Verdicts" in render("select_v1", **{**common, "basis": basis}, status="s", live="l", k=5).system
    assert agent_config.prompt_sources_digest() != ""


# -- the toy campaign --------------------------------------------------------------------------------

def test_toy_campaign_runs_end_to_end_and_every_llm_pick_cites_a_live_hypothesis(llm_world, tmp_path):
    rounds, reveals = _campaign(llm_world, tmp_path)
    assert len(reveals[reveals["round"] > 0]) == 24
    assert _jsonl(tmp_path / "fallbacks.jsonl") == []
    picks = _jsonl(tmp_path / "picks.jsonl")
    summary = _jsonl(tmp_path / "rounds.jsonl")
    assert [s["round"] for s in summary] == [1, 2, 3]
    llm_picks = [p for p in picks if p["source"] == "llm"]
    assert llm_picks and all(s["n_model"] == 2 for s in summary)
    assert all(s["n_model"] + s["n_llm"] + s["n_topup"] == 8 for s in summary)
    # each LLM pick cites a hypothesis that was live when the batch was assembled
    final = json.loads((tmp_path / "state_final.json").read_text())
    status = {h["id"]: h for h in final["state"]["hypotheses"].values()} if isinstance(
        final["state"]["hypotheses"], dict) else {h["id"]: h for h in final["state"]["hypotheses"]}
    assert {p["hypothesis_id"] for p in llm_picks} <= set(status)
    assert all(p["candidate_id"] and p["expected"] == "hit" for p in llm_picks)
    # the invalid hypothesis and the never-issued ID were refused, with reasons
    assert any(r["reason"] == "ID not issued this round" for s in summary for r in s["refusals"])
    assert any(r["reason"].startswith("its drug pair is not in the scope") for s in summary for r in s["refusals"])
    # every LLM pick's pair is in its hypothesis' scope
    names = {f"CHEMBL{i:02d}": f"DRUG{i:02d}" for i in range(10)}
    assert all((names[p["drug_a"]], names[p["drug_b"]]) in SCOPES[p["hypothesis_id"]] for p in llm_picks)
    assert any(e["op"] == "register" and e["status"] == "invalid" for s in summary for e in s["events"])
    # the picks are the revealed experiments, in order
    paid = reveals[reveals["round"] > 0]
    assert [(p["drug_a"], p["drug_b"], p["cellosaurus_ac"]) for p in picks] == list(
        paid[["drug_a", "drug_b", "cellosaurus_ac"]].itertuples(index=False, name=None))
    # predictions frozen at registration (H6): one per pair of the rule-bearing hypothesis
    assert len(final["predictions"]) == 9 and {p["rule"] for p in final["predictions"]} == {"KRAS_mut == 1"}
    # tool calls are logged with their round; held-out lines never appear in prompts or tool output
    tools = _jsonl(tmp_path / "tool_calls.jsonl")
    assert tools and all("round" in t for t in tools)
    prompts = (tmp_path / "prompts.jsonl").read_text()
    assert "LINE-6" not in prompts and "LINE-7" not in prompts
    assert "LINE-6" not in json.dumps(tools) and "LINE-7" not in json.dumps(tools)
    assert "run_python" not in json.dumps(summary[0]["tools_offered"])
    calls = _jsonl(tmp_path / "llm_calls.jsonl")
    assert {c["stage"] for c in calls} >= {"explore", "select", "analysis", "comparative", "assemble", "critic"}
    assert "exploit" in {c["stage"] for c in calls}


def test_results_of_llm_picks_are_filed_with_both_verdicts_and_the_noise_std(llm_world, tmp_path):
    _campaign(llm_world, tmp_path)
    snap = json.loads((tmp_path / "state_r02.json").read_text())
    results = [m for m in snap["obs_meta"].values() if m["kind"] == "result"]
    picks = [p for p in _jsonl(tmp_path / "picks.jsonl") if p["source"] == "llm" and p["round"] == 1]
    assert len(results) == len(picks) > 0
    for m in results:
        assert m["saved"]["noise_std"] is not None and m["saved"]["noise_std"] > 0
        (v,) = m["verdicts"]
        assert v["filed"] == v["residual"] and v["absolute"] in ("supports", "refutes", "neutral")
    # literature can't refute: the scripted refutes was filed as neutral, with a note
    lit = [m for m in snap["obs_meta"].values() if m["kind"] == "literature"]
    assert lit and all(any("can't refute" in n for n in m["notes"]) for m in lit)


def test_a_broken_answer_causes_exactly_one_fallback_round(llm_world, tmp_path):
    llm_world["holder"]["make"] = lambda: BrokenExplore(broken_round=2)
    _campaign(llm_world, tmp_path)
    fb = _jsonl(tmp_path / "fallbacks.jsonl")
    assert [(f["round"], f["kind"]) for f in fb] == [(2, "stage_failed")]
    picks = _jsonl(tmp_path / "picks.jsonl")
    assert {p["source"] for p in picks if p["round"] == 2} == {"fallback"}
    assert "llm" in {p["source"] for p in picks if p["round"] == 3}
    # the memory went back to its state before round 2's LLM work: round 2 registered nothing new
    s2, s3 = (json.loads((tmp_path / f"state_r0{i}.json").read_text()) for i in (2, 3))
    assert len(s3["specs"]) == len(s2["specs"])


def test_fallback_rounds_are_bo_ucb_rounds(llm_world, tmp_path, world):  # noqa: F811
    """With every round capped, the agent's campaign is the bo_ucb campaign."""
    _, rv_agent = _campaign(llm_world, tmp_path / "a", caps={"calls_round": 1})
    fb = _jsonl(tmp_path / "a" / "fallbacks.jsonl")
    assert [f["kind"] for f in fb] == ["round_cap"] * 3
    spec = rn.CampaignSpec("bo_ucb", "syn", 0, budget=24, batch_size=8)
    _, rv_ucb = rn.run_campaign(spec, world["gfs"], GP_TINY, world["factory"], surrogate="gp")
    cols = ["round", "drug_a", "drug_b", "cellosaurus_ac"]
    pd.testing.assert_frame_equal(rv_agent[cols].reset_index(drop=True), rv_ucb[cols].reset_index(drop=True))


def test_replay_is_identical(llm_world, tmp_path):
    _, rv1 = _campaign(llm_world, tmp_path / "a")
    _, rv2 = _campaign(llm_world, tmp_path / "b")
    pd.testing.assert_frame_equal(rv1.drop(columns="run_id"), rv2.drop(columns="run_id"))
    for name in ("picks.jsonl", "prompts.jsonl", "tool_calls.jsonl", "rounds.jsonl"):
        a = (tmp_path / "a" / name).read_text()
        b = (tmp_path / "b" / name).read_text()
        if name == "rounds.jsonl":  # spend is identical too, but compare without float formatting noise
            a, b = [[{k: v for k, v in json.loads(x).items()} for x in t.splitlines()] for t in (a, b)]
        assert a == b, name


def test_the_per_pair_rule_holds_for_the_agents_batches(llm_world, tmp_path):
    _, reveals = _campaign(llm_world, tmp_path, rule=3, budget=40)
    per_pair = reveals.groupby(["drug_a", "drug_b"]).size()
    assert per_pair.max() <= 3
    assert _jsonl(tmp_path / "fallbacks.jsonl") == []


def test_an_analysis_without_its_submit_call_gets_one_recovery_call(llm_world, tmp_path):
    llm_world["holder"]["make"] = lambda: fake_llm(
        tool_responder=lambda prompt, tools: {"name": "get_history", "input": {}})  # never submits
    _campaign(llm_world, tmp_path, budget=8)
    calls = _jsonl(tmp_path / "llm_calls.jsonl")
    n_analysis_turns = sum(c["stage"] == "analysis" for c in calls)
    n_recovery = sum(c["stage"] == "analysis_recovery" for c in calls)
    summary = _jsonl(tmp_path / "rounds.jsonl")
    assert n_recovery == summary[0]["n_chosen"] > 0
    assert n_analysis_turns == n_recovery * make_config("agent").max_calls_per_analysis
    assert _jsonl(tmp_path / "fallbacks.jsonl") == []


def test_the_provider_refuses_an_unknown_model_and_missing_credentials(monkeypatch, tmp_path):
    from combo_agent.selectors.agent import llm as agent_llm

    with pytest.raises(ValueError, match="price table"):
        agent_llm.build_llm("some-new-model", 0.0, env_file=tmp_path / "none.env")
    for k in ("OPENAI_BASE_URL", "OPENAI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(RuntimeError, match="OPENAI_BASE_URL"):
        agent_llm.build_llm("gemini-3.5-flash-lite", 0.0, env_file=tmp_path / "none.env")


def test_a_literature_variant_without_a_backend_stops_the_campaign(llm_world, tmp_path):
    """H29: `agent` with no literature backend would silently be agent_no_lit."""
    def no_backend():
        raise ValueError("no literature backend in this test")

    llm_world["holder"]["literature"] = no_backend
    with pytest.raises(ValueError, match="no literature backend"):
        _campaign(llm_world, tmp_path, budget=16)
    assert not (tmp_path / "rounds.jsonl").exists()


def test_skeleton_mode_is_unchanged_by_the_llm_code(world, tmp_path):  # noqa: F811
    """mode: ucb still writes no LLM artifacts and never builds a store or an LLM."""
    spec = rn.CampaignSpec("agent", "syn", 0, budget=16, batch_size=8)
    rn.run_campaign(spec, world["gfs"], GP_TINY, world["factory"], surrogate="gp", artifacts_dir=tmp_path)
    assert not (tmp_path / "rounds.jsonl").exists() and not (tmp_path / "prompts.jsonl").exists()
    assert {p["source"] for p in _jsonl(tmp_path / "picks.jsonl")} == {"model"}
