"""M6 Step 3: the campaign tools, the agent's store view (held-out lines hidden, A5) and the
reveal-aware leak scan. No LLM.

Unit tests use the toy feature store from test_tools.py and a hand-made round context. The
integration test (COMBO_INTEGRATION=1) makes 100 random tool calls on the real data and scans them.
"""

from __future__ import annotations

import asyncio
import json
import os
import re

import numpy as np
import pandas as pd
import pytest

from combo_agent.eval.leak_scan import LeakScanner, read_reveals, reveals_for
from combo_agent.lab.oracle import KEY, Result, Triplet
from combo_agent.models.prediction import Prediction
from combo_agent.tools import ToolError, campaign, omics, registry
from combo_agent.tools import probes as tool_probes
from combo_agent.tools.campaign import IssuedIds, RoundView
from combo_agent.selectors.base import SelectionContext
from test_tools import store  # noqa: F401  (pytest fixture: the toy FeatureStore)

THR = {"y_syn": 10.0, "y_inh": 60.0}
SELECTABLE = ["CVCL_2", "CVCL_3", "CVCL_4", "CVCL_5", "CVCL_6", "CVCL_7"]


def _r(a, b, c, syn, inh, rnd, reps=1):
    return Result(Triplet(a, b, c), syn, inh, float("nan") if reps == 1 else 1.0, float("nan"), reps, rnd)


HISTORY = [
    _r("CHEMBL1", "CHEMBL2", "CVCL_2", 12.345, 70.04, 0),
    _r("CHEMBL1", "CHEMBL2", "CVCL_3", -3.21, 20.5, 1, reps=3),
    *[_r("CHEMBL2", "CHEMBL3", c, 5.0 + i, 61.0 + i, 2) for i, c in enumerate(SELECTABLE)],  # pair fully tested
]


def toy_view(store, history=HISTORY, issued=None, target="syn"):
    """Untested selectable experiments of the toy store, with predictions that rise with line number."""
    tested = {tuple(r.triplet) for r in history}
    rows = [(a, b, c) for a, b in (("CHEMBL1", "CHEMBL2"), ("CHEMBL1", "CHEMBL3"), ("CHEMBL2", "CHEMBL3"))
            for c in SELECTABLE if (a, b, c) not in tested]
    cand = pd.DataFrame(rows, columns=KEY).assign(split="selectable")
    n = len(cand)
    line_no = cand.cellosaurus_ac.str[-1].astype(int).to_numpy()
    pred = Prediction(mean_syn=line_no * 2.0 - 0.4, std_syn=np.full(n, 3.3), mean_inh=40.0 + line_no,
                      std_inh=np.full(n, 6.6))
    ctx = SelectionContext(cand, list(history), None, pred, THR)
    return RoundView(ctx, store.view(), issued or IssuedIds(3), target)


def _decimals(text):
    """Numbers with a decimal point, ignoring the printed public thresholds."""
    return [m for m in re.findall(r"-?\d+\.\d+", text) if m not in ("10.00", "60.00")]


# -- the store view (A5) ----------------------------------------------------------------------------

def test_view_hides_heldout_lines_from_every_tool(store):
    view = store.view()
    assert list(view.cells.index) == SELECTABLE and "split" not in view.cells.columns
    assert "split" in store.cells.columns and len(store.cells) == 7  # the full store is unchanged
    with pytest.raises(ToolError, match="unknown cell line") as held:
        view.resolve_line("A-549")
    with pytest.raises(ToolError, match="unknown cell line") as absent:
        view.resolve_line("HeLa")
    # the message echoes the typed name; its suggestions come from selectable lines only
    assert "A-549" not in str(held.value).replace("'A-549'", "") and "A-549" not in str(absent.value)
    for out in (omics.find_lines(view, "KRAS_mut == 1"), omics.find_lines(view, "lineage == Lung"),
                omics.gene_expression(view, "EGFR"), omics.get_cell(view, "NCI-H23")):
        text = json.dumps(out)
        assert "A-549" not in text and "CVCL_1\"" not in text and "CVCL_1 " not in text
        assert "split" not in text and "heldout" not in text
    # tertiles are cut over the selectable lines only (M7 must reuse these cut-points)
    lines = omics.gene_expression(view, "EGFR", lines=["NCI-H23", "SR"])["evidence"]
    assert [r["tertile"] for r in lines] == ["high", "low"]
    with pytest.raises(ToolError, match="split is not available"):
        omics.find_lines(view, "KRAS_mut == 1", split="heldout")


def test_full_store_tools_still_show_the_split(store):
    assert "split = heldout" in omics.get_cell(store, "A-549")["summary"]
    assert omics.find_lines(store, "KRAS_mut == 1")["evidence"][1]["lines"][0]["split"] in ("heldout", "selectable")


def test_agent_tool_specs_take_no_split_and_name_no_heldout_line(store):
    v = toy_view(store)
    specs = registry.offered({"features": v.store, "model": v, "oracle": v}, hide_args=registry.AGENT_HIDDEN_ARGS)
    assert [t.name for t in specs] == ["get_drug", "get_cell", "find_lines", "gene_expression",
                                       "drug_targets_in_line", "shared_targets", "query_model", "resolve",
                                       "get_history"]
    find = next(t for t in specs if t.name == "find_lines")
    assert "split" not in find.properties and "split" not in json.dumps(find.input_schema)
    assert "split" in next(t for t in registry.TOOLS if t.name == "find_lines").properties  # registry unchanged
    schema = json.dumps([t.input_schema for t in specs] + [t.description for t in specs])
    assert "A-549" not in schema and "CVCL_0023" not in schema


# -- query_model --------------------------------------------------------------------------------------

def test_query_model_prints_integer_predictions_best_first(store):
    v = toy_view(store)
    out = campaign.query_model(v, "trametinib", "cisplatin")
    s = out["summary"]
    assert "6 untested line(s)" in s and "already have results" not in s
    rows = [ln for ln in s.splitlines() if ln.startswith("- ")]
    assert rows[0].startswith("- SR (Lymphoid): synergy 14 ± 3") and rows[-1].startswith("- NCI-H23")
    assert "killing 47 ± 7" in rows[0] and "P(hit)" in rows[0]
    assert _decimals(json.dumps(out)) == []
    assert out["evidence"] == [{"pair": ["CHEMBL1", "CHEMBL3"], "rule": None, "n_lines": 6, "target": "synergy",
                                "best_line": "SR", "best_mean": 14, "best_std": 3, "best_p_hit": "86%"}]


def test_query_model_rule_tested_note_and_errors(store):
    v = toy_view(store)
    s = campaign.query_model(v, "CHEMBL2", "TRAMETINIB", rule="KRAS_mut == 1")["summary"]
    # KRAS-mutant selectable lines: NCI-H23 (tested) and HCT 116 (tested) -> none left
    assert "0 untested line(s)" in s and "2 line(s) of this pair already have results" in s
    s = campaign.query_model(v, "trametinib", "gefitinib", rule="lineage == Breast")["summary"]
    assert "2 untested line(s)" in s and "MCF-7" in s and "T-47D" in s
    assert "0 untested" in campaign.query_model(v, "gefitinib", "cisplatin")["summary"]  # fully tested pair
    with pytest.raises(ToolError, match="same drug"):
        campaign.query_model(v, "trametinib", "GSK1120212")
    with pytest.raises(ToolError, match="unknown drug"):
        campaign.query_model(v, "trametinib", "aspirin")
    with pytest.raises(ToolError, match="at most 2 terms"):
        campaign.query_model(v, "trametinib", "gefitinib", rule="KRAS_mut == 1 and PTEN_mut == 0 and MYC_gain == 1")


def test_query_model_refuses_a_pair_outside_the_screen(store):
    one_pair = [r for r in HISTORY if (r.triplet.drug_a, r.triplet.drug_b) != ("CHEMBL2", "CHEMBL3")]
    v = toy_view(store, history=one_pair)
    ctx = v.ctx
    keep = ~((ctx.candidates.drug_a == "CHEMBL2") & (ctx.candidates.drug_b == "CHEMBL3")).to_numpy()
    pred = Prediction(*(np.asarray(x)[keep] for x in (ctx.pred.mean_syn, ctx.pred.std_syn,
                                                      ctx.pred.mean_inh, ctx.pred.std_inh)))
    v2 = RoundView(SelectionContext(ctx.candidates[keep].reset_index(drop=True), one_pair, None, pred, THR),
                   v.store, IssuedIds(3), "syn")
    with pytest.raises(ToolError, match="not a pair in this screen"):
        campaign.query_model(v2, "gefitinib", "cisplatin")


# -- resolve ------------------------------------------------------------------------------------------

def test_resolve_issues_ids_for_untested_experiments_and_reuses_shortlist_ids(store):
    ids = IssuedIds(3)
    pre = ids.issue(Triplet("CHEMBL1", "CHEMBL3", "CVCL_7"))  # as if the shortlist had shown it
    v = toy_view(store, issued=ids)
    out = campaign.resolve(v, "cisplatin", "trametinib", rule="lineage == Bowel")
    assert "2 untested experiment(s)" in out["summary"]
    got = out["evidence"][0]["ids"]
    assert len(got) == 2 and pre not in got
    cands = {tuple(t) for t in v.ctx.triplets(np.arange(len(v.ctx.candidates)))}
    assert all(tuple(ids.get(c)) in cands for c in got)
    assert {ids.get(c).cellosaurus_ac for c in got} == {"CVCL_3", "CVCL_4"}
    again = campaign.resolve(v, "trametinib", "cisplatin")
    assert pre in again["evidence"][0]["ids"] and len(ids) == 6
    assert _decimals(json.dumps(again)) == []
    assert campaign.resolve(v, "gefitinib", "cisplatin")["evidence"][0]["ids"] == []


# -- get_history ----------------------------------------------------------------------------------------

def test_get_history_prints_revealed_values_to_one_decimal_and_nothing_about_replicates(store):
    v = toy_view(store)
    out = campaign.get_history(v)
    s = out["summary"]
    # 10.0 is exactly the threshold: a hit, as for the oracle and the runner (`>=`; known issue H7)
    assert s.startswith("8 revealed result(s), over 2 drug pair(s): 2 synergy hit(s) (hit = at or above 10.00)")
    assert "synergy 12.3 (hit), killing 70.0 (hit)" in s and "synergy -3.2, killing 20.5" in s
    assert "synergy 10.0 (hit)" in s
    assert "12.34" not in s and "70.04" not in s
    assert not re.search(r"rep|\bsd\b|std|±", s, flags=re.I)
    rounds = [int(m) for m in re.findall(r"round (\d+):", s)]
    assert rounds == sorted(rounds, reverse=True)
    assert out["evidence"] == [{"n_results": 8, "n_pairs": 2, "n_hits": 2, "target": "synergy"}]
    assert "2 revealed" in campaign.get_history(v, drug="trametinib")["summary"]
    s = campaign.get_history(v, rule="lineage == Lung")["summary"]
    assert s.startswith("2 revealed result(s) in lines where `lineage == Lung`")
    assert "0 revealed" in campaign.get_history(v, drug="trametinib", rule="lineage == Breast")["summary"]
    k = campaign.get_history(toy_view(store, target="inh"))["summary"]
    assert "7 killing hit(s)" in k and "hit = at or above 60.00" in k


def test_get_history_summarises_by_pair_when_long(store):
    many = [_r("CHEMBL1", "CHEMBL2", SELECTABLE[i % 6], 11.0 + i / 10, 50.0, 1 + i // 16) for i in range(70)]
    v = toy_view(store, history=many)
    s = campaign.get_history(v)["summary"]
    assert "Too many to list" in s and len(s.splitlines()) == 3
    assert re.search(r"TRAMETINIB \+ GEFITINIB: 70 line\(s\) tested, 70 hit\(s\); best synergy 17\.9", s)


# -- probes and the log ---------------------------------------------------------------------------------

def test_all_agent_tools_run_as_logged_probes_with_the_round(store, tmp_path):
    v = toy_view(store)
    log = tool_probes.ToolCallLog(tmp_path / "tool_calls.jsonl", round=3)
    probes = {p.name: p for p in tool_probes.as_probes({"features": v.store, "model": v, "oracle": v}, log,
                                                       hide_args=registry.AGENT_HIDDEN_ARGS)}
    assert asyncio.run(probes["query_model"].run(drug_a="trametinib", drug_b="cisplatin")).ok
    assert asyncio.run(probes["resolve"].run(drug_a="trametinib", drug_b="gefitinib", rule=None)).ok
    assert asyncio.run(probes["get_history"].run(drug="gefitinib")).ok
    bad = asyncio.run(probes["get_cell"].run(line="A-549"))
    assert not bad.ok and "unknown cell line" in bad.summary
    log.round = 4
    assert asyncio.run(probes["get_history"].run()).ok
    recs = [json.loads(x) for x in (tmp_path / "tool_calls.jsonl").read_text().splitlines()]
    assert [r["round"] for r in recs] == [3, 3, 3, 3, 4]
    plain = tool_probes.ToolCallLog(tmp_path / "plain.jsonl")
    plain.write("t", {}, True, "s", None)
    assert "round" not in json.loads((tmp_path / "plain.jsonl").read_text())


# -- the reveal-aware leak scan -------------------------------------------------------------------------

def _scanner():
    labels = pd.DataFrame([("CHEMBL1", "CHEMBL2", "CVCL_2", 12.345, 70.04), ("CHEMBL1", "CHEMBL3", "CVCL_7", 4.567, 33.3)],
                          columns=[*KEY, "y_syn", "y_inh"])
    names = {"CVCL_1": "A-549", "CVCL_2": "NCI-H23", "CVCL_7": "SR"}
    return LeakScanner({"CHEMBL1": ["trametinib"], "CHEMBL2": ["gefitinib"], "CHEMBL3": ["cisplatin"]},
                       names, labels, heldout=["CVCL_1"])


def test_revealed_results_are_exempt_only_after_they_were_revealed():
    sc = _scanner()
    revealed = {("CHEMBL1", "CHEMBL2", "CVCL_2"): 2}
    text = "- round 2: TRAMETINIB + GEFITINIB in NCI-H23 (Lung): synergy 12.3 (hit), killing 70.0 (hit)"
    assert sc.scan([{"tool": "get_history", "summary": text, "round": 3}], revealed) == []
    assert len(sc.scan([{"tool": "get_history", "summary": text, "round": 2}], revealed)) == 2  # not yet revealed
    assert len(sc.scan([{"tool": "get_history", "summary": text}], revealed)) == 2  # no round: strict
    assert len(sc.scan([{"tool": "get_history", "summary": text, "round": 3}])) == 2  # no reveals: strict
    planted = {"tool": "query_model", "summary": "TRAMETINIB + CISPLATIN in SR: synergy 4.6", "round": 9}
    assert [f.cellosaurus_ac for f in sc.scan([planted], revealed)] == ["CVCL_7"]


def test_logged_campaign_tools_scan_clean_with_reveals(store, tmp_path):
    v = toy_view(store)
    log = tool_probes.ToolCallLog(tmp_path / "calls.jsonl", round=3)
    for fn, kw in [(campaign.get_history, {}), (campaign.query_model, {"drug_a": "trametinib", "drug_b": "cisplatin"}),
                   (campaign.resolve, {"drug_a": "trametinib", "drug_b": "gefitinib"})]:
        out = fn(v, **kw)
        log.write(fn.__name__, kw, True, out["summary"], out["evidence"])
    recs = [json.loads(x) for x in (tmp_path / "calls.jsonl").read_text().splitlines()]
    revealed = {tuple(r.triplet): r.round for r in HISTORY}
    sc = _scanner()
    assert sc.scan(recs, revealed) == []
    assert sc.scan(recs)  # without the exemption, get_history's revealed values are flagged


def test_heldout_mentions_flag_outputs_but_not_echoed_arguments_or_literature():
    sc = _scanner()
    recs = [
        {"tool": "find_lines", "args": {"rule": "KRAS_mut == 1"}, "summary": "rule_true: A-549 (Lung), SR"},
        {"tool": "get_cell", "args": {"line": "A549"}, "summary": "get_cell could not run: unknown cell line 'A549'"},
        {"tool": "search_literature", "args": {"query": "MEK"}, "summary": "... in A549 cells ..."},
        {"tool": "get_drug", "args": {}, "summary": "fine", "evidence": [{"line": "CVCL_1"}]},
        {"tool": "get_cell", "args": {"line": "SR"}, "summary": "SR (CVCL_7): Lymphoid"},
    ]
    assert [(m.record, m.cellosaurus_ac) for m in sc.heldout_mentions(recs)] == [(0, "CVCL_1"), (3, "CVCL_1")]


def test_reveals_path_of_a_log(tmp_path):
    log = tmp_path / "runs" / "agent__syn__s0.agent" / "tool_calls.jsonl"
    assert reveals_for(log) == tmp_path / "runs" / "agent__syn__s0.reveals.parquet"
    with pytest.raises(ValueError):
        reveals_for(tmp_path / "tool_calls.jsonl")
    df = pd.DataFrame([("A", "B", "C", 2)], columns=[*KEY, "round"]).assign(y_syn=1.0)
    df.to_parquet(tmp_path / "r.parquet")
    assert read_reveals(tmp_path / "r.parquet") == {("A", "B", "C"): 2}


# -- real data: 100 random tool calls -------------------------------------------------------------------

RULES = ["KRAS_mut == 1", "TP53_mut == 0", "lineage == Breast", "lineage == Skin and BRAF_mut == 1",
         "EGFR_expr == high", "PTEN_loss == 1", "MYC_gain == 1", "lineage == Lung", "CDKN2A_loss == 1 and TP53_mut == 1"]
GENES = ["EGFR", "ERBB2", "MYC", "PTEN", "BCL2", "MTOR", "AKT1", "KRAS"]


@pytest.mark.skipif(os.environ.get("COMBO_INTEGRATION") != "1",
                    reason="needs the data bundle and GP fits on a real seed set; set COMBO_INTEGRATION=1")
def test_real_data_random_tool_calls_scan_clean_and_never_name_a_heldout_line(tmp_path):
    from combo_agent.data import paths
    from combo_agent.lab.oracle import Oracle
    from combo_agent.lab.outcomes import outcome_guard
    from combo_agent.models.gp import GPFeatures, GPModel
    from combo_agent.selectors.baselines import UCBSelector
    from combo_agent.tools.store import FeatureStore

    oracle = Oracle.from_cache(seed=0, selector="agent")
    features = GPFeatures.from_cache()
    full = FeatureStore()
    heldout_names = set(full.cells.loc[full.cells["split"] != "selectable", "cellosaurus_name"])
    rng = np.random.default_rng(0)
    log = tool_probes.ToolCallLog(tmp_path / "x.agent" / "tool_calls.jsonl")
    with outcome_guard():
        for rnd in (1, 2, 3):  # three bo_ucb rounds, so the history holds more than the seed set
            cand = oracle.candidate_frame()
            model = GPModel(features, seed=rnd).fit(oracle.history())
            ctx = SelectionContext(cand, oracle.history(), model, model.predict(cand), dict(oracle.thresholds))
            if rnd < 3:
                oracle.run(UCBSelector().select(ctx, 16, "syn", rng))
        log.round = oracle.round + 1
        view = RoundView(ctx, full.view(), IssuedIds(log.round), "syn")
        probes = {p.name: p for p in tool_probes.as_probes({"features": view.store, "model": view, "oracle": view},
                                                           log, hide_args=registry.AGENT_HIDDEN_ARGS)}
        hist_pairs = sorted({(r.triplet.drug_a, r.triplet.drug_b) for r in ctx.history})
        cand_pairs = ctx.candidates[["drug_a", "drug_b"]].drop_duplicates().to_numpy().tolist()
        lines = sorted(view.store.cells.index)
        drugs = sorted({d for p in cand_pairs for d in p})

        def name(d):
            return view.store.drug_name(d) if rng.random() < 0.7 else d

        for i in range(100):
            tool = ["query_model", "resolve", "get_history", "get_drug", "get_cell", "find_lines",
                    "gene_expression", "drug_targets_in_line", "shared_targets"][i % 9]
            pair = hist_pairs[rng.integers(len(hist_pairs))] if rng.random() < 0.5 else cand_pairs[rng.integers(len(cand_pairs))]
            rule = RULES[rng.integers(len(RULES))] if rng.random() < 0.5 else None
            args = {
                "query_model": {"drug_a": name(pair[0]), "drug_b": name(pair[1]), "rule": rule},
                "resolve": {"drug_a": name(pair[0]), "drug_b": name(pair[1]), "rule": rule},
                "get_history": {"drug": name(pair[0]) if rng.random() < 0.5 else None, "rule": rule},
                "get_drug": {"drug": name(drugs[rng.integers(len(drugs))])},
                "get_cell": {"line": lines[rng.integers(len(lines))]},
                "find_lines": {"rule": rule or "KRAS_mut == 1"},
                "gene_expression": {"gene": GENES[rng.integers(len(GENES))], "rule": rule},
                "drug_targets_in_line": {"drug": name(pair[0]), "line": lines[rng.integers(len(lines))]},
                "shared_targets": {"drug_a": name(pair[0]), "drug_b": name(pair[1])},
            }[tool]
            asyncio.run(probes[tool].run(**args))
        # the agent may type a held-out name it knows from the literature; the answer must not differ
        asyncio.run(probes["get_cell"].run(line="A-549"))
        asyncio.run(probes["get_cell"].run(line="HeLa"))
    records = [json.loads(x) for x in log.path.read_text().splitlines()]
    assert len(records) == 102 and sum(r["ok"] for r in records) >= 80
    assert {r["tool"] for r in records} >= {"query_model", "resolve", "get_history"}
    for r in records[-2:]:  # same answer as for a line outside the screen; suggestions are selectable lines
        assert not r["ok"] and "unknown cell line" in r["summary"]

    scanner = LeakScanner.from_cache()
    revealed = {tuple(r.triplet): r.round for r in oracle.history()}
    assert scanner.scan(records, revealed) == []
    assert scanner.heldout_mentions(records) == []
    text = json.dumps([[r["summary"], r["evidence"]] for r in records[:-2]])  # the last two echo typed names
    named = [n for n in heldout_names if len(n) > 3 and n in text]
    assert named == [], named
    # the command line, as a scored run will call it: reveals taken from the log's own run folder
    from combo_agent.eval import leak_scan
    pd.DataFrame([{"drug_a": r.triplet.drug_a, "drug_b": r.triplet.drug_b, "cellosaurus_ac": r.triplet.cellosaurus_ac,
                   "round": r.round} for r in oracle.history()]).to_parquet(tmp_path / "x.reveals.parquet")
    assert leak_scan.main([str(log.path), "--reveals-auto", "--heldout"]) == 0
    assert leak_scan.main([str(log.path), "--heldout"]) == 1
    # the scan does see values: without the exemption, get_history's revealed results are flagged
    assert any(f.tool == "get_history" for f in scanner.scan(records))
    # a hidden value of an experiment still unrevealed is caught, exemption or not
    lab = pd.read_parquet(paths.processed_dir() / "labels.parquet")
    unrevealed = ctx.candidates.iloc[5]
    row = lab[(lab.drug_a == unrevealed.drug_a) & (lab.drug_b == unrevealed.drug_b)
              & (lab.cellosaurus_ac == unrevealed.cellosaurus_ac)].iloc[0]
    leak = {"tool": "query_model", "round": log.round,
            "summary": f"{full.drug_name(row.drug_a)} + {full.drug_name(row.drug_b)} in "
                       f"{full.line_name(row.cellosaurus_ac)}: synergy {row.y_syn:.1f}"}
    assert len(scanner.scan([leak], revealed)) >= 1
