"""M6 Step 4: the agent's memory (hypotheses, observations, code verdicts, frozen predictions).

Gate (m6-agent.md Step 4): JSON round trip identical; the live cap, the 3-round cooldown and
provisional-can't-refute enforced; an invalid rule rejected; verdicts on the residual (H11) and
against the seed-set median (H2). Unit tests use a hand-made resolver; the integration test resolves
real drugs, classes and rules on the agent's store view (COMBO_INTEGRATION=1).
"""

from __future__ import annotations

import json
import math
import os

import pytest

from combo_agent.eval import runner as rn
from combo_agent.lab.oracle import Result, Triplet
from combo_agent.selectors.agent.memory import AgentMemory, ScopeResolver, canonical_pair, pool_pairs
from combo_agent.selectors.agent.records import HypothesisDraft, SavedPrediction
from combo_agent.selectors.agent.surprises import Surprise
from combo_agent.selectors.agent.verdicts import absolute_relation, residual_relation, seed_median, verdict
from combo_agent.tools import ToolError
from test_m4 import GP_TINY, world  # noqa: F401  (world is a pytest fixture)

THR = 10.0
DRUGS = {"CHEMBL1": "MEKI", "CHEMBL2": "PI3KI", "CHEMBL3": "AKTI", "CHEMBL4": "TOPOI", "CHEMBL5": "MEKI2"}
GENES = {"CHEMBL1": frozenset({"MAP2K1"}), "CHEMBL2": frozenset({"PIK3CA"}), "CHEMBL3": frozenset({"AKT1"}),
         "CHEMBL4": frozenset({"TOP2A"}), "CHEMBL5": frozenset({"MAP2K1", "MAP2K2"})}
POOL = {canonical_pair(a, b) for a in DRUGS for b in DRUGS if a < b} - {("CHEMBL4", "CHEMBL5")}


def _resolve_drug(text: str) -> str:
    by_name = {v.lower(): k for k, v in DRUGS.items()}
    key = text.strip()
    if key in DRUGS:
        return key
    if key.lower() in by_name:
        return by_name[key.lower()]
    raise ToolError(f"unknown drug {text!r}")


def _check_rule(text: str) -> str:
    from combo_agent.tools import rules

    rule = rules.parse(text)  # grammar and gene lists only: no store in unit tests
    if any(t.kind == "lineage" and t.value.lower() == "atlantis" for t in rule.terms):
        raise ToolError("unknown lineage 'Atlantis'")
    return str(rule)


RESOLVER = ScopeResolver(resolve_drug=_resolve_drug, drug_genes=GENES, check_rule=_check_rule)


def _seed(values=(-4.0, -1.0, 0.0, 2.0, 30.0)):
    return [Result(Triplet("CHEMBL1", "CHEMBL4", f"CVCL_{i}"), v, 50.0, math.nan, math.nan, 1, 0)
            for i, v in enumerate(values)]


def _memory(**kw) -> AgentMemory:
    m = AgentMemory("syn", THR, resolver=RESOLVER, **kw)
    m.set_reference(_seed())
    return m


def _draft(statement="MEK + PI3K co-inhibition synergizes in KRAS-mutant lines", **kw):
    base = dict(statement=statement, drugs_a=["target:MAP2K1"], drugs_b=["PI3KI"],
                context_rule="KRAS_mut == 1", mechanism="feedback reactivation", level="mechanistic")
    return HypothesisDraft(**{**base, **kw})


# -- registration, scope expansion and frozen predictions (H6) ------------------------------------

def test_register_expands_a_class_to_pool_pairs_and_freezes_one_prediction_per_pair():
    m = _memory()
    out = m.register(_draft(), 1, POOL)
    assert out.status == "added" and out.hid == "h1"
    spec = m.specs["h1"]
    assert spec.side_a == ["target:MAP2K1"] and spec.side_b == ["CHEMBL2"]
    assert spec.pairs == [("CHEMBL1", "CHEMBL2"), ("CHEMBL2", "CHEMBL5")]
    assert spec.context_rule == "KRAS_mut == 1" and spec.registered_round == 1 and spec.outcome == "syn"
    assert [(p.pair, p.rule, p.direction, p.registered_round, p.hypothesis_id) for p in m.predictions] == [
        (("CHEMBL1", "CHEMBL2"), "KRAS_mut == 1", "rule_true_higher", 1, "h1"),
        (("CHEMBL2", "CHEMBL5"), "KRAS_mut == 1", "rule_true_higher", 1, "h1")]


def test_scope_keeps_only_pairs_in_the_pool():
    m = _memory()
    out = m.register(_draft(drugs_b=["TOPOI"]), 1, POOL)  # (CHEMBL4, CHEMBL5) is not in the pool
    assert out.ok and m.specs[out.hid].pairs == [("CHEMBL1", "CHEMBL4")]


def test_statistical_hypothesis_without_rule_registers_no_prediction():
    m = _memory()
    out = m.register(_draft(level="statistical", context_rule=None), 2, POOL)
    assert out.ok and m.specs[out.hid].context_rule is None and m.predictions == []


@pytest.mark.parametrize("kw, fragment", [
    ({"context_rule": "KRAS_mut == 1 or TP53_mut == 1"}, "only '==' and 'and'"),
    ({"context_rule": "KRAS_mut == 1 and TP53_mut == 1 and lineage == Lung"}, "at most 2 terms"),
    ({"context_rule": "lineage == Atlantis"}, "unknown lineage"),
    ({"context_rule": "FOO_mut == 1"}, "not in the mut gene list"),
    ({"drugs_b": ["aspirin"]}, "unknown drug"),
    ({"drugs_b": ["target:NOTAGENE"]}, "no drug in the screen targets"),
])
def test_invalid_rules_drugs_and_classes_are_rejected_and_register_nothing(kw, fragment):
    m = _memory()
    out = m.register(_draft(**kw), 1, POOL)
    assert out.status == "invalid" and fragment in out.message
    assert m.state.hypotheses == {} and m.predictions == [] and m.events[-1]["op"] == "invalid"


def test_mechanistic_needs_a_rule_and_a_bad_draft_is_invalid_not_an_exception():
    m = _memory()
    out = m.register({"statement": "x", "drugs_a": ["MEKI"], "drugs_b": ["PI3KI"], "level": "mechanistic"}, 1, POOL)
    assert out.status == "invalid" and "context_rule" in out.message
    assert m.register({"statement": "x", "drugs_a": [], "drugs_b": ["PI3KI"]}, 1, POOL).status == "invalid"


def test_scope_past_the_pair_limit_or_outside_the_pool_is_rejected():
    m = _memory(max_pairs=2)
    wide = m.register(_draft(drugs_a=["MEKI", "AKTI", "TOPOI"], drugs_b=["PI3KI", "MEKI2"]), 1, POOL)
    assert wide.status == "invalid" and "narrow it" in wide.message
    none = m.register(_draft(drugs_a=["TOPOI"], drugs_b=["MEKI2"]), 1, POOL)
    assert none.status == "invalid" and "no drug pair" in none.message


def test_a_statement_already_held_is_a_duplicate_with_its_id():
    m = _memory()
    m.register(_draft(), 1, POOL)
    dup = m.register(_draft(statement="  mek + PI3K co-inhibition SYNERGIZES in KRAS mutant lines. "), 2, POOL)
    assert dup.status == "duplicate" and dup.hid == "h1" and "retained" in dup.message
    m.set_aside("h1", "no support", 2)
    again = m.register(_draft(), 3, POOL)
    assert again.status == "duplicate" and "set aside" in again.message
    assert len(m.state.hypotheses) == 1 and len(m.predictions) == 2


def test_pool_pairs_include_pairs_that_left_the_candidates():
    hist = [Result(Triplet("CHEMBL5", "CHEMBL4", "CVCL_0"), 1.0, 1.0, math.nan, math.nan, 1, 3)]
    assert pool_pairs([("CHEMBL2", "CHEMBL1")], hist) == {("CHEMBL1", "CHEMBL2"), ("CHEMBL4", "CHEMBL5")}


# -- the live cap and the cooldown (H5) -----------------------------------------------------------

def test_at_most_max_live_hypotheses():
    m = _memory(max_live=3)
    for i in range(3):
        assert m.register(_draft(statement=f"claim {i}"), 1, POOL).ok
    full = m.register(_draft(statement="claim 3"), 1, POOL)
    assert full.status == "full" and len(m.live()) == 3
    m.set_aside("h2", "refuted twice", 2)
    # a new claim needs its own scope: the same scope as a set-aside one is refused (H50)
    assert m.register(_draft(statement="claim 3", context_rule="KRAS_mut == 0"), 2, POOL).ok
    # a revival can't break the cap either, even after the cooldown
    assert m.revive("h2", 9).status == "full"


def test_set_aside_hypothesis_returns_only_after_the_cooldown():
    m = _memory(cooldown=3)
    m.register(_draft(), 1, POOL)
    m.set_aside("h1", "no support", 2)
    for r in (2, 3, 4):
        out = m.revive("h1", r)
        assert out.status == "refused" and "cooling down until round 5" in out.message
        assert m.eligible(r) == []
    assert [h.id for h in m.eligible(5)] == ["h1"]
    assert m.revive("h1", 5).ok and m.is_live("h1")
    assert m.revive("h1", 6).status == "refused"  # not set aside any more


def test_retain_and_set_aside_refuse_unknown_or_shelved():
    m = _memory()
    m.register(_draft(), 1, POOL)
    assert m.retain("h1", 2).ok and m.state.hypotheses["h1"].status == "tested"
    assert m.retain("h9", 2).status == "refused"
    m.set_aside("h1", "x", 2)
    assert m.set_aside("h1", "x", 3).status == "refused"


# -- verdicts (H2, H11) ---------------------------------------------------------------------------

def test_the_median_reference_is_the_seed_set_not_the_history():
    later = [Result(Triplet("CHEMBL1", "CHEMBL2", f"CVCL_{i}"), 40.0, 90.0, math.nan, math.nan, 1, 1) for i in range(20)]
    assert seed_median(_seed() + later, "syn") == 0.0
    m = _memory()
    assert m.reference_median == 0.0 and m.set_reference(later + _seed()) == 0.0  # fixed once set
    with pytest.raises(ValueError):
        seed_median(later, "syn")


@pytest.mark.parametrize("y, expected, rel", [
    (10.0, "hit", "supports"),      # at the threshold is a hit (>=, H7)
    (5.0, "hit", "neutral"),        # missed by less than the margin (6)
    (3.9, "hit", "refutes"),
    (0.1, "above_median", "supports"),
    (-5.0, "above_median", "neutral"),
    (-6.1, "above_median", "refutes"),
    (-0.1, "below_median", "supports"),
    (6.1, "below_median", "refutes"),
])
def test_absolute_relation(y, expected, rel):
    assert absolute_relation(y, expected, THR, 0.0, 6.0) == rel


@pytest.mark.parametrize("z, expected, rel", [
    (1.0, "hit", "supports"), (0.99, "hit", "neutral"), (-1.0, "hit", "refutes"),
    (1.5, "above_median", "supports"), (-1.0, "below_median", "supports"), (1.2, "below_median", "refutes"),
])
def test_residual_relation(z, expected, rel):
    assert residual_relation(z, expected, 1.0) == rel


def test_a_hit_the_model_already_expected_does_not_support_the_hypothesis():
    """H11: absolute says supports, residual says neutral, and the residual is what gets filed."""
    saved = SavedPrediction(mean=14.0, std=5.0, noise_std=4.0)
    v = verdict("h1", "hit", 15.0, saved, THR, 0.0, 1.0, "residual")
    assert (v.absolute, v.residual, v.filed, v.z) == ("supports", "neutral", "neutral", 0.2)
    assert verdict("h1", "hit", 15.0, saved, THR, 0.0, 1.0, "absolute").filed == "supports"
    assert verdict("h1", "hit", 15.0, saved, THR, 0.0, 1.0, "agree").filed == "neutral"
    # beating the model's expectation does support it
    assert verdict("h1", "hit", 25.0, saved, THR, 0.0, 1.0, "agree").filed == "supports"
    # LLM-facing text: model numbers as integers, measured value at one decimal
    assert "vs model 14 +/- 5" in v.why and "measured 15.0" in v.why


def test_absolute_margin_falls_back_to_the_predictive_std():
    no_noise = SavedPrediction(mean=0.0, std=8.0)
    assert verdict("h1", "hit", 3.0, no_noise, THR, 0.0, 1.0, "absolute").absolute == "neutral"  # 10 - 8 = 2
    assert verdict("h1", "hit", 1.9, no_noise, THR, 0.0, 1.0, "absolute").absolute == "refutes"


def test_record_result_files_an_observation_with_the_code_verdict():
    m = _memory()
    m.register(_draft(), 1, POOL)
    r = Result(Triplet("CHEMBL2", "CHEMBL1", "CVCL_9"), 22.0, 70.0, math.nan, math.nan, 1, 1)
    oid, v = m.record_result(r, "h1", "hit", SavedPrediction(mean=6.0, std=5.0, noise_std=4.0))
    assert v.filed == "supports" and v.z == 3.2
    o = m.state.observations[oid]
    assert o.content == "round 1: CHEMBL1 + CHEMBL2 in CVCL_9: syn 22.0" and o.origin == "result"
    assert o.verdicts["h1"]["relation"] == "supports"
    meta = m.obs_meta[oid]
    assert meta.kind == "result" and not meta.provisional and meta.triplets == [("CHEMBL1", "CHEMBL2", "CVCL_9")]
    assert meta.verdicts[0].absolute == "supports" and meta.measured == 22.0
    assert m.state.hypotheses["h1"].status == "tested"
    assert m.tally("h1") == {"supports": 1, "refutes": 0, "neutral": 0}


def test_two_results_never_fold_into_one_observation():
    m = _memory()
    m.register(_draft(), 1, POOL)
    saved = SavedPrediction(mean=0.0, std=5.0)
    for line in ("CVCL_1", "CVCL_2"):
        m.record_result(Result(Triplet("CHEMBL1", "CHEMBL2", line), 0.0, 0.0, math.nan, math.nan, 1, 1),
                        "h1", "hit", saved)
    assert len(m.state.observations) == 2 and m.tally("h1")["neutral"] == 2


def test_unresolved_is_the_absence_of_a_verdict():
    m = _memory()
    m.register(_draft(), 1, POOL)
    assert m.tally("h1") == {"supports": 0, "refutes": 0, "neutral": 0}


def test_surprises_are_filed_by_code_without_verdicts():
    m = _memory()
    s = Surprise("CHEMBL1", "CHEMBL2", "CVCL_3", 2, "syn", 30.0, 4.4, 6.0, 4.266667)
    oid = m.record_surprise(s)
    o = m.state.observations[oid]
    assert o.origin == "surprise" and o.verdicts == {} and "far above the model's 4 +/- 6" in o.content
    assert m.obs_meta[oid].kind == "surprise"


# -- observations the LLM files (provisional can't refute) ----------------------------------------

def test_a_provisional_observation_cannot_refute():
    m = _memory()
    m.register(_draft(), 1, POOL)
    m.register(_draft(statement="another claim"), 1, POOL)
    filed = m.add_observation("PMID 1: MEK+PI3K failed in KRAS lines", "literature", 2, sources=["PMID:1"],
                              verdicts=[{"hypothesis": "h1", "relation": "refutes", "why": "trial failed"},
                                        {"hypothesis": "h2", "relation": "supports", "why": "x"},
                                        {"hypothesis": "h7", "relation": "supports", "why": "x"},
                                        {"hypothesis": "h2", "relation": "proves", "why": "x"}])
    o = m.state.observations[filed.oid]
    assert o.verdicts["h1"]["relation"] == "neutral" and "provisional" in o.verdicts["h1"]["why"]
    assert o.verdicts["h2"]["relation"] == "supports" and "h7" not in o.verdicts
    assert len(filed.notes) == 3 and m.obs_meta[filed.oid].provisional
    # a database observation is not provisional: it may refute
    db = m.add_observation("h1's MEK drug does not bind MAP2K1 in ChEMBL", "database", 2,
                           verdicts=[{"hypothesis": "h1", "relation": "refutes", "why": "no target"}])
    assert m.state.observations[db.oid].verdicts["h1"]["relation"] == "refutes"


def test_the_llm_cannot_file_results_or_surprises():
    m = _memory()
    for kind in ("result", "surprise", "rumour"):
        filed = m.add_observation("round 3: X + Y in Z: syn 40.0", kind, 3)
        assert filed.oid == "" and filed.notes
    assert m.state.observations == {}


def test_single_hyp_variant_keeps_results_as_notes_only():
    m = _memory(observation_space=False)
    m.register(_draft(), 1, POOL)
    r = Result(Triplet("CHEMBL1", "CHEMBL2", "CVCL_9"), -8.0, 70.0, math.nan, math.nan, 1, 1)
    oid, v = m.record_result(r, "h1", "hit", SavedPrediction(mean=6.0, std=5.0))
    assert oid == "" and v.filed == "refutes" and m.state.observations == {}
    assert "round 1: CHEMBL1 + CHEMBL2 in CVCL_9: syn -8.0 (refutes" in m.state.hypotheses["h1"].notes
    assert m.add_observation("PMID 1", "literature", 1).oid == ""
    assert m.record_surprise(Surprise("CHEMBL1", "CHEMBL2", "CVCL_3", 2, "syn", 30.0, 4.4, 6.0, 4.3)) == ""


# -- persistence ----------------------------------------------------------------------------------

def _busy_memory() -> AgentMemory:
    m = _memory()
    m.register(_draft(), 1, POOL)
    m.register(_draft(statement="AKT + TOP2 in breast", drugs_a=["AKTI"], drugs_b=["TOPOI"],
                      context_rule="lineage == Breast", level="cross_cancer", region="AKT axis"), 1, POOL)
    m.register(_draft(statement="bad", context_rule="lineage == Atlantis"), 1, POOL)
    m.record_result(Result(Triplet("CHEMBL1", "CHEMBL2", "CVCL_9"), 22.0, 70.0, math.nan, math.nan, 1, 1),
                    "h1", "hit", SavedPrediction(mean=6.0, std=5.0, noise_std=4.0))
    m.record_surprise(Surprise("CHEMBL3", "CHEMBL4", "CVCL_3", 1, "syn", -30.0, 4.4, 6.0, -5.7))
    m.add_observation("PMID 2: AKT and TOP2 antagonize", "literature", 2, sources=["PMID:2"],
                      verdicts=[{"hypothesis": "h2", "relation": "refutes", "why": "antagonism"}])
    m.set_aside("h2", "contradicted", 2)
    return m


def test_snapshot_round_trips_through_json_exactly(tmp_path):
    m = _busy_memory()
    path = m.write(tmp_path / "state_r03.json", 3)
    data = json.loads(path.read_text())
    assert data["round"] == 3
    back = AgentMemory.restore(data, resolver=RESOLVER)
    assert back.snapshot() == m.snapshot()
    assert json.dumps(back.snapshot(), sort_keys=True) == json.dumps(m.snapshot(), sort_keys=True)
    # ids continue where they left off, and earlier predictions are unchanged
    before = [p.model_dump() for p in back.predictions]
    out = back.register(_draft(statement="new claim"), 4, POOL)
    assert out.hid == "h3" and [p.model_dump() for p in back.predictions[:len(before)]] == before
    # the cooldown survives a restore
    assert back.revive("h2", 4).status == "refused" and back.revive("h2", 5).ok


def test_restore_refuses_an_unknown_snapshot_version():
    snap = _busy_memory().snapshot()
    with pytest.raises(ValueError, match="version"):
        AgentMemory.restore({**snap, "version": 99})


# -- the skeleton writes its memory every round ---------------------------------------------------

def test_skeleton_agent_writes_state_files_and_files_surprises(world, tmp_path):  # noqa: F811
    spec = rn.CampaignSpec("agent", "syn", 0, budget=24, batch_size=8)
    msg = rn.run_one(spec, tmp_path / "out", "compact", GP_TINY, world["gfs"], world["factory"], surrogate="gp",
                     diagnostics=False)
    assert msg.startswith("done"), msg
    art = tmp_path / "out" / "runs" / "agent__syn__s0.agent"
    files = sorted(p.name for p in art.glob("state_r*.json"))
    assert files == ["state_r01.json", "state_r02.json", "state_r03.json"]
    last = json.loads((art / "state_r03.json").read_text())
    n_surprises = sum(1 for _ in (art / "surprises.jsonl").open()) if (art / "surprises.jsonl").exists() else 0
    assert len(last["state"]["observations"]) == n_surprises
    assert last["state"]["hypotheses"] == [] and last["reference_median"] is not None
    assert AgentMemory.restore(last).snapshot() == {k: v for k, v in last.items() if k != "round"}


# -- real data ------------------------------------------------------------------------------------

@pytest.mark.skipif(os.environ.get("COMBO_INTEGRATION") != "1",
                    reason="needs the data bundle; set COMBO_INTEGRATION=1")
def test_resolver_on_the_agent_store_view():
    from combo_agent.tools.store import FeatureStore

    store = FeatureStore().view()
    res = ScopeResolver.from_store(store)
    assert res.resolve_item("mk-2206") == res.resolve_item("MK-2206") == "CHEMBL1079175"
    assert res.resolve_item("target:akt1") == "target:AKT1" and "CHEMBL1079175" in res.members("target:AKT1")
    assert res.check_rule("kras_mut == 1") == "KRAS_mut == 1"
    for bad in ("lineage == Atlantis", "KRAS_mut == 2", "TP53_mut == 1 and KRAS_mut == 1 and lineage == Lung"):
        with pytest.raises(ToolError):
            res.check_rule(bad)
    with pytest.raises(ToolError, match="unknown drug"):
        res.resolve_item("trametinib")  # not in the screen
    # the alkylators and platinums have no target gene; their ChEMBL target is DNA
    dna = res.members(res.resolve_item("target:dna"))
    assert {res.resolve_item(n) for n in ("cisplatin", "temozolomide", "melphalan")} <= dna
    assert sum(1 for g in res.drug_genes.values() if not g) < 34
    # the held-out lines are not in the view, so a rule is checked on the selectable lines only
    assert len(store.cells) == 46


# -- audit 3 (2026-12-01): a reworded set-aside hypothesis, per-pick chance -------------------------

def test_a_reworded_set_aside_hypothesis_is_refused_until_revived():
    m = _memory(cooldown=3)
    assert m.register(_draft(statement="MEK plus PI3K is synergistic in KRAS lines"), 1, POOL).ok
    m.set_aside("h1", "refuted", 4)
    again = m.register(_draft(statement="PI3K with MEK synergises where KRAS is mutant"), 4, POOL)
    assert again.status == "duplicate" and again.hid == "h1" and "revive h1" in again.message
    assert m.revive("h1", 5).status == "refused"  # the cooldown still holds
    # a different scope (another rule) is a different claim
    assert m.register(_draft(statement="the same pair where KRAS is wild type", context_rule="KRAS_mut == 0"),
                      4, POOL).ok


def test_chance_per_pick_depends_on_the_prediction_under_agree_but_not_residual():
    from combo_agent.selectors.agent.records import SavedPrediction
    from combo_agent.selectors.agent.verdicts import chance_of

    thr, med = 9.3, 0.0
    sure, edge, low = (SavedPrediction(mean=m, std=6.0, noise_std=5.0) for m in (25.0, 9.0, -5.0))
    s_sure, r_sure = chance_of("hit", sure, thr, med, 1.0, "per_expectation")
    s_low, r_low = chance_of("hit", low, thr, med, 1.0, "per_expectation")
    assert r_sure < 0.01 and 0.14 < s_sure < 0.17   # supported by chance, almost never refuted
    assert s_low < 0.02 and 0.14 < r_low < 0.17
    for sp in (sure, edge, low):  # residual: the z-tail, whatever the prediction
        s, r = chance_of("hit", sp, thr, med, 1.0, "residual")
        assert abs(s - 0.1587) < 1e-3 and abs(r - 0.1587) < 1e-3
    s_wide, _ = chance_of("hit", edge, thr, med, 1.0, "residual", inflation=1.5)
    assert s_wide > 0.2


def test_memory_states_chance_from_the_picks_and_keeps_it_through_a_snapshot():
    from combo_agent.lab.oracle import Result, Triplet
    from combo_agent.selectors.agent.records import SavedPrediction

    m = _memory(verdict_basis="per_expectation")
    m.reference_median = 0.0
    assert m.register(_draft(statement="claim"), 1, POOL).ok
    pair = m.specs["h1"].pairs[0]
    for i, mean in enumerate((25.0, 25.0, 25.0)):
        r = Result(Triplet(pair[0], pair[1], f"CVCL_{i}"), 30.0, 50.0, math.nan, math.nan, 1, 2)
        m.record_result(r, "h1", "hit", SavedPrediction(mean=mean, std=6.0, noise_std=5.0))
    cs, cr, sd = m.result_chance("h1")
    assert 0.4 < cs < 0.55 and cr < 0.01 and sd > 0.5
    back = type(m).restore(m.snapshot(), resolver=m.resolver)
    assert back.result_chance("h1") == (cs, cr, sd)
