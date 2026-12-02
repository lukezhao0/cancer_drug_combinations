"""M5 leakage filter tests (known issues E1–E3; decision D-18). No network, no data bundle.

- E3: the gate test set (`tests/fixtures/m5/`) through `LeakageFilter`: every positive blocked, every
  negative kept; the audit record of `LiteratureSearch` (one record per call, every PMID, why).
- E2: pair-and-line positives (only that rule can catch them) and hard negatives.
- E1: spellings the live filter misses. They are `xfail(strict=True)` on `LeakageFilter` (the grid
  runs with it unchanged) and must pass on `StrictLeakageFilter`, which the post-hoc audit uses.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from combo_agent.lab.splits import TERMS_CSV, load_terms
from combo_agent.literature.leakage import LeakageFilter, load_sources
from combo_agent.literature.leakage_strict import StrictLeakageFilter, preferred_names
from combo_agent.literature.pubmed import Doc
from combo_agent.literature.retrieval import LiteratureSearch

FIX = Path(__file__).parent / "fixtures" / "m5"
TESTSET = [json.loads(x) for x in (FIX / "leakage_testset.jsonl").read_text().splitlines() if x.strip()]
LEX = json.loads((FIX / "lexicon.json").read_text())


def _args():
    citers: dict[str, list[str]] = {}
    for row in TESTSET:
        if row["cited_by_sources"]:
            citers[str(row["doc"]["pmid"])] = list(row["cited_by_sources"])
    return (load_sources(), citers, load_terms(TERMS_CSV), LEX["lines"], [tuple(p) for p in LEX["pairs"]])


@pytest.fixture(scope="module")
def live() -> LeakageFilter:
    return LeakageFilter(*_args())


@pytest.fixture(scope="module")
def strict() -> StrictLeakageFilter:
    return StrictLeakageFilter(*_args(), preferred_names=preferred_names())


def doc(text: str, pmid: str = "99999999") -> Doc:
    title, _, abstract = text.partition("\n")
    return Doc(pmid=pmid, title=title, abstract=abstract, year=2020)


# -- E3: the gate set ------------------------------------------------------------------------------


@pytest.mark.parametrize("row", TESTSET, ids=[r["why"][:40] for r in TESTSET])
def test_gate_set(live, strict, row):
    d = Doc.from_dict(row["doc"])
    for f in (live, strict):
        dec = f.check(d)
        assert dec.kept == (row["label"] == "negative"), (row["why"], dec.reasons)


class FakePubMed:
    maxdate = "2026/11/01"

    def __init__(self, docs: list[Doc]):
        self.docs = {d.pmid: d for d in docs}
        self.cache_stats = {"hits": 0, "misses": 0}

    def search(self, query, retmax=20):
        return list(self.docs)[:retmax] + ["00000001"]   # one PMID that can't be fetched

    def fetch(self, pmids):
        return [self.docs[p] for p in pmids if p in self.docs]


def test_audit_record_lists_every_pmid_and_why(live, tmp_path):
    clean = Doc.from_dict(next(r["doc"] for r in TESTSET if r["label"] == "negative"))
    leak = Doc.from_dict(next(r["doc"] for r in TESTSET if r["kind"] == "source"))
    search = LiteratureSearch(FakePubMed([clean, leak]), live, tmp_path / "audit.jsonl", clock=lambda: "t")
    out = search.search("anything", k=5)
    search.search("again", k=5)
    recs = [json.loads(x) for x in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert [r["call"] for r in recs] == [1, 2]                         # one record per call
    r = recs[0]
    assert {x["pmid"] for x in r["retrieved"]} == {clean.pmid, leak.pmid}
    assert r["returned"] == [clean.pmid] and r["n_blocked"] == 1 and r["not_fetched"] == ["00000001"]
    blocked = next(x for x in r["retrieved"] if x["pmid"] == leak.pmid)
    assert not blocked["kept"] and "source_paper" in blocked["reasons"]
    assert [e["pmid"] for e in out["evidence"]] == [clean.pmid]


# -- E2: pair-and-line positives and hard negatives -----------------------------------------------

PAIR_LINE_POSITIVES = [
    "Imatinib and doxorubicin act synergistically in K-562 cells\nWe treated K-562 with imatinib plus doxorubicin.",
    "Docetaxel with cisplatin in A549 lung cancer cells\nThe combination of docetaxel and cisplatin reduced A-549 growth.",
    "Paclitaxel and carboplatin in OVCAR-3\nWe tested paclitaxel with carboplatin in OVCAR3 ovarian cancer cells.",
]
HARD_NEGATIVES = [
    # a pool pair, no pool line
    "Paclitaxel plus carboplatin in advanced ovarian cancer: a phase III trial\nPatients received paclitaxel and carboplatin.",
    # a pool line and one pool drug only
    "Doxorubicin resistance in MCF-7 cells\nMCF-7 cells were exposed to doxorubicin for 12 weeks.",
    # the word almanac, lower case, no screen
    "The pharmacist's almanac of drug interactions\nA review of interactions between common medicines.",
    # combination words without a screen name
    "Drug combinations in clinical oncology\nA historical review of combination chemotherapy regimens.",
]


@pytest.mark.parametrize("text", PAIR_LINE_POSITIVES)
def test_pair_and_line_positive(live, strict, text):
    for f in (live, strict):
        assert "pair_and_line" in f.check(doc(text)).reasons


@pytest.mark.parametrize("text", HARD_NEGATIVES)
def test_hard_negative_kept(live, strict, text):
    for f in (live, strict):
        assert f.check(doc(text)).kept, f.check(doc(text)).reasons


# -- E1: spellings ---------------------------------------------------------------------------------

E1_CASES = {
    "hyphen_suffix": "Cisplatin-resistant and docetaxel-treated A549 cells\nResistance in NSCLC.",
    "nci_h_without_prefix": "Imatinib and doxorubicin in H460 cells\nWe studied lung cancer cells.",
    "unicode_hyphen": "Imatinib with doxorubicin in MDA‐MB‐231 cells\nBreast cancer study.",
    "brand_names": "Gleevec and Taxotere in K-562 cells\nA combination study.",
    "abbreviations": "DOX plus PTX in HT-29 cells\nColon cancer combination.",
    "carboplatin_abbrev": "CBDCA with paclitaxel in OVCAR-3 cells\nOvarian study.",
}


@pytest.mark.parametrize("case", sorted(E1_CASES))
def test_strict_filter_catches_e1_spellings(strict, case):
    assert "pair_and_line" in strict.check(doc(E1_CASES[case])).reasons


@pytest.mark.parametrize("case", sorted(E1_CASES))
@pytest.mark.xfail(strict=True, reason="E1: the live filter misses this spelling (fix after the grid)")
def test_live_filter_e1_spellings(live, case):
    assert "pair_and_line" in live.check(doc(E1_CASES[case])).reasons


def test_strict_drug_pattern_still_respects_word_boundaries(strict):
    assert strict.drugs_in("the 15-FU1 construct") == []
    assert "CHEMBL11359" in strict.drugs_in("cisplatin-resistant cells")
