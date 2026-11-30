"""Leak scan of logged tool outputs (target_design.md §10, known issue A4).

Evaluation code: it reads the hidden outcomes (allowlisted in `tests/test_label_access.py`) to check
what the agent's tools actually returned. Run it on the tool-call logs of every scored run.

**What counts as a leak.** A tool output that names one experiment, a drug pair plus a cell line,
together with a number equal to that experiment's measured synergy or killing score at the rounding
it was printed with (1, 2 or 3 decimals). Anchoring on the experiment, not only the number, is what
makes the scan both sensitive and specific: the hidden outcomes take ~85k distinct 3-decimal values,
so a bare number almost always matches *some* label by chance, but rarely the label of the experiment
it is printed next to.

**Windows.** A number counts only if it sits in the same window as the experiment's names:

* summary text, split into lines and sentences (printed JSON is parsed and treated as objects);
* each JSON object (dict) of the evidence, at every nesting level, with its own fields only (a
  nested object or a list of objects gets its own window);
* long evidence strings (abstracts, a program's printed output), treated like summary text. A
  summary that only repeats an evidence string (run_python's does) is scanned once, via the evidence.

A window that names more than `MAX_NAMES` drugs or lines (a whole feature table, say) is not a
statement about one experiment and is skipped; its smaller sub-objects are still scanned.

Logs come from `tools/probes.py`: `as_probes(..., log=ToolCallLog(path))` writes one JSON line per
tool call (`tool`, `args`, `ok`, `summary`, `evidence`).

Run: python -m combo_agent.eval.leak_scan runs/<campaign>/tool_calls.jsonl [more logs...]
     (exit status 1 if anything is flagged)
"""

from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from combo_agent.data import paths
from combo_agent.lab.oracle import KEY
from combo_agent.lab.splits import TERMS_CSV, load_terms
from combo_agent.literature.leakage import _drug_pattern, line_pattern

DECIMALS = (1, 2, 3)
MAX_NAMES = 6
LONG_TEXT = 200
_NUMBER = re.compile(r"(?<![\w.])-?\d+\.(\d{1,3})(?!\d)")
#: Text windows end at a line break, a sentence end, or a JSON brace/bracket (so printed JSON that was
#: cut short, and so cannot be parsed, still splits into one window per object).
_SENTENCE = re.compile(r"\n|(?<=[.;!?])\s+|[{}\[\]]")


@dataclass(frozen=True)
class Finding:
    record: int          # 0-based index of the log record
    tool: str
    drug_a: str
    drug_b: str
    cellosaurus_ac: str
    outcome: str         # y_syn or y_inh
    printed: str         # the number as printed
    value: float         # the hidden value it matches
    window: str          # the text it was found in (truncated)


class LeakScanner:
    """Finds hidden outcomes printed next to the experiment they belong to."""

    def __init__(self, drug_terms: dict[str, list[str]], line_names: dict[str, str], labels: pd.DataFrame):
        self._drugs = {d: _drug_pattern(sorted({d, *terms})) for d, terms in drug_terms.items()}
        self._lines = {ac: re.compile(rf"{line_pattern(name).pattern}|(?<![\w-]){re.escape(ac)}(?![\w-])",
                                      line_pattern(name).flags)
                       for ac, name in line_names.items()}
        lab = labels.set_index(KEY)[["y_syn", "y_inh"]]
        self._values = {k: (float(s), float(i)) for k, s, i in zip(lab.index, lab["y_syn"], lab["y_inh"])}

    @classmethod
    def from_cache(cls, processed: Path | None = None) -> LeakScanner:
        processed = processed or paths.processed_dir()
        drugs = pd.read_parquet(processed / "drugs.parquet", columns=["drug_id", "preferred_name"])
        terms = load_terms(TERMS_CSV)
        drug_terms = {d: [*terms.get(d, []), str(n)] for d, n in drugs.itertuples(index=False) if isinstance(n, str)}
        cells = pd.read_parquet(processed / "cells.parquet", columns=["cellosaurus_ac", "cellosaurus_name"])
        labels = pd.read_parquet(processed / "labels.parquet", columns=[*KEY, "y_syn", "y_inh"])
        return cls(drug_terms, dict(cells.itertuples(index=False)), labels)

    # -- scanning ---------------------------------------------------------------------------------
    def scan_window(self, text: str) -> list[tuple[tuple[str, str, str], str, str, float]]:
        numbers = list(_NUMBER.finditer(text))
        if not numbers:
            return []
        drugs = sorted(d for d, p in self._drugs.items() if p.search(text))
        if len(drugs) < 2 or len(drugs) > MAX_NAMES:
            return []
        lines = sorted(ac for ac, p in self._lines.items() if p.search(text))
        if not lines or len(lines) > MAX_NAMES:
            return []
        out = []
        for (a, b), c in itertools.product(itertools.combinations(drugs, 2), lines):
            vals = self._values.get((a, b, c))
            if vals is None:
                continue
            for m in numbers:
                printed, ndec = m.group(0), len(m.group(1))
                for name, v in zip(("y_syn", "y_inh"), vals):
                    if ndec in DECIMALS and round(v, ndec) == float(printed):
                        out.append(((a, b, c), name, printed, v))
        return out

    def scan_record(self, record: dict[str, Any], index: int = 0) -> list[Finding]:
        tool = str(record.get("tool", "?"))
        found: dict[tuple, Finding] = {}
        for window in _windows(record):
            for (a, b, c), name, printed, v in self.scan_window(window):
                f = Finding(index, tool, a, b, c, name, printed, v, window[:300])
                found.setdefault((a, b, c, name, printed), f)
        return list(found.values())

    def scan(self, records: Iterable[dict[str, Any]]) -> list[Finding]:
        return [f for i, r in enumerate(records) for f in self.scan_record(r, i)]


def _windows(record: dict[str, Any]) -> Iterator[str]:
    summary = str(record.get("summary") or "")
    evidence = record.get("evidence")
    # A summary that only repeats (a truncation of) an evidence string, as run_python's does, is
    # scanned once, through the evidence, where printed JSON can be split into its objects.
    if not (summary and any(summary.strip() in s for s in _strings(evidence))):
        yield from _text_windows(summary)
    yield from _object_windows(evidence)


def _strings(obj: Any) -> Iterator[str]:
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _strings(v)


def _text_windows(text: str) -> Iterator[str]:
    """Printed JSON is scanned object by object; other text line by line and sentence by sentence."""
    stripped = text.strip()
    if stripped[:1] in "[{":
        try:
            yield from _object_windows(json.loads(stripped))
            return
        except ValueError:
            pass
    yield from (p for p in _SENTENCE.split(text) if p.strip())


def _object_windows(obj: Any) -> Iterator[str]:
    if isinstance(obj, dict):
        yield json.dumps(_own_fields(obj), default=str, ensure_ascii=False)
        for v in obj.values():
            yield from _object_windows(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _object_windows(v)
    elif isinstance(obj, str) and len(obj) > LONG_TEXT:  # e.g. an abstract or a program's printed output
        yield from _text_windows(obj)


def _own_fields(obj: dict) -> dict:
    """An object's own fields for its window: scalars, and lists or dicts of scalars. Nested objects and
    lists of objects (a table of rows, say) are left out; they get windows of their own. Long strings
    are blanked; they are scanned on their own, sentence by sentence."""
    def flat(v: Any) -> Any:
        if isinstance(v, str):
            return "..." if len(v) > LONG_TEXT else v
        if isinstance(v, dict):
            return {k: flat(x) for k, x in v.items()} if not any(isinstance(x, (dict, list, tuple)) for x in v.values()) else "..."
        if isinstance(v, (list, tuple)):
            return [flat(x) for x in v] if not any(isinstance(x, (dict, list, tuple)) for x in v) else "..."
        return v

    return {k: flat(v) for k, v in obj.items()}


def read_log(path: Path) -> list[dict[str, Any]]:
    with Path(path).open() as f:
        return [json.loads(line) for line in f if line.strip()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("logs", nargs="+", type=Path)
    args = ap.parse_args(argv)
    scanner = LeakScanner.from_cache()
    n_flagged = 0
    for log in args.logs:
        records = read_log(log)
        findings = scanner.scan(records)
        n_flagged += len(findings)
        print(f"{log}: {len(records)} tool calls, {len(findings)} flagged")
        for f in findings:
            print("  " + json.dumps(asdict(f), ensure_ascii=False))
    return 1 if n_flagged else 0


if __name__ == "__main__":
    sys.exit(main())
