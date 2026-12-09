"""Agent settings (target_design.md §8): one validated, frozen record per campaign.

A campaign's agent is fully described by its variant name plus an optional YAML file of overrides
(`--agent-config`, e.g. `configs/agent_dev.yaml`). The record is copied into the run folder and
hashed into the run's settings, so every reported number traces back to the exact settings used.

Variants (design §7, §10). The variant name alone sets the ablation flags, and a config file may not
override them, so a run id such as `agent_no_lit__syn__s0` always means the same ablation:

    agent             full system
    agent_no_lit      literature search off
    agent_single_hyp  no separate observation space (one hypothesis set only)
    agent_masked      drug names and ChEMBL IDs replaced by codes; literature off (known issue E7)

The settings record also carries a hash of the prompt templates (`prompts/`), the stage-output
schemas (`records.py`) and the verdict rules whose text the LLM reads (`verdicts.py`), once they
exist: editing any of them changes the digest, so a run never resumes
with mixed prompts (known issues H7, H13). `prompt_version` alone would not catch an unversioned edit.

Modes:
    ucb  the skeleton: every pick is a bo_ucb pick (the plumbing gate; Steps 1-4)
    llm  the LLM round (Step 5, `round.py`): bo_ucb fills `min_model_slots`, the LLM the rest, a
         diversity-aware bo_ucb top-up whatever the LLM leaves. The provider (Step 6, `llm.py`) sends
         temperature 0 and keys its cache on it; pilot and scored runs use `configs/agent_pilot.yaml`
"""

from __future__ import annotations

import hashlib
import os
import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

#: variant name -> the ablation flags it fixes
VARIANTS: dict[str, dict[str, bool]] = {
    "agent": {},
    "agent_no_lit": {"use_literature": False},
    "agent_single_hyp": {"observation_space": False},
    "agent_masked": {"mask_names": True, "use_literature": False},
}
#: flags only the variant name may set
VARIANT_FLAGS = ("use_literature", "observation_space", "mask_names")

AGENT_DIR = Path(__file__).resolve().parent
#: what the LLM is shown and what it must return: hashed into every agent run's settings
PROMPT_DIR = AGENT_DIR / "prompts"
SCHEMA_FILES = ("records.py", "verdicts.py", "schemas.py")
#: modules that write text the LLM reads (stage context, result and surprise lines, the shortlist,
#: tool outputs and tool definitions): also hashed, so an edit there is a new setting (audit 3, H51)
PROMPT_TEXT_FILES = ("round.py", "memory.py", "shortlist.py", "surprises.py", "assemble.py", "masking.py",
                     "../../tools/campaign.py", "../../tools/omics.py", "../../tools/store.py",
                     "../../tools/registry.py", "../../tools/probes.py", "../../tools/rules.py")


def prompt_sources_digest() -> str:
    """sha256 over the prompt templates, the stage-output schema modules and the modules that write
    LLM-facing text (names and bytes, in a fixed order). Files that don't exist are left out."""
    files = sorted(f for f in PROMPT_DIR.rglob("*") if f.is_file()) if PROMPT_DIR.is_dir() else []
    files += [AGENT_DIR / name for name in (*SCHEMA_FILES, *PROMPT_TEXT_FILES) if (AGENT_DIR / name).is_file()]
    h = hashlib.sha256()
    for f in files:
        h.update(Path(os.path.relpath(f, AGENT_DIR)).as_posix().encode() + b"\0")
        h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


class CostCaps(BaseModel):
    """Spending limits. When a round cap is reached, that round falls back to `bo_ucb`; when the
    campaign cap is reached, every remaining round does (the campaign is then flagged `capped`)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    usd_campaign: float = Field(6.0, gt=0)
    usd_round: float = Field(0.60, gt=0)
    #: above the structural maximum (H12): 6 single-call stages + 5 analyses x (3 tool turns + the
    #: submit turn + one recovery call) = 31, plus one schema retry per single-call stage = 37; with
    #: plumbing_fixes the assemble repair adds 2 (39), with fill_slots the explore retry 2 more (41)
    calls_round: int = Field(40, ge=1)
    input_tokens_round: int = Field(600_000, ge=1)
    output_tokens_round: int = Field(60_000, ge=1)


Expectation = Literal["hit", "above_median", "below_median"]


class ChanceRate(BaseModel):
    """The shares of results that support and refute a hypothesis with no skill, for picks with one
    expectation under the filed verdict basis and margin (from the baseline-only verdict replay,
    `scripts/verdict_replay.py`, H30)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    supports: float = Field(ge=0, le=1)
    refutes: float = Field(ge=0, le=1)


class AgentConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = "agent"
    #: "ucb": the skeleton (every pick is a bo_ucb pick); "llm": the LLM round (module docstring)
    mode: Literal["ucb", "llm"] = "ucb"
    #: batch slots always filled by bo_ucb's own top picks (design §8 step 8)
    min_model_slots: int = Field(4, ge=0)

    #: the LLM round (round.py; m6-agent.md Step 5)
    #: hypotheses chosen for candidate analysis per round (design §8 step 5)
    select_k: int = Field(5, ge=1)
    #: tool calls per candidate analysis (design §8 step 6); the submit turn comes on top
    analysis_tool_calls: int = Field(3, ge=0)
    #: new hypotheses explore may propose in one round
    max_new_hypotheses: int = Field(5, ge=0)
    #: LLM picks that may cite one hypothesis in one batch
    max_picks_per_hypothesis: int = Field(6, ge=1)
    #: discriminating requests comparative analysis may make (each is resolved by code to IDs)
    max_requests: int = Field(6, ge=0)
    #: share of results that support (and, separately, refute) a hypothesis with no skill, shown to
    #: exploit next to every tally (H19). 0.17 is the residual basis at z0 = 1 on m4_gp_main bo_ucb
    #: picks (artifacts/m6/verdict_replay_m4_gp_main.md); refresh it with O-6 from the capped replay
    no_skill_rate: float = Field(0.17, ge=0, le=1)
    #: per expectation, the chance shares of supports and refutes for the chosen basis and margin (H30);
    #: when set, they replace `no_skill_rate` in every prompt. Copy them from the replay report
    no_skill_rates: dict[Expectation, ChanceRate] | None = None
    #: the verdict basis and margin `no_skill_rates` were measured at (H52); required with the block
    #: and must equal `verdict_basis` / `verdict_z`, so rates for z0 = 1 can't be shown at z0 = 2
    no_skill_basis: Literal["residual", "absolute", "agree", "per_expectation"] | None = None
    no_skill_z: float | None = None

    #: the shortlist the LLM chooses from (shortlist.py): top by UCB, then by std, then wildcard pairs
    shortlist_ucb: int = Field(200, ge=1)
    shortlist_std: int = Field(50, ge=0)
    shortlist_wild: int = Field(50, ge=0)
    #: at most this many lines per drug pair in the ucb and std sections (0: no cap)
    shortlist_max_lines_per_pair: int = Field(10, ge=0)
    #: a revealed result is a surprise when |measured - predicted| > surprise_z * predicted std
    surprise_z: float = Field(2.0, gt=0)

    #: memory (memory.py; design §8): live-hypothesis cap, rounds a set-aside hypothesis waits
    max_live_hypotheses: int = Field(20, ge=1)
    cooldown_rounds: int = Field(3, ge=0)
    #: H67 (b), decided 2026-12-01 (D-17): exploit may set a hypothesis aside only once code has filed
    #: at least this many results of its picks, or when none of its drug pairs has lines left. One
    #: round (about 5 results) can't tell a hypothesis from chance (sd of supports - refutes about 1.3).
    #: 0: no minimum (the prompt alone asks for "a fair test", as built in Step 5)
    min_results_set_aside: int = Field(0, ge=0)
    #: a hypothesis' scope may cover at most this many drug pairs (frozen at registration, H6)
    max_pairs_per_hypothesis: int = Field(30, ge=1)
    #: code verdicts (verdicts.py): residual margin |z| for support / refute, and which basis is
    #: filed into the State. Provisional defaults until the H2/H11 replay on baseline reveals
    #: (scripts/verdict_replay.py) is reviewed; never set from agent results
    verdict_z: float = Field(1.0, gt=0)
    verdict_basis: Literal["residual", "absolute", "agree", "per_expectation"] = "residual"
    #: what chance gives each result is computed per pick from its saved prediction, with the
    #: model's std widened by this factor (H48; the capped replay's sd(z) is 1.235, H19). 1: a
    #: calibrated model. Baseline-only evidence; never set from agent results
    chance_inflation: float = Field(1.0, ge=1.0)
    #: a `literature` observation is filed only if its sources name a PMID that search_literature
    #: returned in the same analysis (O-10, H34); in agent_no_lit and agent_masked that refuses every
    #: literature observation. False: as built in Step 5 (sources not checked)
    literature_needs_pmid: bool = False
    #: an observation's kind must match a tool its analysis called successfully (O-13, H44):
    #: `literature` only after search_literature, `database` only after a drug or cell-line tool
    #: (query_model, resolve and get_history are not evidence). False: kinds not checked (Step 5)
    kind_matches_tools: bool = False
    #: the fixes from the first real-provider round (plumbing round, 2026-12-01; H59-H62): the assemble
    #: prompt lists, per live hypothesis, the candidate IDs whose drug pair is in its scope (H59) and the
    #: reserved slots by ID (H62); after refusals one repair call is shown the reasons and fills the free
    #: LLM slots (H60); a blank observation is skipped, not refused (H61); the comparative prompt states
    #: the rule grammar (H62). Round v2 (H63-H65): the repair index counts the accepted picks; the
    #: submit tool marks observation fields required and a blank `content` is salvaged; explore says
    #: there is no `or`. False: Step 5 behaviour, every prompt rendered exactly as before
    plumbing_fixes: bool = False
    #: the fixes from the seed-0 rounds of the first full grid (2026-12-01, H77-H79): the LLM filled
    #: only 24-45% of its slots because its live hypotheses had no candidate IDs to cite. With the flag:
    #: before assemble, code issues IDs (with the model's predictions) for the best untested lines of
    #: each live hypothesis' open pairs, so every hypothesis with lines left can be cited (H77); a live
    #: hypothesis none of whose pairs can run another line is set aside by code, can't be revived, and
    #: a new hypothesis with no open pair, or with the scope and rule of a live one, is refused (H78);
    #: every hypothesis states its open pairs; a literature query (same words, any order) that already
    #: returned 0 papers this campaign is not run again (H79). Needs `plumbing_fixes`. False: as before
    capacity_fixes: bool = False
    #: H81 (20-round check, 2026-12-01): a live hypothesis that no LLM pick has cited for this many LLM
    #: rounds in a row (counted from its registration, revival or latest pick; fallback rounds don't
    #: count) is set aside by code at the start of the round, and may be revived after the cooldown
    #: like any set-aside hypothesis. Without it the live set filled to `max_live` by rounds 10-13
    #: with hypotheses never picked (exploit reviews only hypotheses with results, D-17 needs 8
    #: results) and every later registration was refused. Not subject to D-17: it is about
    #: inactivity, not evidence. 0: off
    stale_rounds: int = Field(0, ge=0)
    #: the k0 experiment (2026-12-01, team): the LLM fills every slot (`min_model_slots: 0`). With the
    #: flag: before assemble, code issues IDs for up to 5 lines of up to 6 open pairs per live
    #: hypothesis, also for pairs that already hold an ID (H77 issued 3 lines of 4 pairs, none for a
    #: pair with an ID); explore is told how many picks the live set can supply against the slots; when
    #: it can supply fewer after explore, one `explore_retry` call is shown the shortfall and open pairs
    #: no live hypothesis covers; the assemble repair call also runs when nothing was refused but slots
    #: the live set could fill are still free. Needs `capacity_fixes`. False: as before
    fill_slots: bool = False

    use_literature: bool = True
    observation_space: bool = True
    mask_names: bool = False

    model: str = "gemini-3.5-flash-lite"
    #: sent with every request and part of every cache key (E4; `llm.AgentLLM`)
    temperature: float = Field(0.0, ge=0)
    #: the provider's reasoning setting, sent when set (Gemini's OpenAI endpoint: none, low, medium,
    #: high); None = the provider's default. Open (m6-decisions.md O-9): it changes cost and behaviour
    reasoning_effort: Literal["none", "low", "medium", "high"] | None = None
    #: output-token limit per call
    max_tokens: int = Field(16000, ge=256)
    prompt_version: str = "v1"
    caps: CostCaps = CostCaps()

    @model_validator(mode="after")
    def _consistent(self) -> AgentConfig:
        if self.name not in VARIANTS:
            raise ValueError(f"unknown agent variant {self.name!r}; known: {', '.join(VARIANTS)}")
        for flag, value in VARIANTS[self.name].items():
            if getattr(self, flag) != value:
                raise ValueError(f"{self.name} requires {flag}={value}")
        if self.mask_names and self.use_literature:
            raise ValueError("masked-name runs must turn literature off: abstracts carry real drug names (E7)")
        if self.capacity_fixes and not self.plumbing_fixes:
            raise ValueError("capacity_fixes builds on the scope index of plumbing_fixes: set both")
        if self.fill_slots and not self.capacity_fixes:
            raise ValueError("fill_slots builds on the scope IDs of capacity_fixes: set capacity_fixes (and plumbing_fixes)")
        if self.caps.usd_round > self.caps.usd_campaign:
            raise ValueError("caps.usd_round is larger than caps.usd_campaign")
        if self.no_skill_rates:
            # H52: the rates belong to one basis and margin; refuse them under another
            if self.no_skill_basis is None or self.no_skill_z is None:
                raise ValueError("no_skill_rates needs no_skill_basis and no_skill_z (what they were measured at)")
            if self.no_skill_basis != self.verdict_basis or abs(self.no_skill_z - self.verdict_z) > 1e-9:
                raise ValueError(f"no_skill_rates were measured at basis {self.no_skill_basis}, z0 {self.no_skill_z}; "
                                 f"this config files verdicts at {self.verdict_basis}, z0 {self.verdict_z}")
        return self

    def chance(self, expected: str) -> tuple[float, float]:
        """(supports, refutes) shares a no-skill pick with this expectation collects by chance."""
        if self.no_skill_rates and expected in self.no_skill_rates:
            r = self.no_skill_rates[expected]  # type: ignore[index]
            return r.supports, r.refutes
        return self.no_skill_rate, self.no_skill_rate

    @property
    def max_calls_per_analysis(self) -> int:
        """Model turns in one candidate analysis: its tool calls and the submit turn."""
        return self.analysis_tool_calls + 1

    def settings(self) -> dict[str, Any]:
        """JSON-ready settings, as written to the run folder, with the prompt/schema source hash."""
        return {**self.model_dump(mode="json"), "prompt_sources_sha256": prompt_sources_digest()}

    def digest(self) -> str:
        """sha256 of the settings (key order fixed)."""
        return hashlib.sha256(json.dumps(self.settings(), sort_keys=True).encode()).hexdigest()


def make_config(name: str, /, **overrides: Any) -> AgentConfig:
    """The config of agent variant `name`, with overrides from a config file or a test.

    Raises ValueError for an unknown variant, an override of a variant flag, or a mismatched name."""
    if name not in VARIANTS:
        raise ValueError(f"unknown agent variant {name!r}; known: {', '.join(VARIANTS)}")
    if overrides.get("name", name) != name:
        raise ValueError(f"config names variant {overrides['name']!r}, but the selector is {name!r}")
    fixed = sorted(set(overrides) & set(VARIANT_FLAGS))
    if fixed:
        raise ValueError(f"{', '.join(fixed)} are set by the variant name, not by the config")
    return AgentConfig(**{**overrides, "name": name, **VARIANTS[name]})


def load_config_file(path: Path | str) -> dict[str, Any]:
    """Overrides from a YAML file (a top-level mapping; empty file = no overrides)."""
    import yaml

    data = yaml.safe_load(Path(path).read_text()) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path}: an agent config file must be a mapping of settings")
    return data
