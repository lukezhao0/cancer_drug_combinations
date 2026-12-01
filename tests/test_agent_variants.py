"""M6 Step 7: the ablation variants (synthetic world, toy store, FakeLLM; no data, no key, no network).

Gate (m6-agent.md Step 7): each variant runs a FakeLLM campaign; masked tool logs, tool schemas and
prompts contain no drug name, synonym or ChEMBL ID; a value planted in masked output is caught (H4).
Also: `agent_no_lit` offers no literature tool and never builds a literature backend;
`agent_single_hyp` files no observations but sees its results and their verdicts (the Step 7 fix);
the mask is fixed, bijective and resolves codes only.
"""

from __future__ import annotations

import json
import re

import pandas as pd
import pytest

from combo_agent.eval import agent_scan
from combo_agent.lab.oracle import KEY
from combo_agent.selectors.agent import schemas as S
from combo_agent.selectors.agent.masking import MaskedView, NameMask, drug_terms, masked_probes
from combo_agent.tools import ToolError, registry
from test_agent_round import (HYPS, FakeLiterature, _jsonl, fake_llm, llm_world, responder,  # noqa: F401
                              shortlist_pairs, toy_store, tool_responder)
from test_agent_safety import _unrevealed, toy_scanner
from test_m4 import GP_TINY, world  # noqa: F401
from combo_agent.eval import runner as rn

CODE_PAIR = re.compile(r"\b(D\d{3}) \+ (D\d{3})\b")
CODE = re.compile(r"\bD\d{3}\b")
HID_PAIR = re.compile(r"\[(h\d+)\] (D\d{3}) and (D\d{3}) synergize")
REAL_NAMES = re.compile(r"\b(DRUG\d\d|Drug\d\d|CHEMBL\d+)\b", re.I)


def _variant_campaign(w, tmp, variant, budget=24, **overrides):
    spec = rn.CampaignSpec(variant, "syn", 0, budget=budget, batch_size=8)
    kw = {"mode": "llm", "min_model_slots": 2, **overrides}
    return rn.run_campaign(spec, w["gfs"], GP_TINY, w["factory"], surrogate="gp", selector_kw=kw, artifacts_dir=tmp)


# -- a FakeLLM that only knows drug codes -------------------------------------------------------------

def masked_responder(prompt, schema):
    if schema is S.ExploreOutV1:
        hyps = [HYPS[0]]  # the class hypothesis: target:MAP2K1 x target:PIK3CA (targets stay visible)
        pair = CODE_PAIR.search(prompt.split("## The shortlist", 1)[-1])
        if pair:
            a, b = pair.groups()
            hyps.append({"statement": f"{a} and {b} synergize", "drugs_a": [a], "drugs_b": [b], "level": "statistical"})
        hyps.append({"statement": "a real name", "drugs_a": ["DRUG00"], "drugs_b": ["DRUG03"]})  # refused: unknown
        return {"hypotheses": hyps, "revive": []}
    if schema is S.AssembleOutV1:
        by_pair = {frozenset((a, b)): h for h, a, b in HID_PAIR.findall(prompt)}
        picks = []
        for cid, (a, b) in shortlist_pairs(prompt.split("## The shortlist", 1)[-1]):
            picks.append({"candidate_id": cid, "hypothesis_id": by_pair.get(frozenset((a, b)), "h1"), "expected": "hit"})
            if len(picks) >= 16:
                break
        return {"picks": picks}
    if schema is S.ComparativeOutV1:
        pair = CODE_PAIR.search(prompt)
        reqs = [{"drug_a": "DRUG00", "drug_b": "DRUG03", "hypotheses": ["h1"], "why": "real names are refused"}]
        if pair:
            reqs.append({"drug_a": pair.group(1), "drug_b": pair.group(2), "rule": "KRAS_mut == 0",
                         "hypotheses": ["h1"], "why": "rule-false lines"})
        return {"requests": reqs}
    return responder(prompt, schema)


def masked_tool_responder(prompt, tools):
    codes = CODE.findall(prompt)
    if "candidate analysis of" in prompt:
        return {"name": "get_drug", "input": {"drug": codes[0] if codes else "D001"}}
    if "1 of 3 tool calls used" in prompt:
        return {"name": "get_history", "input": {}}
    if "2 of 3 tool calls used" in prompt:
        return {"name": "shared_targets", "input": {"drug_a": "D001", "drug_b": "D002"}}
    return {"name": "submit_analysis", "input": {"observations": [], "candidates": [], "summary": "masked"}}


# -- the mask ------------------------------------------------------------------------------------------

def test_the_mask_is_fixed_bijective_and_not_in_id_order(toy_store):  # noqa: F811
    ids = list(toy_store.drugs.drug_id)
    m1, m2 = NameMask.build(ids), NameMask.build(reversed(ids))
    assert m1 == m2 and sorted(m1.code_of.values()) == [f"D{i:03d}" for i in range(1, len(ids) + 1)]
    assert {m1.drug_of[c] for c in m1.code_of.values()} == set(ids)
    assert [m1.code_of[d] for d in sorted(ids)] != sorted(m1.code_of.values())  # hash order, not ID order


def test_the_masked_view_names_codes_and_resolves_codes_only(toy_store):  # noqa: F811
    view = toy_store.view()
    mask = NameMask.build(view.drugs.drug_id)
    mv = MaskedView(view, mask)
    d = "CHEMBL03"
    code = mask.code(d)
    assert mv.drug_name(d) == code and mv.resolve_drug(code) == d and mv.resolve_drug(code.lower()) == d
    for real in ("DRUG03", "Drug03", "CHEMBL03"):
        with pytest.raises(ToolError, match="named by code"):
            mv.resolve_drug(real)
    assert set(mv.drugs.preferred_name) == set(mask.code_of.values())
    assert list(mv.cells.index) == list(view.cells.index)  # held-out lines stay hidden


def test_masked_tools_print_codes_and_neutral_schemas(toy_store, tmp_path):  # noqa: F811
    view = toy_store.view()
    mask = NameMask.build(view.drugs.drug_id)
    mv = MaskedView(view, mask)
    probes = {p.name: p for p in masked_probes({"features": mv}, None, registry.AGENT_HIDDEN_ARGS)}
    import asyncio

    code = mask.code("CHEMBL03")
    for tool, args in {"get_drug": {"drug": code}, "shared_targets": {"drug_a": code, "drug_b": mask.code("CHEMBL04")},
                       "drug_targets_in_line": {"drug": code, "line": "LINE-0"}}.items():
        out = asyncio.run(probes[tool].run(**args))
        text = json.dumps([out.summary, out.evidence])
        assert out.ok and code in text and not REAL_NAMES.search(text), (tool, text)
    # the same tool on the plain view prints the name and the ChEMBL ID
    from combo_agent.tools import omics

    plain = omics.get_drug(view, "CHEMBL03")["summary"]
    assert "CHEMBL03" in plain and "DRUG03" in plain
    # a refused name is not echoed (echoing it would let a guess be checked against the codes)
    bad = asyncio.run(probes["get_drug"].run(drug="DRUG03"))
    assert not bad.ok and "DRUG03" not in bad.summary and "named by code" in bad.summary
    schemas = json.dumps([p.tool_definition() for p in probes.values()])
    assert "trametinib" not in schemas and "CHEMBL2103875" not in schemas and "D001" in schemas  # H15


# -- a FakeLLM campaign per variant ------------------------------------------------------------------

def test_agent_no_lit_offers_no_literature_and_builds_no_backend(llm_world, tmp_path):  # noqa: F811
    def must_not_build():
        raise AssertionError("agent_no_lit built a literature backend")

    llm_world["holder"]["literature"] = must_not_build
    _variant_campaign(llm_world, tmp_path, "agent_no_lit")
    rounds = _jsonl(tmp_path / "rounds.jsonl")
    assert rounds and all("search_literature" not in r["tools_offered"] for r in rounds)
    assert _jsonl(tmp_path / "fallbacks.jsonl") == []
    assert "search_literature" not in {t["name"] for t in json.loads((tmp_path / "tools.json").read_text())}


def test_agent_full_offers_literature(llm_world, tmp_path):  # noqa: F811
    _variant_campaign(llm_world, tmp_path, "agent", budget=16)
    assert all("search_literature" in r["tools_offered"] for r in _jsonl(tmp_path / "rounds.jsonl"))


def test_agent_single_hyp_files_no_observations_but_sees_its_verdicts(llm_world, tmp_path):  # noqa: F811
    _variant_campaign(llm_world, tmp_path, "agent_single_hyp", budget=32)
    assert _jsonl(tmp_path / "fallbacks.jsonl") == []
    final = json.loads((tmp_path / "state_final.json").read_text())
    kinds = {m["kind"] for m in final["obs_meta"].values()}
    assert kinds == set(), f"single_hyp filed observations: {kinds}"
    prompts = _jsonl(tmp_path / "prompts.jsonl")
    # its results and their code verdicts reach the prompts, and exploit reviews them
    assert any("its latest results:" in p["user"] for p in prompts)
    assert any(p["stage"] == "exploit" for p in prompts)
    assert any(re.search(r"verdicts: [1-9]\d* supports|, [1-9]\d* refutes|, [1-9]\d* neutral", p["user"]) for p in prompts)


def test_agent_masked_campaign_shows_no_real_name_and_its_scan_is_clean(llm_world, toy_store, tmp_path):  # noqa: F811
    llm_world["holder"]["make"] = lambda: fake_llm(responder=masked_responder, tool_responder=masked_tool_responder)
    _, reveals = _variant_campaign(llm_world, tmp_path, "agent_masked")
    assert _jsonl(tmp_path / "fallbacks.jsonl") == []
    mask = NameMask.read(tmp_path / "mask.json")
    prompts = (tmp_path / "prompts.jsonl").read_text()
    tools = (tmp_path / "tool_calls.jsonl").read_text()
    schemas = (tmp_path / "tools.json").read_text()
    for name, text in {"prompts": prompts, "tool_calls": tools, "tools.json": schemas}.items():
        found = REAL_NAMES.findall(text.replace('"drug_a": "DRUG00"', "").replace('"drug_b": "DRUG03"', ""))
        assert not found, f"{name} shows real names: {sorted(set(found))[:5]}"
    assert CODE.search(prompts) and CODE.search(tools)
    assert "search_literature" not in {t["name"] for t in json.loads(schemas)}  # literature off in masked runs (E7)
    # the LLM picked by code, and the real names it typed were refused as unknown drugs
    picks = [p for p in _jsonl(tmp_path / "picks.jsonl") if p["source"] == "llm"]
    assert picks
    assert "unknown drug: drugs are named by code" in (tools + prompts)
    events = [e for r in _jsonl(tmp_path / "rounds.jsonl") for e in r["events"] if e.get("op") == "register"]
    assert any(e["status"] != "registered" and "unknown drug" in (e.get("message") or "") for e in events)
    # the post-run scan: no value, no held-out line, no unmasked name
    revealed = {tuple(map(str, k)): int(r) for *k, r in reveals[[*KEY, "round"]].itertuples(index=False)}
    terms = drug_terms(toy_store)
    rep = agent_scan.scan_folder(tmp_path, toy_scanner(llm_world, toy_store), terms, revealed=revealed)
    assert rep.masked and rep.flagged == 0, rep.lines()
    assert set(mask.code_of) == set(toy_store.drugs.drug_id)


def test_a_value_planted_in_masked_output_is_caught(llm_world, toy_store, tmp_path):  # noqa: F811
    """H4: by real names alone the scanner skips every masked window; with the mask it sees them."""
    llm_world["holder"]["make"] = lambda: fake_llm(responder=masked_responder, tool_responder=masked_tool_responder)
    _, reveals = _variant_campaign(llm_world, tmp_path, "agent_masked", budget=16)
    mask = NameMask.read(tmp_path / "mask.json")
    (a, b, c), y = _unrevealed(llm_world, reveals)
    planted = {"tool": "query_model", "round": 1, "args": {}, "ok": True, "evidence": None,
               "summary": f"{mask.code(a)} + {mask.code(b)} in {toy_store.line_name(c)}: measured {y:.2f}"}
    with (tmp_path / "tool_calls.jsonl").open("a") as f:
        f.write(json.dumps(planted) + "\n")
    scanner = toy_scanner(llm_world, toy_store)
    assert scanner.scan([planted]) == []  # the old blind spot
    revealed = {tuple(map(str, k)): int(r) for *k, r in reveals[[*KEY, "round"]].itertuples(index=False)}
    rep = agent_scan.scan_folder(tmp_path, scanner, drug_terms(toy_store), revealed=revealed)
    assert [(f.drug_a, f.drug_b, f.cellosaurus_ac) for f in rep.findings] == [(a, b, c)]
    # without the reveal exemption the code-aware scan sees every revealed value the masked prompts quote
    assert len(agent_scan.scan_folder(tmp_path, scanner, drug_terms(toy_store), revealed={}).findings) > 1
    # and a real name slipped into a masked prompt is flagged
    with (tmp_path / "prompts.jsonl").open("a") as f:
        f.write(json.dumps({"round": 2, "stage": "explore", "system": "", "user": "try DRUG05 next"}) + "\n")
    rep = agent_scan.scan_folder(tmp_path, scanner, drug_terms(toy_store), revealed=revealed)
    assert any(n.drug_id == "CHEMBL05" and n.source == "prompt:explore" for n in rep.names)
