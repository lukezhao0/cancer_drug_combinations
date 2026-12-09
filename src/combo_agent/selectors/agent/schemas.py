"""What each LLM stage of the round hands back (M6 Step 5; m6-agent.md §3 Step 5).

These are the shapes the model fills, so every field has a default: one malformed item must not
fail a whole stage. Code then checks each item on its own (`AgentMemory.register` for hypotheses,
`assemble.validate_picks` for picks) and refuses the bad ones with a reason the model sees next
time. A stage counts as a schema failure only when its answer can't be parsed at all.

Class names carry the prompt version (`...V1`): SHELDON's cache keys a structured call on the
schema's *name*, not its content (known issue H13), so a changed schema must get a new name. This
module is hashed into every agent run's settings (`config.prompt_sources_digest`).

    stage        call       schema             submitted with
    exploit      complete   ExploitOutV1       -
    explore      complete   ExploreOutV1       -
    select       complete   SelectOutV1        -
    analysis     converse   AnalysisOutV1      the `submit_analysis` tool (recovery: complete)
    comparative  complete   ComparativeOutV1   -
    assemble     complete   AssembleOutV1      -
    critic       complete   CriticOutV1        -
"""

from __future__ import annotations

import copy
from typing import Any, Literal

from pydantic import BaseModel, Field, PrivateAttr, model_validator
from sheldon.methods.stage import submit_tool

SCHEMA_VERSION = "v1"


class ExploitDecision(BaseModel):
    hypothesis: str = Field(default="", description="Hypothesis id, e.g. h3")
    op: Literal["keep", "set_aside"] = Field(default="keep", description="keep it live, or set it aside")
    reason: str = Field(default="", description="Why, citing its tally and observation ids")


class ExploitOutV1(BaseModel):
    decisions: list[ExploitDecision] = Field(default_factory=list)


class HypothesisProposal(BaseModel):
    statement: str = Field(default="", description="The claim, stated so revealed results can test it")
    drugs_a: list[str] = Field(default_factory=list,
                               description="One side of the pair scope: drug names or ChEMBL IDs, or classes "
                                           "written target:GENE (e.g. target:MAP2K1, target:DNA)")
    drugs_b: list[str] = Field(default_factory=list, description="The other side, in the same form")
    context_rule: str = Field(default="", description="Cell-line rule where it should hold; empty for every line")
    mechanism: str = Field(default="", description="The biological mechanism, in one or two sentences")
    level: Literal["mechanistic", "cross_cancer", "statistical"] = Field(
        default="statistical", description="mechanistic needs a context_rule")
    rationale: str = Field(default="", description="Why it could be true, and what result would show it false")
    region: str = Field(default="", description="A short label grouping related hypotheses, e.g. 'MAPK x PI3K'")


class ExploreOutV1(BaseModel):
    hypotheses: list[HypothesisProposal] = Field(default_factory=list)
    revive: list[str] = Field(default_factory=list, description="Ids of set-aside hypotheses to bring back")


class SelectOutV1(BaseModel):
    chosen: list[str] = Field(default_factory=list, description="Hypothesis ids to analyse this round, most valuable first")
    reasoning: str = ""


class VerdictProposal(BaseModel):
    hypothesis: str = Field(default="", description="Hypothesis id")
    relation: Literal["supports", "refutes", "neutral"] = "neutral"
    why: str = ""


#: keys flash-lite used instead of `content` in the plumbing rounds (H64); read only with plumbing_fixes
CONTENT_ALIASES = ("finding", "observation", "text", "description", "title", "why", "note")


class ObservationProposal(BaseModel):
    content: str = Field(default="", description="What was found, checkable by another reader")
    kind: Literal["literature", "database"] = Field(
        default="database", description="literature: from search_literature; database: from the drug or "
                                        "cell-line tools")
    sources: list[str] = Field(default_factory=list, description="PMIDs or tool names it rests on")
    verdicts: list[VerdictProposal] = Field(default_factory=list)

    #: text the model put under another key when it left `content` out (H64). A private attribute, so
    #: the JSON schema the model sees is unchanged; round.py reads it only with `plumbing_fixes`
    _alt_content: str = PrivateAttr(default="")

    @model_validator(mode="wrap")
    @classmethod
    def _keep_alt_content(cls, data: Any, handler: Any) -> ObservationProposal:
        obj = handler(data)
        if isinstance(data, dict) and not str(data.get("content") or "").strip():
            found = [str(data[k]).strip() for k in CONTENT_ALIASES if isinstance(data.get(k), str) and data[k].strip()]
            obj._alt_content = ". ".join(dict.fromkeys(found))
        return obj

    def salvaged_content(self) -> tuple[str, str]:
        """(text, where it came from) for an observation whose `content` is blank: another key the
        model used, else its verdicts' reasons; ("", "") when there is nothing (H64)."""
        if self._alt_content:
            return self._alt_content, "other_key"
        whys = [v.why.strip() for v in self.verdicts if v.why.strip()]
        if whys:
            return " ".join(dict.fromkeys(whys)), "verdict_why"
        return "", ""


class AnalysisOutV1(BaseModel):
    observations: list[ObservationProposal] = Field(default_factory=list)
    candidates: list[str] = Field(default_factory=list,
                                  description="Candidate IDs (e.g. C017) whose results would test this hypothesis best")
    summary: str = Field(default="", description="What the evidence says about the hypothesis, in two sentences")


class Request(BaseModel):
    drug_a: str = ""
    drug_b: str = ""
    rule: str = Field(default="", description="Optional cell-line rule; empty for every untested line")
    hypotheses: list[str] = Field(default_factory=list, description="The hypothesis ids this request separates")
    why: str = Field(default="", description="What result each hypothesis predicts here")


class ComparativeOutV1(BaseModel):
    requests: list[Request] = Field(default_factory=list)


class PickProposal(BaseModel):
    candidate_id: str = Field(default="", description="An ID issued this round, e.g. C017")
    hypothesis_id: str = Field(default="", description="The live hypothesis this pick tests, e.g. h3")
    expected: str = Field(default="hit", description="hit, above_median or below_median")
    reason: str = ""


class AssembleOutV1(BaseModel):
    picks: list[PickProposal] = Field(default_factory=list)


class CriticFlag(BaseModel):
    candidate_id: str = ""
    issue: Literal["redundant", "cannot_discriminate", "low_value", "other"] = "other"
    note: str = ""


class CriticOutV1(BaseModel):
    flags: list[CriticFlag] = Field(default_factory=list)
    revise: bool = Field(default=False, description="True to replace the picks with `picks`")
    picks: list[PickProposal] = Field(default_factory=list, description="The revised pick list (only if revise)")


SUBMIT_ANALYSIS = submit_tool("submit_analysis",
                              "Submit this hypothesis' observations and candidates. Call once, at the end.",
                              AnalysisOutV1)


def _with_required(tool: dict[str, Any]) -> dict[str, Any]:
    """The same tool, with the fields an answer needs marked required in the schema the model sees
    (H64: flash-lite left `content` out of all 13 observations in plumbing round v2 and 16 of 24
    in v1; no field was required). Parsing is unchanged: every field still has a default."""
    out = copy.deepcopy(tool)
    schema = out["input_schema"]
    schema["required"] = ["observations", "candidates", "summary"]
    defs = schema.get("$defs", {})
    if "ObservationProposal" in defs:
        defs["ObservationProposal"]["required"] = ["content", "kind", "sources", "verdicts"]
    if "VerdictProposal" in defs:
        defs["VerdictProposal"]["required"] = ["hypothesis", "relation", "why"]
    return out


#: what `plumbing_fixes` offers instead of SUBMIT_ANALYSIS (H64)
SUBMIT_ANALYSIS_REQUIRED = _with_required(SUBMIT_ANALYSIS)

#: stage -> the schema of its answer
STAGE_SCHEMAS: dict[str, type[BaseModel]] = {
    "exploit": ExploitOutV1, "explore": ExploreOutV1, "select": SelectOutV1, "analysis": AnalysisOutV1,
    "comparative": ComparativeOutV1, "assemble": AssembleOutV1, "critic": CriticOutV1,
}
