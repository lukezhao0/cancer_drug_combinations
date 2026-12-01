"""The agent's records (target_design.md §8 "Records", §9 "Prediction format").

What the LLM proposes and what code freezes from it. Hashed into every agent run's settings
(`config.prompt_sources_digest`), so an edited record never resumes a run made with the old one.

    HypothesisDraft   what the LLM proposes: drugs or drug classes, a cell-line rule, a mechanism
    HypothesisSpec    the draft after code has checked it: drugs resolved, scope expanded to the
                      concrete drug pairs of the pool, rule parsed; frozen at registration
    Prediction        design §9: one machine-checkable claim per drug pair in scope, written when
                      the hypothesis is registered, before anyone looks at held-out lines (H6)
    Pick              one LLM pick: an issued candidate ID, the hypothesis it tests, what it expects
    SavedPrediction   the GP's prediction for a pick, saved when it was picked
    Verdict           a code-computed relation between one revealed result and one hypothesis
    ObsMeta           what we know about an observation beyond SHELDON's record of it

Pair scope. Each side of a hypothesis is a list of drugs, each named by ChEMBL ID or name, or a
drug class written `target:GENE` (every pool drug whose ChEMBL targets include GENE, e.g.
`target:MAP2K1`; for a non-protein target its ChEMBL name, e.g. `target:DNA`). Code expands the two sides to the drug pairs that exist in the campaign's pool
at registration and freezes that list; a class never grows later (H6).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Level = Literal["mechanistic", "cross_cancer", "statistical"]
Outcome = Literal["syn", "inh"]
#: what a pick's result is expected to be. `hit`: at or above the public hit threshold;
#: `above_median` / `below_median`: relative to the median of the campaign's seed set (H2)
Expected = Literal["hit", "above_median", "below_median"]
Relation = Literal["supports", "refutes", "neutral"]
ObsKind = Literal["result", "surprise", "literature", "database"]
#: kinds the LLM may file (results and surprises are filed by code only)
LLM_OBS_KINDS: tuple[str, ...] = ("literature", "database")
#: kinds that are provisional: they may guide but never refute (design §8)
PROVISIONAL_KINDS: tuple[str, ...] = ("literature",)

CLASS_PREFIX = "target:"
MAX_SIDE_ITEMS = 6
MAX_TEXT = 600


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class HypothesisDraft(_Frozen):
    """A hypothesis as the LLM proposes it. Nothing here has been checked against the pool."""

    statement: str = Field(min_length=1, max_length=MAX_TEXT)
    drugs_a: list[str] = Field(min_length=1, max_length=MAX_SIDE_ITEMS)
    drugs_b: list[str] = Field(min_length=1, max_length=MAX_SIDE_ITEMS)
    #: the cell-line condition, in the rule grammar of `tools/rules.py`; None = every line
    context_rule: str | None = None
    mechanism: str = Field("", max_length=MAX_TEXT)
    level: Level = "statistical"
    rationale: str = Field("", max_length=MAX_TEXT)
    region: str = ""

    @field_validator("drugs_a", "drugs_b")
    @classmethod
    def _strip(cls, v: list[str]) -> list[str]:
        out = [s.strip() for s in v if s and s.strip()]
        if not out:
            raise ValueError("each side needs at least one drug or drug class")
        return out

    @field_validator("context_rule")
    @classmethod
    def _blank_rule(cls, v: str | None) -> str | None:
        return v.strip() if v and v.strip() else None

    @model_validator(mode="after")
    def _level_needs_rule(self) -> HypothesisDraft:
        if self.level == "mechanistic" and self.context_rule is None:
            raise ValueError("a mechanistic hypothesis must state a context_rule (design §9)")
        return self


class HypothesisSpec(_Frozen):
    """A registered hypothesis: the draft after code has resolved and frozen it."""

    hid: str
    statement: str
    #: the sides as written, after resolution: drug IDs and `target:GENE` classes
    side_a: list[str]
    side_b: list[str]
    #: every pool drug pair in scope, canonical (drug_a < drug_b), sorted; frozen at registration
    pairs: list[tuple[str, str]]
    context_rule: str | None
    mechanism: str
    level: Level
    outcome: Outcome
    registered_round: int


class Prediction(_Frozen):
    """Design §9: the outcome is higher in rule-true lines than in rule-false lines, for this pair."""

    pair: tuple[str, str]
    outcome: Outcome
    rule: str
    direction: Literal["rule_true_higher"] = "rule_true_higher"
    registered_round: int
    hypothesis_id: str


class Pick(_Frozen):
    """One LLM pick (Step 5 fills these)."""

    candidate_id: str
    hypothesis_id: str
    expected: Expected
    reason: str = Field("", max_length=MAX_TEXT)


class SavedPrediction(_Frozen):
    """The GP's prediction for a picked experiment, saved when it was picked (the next round's GP
    has seen the result, so its prediction is no longer a prediction)."""

    mean: float
    #: predictive std of one measurement (model uncertainty plus noise)
    std: float = Field(gt=0)
    #: the measurement-noise part of `std` (the absolute verdict's margin); None if the model has none
    noise_std: float | None = None


class Verdict(_Frozen):
    """A code-computed relation between one revealed result and one hypothesis (Step 4).

    absolute  the result against a fixed bar: the hit threshold or the seed-set median (H2)
    residual  the result against the GP's own prediction for it, z = (y - mean) / std (H11): a
              hypothesis earns support only when the result beat what the model already expected
    """

    hypothesis_id: str
    expected: Expected
    absolute: Relation
    residual: Relation
    z: float
    #: the relation filed into SHELDON's State (one of the two, by `AgentConfig.verdict_basis`)
    filed: Relation
    why: str


class ObsMeta(_Frozen):
    kind: ObsKind
    provisional: bool
    round: int
    #: experiments the observation is about, as [drug_a, drug_b, cellosaurus_ac]
    triplets: list[tuple[str, str, str]] = []
    #: for code-filed results and surprises: the measured value and the saved prediction
    measured: float | None = None
    saved: SavedPrediction | None = None
    #: code-computed verdicts (results only), with both bases
    verdicts: list[Verdict] = []
    #: why an LLM verdict was changed on filing (e.g. a provisional observation can't refute)
    notes: list[str] = []
