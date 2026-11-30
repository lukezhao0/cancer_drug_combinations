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

Status (M6 Step 2): only `mode: ucb` exists, the skeleton that picks exactly what `bo_ucb` picks.
The shortlist and surprise settings are live (they shape what the LLM will be shown; the skeleton
only logs it). The LLM settings and cost caps are recorded now so config files stay stable; they
take effect when the LLM round is built.
"""

from __future__ import annotations

import hashlib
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


class CostCaps(BaseModel):
    """Spending limits. When a round cap is reached, that round falls back to `bo_ucb`; when the
    campaign cap is reached, every remaining round does (the campaign is then flagged `capped`)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    usd_campaign: float = Field(6.0, gt=0)
    usd_round: float = Field(0.60, gt=0)
    calls_round: int = Field(30, ge=1)
    input_tokens_round: int = Field(600_000, ge=1)
    output_tokens_round: int = Field(60_000, ge=1)


class AgentConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = "agent"
    #: "ucb": the skeleton (every pick is a bo_ucb pick). The LLM round arrives in Step 5.
    mode: Literal["ucb"] = "ucb"
    #: batch slots always filled by bo_ucb's own top picks (design §8 step 8)
    min_model_slots: int = Field(4, ge=0)

    #: the shortlist the LLM chooses from (shortlist.py): top by UCB, then by std, then wildcard pairs
    shortlist_ucb: int = Field(200, ge=1)
    shortlist_std: int = Field(50, ge=0)
    shortlist_wild: int = Field(50, ge=0)
    #: at most this many lines per drug pair in the ucb and std sections (0: no cap)
    shortlist_max_lines_per_pair: int = Field(10, ge=0)
    #: a revealed result is a surprise when |measured - predicted| > surprise_z * predicted std
    surprise_z: float = Field(2.0, gt=0)

    use_literature: bool = True
    observation_space: bool = True
    mask_names: bool = False

    model: str = "gemini-3.5-flash-lite"
    temperature: float = Field(0.0, ge=0)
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
        if self.caps.usd_round > self.caps.usd_campaign:
            raise ValueError("caps.usd_round is larger than caps.usd_campaign")
        return self

    def settings(self) -> dict[str, Any]:
        """JSON-ready settings, as written to the run folder."""
        return self.model_dump(mode="json")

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
