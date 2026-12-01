"""Drug-name masking for the `agent_masked` ablation (M6 Step 7; design §7, §10; m6-agent.md Step 7).

In a masked campaign the LLM never sees a drug's name, synonyms or ChEMBL ID (LLMs know ChEMBL
IDs): every drug is a code, `D001` ... `D122`. Targets, mechanism of action and clinical phase stay
visible, so the agent can still reason about mechanisms, only not recall what it knows about named
drugs. Rare targets plus phase can still identify a drug, so the masking is partial; the report must
say so. Literature is off in masked runs (abstracts name drugs, E7; enforced by `AgentConfig`).

    NameMask     drug ID <-> code. Codes follow a fixed hash order of the drug IDs (not ChEMBL ID
                 order, whose numbers carry registration order), so every masked campaign uses the same
                 codes. Written to `<run_id>.agent/mask.json`, an outcome folder (no tool can read it)
    MaskedView   the agent's store view with codes for names: `drug_name` gives the code and
                 `resolve_drug` accepts codes only, so a real name or ChEMBL ID typed by the LLM is
                 "unknown", exactly like a drug not in the screen
    masked_probes the agent's tools in a masked run, with neutral drug-argument examples in their
                 schemas (H15: the default example names a real drug)

**Masking is done at the source, never by rewriting text.** The masked view prints codes wherever a
tool prints a drug (`drug_name`, `public_drug_id`, the `drugs` table), and a refused drug argument is
not echoed back. A text pass that turned every name into its code would also turn a name the LLM
typed (a guess, echoed in an error message) into that drug's code, and so confirm the guess. The
post-run scan (`eval/agent_scan.py`) checks that no name or ChEMBL ID reached a tool output, a tool
schema or a prompt; a name the LLM wrote itself, quoted back verbatim, is flagged there too.

Cell lines are not masked.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path
from typing import Any

import pandas as pd
from sheldon.core.probes import CallableProbe, Probe, ProbeResult

from combo_agent.lab.outcomes import OutcomeAccessError
from combo_agent.tools import ToolError, registry
from combo_agent.tools.probes import RENDER_LIMIT, ToolCallLog
from combo_agent.tools.store import SelectableView, _did_you_mean, _norm

#: fixes the code order; change it only with a new mask version
MASK_SALT = "combo-agent-mask-v1"
#: the drug arguments' description in masked runs (H15)
MASKED_DRUG_ARG = "Drug code, e.g. 'D001'. Drug names and ChEMBL IDs are hidden in this campaign."
DRUG_ARGS = ("drug", "drug_a", "drug_b")
#: drugs-table columns blanked in the masked view
IDENTIFYING_COLUMNS = ("smiles", "inchikey", "structure_key")


@dataclass(frozen=True)
class NameMask:
    """drug ID -> code (and back)."""

    code_of: Mapping[str, str]

    @classmethod
    def build(cls, drug_ids: Iterable[str], salt: str = MASK_SALT) -> NameMask:
        ids = sorted({str(d) for d in drug_ids}, key=lambda d: hashlib.sha256(f"{salt}:{d}".encode()).hexdigest())
        if len(ids) > 999:
            raise ValueError("more than 999 drugs: widen the code")
        return cls({d: f"D{i:03d}" for i, d in enumerate(ids, start=1)})

    @cached_property
    def drug_of(self) -> dict[str, str]:
        return {c: d for d, c in self.code_of.items()}

    def code(self, drug_id: str) -> str:
        return self.code_of[drug_id]

    def to_dict(self) -> dict[str, Any]:
        return {"salt": MASK_SALT, "code_of": dict(sorted(self.code_of.items()))}

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n")

    @classmethod
    def read(cls, path: Path) -> NameMask:
        return cls(json.loads(Path(path).read_text())["code_of"])


def drug_terms(store: Any, extra: Mapping[str, Iterable[str]] | None = None) -> dict[str, list[str]]:
    """Every way a drug can be named: its ID, preferred name, source labels and (with `extra`, the
    literature terms table) its synonyms."""
    out: dict[str, set[str]] = {}
    for row in store.drugs.itertuples():
        names = {str(row.drug_id), str(row.preferred_name), str(getattr(row, "chembl_parent_id", "") or "")}
        names |= set(str(getattr(row, "source_ids", "") or "").split("|"))
        out[str(row.drug_id)] = {n.strip() for n in names if n and n.strip() and n.strip().lower() != "nan"}
    for d, terms in (extra or {}).items():
        if str(d) in out:
            out[str(d)] |= {t.strip() for t in terms if t and t.strip()}
    return {d: sorted(v) for d, v in out.items()}


def default_terms() -> dict[str, list[str]]:
    """The literature terms table (`data/curated/drug_pubmed_terms.csv`), if present."""
    from combo_agent.lab.splits import TERMS_CSV, load_terms

    return load_terms(TERMS_CSV) if TERMS_CSV.exists() else {}


class MaskedView(SelectableView):
    """The agent's store view (selectable lines only) with drug codes for drug names."""

    def __init__(self, view: SelectableView, mask: NameMask) -> None:
        super().__init__(view._parent)
        self.mask = mask

    @cached_property
    def drugs(self) -> pd.DataFrame:
        df = self._parent.drugs.copy()
        codes = df["drug_id"].astype(str).map(self.mask.code_of)
        if codes.isna().any():
            raise ValueError("the mask has no code for some drugs of the store")
        df["preferred_name"] = codes
        for col in ("source_ids", "chembl_parent_id"):
            if col in df.columns:
                df[col] = codes
        # structures identify a drug as surely as its name; no tool prints them, but none may
        for col in IDENTIFYING_COLUMNS:
            if col in df.columns:
                df[col] = None
        return df

    @cached_property
    def _drug_index(self) -> dict[str, str]:
        return {_norm(c): d for d, c in self.mask.code_of.items()}

    def resolve_drug(self, text: str) -> str:
        hit = self._drug_index.get(_norm(text))
        if hit is None:
            codes = sorted(self.mask.code_of.values())
            # the typed text is not echoed (module docstring); a close code is suggested
            raise ToolError(f"unknown drug: drugs are named by code in this campaign (D001 to {codes[-1]})"
                            f"{_did_you_mean(text, codes)}")
        return hit

    def drug_name(self, drug_id: str) -> str:
        return self.mask.code_of[str(drug_id)]

    def public_drug_id(self, drug_id: str) -> str:
        return self.mask.code_of[str(drug_id)]


def masked_tool(spec: registry.ToolSpec) -> registry.ToolSpec:
    """The tool with neutral drug-argument examples (H15)."""
    props = {k: ({**v, "description": MASKED_DRUG_ARG} if k in DRUG_ARGS else v) for k, v in spec.properties.items()}
    return replace(spec, properties=props)


def masked_probes(backends: Mapping[str, Any], log: ToolCallLog | None,
                  hide_args: Mapping[str, tuple[str, ...]] | None = None) -> list[Probe]:
    """`tools.probes.as_probes` for a masked run (neutral schemas; outputs come from the masked view)."""
    return [_probe(masked_tool(spec), backends[spec.needs], log) for spec in registry.offered(backends, hide_args)]


def _probe(spec: registry.ToolSpec, backend: Any, log: ToolCallLog | None) -> Probe:
    async def run(**kwargs: Any) -> ProbeResult:
        args = {k: v for k, v in kwargs.items() if v not in (None, "", [])}
        try:
            out = await asyncio.to_thread(spec.fn, backend, **args)
        except ToolError as e:
            summary = f"{spec.name} could not run: {e}"
            if log is not None:
                log.write(spec.name, args, False, summary, None)
            return ProbeResult(summary=summary, ok=False)
        except OutcomeAccessError:
            raise  # stops the campaign (H31); never shown to the model
        except Exception as e:
            # anything else (bad arguments, a KeyError) is shown to the model by SHELDON's tool loop:
            # log it, so the leak scan sees that text too (H45)
            if log is not None:
                log.write(spec.name, args, False, f"{spec.name} failed: {type(e).__name__}: {e}", None)
            raise
        if log is not None:
            log.write(spec.name, args, True, out["summary"], out["evidence"])
        return ProbeResult(summary=out["summary"], evidence=out["evidence"], limit=RENDER_LIMIT)

    return CallableProbe(spec.name, spec.description, run, input_schema=spec.input_schema, max_strength=0.8)
