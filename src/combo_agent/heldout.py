"""combo-heldout: predict a drug pair's synergy and killing in held-out cell lines (outcome-scored).

Built by `scripts/build_heldout_task.py`; scored after the run by `scripts/score_heldout.py` against
outcomes this module never reads. `score()` here checks only that the answer parses and covers every
target line. It is not the accuracy score.

Tools are switched by `benchmark_opts`, so ablations are config changes:
  python: true      run_python, preloaded with cell/drug features and this pair's visible outcomes
  lookups: true     feature lookup tools (get_drug, get_cell, find_lines, gene_expression, ...)
  literature: true  search_literature (PubMed, behind the leakage filter)
"""

from __future__ import annotations

import json
import re
from functools import cached_property
from pathlib import Path
from typing import Any

from sheldon.benchmarks.base import Benchmark
from sheldon.core.probes import Probe, ProbeResult
from sheldon.core.registry import benchmarks
from sheldon.core.types import Prediction, RunContext, Score, Task

from combo_agent.data import paths
from combo_agent.tools import probes as tool_probes
from combo_agent.tools import registry
from combo_agent.tools.store import FeatureStore

ROOT = Path(__file__).resolve().parents[2]
TASKS_FILE = ROOT / "artifacts" / "heldout_eval" / "tasks.json"
OUTCOMES = ("synergy", "killing")

QUESTION = """\
Drug pair: {name_a} ({drug_a}) + {name_b} ({drug_b}), tested in the NCI-60 cancer cell-line panel.

Predict, for each of the {n} target cell lines below, this combination's
  synergy: mean Bliss excess (0 = independent action, > 0 = synergy, < 0 = antagonism). Across the
           panel's training data: median 0.0, middle 50% -2.9 to 3.0, 5th-95th percentile -8.9 to 9.3.
  killing: mean combination sensitivity score, CSS (higher = the pair kills more cells). Across the
           panel's training data: median 19, middle 50% 4.9 to 37.9, 5th-95th percentile -3.8 to 63.

Target cell lines (no outcome of any drug combination has been measured in them that you can see):
{targets}

{data_note}
Accuracy is judged by how well your values rank the target lines for each outcome, and by absolute
error. Explain the reasoning behind the main differences between lines.
"""

DATA_NOTE_PYTHON = (
    "Data in run_python (preloaded variables): `pair_training`: this pair's measured synergy and killing "
    "in the panel's other (training) cell lines; `drug_a_by_line` / `drug_b_by_line`: per training line, "
    "the mean synergy and killing of other pairs containing each drug. All three are lists of dicts "
    "(keys: cellosaurus_ac, synergy, killing; plus name and lineage in pair_training). "
    + tool_probes.PYTHON_CONTEXT_DOC
    + " Each run_python call starts fresh: import numpy/pandas and redefine your variables every time. "
    "The other tools are separate tool calls, not Python functions."
)
DATA_NOTE_NONE = "No measured combination outcomes are available to you."

ANSWER_FORMAT = (
    "End with one JSON object mapping every target line's Cellosaurus accession to its predictions, "
    'e.g. {"CVCL_0000": {"synergy": 1.2, "killing": 25.0}, ...}. Every target line must appear, '
    "with numbers (no ranges)."
)

#: Extra words a run_python snippet may not contain: the hidden answers live under this folder.
EXTRA_BLOCKED = ("heldout_eval", "heldout_answers")


class HeldoutPythonProbe(tool_probes.GuardedPythonProbe):
    async def run(self, **kwargs: Any):
        code = str(kwargs.get("code", ""))
        if hit := next((w for w in EXTRA_BLOCKED if w in code.lower()), None):
            out = ProbeResult(summary=f"snippet refused: it mentions {hit!r}. Use the preloaded variables.", ok=False)
            if self.log is not None:
                self.log.write(self.name, {"code": code}, False, out.summary, None)
            return out
        return await super().run(**kwargs)


def parse_prediction(text: str | None) -> dict[str, dict[str, float]] | None:
    """The last JSON object in `text` that maps line IDs to {synergy, killing} numbers."""
    if not text:
        return None
    text = re.sub(r"```(?:json)?", "", str(text))
    best = None
    for m in re.finditer(r"\{", text):
        depth = 0
        for i in range(m.start(), len(text)):
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            if depth == 0:
                try:
                    obj = json.loads(text[m.start():i + 1])
                except json.JSONDecodeError:
                    break
                if isinstance(obj, dict):
                    obj = obj.get("predictions", obj)
                if isinstance(obj, dict) and obj and all(isinstance(v, dict) for v in obj.values()):
                    best = obj
                break
    if best is None:
        return None
    out = {}
    for line, v in best.items():
        try:
            out[str(line).strip()] = {k: float(v[k]) for k in OUTCOMES}
        except (KeyError, TypeError, ValueError):
            continue
    return out or None


@benchmarks.register("combo-heldout")
class ComboHeldout(Benchmark):
    name = "combo-heldout"
    splits = ("eval",)
    blurb = "predict a drug pair's synergy and killing in held-out NCI-60 lines (scored post-hoc)"
    answer_format = ANSWER_FORMAT
    probes_essential = True

    def opt(self, key: str, default: bool = True) -> bool:
        v = self.opts.get(key, default)
        return v if isinstance(v, bool) else str(v).lower() in ("1", "true", "yes")

    @cached_property
    def spec(self) -> dict[str, dict]:
        return {t["id"]: t for t in json.loads(TASKS_FILE.read_text())["tasks"]}

    @cached_property
    def store(self) -> FeatureStore:
        return FeatureStore(self.opts.get("data_cache"))

    @cached_property
    def features_context(self) -> dict[str, Any]:
        return tool_probes.python_context(self.store)

    @cached_property
    def leakage_filter(self):
        """The M5 leakage filter, built from the pool's pair list instead of the M2 fame table."""
        import pandas as pd  # noqa: PLC0415

        from combo_agent.literature import leakage as lk  # noqa: PLC0415
        processed = paths.processed_dir()
        bl = pd.read_parquet(processed / "m5" / "blocklist.parquet")
        citers: dict[str, list[str]] = {}
        for pmid, src in bl.loc[bl.reason == "cites_source", ["pmid", "via"]].itertuples(index=False):
            citers.setdefault(pmid, []).append(src)
        pairs = pd.read_parquet(processed / "pool.parquet", columns=["drug_a", "drug_b"]).drop_duplicates()
        cells = pd.read_parquet(processed / "cells.parquet", columns=["cellosaurus_ac", "cellosaurus_name"])
        return lk.LeakageFilter(lk.load_sources(), citers, lk.load_terms(lk.TERMS_CSV), dict(cells.itertuples(index=False)),
                                list(pairs.itertuples(index=False, name=None)))

    def visible(self, task_id: str) -> dict[str, Any]:
        root = Path(self.opts.get("data_cache") or paths.data_cache())
        return json.loads((root / "heldout_eval" / "visible" / f"{task_id}.json").read_text())

    def check(self) -> list[str]:
        problems = self.store.available()
        if not TASKS_FILE.exists():
            problems.append(f"missing {TASKS_FILE}; run scripts/build_heldout_task.py")
        return problems

    def load(self, split: str = "eval", limit: int | None = None, seed: int = 0) -> list[Task]:
        if split not in self.splits:
            raise ValueError(f"unsupported split: {split}")
        note = DATA_NOTE_PYTHON if self.opt("python") else DATA_NOTE_NONE
        tasks = []
        for tid, t in self.spec.items():
            targets = "\n".join(f"  {x['cellosaurus_ac']}  {x['name']}  ({x['lineage']})" for x in t["targets"])
            q = QUESTION.format(n=len(t["targets"]), data_note=note, **{**t, "targets": targets})
            tasks.append(Task(id=tid, benchmark=self.name, question=q,
                              payload={"targets": [x["cellosaurus_ac"] for x in t["targets"]]}))
        if ids := self.opts.get("task_ids"):
            tasks = [t for t in tasks if t.id in set(ids)]
        return self.subsample(tasks, limit, seed)

    def python_context(self, task: Task) -> dict[str, Any]:
        vis = self.visible(task.id)
        return {**self.features_context, "pair_training": vis["pair_training_outcomes"],
                "drug_a_by_line": vis["drug_a_other_pairs_by_line"], "drug_b_by_line": vis["drug_b_other_pairs_by_line"]}

    def probes(self, task: Task) -> list[Probe]:
        out: list[Probe] = []
        if self.opt("python"):
            out.append(HeldoutPythonProbe(timeout=float(self.opts.get("exec_timeout", 30.0)),
                                          context=self.python_context(task)))
        backends: dict[str, Any] = {}
        if self.opt("lookups"):
            backends["features"] = self.store
        if self.opt("literature"):
            from combo_agent.literature.pubmed import PubMed  # noqa: PLC0415
            from combo_agent.literature.retrieval import LiteratureSearch  # noqa: PLC0415
            log_dir = Path(self.opts.get("literature_log_dir") or ROOT / "runs" / "heldout_literature")
            backends["literature"] = LiteratureSearch(PubMed(), self.leakage_filter, log_dir / f"{task.id}.jsonl")
        return out + tool_probes.as_probes(backends, hide_args=registry.AGENT_HIDDEN_ARGS)

    async def score(self, task: Task, pred: Prediction, ctx: RunContext) -> Score:
        """Not accuracy: the fraction of target lines with a parsed prediction."""
        parsed = parse_prediction(pred.answer if isinstance(pred.answer, str) else json.dumps(pred.answer))
        targets = task.payload["targets"]
        cov = sum(t in (parsed or {}) for t in targets) / len(targets)
        calls: dict[str, int] = {}
        for probe, _ in getattr(ctx.tools, "history", []) or []:
            calls[probe.name] = calls.get(probe.name, 0) + 1
        return Score(task.id, cov, metrics={"coverage": cov, "parsed": float(parsed is not None),
                                            "tool_calls": float(sum(calls.values()))},
                     detail={"tool_calls": calls, "score_meaning": "coverage only; accuracy in score_heldout.py"})
