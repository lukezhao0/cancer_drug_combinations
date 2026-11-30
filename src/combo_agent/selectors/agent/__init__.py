"""The agent (M6, target_design.md §8): the shared GP scores candidates, an LLM reasons over
mechanisms and picks most of each batch from them. Built in steps; see `selector.py` for the status.

    config.py    AgentConfig: variant flags, LLM settings, cost caps; YAML overrides
    selector.py  AgentSelector: the Selector the campaign runner builds once per campaign

Build an agent with `combo_agent.selectors.make("agent_no_lit", artifacts_dir=..., **overrides)`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from combo_agent.selectors.agent.config import VARIANTS, AgentConfig, load_config_file, make_config  # noqa: F401
from combo_agent.selectors.agent.selector import AgentSelector  # noqa: F401


def make_agent(name: str, /, artifacts_dir: Path | str | None = None, **overrides: Any) -> AgentSelector:
    return AgentSelector(make_config(name, **overrides), artifacts_dir=artifacts_dir)
