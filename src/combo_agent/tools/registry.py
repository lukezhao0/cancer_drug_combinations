"""Tool specs: one record per tool the LLM can call, with the backend it needs.

A tool is offered only when its backend is supplied and it has an implementation, so the tools from
later milestones are declared here (name, schema, backend) and switch on when their backend exists:

    features    FeatureStore            this module's tools (M1 data only)
    model       campaign RoundView      query_model, resolve   (M6; tools/campaign.py)
    oracle      campaign RoundView      get_history            (M6; revealed results only, never the Oracle)
    literature  leakage-filtered search search_literature      (M5)

The agent passes its RoundView as both the `model` and the `oracle` backend, its FeatureStore view
(`FeatureStore.view()`) as `features`, and `hide_args=AGENT_HIDDEN_ARGS`, so no tool can name or
filter by the held-out split (known issue A5).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from combo_agent.literature import retrieval
from combo_agent.tools import campaign, omics, rules

BACKENDS = ("features", "model", "oracle", "literature")


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    properties: dict[str, dict[str, Any]]
    required: tuple[str, ...]
    needs: str
    #: fn(backend, **arguments) -> {"summary": str, "evidence": list[dict]}; None = declared only.
    fn: Callable[..., dict[str, Any]] | None = None

    @property
    def input_schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": self.properties, "required": list(self.required),
                "additionalProperties": False}


def _s(description: str) -> dict[str, Any]:
    return {"type": "string", "description": description}


_DRUG = "Drug name or ChEMBL ID, e.g. 'trametinib' or 'CHEMBL2103875'."
# The example is a selectable line: a held-out line's name must not appear in the agent's tool schema (A5).
_LINE = "Cell line name or Cellosaurus accession, e.g. 'MCF-7' or 'CVCL_0031'."
_RULE = f"A cell-line rule. {rules.GRAMMAR} Example: 'KRAS_mut == 1 and PTEN_loss == 0'."

TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec("get_drug", "Look up a drug's targets, mechanism of action and clinical phase (ChEMBL).",
             {"drug": _s(_DRUG)}, ("drug",), "features", omics.get_drug),
    ToolSpec("get_cell", "Look up a cell line's lineage, disease, driver mutations and copy-number events.",
             {"line": _s(_LINE)}, ("line",), "features", omics.get_cell),
    ToolSpec("find_lines",
             "List the cell lines that do and do not satisfy a rule. Shows whether a mechanism's "
             "context exists in the panel and whether it can be tested (at least 3 lines per side).",
             {"rule": _s(_RULE), "lineage": _s("Optional: restrict to one lineage, e.g. 'Lung'."),
              "split": {"type": "string", "enum": list(omics.SPLITS),
                        "description": "Optional: restrict to selectable or held-out lines."}},
             ("rule",), "features", omics.find_lines),
    ToolSpec("gene_expression",
             "Expression of one gene across cell lines. With `rule`, compares rule-true against "
             "rule-false lines (medians and a Mann-Whitney p-value). With `lines`, gives each line's "
             "value and tertile. With neither, gives the range and the highest and lowest lines.",
             {"gene": _s("HGNC gene symbol, e.g. 'EGFR'."), "rule": _s("Optional. " + _RULE),
              "lines": {"type": "array", "items": {"type": "string"}, "description": "Optional. " + _LINE}},
             ("gene",), "features", omics.gene_expression),
    ToolSpec("drug_targets_in_line",
             "For each target gene of a drug, its expression, mutation and copy-number status in one cell line.",
             {"drug": _s(_DRUG), "line": _s(_LINE)}, ("drug", "line"), "features", omics.drug_targets_in_line),
    ToolSpec("shared_targets", "Compare two drugs: shared target genes, distinct targets and mechanisms.",
             {"drug_a": _s(_DRUG), "drug_b": _s(_DRUG)}, ("drug_a", "drug_b"), "features", omics.shared_targets),
    # -- campaign tools (tools/campaign.py): this round's predictions, candidates and results ---------
    ToolSpec("query_model",
             "The model's predicted mean and standard deviation of synergy and killing, and the chance of "
             "a hit, for a drug pair's untested cell lines (optionally only lines matching a rule). "
             "Never returns measured results.",
             {"drug_a": _s(_DRUG), "drug_b": _s(_DRUG), "rule": _s("Optional. " + _RULE)},
             ("drug_a", "drug_b"), "model", campaign.query_model),
    ToolSpec("resolve",
             "Turn a drug pair and an optional cell-line rule into the experiments still untested, each "
             "with an ID you can pick.",
             {"drug_a": _s(_DRUG), "drug_b": _s(_DRUG), "rule": _s("Optional. " + _RULE)},
             ("drug_a", "drug_b"), "model", campaign.resolve),
    ToolSpec("get_history", "Results of experiments already run in this campaign (revealed results only), "
             "optionally only those with one drug or in lines matching a rule.",
             {"drug": _s("Optional. " + _DRUG), "rule": _s("Optional. " + _RULE)}, (), "oracle",
             campaign.get_history),
    ToolSpec("search_literature",
             "Search PubMed titles and abstracts for mechanism evidence. Papers that report or reanalyse "
             "the screen this campaign's results come from are withheld by a leakage filter, and every "
             "call is logged. PubMed returns only papers that match every word, so use 2-4 key terms, "
             "and if nothing comes back, search again with fewer.",
             {"query": _s("PubMed query of 2-4 key terms, e.g. 'MEK inhibitor KRAS'."),
              "k": {"type": "integer", "minimum": 1, "maximum": retrieval.MAX_K,
                    "description": f"Optional: number of abstracts (default {retrieval.DEFAULT_K})."}},
             ("query",), "literature", retrieval.search_literature),
)

assert all(t.needs in BACKENDS for t in TOOLS)
assert len({t.name for t in TOOLS}) == len(TOOLS)


#: Arguments the agent's tools do not take: the held-out split stays hidden (known issue A5).
AGENT_HIDDEN_ARGS: dict[str, tuple[str, ...]] = {"find_lines": ("split",)}


def offered(backends: Mapping[str, Any], hide_args: Mapping[str, tuple[str, ...]] | None = None) -> list[ToolSpec]:
    """The tools that can run with the backends supplied, without the arguments in `hide_args`."""
    out = []
    for t in TOOLS:
        if t.fn is None or backends.get(t.needs) is None:
            continue
        hidden = set((hide_args or {}).get(t.name, ()))
        if hidden:
            t = replace(t, properties={k: v for k, v in t.properties.items() if k not in hidden},
                        required=tuple(r for r in t.required if r not in hidden))
        out.append(t)
    return out


def pending() -> list[ToolSpec]:
    """Tools declared but not implemented yet."""
    return [t for t in TOOLS if t.fn is None]
