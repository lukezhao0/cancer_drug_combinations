"""A stricter leakage filter for auditing (known issue E1; decision D-18).

`LeakageFilter` misses common spellings in the `pair_and_line` rule. This subclass catches them:

- a drug name followed by a hyphenated word ("cisplatin-resistant", "doxorubicin-induced");
- NCI-H lines written without the prefix ("H460", "H-322M");
- Unicode hyphens and dashes ("MDA‐MB‐231", "5‑FU");
- brand names and abbreviations (Gleevec, Taxotere, DOX, PTX, CBDCA, ...) for pool drugs.

It is **not** used by the agent: the live filter stays as the grid ran it, so the grid's literature
results are reproducible. `scripts/audit_literature_leaks.py` re-checks every abstract a finished
grid showed the agent with this filter and lists any it would have withheld. After the grid, the
same rules can move into `LeakageFilter` for new runs (that changes what new runs see).
"""

from __future__ import annotations

import csv
import dataclasses
import re
from typing import Any

from combo_agent.lab.splits import TERMS_CSV, load_terms
from combo_agent.literature.leakage import Decision, LeakageFilter, line_pattern
from combo_agent.literature.pubmed import Doc

#: Unicode hyphens, dashes and the minus sign -> "-"
HYPHENS = re.compile("[‐‑‒–—−­﹣－]")

#: Extra spellings for pool drugs, keyed by the drug's preferred name (upper case) as in
#: `data/curated/drug_pubmed_terms.csv`. Only spellings specific enough not to fire on ordinary text.
BRAND_SYNONYMS: dict[str, tuple[str, ...]] = {
    "IMATINIB": ("Gleevec", "Glivec"),
    "DOCETAXEL ANHYDROUS": ("Taxotere", "DTX"),
    "DOXORUBICIN": ("DOX", "Doxil", "Adriamycin"),
    "PACLITAXEL": ("PTX", "Taxol", "Abraxane"),
    "CARBOPLATIN": ("CBDCA", "Paraplatin"),
    "CISPLATIN": ("DDP", "Platinol"),
    "FLUOROURACIL": ("5-FU", "5FU", "Adrucil"),
    "GEMCITABINE": ("Gemzar", "GEM"),
    "ERLOTINIB": ("Tarceva",),
    "GEFITINIB": ("Iressa",),
    "SORAFENIB": ("Nexavar",),
    "SUNITINIB": ("Sutent",),
    "LAPATINIB": ("Tykerb", "Tyverb"),
    "BORTEZOMIB": ("Velcade",),
    "VORINOSTAT": ("Zolinza", "SAHA"),
    "TEMOZOLOMIDE": ("Temodar", "Temodal", "TMZ"),
    "IRINOTECAN": ("Camptosar", "CPT-11"),
    "TOPOTECAN": ("Hycamtin",),
    "ETOPOSIDE": ("VP-16", "Etopophos"),
    "METHOTREXATE": ("MTX",),
    "VINCRISTINE": ("Oncovin", "VCR"),
    "VINBLASTINE": ("Velban",),
    "OXALIPLATIN": ("Eloxatin", "L-OHP"),
    "PEMETREXED": ("Alimta",),
    "DASATINIB": ("Sprycel",),
    "NILOTINIB": ("Tasigna",),
    "EVEROLIMUS": ("Afinitor", "RAD001"),
    "SIROLIMUS": ("Rapamune", "rapamycin"),
    "TAMOXIFEN": ("Nolvadex",),
    "CYCLOPHOSPHAMIDE": ("Cytoxan", "CTX"),
    "MITOMYCIN": ("Mutamycin", "MMC"),
    "BLEOMYCIN": ("Blenoxane",),
    "CYTARABINE": ("Ara-C", "AraC", "Cytosar"),
    "DECITABINE": ("Dacogen",),
    "AZACITIDINE": ("Vidaza",),
    "VEMURAFENIB": ("Zelboraf", "PLX4032"),
    "CRIZOTINIB": ("Xalkori",),
    "OLAPARIB": ("Lynparza",),
}


def drug_pattern(terms: list[str]) -> re.Pattern[str]:
    """Like `leakage._drug_pattern`, but a hyphen followed by a letter may follow the name
    ("cisplatin-resistant"), while "5-FU" still never matches inside "15-FU1"."""
    alts = sorted({re.escape(HYPHENS.sub("-", t)) for t in terms}, key=len, reverse=True)
    return re.compile(r"(?<![\w-])(?:" + "|".join(alts) + r")(?!\w)(?!-[\d])", re.I)


def strict_line_pattern(name: str) -> re.Pattern[str]:
    """Like `leakage.line_pattern`, plus NCI-H lines without the prefix ("H460", "H-322M")."""
    base = line_pattern(name)
    m = re.match(r"^NCI-(H\d+\w*)$", name)
    if not m:
        return base
    short = r"H[\s-]?" + re.escape(m.group(1)[1:])
    return re.compile(rf"{base.pattern}|(?<![\w-]){short}(?![\w-])", re.I)


class StrictLeakageFilter(LeakageFilter):
    """`LeakageFilter` with the E1 spellings; the other rules are unchanged."""

    def __init__(self, sources: list[dict[str, Any]], citers: dict[str, list[str]],
                 drug_terms: dict[str, list[str]], line_names: dict[str, str], pool_pairs, strict: bool = False,
                 preferred_names: dict[str, str] | None = None) -> None:
        super().__init__(sources, citers, drug_terms, line_names, pool_pairs, strict)
        names = preferred_names or {}
        terms = {d: list(t) + list(BRAND_SYNONYMS.get(names.get(d, "").upper(), ())) for d, t in drug_terms.items()}
        self._drugs = {d: drug_pattern(t) for d, t in terms.items()}
        self._lines = {ac: (name, strict_line_pattern(name)) for ac, name in line_names.items()}

    def check(self, doc: Doc) -> Decision:
        norm = dataclasses.replace(doc, title=HYPHENS.sub("-", doc.title), abstract=HYPHENS.sub("-", doc.abstract))
        return super().check(norm)

    @classmethod
    def from_build(cls, *args, **kwargs) -> StrictLeakageFilter:  # type: ignore[override]
        """As `LeakageFilter.from_build` (same sources, citers, lines and pairs), with the E1 spellings."""
        base = LeakageFilter.from_build(*args, **kwargs)
        out = cls.__new__(cls)
        out.__dict__.update(base.__dict__)
        names, terms = preferred_names(), load_terms(TERMS_CSV)
        out._drugs = {d: drug_pattern(terms[d] + list(BRAND_SYNONYMS.get(names.get(d, "").upper(), ())))
                      for d in base._drugs if terms.get(d)}
        out._lines = {ac: (name, strict_line_pattern(name)) for ac, (name, _) in base._lines.items()}
        return out


def preferred_names(path=None) -> dict[str, str]:
    """drug ID -> preferred name, from the curated PubMed terms file."""
    with (path or TERMS_CSV).open() as f:
        return {r["drug_id"]: r["preferred_name"] for r in csv.DictReader(f)}
