"""Leak scan of an agent campaign's run folder: tool outputs **and prompts** (M6 Steps 6-7).

Evaluation code, run after a campaign (never during one): it uses `leak_scan.LeakScanner`, which
reads the hidden outcomes. For each `<out>/runs/<run_id>.agent/` folder it checks:

1. **Values** (A4, Step 6). `tool_calls.jsonl` and `prompts.jsonl` (every prompt sent, in full) for
   a measured synergy or killing value printed next to its experiment, with the reveal-aware
   exemption: a result revealed in an earlier round than the call or prompt is not a leak (results,
   surprises and verdicts quote revealed values on purpose). Each prompt is scanned as one record of
   the round it was sent in, line by line and sentence by sentence, as tool summaries are.
2. **Held-out lines** (A5). No tool output and no prompt may name a held-out line (tool-argument
   echoes and `search_literature` are exempt, as in `leak_scan`). A prompt that names a held-out line
   the agent's own memory or picks already named in that round or earlier (`state_rNN.json`,
   `picks.jsonl`) is reported apart (`heldout_model`) and not flagged (H55): code never sees a
   held-out line (A5), so that name was written by the model and echoed back. Tool outputs get no
   such exemption.
3. **Masked runs** (Step 7; a `mask.json` in the folder):
   - the value scan also recognises the drug codes (`D001`), so `D001 + D017 in MCF-7: 12.345` is
     caught (H4: the scanner knows drugs by real names only, and would skip every masked window);
   - no tool output, tool schema (`tools.json`, the definitions the model was offered) or prompt
     may name a pool drug (ID, name, source label or literature synonym) or print any ChEMBL ID.

Run: python -m combo_agent.eval.agent_scan runs/<out>/runs/*.agent [more folders...]
     Exit status 1 if anything is flagged. Needs the run's `<run_id>.reveals.parquet` beside the folder.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from combo_agent.eval.leak_scan import (Finding, HeldoutMention, LeakScanner, plain_text, read_log, read_reveals,
                                        reveals_for)
from combo_agent.literature.leakage import _drug_pattern

CHEMBL_ID = re.compile(r"\bCHEMBL\d+\b", re.I)
TOOL_LOG, PROMPT_LOG, MASK_FILE, TOOLS_FILE = "tool_calls.jsonl", "prompts.jsonl", "mask.json", "tools.json"


@dataclass(frozen=True)
class NameMention:
    """A real drug name or ChEMBL ID in a masked run's LLM-facing text."""

    source: str      # "tool:<name>" or "prompt:<stage>"
    record: int
    drug_id: str     # the drug named, or "" for a ChEMBL ID that is not a pool drug
    text: str        # the matching text
    window: str


@dataclass
class ScanReport:
    folder: str
    n_tool_calls: int = 0
    n_prompts: int = 0
    masked: bool = False
    findings: list[Finding] = field(default_factory=list)
    heldout: list[HeldoutMention] = field(default_factory=list)
    names: list[NameMention] = field(default_factory=list)
    #: held-out lines in prompts that the model itself wrote earlier (H55): reported, not flagged
    heldout_model: list[HeldoutMention] = field(default_factory=list)

    @property
    def flagged(self) -> int:
        return len(self.findings) + len(self.heldout) + len(self.names)

    def lines(self) -> list[str]:
        head = (f"{self.folder}: {self.n_tool_calls} tool calls, {self.n_prompts} prompts"
                f"{' (masked)' if self.masked else ''}: {len(self.findings)} value(s), "
                f"{len(self.heldout)} held-out line mention(s)"
                + (f", {len(self.names)} unmasked drug name(s)" if self.masked else "")
                + (f" ({len(self.heldout_model)} held-out mention(s) echoing the model's own text, not flagged)"
                   if self.heldout_model else ""))
        return [head, *("  " + json.dumps(asdict(x), ensure_ascii=False) for x in
                        [*self.findings, *self.heldout, *self.names])]


def prompt_records(path: Path) -> list[dict[str, Any]]:
    """`prompts.jsonl` as leak-scan records: one per prompt, its round, the whole text as summary."""
    if not path.exists():
        return []
    out = []
    for rec in read_log(path):
        text = "\n".join(str(rec.get(k) or "") for k in ("system", "user"))
        out.append({"tool": f"prompt:{rec.get('stage', '?')}", "round": rec.get("round"), "args": {},
                    "summary": text, "evidence": None})
    return out


STATE_FILE = re.compile(r"state_r(\d+)\.json$")


#: the stages that open a round: whatever they show comes from code or from earlier rounds
OPENING_STAGES = frozenset({"exploit", "explore"})


def model_text_by_round(folder: Path) -> tuple[dict[int, str], dict[int, str]]:
    """Per round, (the agent's memory snapshot at its end, `state_rNN.json`: hypotheses, observations,
    events; the picks of that round with their reasons, `picks.jsonl`), as text. Every held-out name in
    them was written by the model: code works on the selectable lines only (A5)."""
    memory: dict[int, str] = {}
    for f in folder.glob("state_r*.json"):
        m = STATE_FILE.search(f.name)
        if m:
            memory[int(m.group(1))] = f.read_text()
    picks: dict[int, list[str]] = {}
    if (folder / "picks.jsonl").exists():
        for rec in read_log(folder / "picks.jsonl"):
            if isinstance(rec.get("round"), int):
                picks.setdefault(rec["round"], []).append(json.dumps(rec, ensure_ascii=False))
    return memory, {r: "\n".join(ts) for r, ts in picks.items()}


def split_model_echoes(mentions: list[HeldoutMention], records: list[dict[str, Any]], scanner: LeakScanner,
                       model_text: tuple[Mapping[int, str], Mapping[int, str]]
                       ) -> tuple[list[HeldoutMention], list[HeldoutMention]]:
    """(flagged, echoes). A held-out mention in a prompt of round r is an echo of the model's own text
    (H55) if the line is named in the model's memory or picks of an earlier round, or, for a stage after
    exploit and explore, in the memory snapshot of round r itself (hypotheses registered by explore,
    observations filed by analyses). Same-round picks never count (they are written after assembly), so
    a name code put into a prompt that the model then copied stays flagged, except through a same-round
    observation or hypothesis; code never sees held-out lines (A5), so that path needs a second fault.
    Tool outputs are never echoes."""
    memory, picks = model_text
    flagged, echoes = [], []
    for m in mentions:
        rec = records[m.record]
        tool, r = str(rec.get("tool", "")), rec.get("round")
        pat = scanner._lines.get(m.cellosaurus_ac)
        own = False
        if tool.startswith("prompt:") and isinstance(r, int) and pat is not None:
            texts = [t for q, t in [*memory.items(), *picks.items()] if q < r]
            if tool.removeprefix("prompt:") not in OPENING_STAGES and r in memory:
                texts.append(memory[r])
            own = any(pat.search(t) for t in texts)
        (echoes if own else flagged).append(m)
    return flagged, echoes


def with_codes(scanner: LeakScanner, code_of: Mapping[str, str]) -> LeakScanner:
    """A copy of the scanner that also recognises each drug by its mask code (H4)."""
    return scanner.add_terms({d: [code] for d, code in code_of.items()})


def name_mentions(records: Iterable[dict[str, Any]], terms: Mapping[str, Iterable[str]],
                  extra_text: Iterable[tuple[str, str]] = ()) -> list[NameMention]:
    """Every pool-drug term or ChEMBL ID in the records' outputs (and in `extra_text`: (source, text)
    pairs such as tool schemas). Tool arguments are not checked: they are what the LLM typed."""
    pats = {d: _drug_pattern(sorted(set(ts))) for d, ts in terms.items() if ts}
    out: list[NameMention] = []

    def check(source: str, i: int, text: str) -> None:
        for d, p in pats.items():
            for m in p.finditer(text):
                out.append(NameMention(source, i, d, m.group(0), text[max(0, m.start() - 80):m.end() + 80]))
        for m in CHEMBL_ID.finditer(text):
            if not any(n.record == i and n.source == source and n.text.lower() == m.group(0).lower() for n in out):
                out.append(NameMention(source, i, "", m.group(0), text[max(0, m.start() - 80):m.end() + 80]))

    for i, r in enumerate(records):
        tool = str(r.get("tool", "?"))
        source = tool if tool.startswith("prompt:") else f"tool:{tool}"
        check(source, i, plain_text(r.get("summary"), r.get("evidence")))
    for j, (source, text) in enumerate(extra_text):
        check(source, j, text)
    return out


def scan_folder(folder: Path, scanner: LeakScanner, terms: Mapping[str, Iterable[str]] | None = None,
                revealed: Mapping[tuple[str, str, str], int] | None = None,
                tool_schemas: Iterable[tuple[str, str]] = ()) -> ScanReport:
    """Scan one `<run_id>.agent/` folder. `revealed` defaults to the run's own reveals file; `terms`
    (drug ID -> every name) is needed for the masked-name check; `tool_schemas` adds the tool
    definitions the LLM was offered to that check."""
    folder = Path(folder)
    tools = read_log(folder / TOOL_LOG) if (folder / TOOL_LOG).exists() else []
    prompts = prompt_records(folder / PROMPT_LOG)
    if revealed is None:
        revealed = read_reveals(reveals_for(folder / TOOL_LOG))
    rep = ScanReport(str(folder), len(tools), len(prompts), masked=(folder / MASK_FILE).exists())
    if rep.masked:
        code_of = json.loads((folder / MASK_FILE).read_text())["code_of"]
        if (folder / TOOLS_FILE).exists():
            tool_schemas = [*tool_schemas, ("tools.json", (folder / TOOLS_FILE).read_text())]
        scanner = with_codes(scanner, code_of)
        if terms is None:
            raise ValueError(f"{folder} is a masked run: pass the drug terms for the name check")
        rep.names = name_mentions([*tools, *prompts], terms, tool_schemas)
    records = [*tools, *prompts]
    rep.findings = scanner.scan(records, revealed)
    rep.heldout, rep.heldout_model = split_model_echoes(scanner.heldout_mentions(records), records, scanner,
                                                        model_text_by_round(folder))
    return rep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folders", nargs="+", type=Path, help="<out>/runs/<run_id>.agent folders")
    args = ap.parse_args(argv)
    from combo_agent.selectors.agent.masking import default_terms, drug_terms
    from combo_agent.tools.store import FeatureStore

    scanner = LeakScanner.from_cache()
    terms = drug_terms(FeatureStore(), default_terms())
    flagged = 0
    for folder in args.folders:
        rep = scan_folder(folder, scanner, terms)
        flagged += rep.flagged
        print("\n".join(rep.lines()))
    return 1 if flagged else 0


if __name__ == "__main__":
    sys.exit(main())
