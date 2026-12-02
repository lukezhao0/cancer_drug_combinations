"""M6 Step 8: judge the agent pilot against its pass criteria (m6-agent.md Step 8, with H8).

Per campaign of the pilot grid (`--grid agent_pilot`, 3 seeds x 2 targets), from its run folder:

1. it finished (its rounds file exists) and no cap was reached (`fallbacks.jsonl` kinds
   `campaign_cap` / `round_cap`);
2. every LLM pick cites a hypothesis (code validates scope and liveness at assembly; checked here
   from `picks.jsonl`);
3. its spend is under the campaign cap of its settings;
4. the leak scan is clean (`eval/agent_scan.py`: values, held-out lines, masked names);
5. a rerun from the LLM cache reproduces its reveals with zero live requests (`--replay`; rounds
   that fell back on a provider error are not replayable and are counted apart, H47);
6. H8: at most 2 rounds fall back, and in the other rounds at least 83% of the LLM's slots hold
   valid LLM picks (D-15: the H8 rule as a share, so it holds at any `min_model_slots`).

Descriptive only (never a pass criterion, never a reason to change a setting): the pre-registered
scores (`capped3`, confirmed pairs, hits at 320) next to capped `bo_ucb` on the same seeds
(`--ref`, default `runs/m4_gp_cap5`), the LLM's share of the batch, set-asides, capacity, cost.

    .venv/bin/python scripts/m6_pilot_check.py runs/m6_pilot             # criteria 1-4, 6 + scores ($0)
    .venv/bin/python scripts/m6_pilot_check.py runs/m6_pilot --replay    # + criterion 5: replays every
                                                                         #   campaign from the cache ($0)
    .venv/bin/python scripts/m6_pilot_check.py runs/m8_agent --seeds 0 --expect 8
                                         # mid-grid: seed 0 only; unfinished campaigns are listed as
                                         # not finished (no leak scan until they end), never an error
    .venv/bin/python scripts/m6_pilot_check.py runs/m8_agent --seeds 0 --selectors agent --replay --expect 2
                                         # after the grid: replay a few campaigns only (H75)
Writes `<out>/pilot_report.md`. Exit status 0 if every criterion passes, 1 otherwise.
"""

from __future__ import annotations

import os

# One BLAS thread, as in the grid's worker processes (runner.run_grid): a campaign run or replayed in this
# process with multi-threaded BLAS gets slightly different GP numbers, and a prediction rounded in a prompt
# can then flip, so a cache replay misses (2026-12-01: 3 of 4 v3 replays did, all 4 identical with one
# thread). Set before numpy is imported; an explicit value in the environment wins.
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_var, "1")

import argparse
import importlib.util
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
H8_SHARE = 10 / 12
MAX_FALLBACK_ROUNDS = 2
CAP_KINDS = {"campaign_cap", "round_cap"}
#: provider errors (timeouts, 5xx) are logged as `exception`; such a round is not replayable (H47)
PROVIDER_KINDS = {"exception"}


def jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def plumbing():
    """scripts/m6_plumbing.py as a module (its LiveCalls guard and campaign runner)."""
    spec = importlib.util.spec_from_file_location("m6_plumbing", ROOT / "scripts" / "m6_plumbing.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def wanted(run_id: str, seeds: set[int] | None, selectors: set[str] | None) -> bool:
    """A campaign `<selector>__<target>__s<seed>` passes the --seeds / --selectors filters (H75)."""
    parts = run_id.split("__")
    if len(parts) != 3 or not parts[2].startswith("s"):
        return seeds is None and selectors is None
    return ((seeds is None or int(parts[2].removeprefix("s")) in seeds)
            and (selectors is None or parts[0] in selectors))


def campaign_rows(out: Path, seeds: set[int] | None = None, selectors: set[str] | None = None) -> list[dict]:
    from combo_agent.eval import agent_scan
    from combo_agent.selectors.agent.masking import default_terms, drug_terms
    from combo_agent.tools.store import FeatureStore

    scanner, terms = agent_scan.LeakScanner.from_cache(), drug_terms(FeatureStore(), default_terms())
    rows = []
    for folder in sorted((out / "runs").glob("*.agent")):
        run_id = folder.name.removesuffix(".agent")
        if not wanted(run_id, seeds, selectors):
            continue
        settings = json.loads((out / "runs" / f"{run_id}.settings.json").read_text()) \
            if (out / "runs" / f"{run_id}.settings.json").exists() else {}
        cap = (settings.get("agent") or {}).get("caps", {}).get("usd_campaign")
        rounds, fb = jsonl(folder / "rounds.jsonl"), jsonl(folder / "fallbacks.jsonl")
        picks = [p for p in jsonl(folder / "picks.jsonl") if p.get("source") == "llm"]
        fb_rounds = {f["round"] for f in fb}
        kinds = Counter(f.get("kind", "?") for f in fb)
        ok_rounds = [r for r in rounds if r["round"] not in fb_rounds]
        slots = sum(r.get("llm_slots", 0) for r in ok_rounds)
        llm = sum(r.get("n_llm", 0) for r in ok_rounds)
        spend = max([r.get("spend_campaign", {}).get("usd", 0.0) for r in rounds]
                    + [f.get("spend_campaign", {}).get("usd", 0.0) for f in fb] + [0.0])
        events = Counter(e["op"] for r in rounds for e in r.get("events", []))
        finished = (out / "runs" / f"{run_id}.parquet").exists()
        # the scan needs the campaign's reveals file, written when it ends: a campaign still running
        # (or stopped) is listed as not finished, not scanned, and never crashes the check
        rep = agent_scan.scan_folder(folder, scanner, terms) if finished else None
        rows.append({
            "run_id": run_id, "folder": folder,
            "finished": finished,
            "n_rounds": len({r["round"] for r in rounds} | fb_rounds),
            "capped": sum(kinds[k] for k in CAP_KINDS), "fallbacks": len(fb_rounds), "fallback_kinds": dict(kinds),
            "provider_fallbacks": sum(v for k, v in kinds.items() if k in PROVIDER_KINDS),
            "uncited": sum(1 for p in picks if not p.get("hypothesis_id")), "llm_picks": len(picks),
            "usd": spend, "cap": cap, "flagged": rep.flagged if rep else 0,
            "scan": rep.lines()[0] if rep else f"{run_id}: not finished, not scanned",
            "heldout_model": len(rep.heldout_model) if rep else 0,
            "llm_slots": slots, "n_llm": llm, "share": llm / slots if slots else 0.0,
            "capacity": sum(r.get("llm_capacity", 0) for r in ok_rounds),
            "topup": sum(r.get("n_topup", 0) for r in ok_rounds),
            "set_aside": events["exploit_set_aside"], "set_aside_refused": events["exploit_set_aside_too_early"],
            "code_aside": f"{events['exhausted_set_aside']} / {events['stale_set_aside']}",
            "registered": events["register"], "empty_answers": sum(len(r.get("empty_answers", [])) for r in rounds),
            "exp_hits": sum(r.get("expected_hits") or 0 for r in ok_rounds),
            "exp_hits_ucb": sum(r.get("expected_hits_bo_ucb") or 0 for r in ok_rounds),
        })
    return rows


def grid_settings(out: Path) -> dict:
    """Budget, batch size and per-pair rule of the grid, from its manifest (H75; defaults: 320 / 16 / 5)."""
    grid = {}
    if (out / "manifest.json").exists():
        grid = json.loads((out / "manifest.json").read_text()).get("grid", {})
    return {"budget": grid.get("budget", 320), "batch_size": grid.get("batch_size", 16),
            "max_lines_per_pair": grid.get("max_lines_per_pair", 5)}


def replay_all(out: Path, rows: list[dict], config: Path) -> dict[str, tuple[bool, int, int]]:
    """Criterion 5: rerun every finished campaign in `rows` into `<out>/replay` from the cache,
    refusing any live request. Returns run_id -> (reveals identical, live requests, replay fallbacks)."""
    from combo_agent.eval import runner as rn
    from combo_agent.selectors.agent import load_config_file

    pl = plumbing()
    kw = load_config_file(config)
    features = rn._gp_features()
    live = pl.LiveCalls()
    live.install()
    res = {}
    grid = grid_settings(out)
    for row in rows:
        if not row["finished"]:
            continue
        sel, target, seed = row["run_id"].split("__")
        spec = rn.CampaignSpec(sel, target, int(seed.removeprefix("s")), **grid)
        dest = out / "replay"
        if (dest / "runs" / f"{spec.run_id}.parquet").exists():
            print(f"{spec.run_id}: replay exists, kept")
        else:
            n0 = live.n
            live.refuse = True
            try:
                msg, _ = pl.run(spec, dest, kw, features)
                print(msg, flush=True)
            except RuntimeError as e:  # a live request was refused
                print(f"{spec.run_id}: {e}", flush=True)
            finally:
                live.refuse = False
            row["replay_live"] = live.n - n0
        a = out / "runs" / f"{spec.run_id}.reveals.parquet"
        b = dest / "runs" / f"{spec.run_id}.reveals.parquet"
        same = b.exists() and subprocess.run([sys.executable, str(ROOT / "scripts" / "compare_reveals.py"), str(a), str(b)],
                                             capture_output=True, text=True).returncode == 0
        res[spec.run_id] = (same, row.get("replay_live", 0), len(jsonl(dest / "runs" / f"{spec.run_id}.agent" / "fallbacks.jsonl")))
    return res


def scores(out: Path, refs: list[Path], run_ids: set[str] | None = None) -> list[str]:
    """The pre-registered scores of each pilot campaign next to capped bo_ucb on the same seed."""
    from combo_agent.eval import metrics

    try:
        rounds, reveals = metrics.load_with(out, [r for r in refs if r.exists()])
    except (FileNotFoundError, ValueError) as e:
        return [f"(scores not computed: {e})"]
    runs = metrics.per_run(rounds, reveals, None)
    cols = [c for c in ("capped3_at_320", "confirmed_at_320", "hits_at_320") if c in runs.columns]
    agent = runs[runs.selector.str.startswith("agent")]
    if run_ids is not None and "run_id" in agent.columns:
        agent = agent[agent.run_id.isin(run_ids)]
    lines = ["| campaign | " + " | ".join(f"{c} (agent / bo_ucb)" for c in cols) + " |", "|:--" + "|--:" * len(cols) + "|"]
    for r in agent.itertuples():
        ucb = runs[(runs.selector == "bo_ucb") & (runs.target == r.target) & (runs.seed == r.seed)]
        vals = [f"{getattr(r, c):.0f} / {ucb[c].iloc[0]:.0f}" if len(ucb) else f"{getattr(r, c):.0f} / -" for c in cols]
        lines.append(f"| {r.run_id} | " + " | ".join(vals) + " |")
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", type=Path, help="the pilot grid folder, e.g. runs/m6_pilot")
    ap.add_argument("--replay", action="store_true", help="also replay every campaign from the cache ($0)")
    ap.add_argument("--config", type=Path, default=None, help="agent config (default: <out>/agent_config.yaml)")
    ap.add_argument("--ref", type=Path, nargs="+", default=[ROOT / "runs" / "m4_gp_cap5"],
                    help="capped baseline grid(s), e.g. runs/m4_gp_cap5 runs/endpoint_cap5/exp6_capped for seeds 10-19")
    ap.add_argument("--expect", type=int, default=6, help="campaigns the grid (after the filters) should hold")
    ap.add_argument("--seeds", type=int, nargs="+", default=None, help="only these seeds (e.g. --seeds 0)")
    ap.add_argument("--selectors", nargs="+", default=None, help="only these variants (e.g. --selectors agent)")
    args = ap.parse_args(argv)

    seeds = set(args.seeds) if args.seeds is not None else None
    selectors = set(args.selectors) if args.selectors is not None else None
    rows = campaign_rows(args.out, seeds, selectors)
    rep = replay_all(args.out, rows, args.config or args.out / "agent_config.yaml") if args.replay else {}
    checks = []
    for r in rows:
        same, live_n, rfb = rep.get(r["run_id"], (None, None, None))
        c = {
            "1 finished, not capped": r["finished"] and r["capped"] == 0,
            "2 LLM picks cite a hypothesis": r["uncited"] == 0,
            "3 spend under the cap": r["cap"] is None or r["usd"] <= r["cap"],
            "4 leak scan clean": r["flagged"] == 0,
            "6 H8: <= 2 fallbacks, >= 83% of LLM slots": r["fallbacks"] <= MAX_FALLBACK_ROUNDS and r["share"] >= H8_SHARE,
        }
        if args.replay:
            c["5 replay identical, 0 live"] = bool(same) and live_n == 0 and (rfb == 0 or r["provider_fallbacks"] > 0)
        checks.append(c)
    all_ok = bool(rows) and len(rows) == args.expect and all(all(c.values()) for c in checks)

    names = list(checks[0]) if checks else []
    L = ["# M6 pilot check (Step 8)", "", f"`{args.out}`: {len(rows)} of {args.expect} campaigns.", "",
         "## Verdict", "", f"**{'PASS' if all_ok else 'FAIL'}**" + ("" if args.replay else
         " (criterion 5 not checked: rerun with `--replay`)"), "",
         "| campaign | " + " | ".join(names) + " |", "|:--" + "|:-:" * len(names) + "|"]
    if seeds is not None or selectors is not None:
        L[2] = (f"`{args.out}`: {len(rows)} of {args.expect} campaigns (seeds {sorted(seeds) if seeds else 'all'}, "
                f"variants {sorted(selectors) if selectors else 'all'}); "
                f"{sum(r['finished'] for r in rows)} finished.")
    for r, c in zip(rows, checks):
        if r["finished"]:
            cells = ["pass" if v else "**FAIL**" for v in c.values()]
        else:  # still running or stopped: criteria 2, 3 and 6 so far, no scan yet
            cells = [("not finished" if k.startswith("1 ") else "not scanned" if k.startswith(("4 ", "5 ")) else
                      ("so far pass" if v else "**so far FAIL**")) for k, v in c.items()]
        L.append(f"| {r['run_id']} | " + " | ".join(cells) + " |")
    L += ["", "## Per campaign", "",
          "| campaign | rounds | fallbacks (kinds) | LLM picks / slots | capacity | top-up | registered | set aside "
          "(refused early) | code set-aside (exhausted / stale) | empty answers | USD (cap) | E[hits] LLM rounds vs bo_ucb |",
          "|:--|--:|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]
    for r in rows:
        L.append(f"| {r['run_id']} | {r['n_rounds']} | {r['fallbacks']} {r['fallback_kinds'] or ''} | "
                 f"{r['n_llm']} / {r['llm_slots']} ({r['share']:.0%}) | {r['capacity']} | {r['topup']} | {r['registered']} | "
                 f"{r['set_aside']} ({r['set_aside_refused']}) | {r['code_aside']} | {r['empty_answers']} | {r['usd']:.2f} ({r['cap']}) | "
                 f"{r['exp_hits']:.1f} vs {r['exp_hits_ucb']:.1f} |")
    if rows:
        usd = [r["usd"] for r in rows]
        L += ["", f"Cost: mean ${sum(usd) / len(usd):.2f}, max ${max(usd):.2f} per campaign; total ${sum(usd):.2f}. "
              "Set `caps` in `configs/agent_report.yaml` from these (about 2x the max), and compare the total with "
              "the billing console (hidden reasoning tokens)."]
    L += ["", "## Leak scans", ""] + [f"- {r['scan']}" + (f" ({r['heldout_model']} model echoes)" if r["heldout_model"] else "")
                                      for r in rows]
    if rep:
        L += ["", "## Replay (criterion 5)", "", "| campaign | identical | live requests | replay fallbacks |", "|:--|:-:|--:|--:|"]
        L += [f"| {k} | {'yes' if s else 'NO'} | {n} | {f} |" for k, (s, n, f) in rep.items()]
    L += ["", "## Scores (descriptive only: 3 seeds say nothing about skill; never tune from them)", ""]
    L += scores(args.out, args.ref, {r["run_id"] for r in rows})
    text = "\n".join(L) + "\n"
    (args.out / "pilot_report.md").write_text(text)
    print(text)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
