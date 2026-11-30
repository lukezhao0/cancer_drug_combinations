"""Compare the revealed experiments of campaigns row for row (the M6 skeleton gates).

An agent that adds no LLM picks (`mode: ucb`, M6 Steps 1-3) must reveal exactly what `bo_ucb`
reveals on the same seed. Two ways to call it:

    # two reveals files
    python scripts/compare_reveals.py runs/m6_gate/runs/agent__syn__s0.reveals.parquet \
        runs/m4_gp_main/runs/bo_ucb__syn__s0.reveals.parquet

    # two run folders: every *.reveals.parquet in A is matched by name in B, after renaming
    # selectors with --map (e.g. agent -> bo_ucb)
    python scripts/compare_reveals.py runs/m6_gate runs/m4_gp_main --map agent=bo_ucb

The per-round files (`<run_id>.parquet`: hit counts, distinct hit pairs, ...) are compared too when
both exist. The run id, the selector name and the timing columns are ignored.
Exit code 0 = everything identical, 1 = a mismatch or a missing file.

Evaluation code: it reads reveals files, which hold revealed outcomes. Never call it from a
selector or from anything that runs during a campaign.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

KEYS = ["round", "drug_a", "drug_b", "cellosaurus_ac"]
#: columns that name the run or time it, so they always differ between an agent run and its baseline
IGNORE = {"run_id", "selector", "fit_s", "predict_s", "select_s"}


def _same(p: pd.DataFrame, q: pd.DataFrame) -> tuple[bool, list[str]]:
    cols = [c for c in p.columns if c in q.columns and c not in IGNORE]
    missing = sorted((set(p.columns) ^ set(q.columns)) - IGNORE)
    same = not missing and p[cols].reset_index(drop=True).equals(q[cols].reset_index(drop=True))
    return same, cols


def _rounds_path(reveals: Path) -> Path:
    """`<run_id>.reveals.parquet` -> `<run_id>.parquet`, the runner's per-round file."""
    return reveals.with_name(reveals.name.replace(".reveals.parquet", ".parquet"))


def compare_files(a: Path, b: Path) -> bool:
    x, y = pd.read_parquet(a), pd.read_parquet(b)
    ok, _ = _same(x, y)
    print(f"{a.name} vs {b.name}: {'IDENTICAL' if ok else 'DIFFERENT'} ({len(x)} vs {len(y)} reveals)")
    if not ok:
        cols = [c for c in KEYS if c in x.columns and c in y.columns]
        n = min(len(x), len(y))
        diff = (x[cols].iloc[:n].reset_index(drop=True) != y[cols].iloc[:n].reset_index(drop=True)).any(axis=1)
        if diff.any():
            i = int(diff.idxmax())
            print(f"   first differing row {i} (round {x['round'].iloc[i]}):")
            print("   A:", x[cols].iloc[i].to_dict())
            print("   B:", y[cols].iloc[i].to_dict())
        elif len(x) != len(y):
            print("   same keys on the common rows; lengths differ")
        else:
            print("   same experiments; values or columns differ")
    ra, rb = _rounds_path(a), _rounds_path(b)
    if ra.exists() and rb.exists():
        same, common = _same(pd.read_parquet(ra), pd.read_parquet(rb))
        print(f"   rounds file: {'IDENTICAL' if same else 'DIFFERENT'} on {len(common)} columns (timings ignored)")
        ok = ok and same
    return ok


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("a", type=Path)
    ap.add_argument("b", type=Path)
    ap.add_argument("--map", action="append", default=[], metavar="FROM=TO",
                    help="rename a selector in A's run ids before looking it up in B (repeatable)")
    args = ap.parse_args(argv)
    if args.a.is_file() and args.b.is_file():
        return 0 if compare_files(args.a, args.b) else 1
    rename = dict(m.split("=", 1) for m in args.map)
    files = sorted((args.a / "runs").glob("*.reveals.parquet"))
    if not files:
        print(f"no reveals files in {args.a / 'runs'}")
        return 1
    ok = True
    for f in files:
        selector, rest = f.name.split("__", 1)
        g = args.b / "runs" / f"{rename.get(selector, selector)}__{rest}"
        if not g.exists():
            print(f"missing in B: {g}")
            ok = False
            continue
        ok = compare_files(f, g) and ok
    print("ALL IDENTICAL" if ok else "MISMATCH")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
