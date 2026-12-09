"""Re-check every abstract a finished grid showed the agent, with the stricter E1 filter (D-18).

The grid ran with the live `LeakageFilter`. This script reads each campaign's
`literature_audit.jsonl`, takes the PMIDs that were *returned* to the agent, loads them from the
PubMed cache (offline: no network, no new requests), and lists every one that
`StrictLeakageFilter` would have withheld, with the rule and the matched names. An empty list means
the literature arms saw nothing the stricter rules block; anything listed goes into the report's
caveats (and the campaign can be named), it is never silently dropped.

    COMBO_OFFLINE=1 .venv/bin/python scripts/audit_literature_leaks.py runs/m8_agent_v3
    # -> runs/m8_agent_v3/literature_leak_audit.md (exit 1 if any shown abstract is flagged)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from combo_agent.literature.leakage_strict import StrictLeakageFilter
from combo_agent.literature.pubmed import Doc, PubMed
from combo_agent.literature.retrieval import OVERFETCH


def replay(pubmed: PubMed, record: dict) -> dict[str, Doc]:
    """The documents one logged search retrieved, from the cache: the same search and fetch
    requests the run made (the cache is keyed by request), so nothing new is sent."""
    pmids = pubmed.search(record["query"], retmax=record["k"] * OVERFETCH)
    return {d.pmid: d for d in pubmed.fetch(pmids)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("grid", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    strict = StrictLeakageFilter.from_build()
    pubmed = PubMed(offline=True)
    rows, missing, n_shown = [], [], 0
    audits = sorted((a.grid / "runs").glob("*.agent/literature_audit.jsonl"))
    for audit in audits:
        run = audit.parent.name.removesuffix(".agent")
        for line in audit.read_text().splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            shown = rec.get("returned", [])
            if not shown:
                continue
            n_shown += len(shown)
            try:
                docs = replay(pubmed, rec)
            except Exception as e:  # a cache miss offline: report, never fetch
                missing.append(f"{run} call {rec.get('call')}: {type(e).__name__}")
                continue
            for pmid in shown:
                d = docs.get(pmid)
                if d is None:
                    missing.append(f"{run} call {rec.get('call')}: PMID {pmid} not in the cache")
                    continue
                dec = strict.check(d)
                if not dec.kept:
                    rows.append((run, rec.get("call"), rec.get("query", ""), pmid, ", ".join(dec.reasons),
                                 json.dumps(dec.matches)[:200], d.title[:120]))
    lines = [f"# Literature leak audit (E1 rules) of `{a.grid}`", "",
             f"Campaigns with a literature log: {len(audits)}. Abstracts shown to the agent: {n_shown}. "
             f"Flagged by the stricter filter: **{len(rows)}**. Not checkable (cache miss): {len(missing)}.", ""]
    if rows:
        lines += ["| Campaign | Call | Query | PMID | Rules | Matches | Title |", "|:--|--:|:--|:--|:--|:--|:--|"]
        lines += ["| " + " | ".join(str(x).replace("|", "/") for x in r) + " |" for r in rows]
        lines += [""]
    if missing:
        lines += ["Not checked:", ""] + [f"- {m}" for m in missing[:50]] + [""]
    out = a.out or a.grid / "literature_leak_audit.md"
    out.write_text("\n".join(lines))
    print(f"{n_shown} shown abstracts, {len(rows)} flagged, {len(missing)} unchecked -> {out}")
    return 1 if rows or missing else 0


if __name__ == "__main__":
    sys.exit(main())
