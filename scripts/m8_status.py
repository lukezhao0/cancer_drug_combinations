"""Live progress of an agent grid (read-only, $0, safe while the grid runs).

    .venv/bin/python scripts/m8_status.py runs/m8_agent_v2            # once
    .venv/bin/python scripts/m8_status.py runs/m8_agent_v2 --every 60 # refresh every 60 s (Ctrl-C to stop)

Per campaign: rounds done, fallbacks, the LLM's share of its slots (H8: at least 83%), capacity,
code set-asides (H78), picks from code-issued scope IDs (H77), spend; for `agent`, literature searches
and the share with 0 papers (H79). Then totals: finished / running / waiting, spend, provider errors in
the console log, and a rough ETA. Descriptive only: never tune a setting from it (hits are not shown).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

H8 = 10 / 12


def jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:  # a line being written right now
            pass
    return out


def campaign(folder: Path, runs: Path) -> dict:
    run_id = folder.name.removesuffix(".agent")
    rounds, fb = jsonl(folder / "rounds.jsonl"), jsonl(folder / "fallbacks.jsonl")
    fb_rounds = {f.get("round") for f in fb}
    ok = [r for r in rounds if r.get("round") not in fb_rounds]
    slots = sum(r.get("llm_slots", 0) for r in ok)
    n_llm = sum(r.get("n_llm", 0) for r in ok)
    usd = max([r.get("spend_campaign", {}).get("usd", 0.0) for r in rounds]
              + [f.get("spend_campaign", {}).get("usd", 0.0) for f in fb] + [0.0])
    ops = Counter(e.get("op") for r in rounds for e in r.get("events", []))
    src = Counter()
    for r in rounds:
        src.update(r.get("llm_pick_sources", {}))
    lit = jsonl(folder / "literature_audit.jsonl")
    zero = sum(1 for x in lit if not (x.get("returned") if isinstance(x.get("returned"), list) else x.get("returned", 0)))
    return {
        "run_id": run_id, "finished": (runs / f"{run_id}.parquet").exists(),
        "rounds": len({r.get("round") for r in rounds} | fb_rounds), "fallbacks": len(fb_rounds),
        "fb_kinds": dict(Counter(f.get("kind", "?") for f in fb)),
        "share": n_llm / slots if slots else None, "n_llm": n_llm, "slots": slots,
        "low_cap": sum(1 for r in ok if r.get("llm_capacity", 0) < r.get("llm_slots", 0)),
        "aside": ops["exhausted_set_aside"], "stale": ops["stale_set_aside"], "revived": sum(
            1 for r in rounds for e in r.get("events", []) if e.get("op") == "revive" and e.get("status") == "ok"),
        "full": sum(1 for r in rounds for e in r.get("events", []) if e.get("op") == "register"
                    and e.get("status") == "full"),
        "live": rounds[-1].get("n_live", 0) if rounds else 0, "scope": src.get("scope", 0), "usd": usd,
        "searches": len(lit), "zero": zero, "mtime": max((p.stat().st_mtime for p in folder.iterdir()), default=0),
    }


def report(out: Path) -> str:
    runs = out / "runs"
    man = json.loads((out / "manifest.json").read_text()) if (out / "manifest.json").exists() else {}
    grid = man.get("grid", {})
    total = len(grid.get("selectors", [])) * len(grid.get("targets", [])) * len(grid.get("seeds", [])) or None
    budget, batch = grid.get("budget", 320), grid.get("batch_size", 16)
    n_rounds = -(-budget // batch)
    rows = [campaign(f, runs) for f in sorted(runs.glob("*.agent"))] if runs.exists() else []
    now = time.time()
    L = [f"{out}  {datetime.now():%H:%M:%S}  (grid started {man.get('started', '?')})", ""]
    L.append(f"{'campaign':34} {'rnd':>6} {'fb':>3} {'LLM/slots':>12} {'H8':>4} {'lowcap':>6} {'aside':>5} "
             f"{'stale':>5} {'rev':>3} {'full':>4} {'live':>4} {'scope':>5} {'USD':>6} {'lit 0/all':>9}  state")
    for r in rows:
        share = f"{r['share']:.0%}" if r["share"] is not None else "-"
        h8 = "-" if r["share"] is None else ("ok" if r["share"] >= H8 and r["fallbacks"] <= 2 else "LOW")
        idle = now - r["mtime"]
        state = "done" if r["finished"] else (f"running" if idle < 600 else f"STALLED {idle / 60:.0f} min")
        lit = f"{r['zero']}/{r['searches']}" if r["searches"] else "-"
        L.append(f"{r['run_id']:34} {r['rounds']:>3}/{n_rounds:<2} {r['fallbacks']:>3} "
                 f"{r['n_llm']:>5}/{r['slots']:<5} {share:>4} {h8:>4} {r['low_cap']:>6} {r['aside']:>5} "
                 f"{r['stale']:>5} {r['revived']:>3} {r['full']:>4} {r['live']:>4} {r['scope']:>5} {r['usd']:>6.2f} {lit:>9}  {state}"
                 + (f"  {r['fb_kinds']}" if r["fb_kinds"] else ""))
    done = [r for r in rows if r["finished"]]
    running = [r for r in rows if not r["finished"]]
    usd = sum(r["usd"] for r in rows)
    L += ["", f"finished {len(done)}" + (f" of {total}" if total else "") + f", running {len(running)}, "
          f"spent ${usd:.2f}" + (f" (mean ${sum(r['usd'] for r in done) / len(done):.2f} per finished campaign)"
                                if done else "")]
    low = [r["run_id"] for r in done if r["share"] is not None and (r["share"] < H8 or r["fallbacks"] > 2)]
    if low:
        L.append(f"H8 FAIL in finished campaigns: {', '.join(low)}")
    started = man.get("started")
    if started and done and total:
        el = now - datetime.strptime(started, "%Y-%m-%d %H:%M:%S").timestamp()
        frac = (len(done) + sum(r["rounds"] / n_rounds for r in running)) / total
        if frac > 0:
            L.append(f"elapsed {el / 3600:.1f} h; about {el * (1 - frac) / frac / 3600:.1f} h left "
                     f"(rough: {frac:.0%} of the grid's rounds done)")
    log = out.parent / f"{out.name}.console.log"
    if log.exists():
        text = log.read_text(errors="replace")
        L.append(f"console log: {text.count('provider error')} provider errors, {text.count('Traceback')} tracebacks"
                 f" ({log})")
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("--every", type=int, default=0, help="refresh every N seconds")
    args = ap.parse_args(argv)
    if not args.every:
        print(report(args.out))
        return 0
    try:
        while True:
            text = report(args.out)
            print("\033[2J\033[H" + text, flush=True)
            time.sleep(args.every)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
