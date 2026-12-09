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
tool call (`tool`, `args`, `ok`, `summary`, `evidence`, and `round` when the agent sets it).

**Revealed results are not leaks.** `get_history` prints results the oracle has already revealed,
next to their experiments, which is exactly the pattern above. With `revealed` (experiment -> the
round it was revealed in, from the campaign's `.reveals.parquet`), a match is exempt when its
experiment was revealed in an earlier round than the call was made in. A record without a round
gets no exemption, so a log that does not record rounds is scanned strictly.

**Held-out lines** (known issue A5, `heldout_mentions`): the agent's tools must never name a
held-out line. Echoes of the agent's own arguments are exempt (a held-out name the agent typed comes
back as "unknown cell line", the same answer as for a line not in the screen), and so is
`search_literature`, whose abstracts name cell lines freely without saying which are in the panel.

Run: python -m combo_agent.eval.leak_scan runs/<campaign>/tool_calls.jsonl [more logs...]
       [--reveals <run>.reveals.parquet | --reveals-auto] [--heldout]
     `--reveals-auto` takes each log's reveals from its own run: for `<run_id>.agent/<log>`, the
     sibling `<run_id>.reveals.parquet`. Exit status 1 if anything is flagged.
"""

from __future__ import annotations

import argparse
import copy
import itertools
import json
import re
import sys
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from combo_agent.data import paths
from combo_agent.lab.oracle import KEY
from combo_agent.lab.splits import TERMS_CSV, load_terms
from combo_agent.literature.leakage import AMBIGUOUS_LINES, _drug_pattern, line_pattern

DECIMALS = (1, 2, 3)
MAX_NAMES = 6
LONG_TEXT = 200
_NUMBER = re.compile(r"(?<![\w.])-?\d+\.(\d{1,3})(?!\d)")
#: Text windows end at a line break, a sentence end, or a JSON brace/bracket (so printed JSON that was
#: cut short, and so cannot be parsed, still splits into one window per object).
_SENTENCE = re.compile(r"\n|(?<=[.;!?])\s+|[{}\[\]]")


#: tools whose output may name held-out lines (abstracts mention cell lines freely)
HELDOUT_EXEMPT_TOOLS = frozenset({"search_literature"})


@dataclass(frozen=True)
class HeldoutMention:
    record: int
    tool: str
    cellosaurus_ac: str
    window: str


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

    def __init__(self, drug_terms: dict[str, list[str]], line_names: dict[str, str], labels: pd.DataFrame,
                 heldout: Iterable[str] = ()):
        self.heldout = frozenset(heldout)
        self._drugs = {d: _drug_pattern(sorted({d, *terms})) for d, terms in drug_terms.items()}
        self._lines = {ac: _scan_line_pattern(ac, name) for ac, name in line_names.items()}
        lab = labels.set_index(KEY)[["y_syn", "y_inh"]]
        self._values = {k: (float(s), float(i)) for k, s, i in zip(lab.index, lab["y_syn"], lab["y_inh"])}

    def add_terms(self, extra: Mapping[str, Iterable[str]]) -> LeakScanner:
        """A copy that also recognises each drug by the extra terms given for it (e.g. its mask code
        in a masked run, H4). Drugs the scanner doesn't know are ignored; this scanner is unchanged."""
        out = copy.copy(self)
        pats = dict(self._drugs)
        for d, terms in extra.items():
            terms = [t for t in ([terms] if isinstance(terms, str) else terms) if t]
            if d in pats and terms:
                alt = "|".join(f"(?<![\\w-]){re.escape(t)}(?![\\w-])" for t in terms)
                pats[d] = re.compile(f"(?:{pats[d].pattern})|{alt}", pats[d].flags)
        out._drugs = pats
        return out

    @classmethod
    def from_cache(cls, processed: Path | None = None) -> LeakScanner:
        processed = processed or paths.processed_dir()
        drugs = pd.read_parquet(processed / "drugs.parquet", columns=["drug_id", "preferred_name"])
        terms = load_terms(TERMS_CSV)
        drug_terms = {d: [*terms.get(d, []), str(n)] for d, n in drugs.itertuples(index=False) if isinstance(n, str)}
        cells = pd.read_parquet(processed / "cells.parquet", columns=["cellosaurus_ac", "cellosaurus_name", "split"])
        labels = pd.read_parquet(processed / "labels.parquet", columns=[*KEY, "y_syn", "y_inh"])
        heldout = cells.loc[cells["split"] != "selectable", "cellosaurus_ac"]
        return cls(drug_terms, dict(zip(cells["cellosaurus_ac"], cells["cellosaurus_name"])), labels, heldout)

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

    def scan_record(self, record: dict[str, Any], index: int = 0,
                    revealed: Mapping[tuple[str, str, str], int] | None = None) -> list[Finding]:
        """Findings in one record. With `revealed`, experiments revealed before the record's round
        are exempt (module docstring)."""
        tool = str(record.get("tool", "?"))
        call_round = record.get("round")
        found: dict[tuple, Finding] = {}
        for window in _windows(record):
            for (a, b, c), name, printed, v in self.scan_window(window):
                if revealed is not None and call_round is not None:
                    when = revealed.get((a, b, c))
                    if when is not None and when < int(call_round):
                        continue
                f = Finding(index, tool, a, b, c, name, printed, v, window[:300])
                found.setdefault((a, b, c, name, printed), f)
        return list(found.values())

    def scan(self, records: Iterable[dict[str, Any]],
             revealed: Mapping[tuple[str, str, str], int] | None = None) -> list[Finding]:
        return [f for i, r in enumerate(records) for f in self.scan_record(r, i, revealed)]

    def heldout_mentions(self, records: Iterable[dict[str, Any]]) -> list[HeldoutMention]:
        """Held-out lines named in tool outputs (not in the call's own arguments; module docstring)."""
        out = []
        for i, r in enumerate(records):
            tool = str(r.get("tool", "?"))
            if tool in HELDOUT_EXEMPT_TOOLS:
                continue
            text = plain_text(r.get("summary"), r.get("evidence"))
            args = plain_text(r.get("args") or {})
            for ac in sorted(self.heldout):
                m = self._lines[ac].search(text) if ac in self._lines else None
                if m and not self._lines[ac].search(args):
                    out.append(HeldoutMention(i, tool, ac, text[max(0, m.start() - 100):m.end() + 100]))
        return out


def _scan_line_pattern(ac: str, name: str) -> re.Pattern[str]:
    """A line's name (any spelling) or accession. Ambiguous names ("SR", "M14") match as whole words,
    case-sensitively: the literature filter accepts them only before "cells" and the like, but the
    tools print "SR (Lymphoid): ...", so that rule would hide such a line's values from the scan. A
    false match still needs both drugs and that experiment's exact value in the same window."""
    base = line_pattern(name)
    alternatives = [base.pattern, rf"(?<![\w-]){re.escape(ac)}(?![\w-])"]
    if name in AMBIGUOUS_LINES:
        alternatives.append(rf"(?-i:(?<![\w-]){re.escape(name)}(?![\w-]))")
    return re.compile("|".join(alternatives), base.flags)


def _windows(record: dict[str, Any]) -> Iterator[str]:
    summary = str(record.get("summary") or "")
    evidence = record.get("evidence")
    # A summary that only repeats (a truncation of) an evidence string, as run_python's does, is
    # scanned once, through the evidence, where printed JSON can be split into its objects.
    if not (summary and any(summary.strip() in s for s in _strings(evidence))):
        yield from _text_windows(summary)
    yield from _object_windows(evidence)


def plain_text(*objs: Any) -> str:
    """Every string in the objects (dict keys included, numbers as printed), one per line, unescaped.
    Not `json.dumps`: it prints a newline as `\\n`, so a name at the start of a line followed an `n`
    and failed the `(?<![\\w-])` boundary of every name pattern (found 2026-12-01: a held-out line
    at the start of a prompt line was not flagged)."""
    out: list[str] = []

    def walk(o: Any) -> None:
        if isinstance(o, str):
            out.append(o)
        elif isinstance(o, dict):
            for k, v in o.items():
                walk(str(k))
                walk(v)
        elif isinstance(o, (list, tuple, set)):
            for v in o:
                walk(v)
        elif o is not None:
            out.append(str(o))

    for o in objs:
        walk(o)
    return "\n".join(out)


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


def read_reveals(path: Path) -> dict[tuple[str, str, str], int]:
    """experiment -> the round it was revealed in, from a campaign's `.reveals.parquet`."""
    df = pd.read_parquet(path, columns=[*KEY, "round"])
    return {(str(a), str(b), str(c)): int(r) for a, b, c, r in df[[*KEY, "round"]].itertuples(index=False)}


def reveals_for(log: Path) -> Path:
    """`<out>/runs/<run_id>.agent/<log>` -> `<out>/runs/<run_id>.reveals.parquet`."""
    folder = Path(log).parent
    if not folder.name.endswith(".agent"):
        raise ValueError(f"{log}: --reveals-auto needs a log inside a <run_id>.agent/ folder")
    return folder.with_name(folder.name[: -len(".agent")] + ".reveals.parquet")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("logs", nargs="+", type=Path)
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--reveals", type=Path, default=None,
                       help="a campaign's .reveals.parquet: exempt results revealed before each call's round")
    group.add_argument("--reveals-auto", action="store_true",
                       help="use each log's own run's reveals (<run_id>.agent/ -> <run_id>.reveals.parquet)")
    ap.add_argument("--heldout", action="store_true", help="also flag any held-out line named in a tool output")
    args = ap.parse_args(argv)
    scanner = LeakScanner.from_cache()
    fixed = read_reveals(args.reveals) if args.reveals else None
    n_flagged = 0
    for log in args.logs:
        records = read_log(log)
        revealed = read_reveals(reveals_for(log)) if args.reveals_auto else fixed
        findings = scanner.scan(records, revealed)
        mentions = scanner.heldout_mentions(records) if args.heldout else []
        n_flagged += len(findings) + len(mentions)
        extra = f", {len(mentions)} held-out line mention(s)" if args.heldout else ""
        print(f"{log}: {len(records)} tool calls, {len(findings)} flagged{extra}")
        for f in [*findings, *mentions]:
            print("  " + json.dumps(asdict(f), ensure_ascii=False))
    return 1 if n_flagged else 0


if __name__ == "__main__":
    sys.exit(main())
