"""M6 plumbing round: one short paid campaign on the real provider, then a free replay from the cache.

The first real LLM calls of the project (HANDOFF-m6 §9g, "one paid calibration round"). It answers
plumbing questions only, never quality ones:

- does the provider accept `temperature` (and `reasoning_effort` when set), and the stage schemas in
  `json_schema` mode (or does SHELDON fall back to `json_object`)?
- does the candidate-analysis tool loop work (Gemini's thought signatures carried between turns)?
- what does a round cost in calls, tokens (new, provider-cached, output) and USD, against the caps?
- do the rules hold on real answers (scope, the 5-line rule, O-10 PMIDs, O-13 evidence kinds), how
  many picks and observations are refused, and does any round fall back to bo_ucb?
- is the run folder leak-scan clean?
- does a rerun from the cache reproduce the batches exactly with **zero** live calls (pilot
  criterion 5)? The replay refuses every live request, so it can never spend money.

Default: `agent_no_lit` (no literature backend, so E1-E3 don't block it), synergy, seed 0, budget 48
(3 rounds of 16 after the 32-experiment seed set), settings from `configs/agent_pilot.yaml`, and a
campaign cap lowered to $1 for this run. Expected cost: a few cents per round.

    .venv/bin/python scripts/m6_plumbing.py                      # dry: what would run, no call
    .venv/bin/python scripts/m6_plumbing.py --yes                # paid run, replay, report
    .venv/bin/python scripts/m6_plumbing.py --replay             # replay + report only ($0)
    .venv/bin/python scripts/m6_plumbing.py --report             # report only, from the folders
    .venv/bin/python scripts/m6_plumbing.py --yes --reasoning-effort low --out runs/m6_plumbing_low

Needs `.env` with OPENAI_BASE_URL (Gemini's OpenAI-compatible endpoint) and OPENAI_API_KEY, both
data bundles, and network access to the endpoint. The LLM cache is `$COMBO_AGENT_LLM_CACHE` or
`data_cache/llm_cache/agent.db` (shared with every later run: keep it). Writes
`<out>/runs/<run_id>.agent/`, `<out>/replay/...` and `<out>/plumbing_report.md`.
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
import json
import logging
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROUNDS_PER_CAMPAIGN = 20  # budget 320 / batch 16


class LiveCalls:
    """Counts the requests that reach the provider (SHELDON builds a request's params only when it is
    really sent, never for a cache hit) and what they carried. `refuse` makes any live request raise."""

    def __init__(self) -> None:
        self.n = 0
        self.params: Counter[str] = Counter()
        self.response_formats: Counter[str] = Counter()
        self.temperatures: Counter[str] = Counter()
        self.refuse = False
        self.installed = False

    def install(self) -> None:
        if self.installed:
            return
        self.installed = True
        from combo_agent.selectors.agent import llm as agent_llm

        original = agent_llm.AgentBackend._params
        live = self

        def counted(backend, req, schema):
            if live.refuse:
                # counted before raising (H74): the selector turns the error into a bo_ucb fallback, so
                # the caller never sees it and this count is the only trace of the attempted request
                live.n += 1
                raise RuntimeError("replay made a live provider request (expected every call from the cache)")
            params = original(backend, req, schema)
            live.n += 1
            live.params.update(k for k in params if k not in ("messages", "tools", "model"))
            rf = params.get("response_format")
            live.response_formats[(rf or {}).get("type", "none") if isinstance(rf, dict) else "none"] += 1
            live.temperatures[str(params.get("temperature", "absent"))] += 1
            return params

        agent_llm.AgentBackend._params = counted


class Messages(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(f"{record.name}: {record.getMessage()}"[:300])


def jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def run(spec, out: Path, kw: dict, features) -> tuple[str, float]:
    from combo_agent.eval import runner as rn

    t0 = time.time()
    msg = rn.run_one(spec, out, "full", {}, features, surrogate="gp", diagnostics=False, selector_kw=kw)
    return msg, time.time() - t0


def folder_of(out: Path, spec) -> Path:
    return out / "runs" / f"{spec.run_id}.agent"


def scan(folder: Path) -> tuple[int, list[str]]:
    from combo_agent.eval import agent_scan
    from combo_agent.selectors.agent.masking import default_terms, drug_terms
    from combo_agent.tools.store import FeatureStore

    rep = agent_scan.scan_folder(folder, agent_scan.LeakScanner.from_cache(), drug_terms(FeatureStore(), default_terms()))
    return rep.flagged, rep.lines()


def reachable(timeout: float = 20.0) -> str | None:
    """None if the provider answers the same client the run uses (one free `models.list()`; an HTTP
    error status still counts as reachable), else the transport error. Run before any paid call: an
    unreachable provider turns every round into a bo_ucb fallback, which costs nothing but measures
    nothing. Both attempts on 2026-12-01 failed this way inside a macOS sandbox: first the host was
    blocked; then the host was allowed but the SDK's TLS check (truststore, the macOS keychain) was
    not (`SSLCertVerificationError OSStatus -26276`), while a plain httpx request got through. So the
    check must go through the SDK, not httpx. Run the paid round from a normal terminal."""
    import os

    import openai
    from sheldon.core.io import load_dotenv

    load_dotenv(ROOT / ".env")
    missing = [k for k in ("OPENAI_BASE_URL", "OPENAI_API_KEY") if not os.environ.get(k)]
    if missing:
        return f"{', '.join(missing)} not set (.env)"
    client = openai.OpenAI(base_url=os.environ["OPENAI_BASE_URL"], api_key=os.environ["OPENAI_API_KEY"],
                           max_retries=0, timeout=timeout)
    try:
        client.models.list()
    except openai.APIStatusError as e:
        if e.status_code in (401, 403):  # answered, but refuses these credentials
            return f"the provider refused the credentials: {e.status_code} {str(e)[:300]}"
        return None  # the provider answered
    except Exception as e:  # noqa: BLE001 - any transport failure means no paid run
        cause = e.__cause__ or e.__context__
        return f"{type(e).__name__}: {e}" + (f" (cause: {cause!r})" if cause else "")
    return None


#: the pilot rule H8 as a share: at least 10 of 12 LLM slots hold valid LLM picks (known-issues H8)
H8_SHARE = 10 / 12


def verdict(first: Path, replay: Path | None, replay_live: int | None, same_ok: bool | None) -> list[str]:
    """One PASS/FAIL line per plumbing criterion, so a run in which every round fell back can never
    read as a success (the identical-replay check is vacuous then: both runs are plain bo_ucb)."""
    fb = jsonl(first / "fallbacks.jsonl")
    calls = jsonl(first / "llm_calls.jsonl")
    fb_rounds = {f["round"] for f in fb}
    n_rounds = max(len(jsonl(first / "rounds.jsonl")), len(fb_rounds))
    llm_rounds = n_rounds - len(fb_rounds)
    flagged, _ = scan(first)
    rows = [("every round ran on the LLM (no fallback to bo_ucb)", not fb and n_rounds > 0,
             f"{llm_rounds} of {n_rounds} rounds; fallbacks: "
             + ("; ".join(f"r{f['round']} {f['reason'][:80]}" for f in fb) or "none")),
            ("calls were logged with tokens and cost", bool(calls) and any(c.get("usd", 0) > 0 for c in calls),
             f"{len(calls)} logged calls, ${sum(c.get('usd', 0.0) for c in calls):.4f}"),
            ("leak scan clean", flagged == 0, f"{flagged} flagged")]
    # H8 (pilot rule): the LLM must really pick. Without this row a run whose LLM picked 1 of 36 slots
    # read PASS (the `low` reasoning round, 2026-12-01)
    rounds = jsonl(first / "rounds.jsonl")
    slots, llm = sum(r.get("llm_slots", 0) for r in rounds), sum(r.get("n_llm", 0) for r in rounds)
    rows.append(("the LLM filled its slots (H8: at least 83%)", slots > 0 and llm >= H8_SHARE * slots,
                 f"{llm} of {slots} LLM slots ({llm / slots:.0%})" if slots else "no LLM slots"))
    if replay is not None and replay.exists():
        rfb = jsonl(replay / "fallbacks.jsonl")
        rows += [("replay made 0 live requests", replay_live == 0, str(replay_live)),
                 ("replay reproduced the paid batches", bool(same_ok) and not rfb and not fb,
                  ("identical" if same_ok else "differs") + (" (vacuous: rounds fell back to bo_ucb)" if fb or rfb else ""))]
    ok = all(r[1] for r in rows)
    return (["## Verdict", "", f"**{'PASS' if ok else 'FAIL'}**", "", "| criterion | result | detail |", "|:--|:--|:--|"]
            + [f"| {n} | {'pass' if g else 'FAIL'} | {d} |" for n, g, d in rows] + [""])


def section(title: str, folder: Path, caps: dict, live: LiveCalls | None, wall: float | None,
            msg: str | None) -> list[str]:
    calls = jsonl(folder / "llm_calls.jsonl")
    rounds = jsonl(folder / "rounds.jsonl")
    fallbacks = jsonl(folder / "fallbacks.jsonl")
    tools = jsonl(folder / "tool_calls.jsonl")
    llm = json.loads((folder / "llm.json").read_text()) if (folder / "llm.json").exists() else {}
    out = [f"## {title}", "", f"- folder: `{folder.relative_to(ROOT) if folder.is_relative_to(ROOT) else folder}`",
           f"- provider: {llm.get('class')}, model {llm.get('model')}, temperature {llm.get('temperature')}, "
           f"reasoning_effort {llm.get('reasoning_effort')}"]
    if msg:
        out.append(f"- runner: `{msg}`")
    if wall is not None:
        n_r = max(len(rounds), len({f["round"] for f in fallbacks}))
        out.append(f"- wall time: {wall:.0f} s for {n_r} rounds ({wall / max(n_r, 1):.0f} s per round, GP included)")
    if live is not None:
        out.append(f"- live provider requests: **{live.n}** (response_format: {dict(live.response_formats) or '-'}; "
                   f"temperature sent: {dict(live.temperatures) or '-'}; params: {sorted(live.params) or '-'})")
    out.append(f"- fallbacks to bo_ucb: **{len(fallbacks)}**"
               + (": " + "; ".join(f"r{f['round']} {f['kind']}: {f['reason'][:160]}" for f in fallbacks) if fallbacks else ""))

    # per round: spend against the caps
    by_round: dict[int, dict] = defaultdict(lambda: Counter())
    for c in calls:
        r = by_round[c["round"]]
        r["calls"] += c.get("calls", 1)
        r["in"] += c.get("input_tokens", 0)
        r["cached"] += c.get("cache_read_tokens", 0)
        r["out"] += c.get("output_tokens", 0)
        r["usd"] += c.get("usd", 0.0)
        r["failed"] += 0 if c.get("ok", True) else 1
    out += ["", "| round | calls | input tok (new) | input tok (provider-cached) | output tok | USD | unparsable answers | "
                "slots model / LLM / top-up | LLM capacity | refused picks |", "|--:|--:|--:|--:|--:|--:|--:|:--|--:|--:|"]
    rr = {r.get("round", i + 1): r for i, r in enumerate(rounds)}
    for i in sorted(set(by_round) | set(rr)):
        b, r = by_round.get(i, Counter()), rr.get(i, {})
        out.append(f"| {i} | {b['calls']} | {b['in']:,} | {b['cached']:,} | {b['out']:,} | {b['usd']:.4f} | {b['failed']} | "
                   f"{r.get('n_model', '-')} / {r.get('n_llm', '-')} / {r.get('n_topup', '-')} | {r.get('llm_capacity', '-')} | "
                   f"{r.get('n_refused', '-')} |")
    paid = [b for b in by_round.values() if b["calls"]]
    if paid:
        n = len(paid)
        mean = {k: sum(b[k] for b in paid) / n for k in ("calls", "in", "cached", "out", "usd")}
        out += ["", f"Mean per round: {mean['calls']:.1f} calls, {mean['in'] + mean['cached']:,.0f} input tokens "
                f"({mean['cached']:,.0f} provider-cached), {mean['out']:,.0f} output tokens, ${mean['usd']:.4f}. "
                f"Caps per round: {caps.get('calls_round')} calls, {caps.get('input_tokens_round'):,} input, "
                f"{caps.get('output_tokens_round'):,} output tokens, ${caps.get('usd_round')}.",
                f"A {ROUNDS_PER_CAMPAIGN}-round campaign at this rate: about **${mean['usd'] * ROUNDS_PER_CAMPAIGN:.2f}** "
                f"(pilot cap ${caps.get('usd_campaign_pilot')}; rounds 1-3 have few hypotheses and short histories, so later "
                "rounds may cost more)."]
    if rounds:
        # the H8 pilot rule (share of the LLM's slots holding valid LLM picks) and what the live
        # hypotheses could supply (H67)
        slots = sum(r.get("llm_slots", 0) for r in rounds)
        llm = sum(r.get("n_llm", 0) for r in rounds)
        capl = [r["llm_capacity"] for r in rounds if "llm_capacity" in r]
        out.append(f"LLM picks: {llm} of {slots} LLM slots ({llm / slots:.0%}; H8 asks at least {H8_SHARE:.0%})"
                   + (f"; the live hypotheses could supply {sum(capl)} (H67)." if capl else ".") if slots else
                   "LLM picks: no LLM slots.")

    # stages
    st: dict[str, Counter] = defaultdict(Counter)
    for c in calls:
        s = st[c["stage"]]
        s["calls"] += 1
        s["ok"] += 1 if c.get("ok", True) else 0
        s["retry"] += 1 if c.get("attempt", 1) > 1 else 0
        s["in"] += c.get("input_tokens", 0) + c.get("cache_read_tokens", 0)
        s["out"] += c.get("output_tokens", 0)
    out += ["", "| stage | calls | parsed | retries | input tok | output tok |", "|:--|--:|--:|--:|--:|--:|"]
    for name, s in st.items():
        out.append(f"| {name} | {s['calls']} | {s['ok']} | {s['retry']} | {s['in']:,} | {s['out']:,} |")

    # the rules on real answers
    events = [e for r in rounds for e in r.get("events", [])]
    ops = Counter(e.get("op") for e in events)
    reg = Counter(e.get("status") for e in events if e.get("op") == "register")
    obs_notes = Counter((n.split(";")[0] if "observation needs" in n or "PMID" in n else n[:80])
                        for e in events if e.get("op") == "observation_refused" for n in e.get("notes", []))
    pick_reasons = Counter(x.get("reason", "")[:70] for r in rounds for x in r.get("refusals", []))
    empty = Counter(s for r in rounds for s in r.get("empty_answers", []))
    tool_use = Counter((t.get("tool"), bool(t.get("ok"))) for t in tools)
    out += ["", f"- events: {dict(ops)}", f"- hypothesis registrations: {dict(reg)}",
            f"- observations refused: {dict(obs_notes) or 'none'}",
            f"- picks refused, by reason: {dict(pick_reasons) or 'none'}",
            f"- empty stage answers: {dict(empty) or 'none'}",
            f"- tool calls (tool, ok): {dict(sorted(tool_use.items(), key=str)) or 'none'}"]
    flagged, lines = scan(folder)
    out += [f"- leak scan: **{'clean' if flagged == 0 else f'{flagged} FLAGGED'}**"]
    if flagged:
        out += ["", "```", *lines[:40], "```"]
    return out + [""]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=ROOT / "runs" / "m6_plumbing")
    ap.add_argument("--variant", default="agent_no_lit", choices=("agent", "agent_no_lit", "agent_single_hyp", "agent_masked"))
    ap.add_argument("--target", default="syn", choices=("syn", "inh"))
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--budget", type=int, default=48, help="paid experiments (48 = 3 rounds of 16)")
    ap.add_argument("--config", type=Path, default=ROOT / "configs" / "agent_pilot.yaml")
    ap.add_argument("--usd-campaign", type=float, default=1.0, help="campaign cap for this run (USD)")
    ap.add_argument("--reasoning-effort", choices=("none", "low", "medium", "high"), default=None,
                    help="override the config's reasoning setting (O-9)")
    ap.add_argument("--yes", action="store_true", help="make the paid calls")
    ap.add_argument("--replay", action="store_true", help="only the free replay and the report")
    ap.add_argument("--report", action="store_true", help="only the report")
    args = ap.parse_args(argv)

    from combo_agent.eval import runner as rn
    from combo_agent.lab.oracle import CAMPAIGN_MAX_LINES_PER_PAIR
    from combo_agent.selectors.agent import load_config_file
    from combo_agent.selectors.agent import llm as agent_llm
    from combo_agent.selectors.agent.config import make_config

    kw = load_config_file(args.config)
    if kw.get("mode") != "llm":
        print(f"{args.config} is not mode: llm", file=sys.stderr)
        return 2
    pilot_cap = kw.get("caps", {}).get("usd_campaign")
    kw["caps"] = {**kw.get("caps", {}), "usd_campaign": args.usd_campaign,
                  "usd_round": min(kw.get("caps", {}).get("usd_round", 0.6), args.usd_campaign)}
    if args.reasoning_effort:
        kw["reasoning_effort"] = args.reasoning_effort
    cfg = make_config(args.variant, **kw)  # validates the settings before anything runs
    spec = rn.CampaignSpec(args.variant, args.target, args.seed, budget=args.budget, batch_size=16,
                           max_lines_per_pair=CAMPAIGN_MAX_LINES_PER_PAIR)
    first, replay = folder_of(args.out, spec), folder_of(args.out / "replay", spec)
    print(f"{spec.run_id}: budget {args.budget} ({args.budget // 16} rounds), model {cfg.model}, temperature "
          f"{cfg.temperature}, reasoning_effort {cfg.reasoning_effort}, caps ${cfg.caps.usd_campaign} campaign / "
          f"${cfg.caps.usd_round} round; LLM cache {agent_llm.cache_path()}; out {args.out}")

    live, replay_live = LiveCalls(), None
    logs = Messages()
    logging.getLogger("sheldon").addHandler(logs)
    logging.getLogger("sheldon").setLevel(logging.INFO)
    wall = msg = rwall = rmsg = None
    if not args.report and not args.replay:
        if not args.yes:
            print("dry run: add --yes to make the paid calls (expected a few cents per round)")
            return 0
        if first.exists():
            print(f"{first} exists: use --replay / --report, or a fresh --out", file=sys.stderr)
            return 2
        err = reachable()
        if err:
            print(f"provider endpoint unreachable, no paid run: {err}", file=sys.stderr)
            return 3
        features = rn._gp_features()
        live.install()
        msg, wall = run(spec, args.out, kw, features)
        print(msg, flush=True)
    if not args.report:
        if replay.exists():
            print(f"{replay} exists: delete it to replay again", file=sys.stderr)
            return 2
        features = rn._gp_features()
        live.install()
        n_before = live.n
        live.refuse = True
        rmsg, rwall = run(spec, args.out / "replay", kw, features)
        live.refuse = False
        replay_live = live.n - n_before
        print(rmsg, flush=True)

    caps = {**cfg.caps.model_dump(), "usd_campaign_pilot": pilot_cap}
    report = ["# M6 plumbing round (real provider)", "",
              f"{spec.run_id}: {args.budget} paid experiments ({args.budget // 16} rounds of 16) after the seed set, at most "
              f"{CAMPAIGN_MAX_LINES_PER_PAIR} lines per pair; settings `{args.config.relative_to(ROOT) if args.config.is_relative_to(ROOT) else args.config}` "
              f"with the campaign cap lowered to ${args.usd_campaign}. Plumbing only: three rounds say nothing about "
              "the agent's quality.", ""]
    if first.exists():
        report += section("Paid run", first, caps, live if wall is not None else None, wall, msg)
    same_ok = None
    if replay.exists():
        report += section("Replay from the cache", replay, caps, None, rwall, rmsg)
        same = subprocess.run([sys.executable, str(ROOT / "scripts" / "compare_reveals.py"), str(args.out),
                               str(args.out / "replay")], capture_output=True, text=True)
        same_ok = same.returncode == 0
        rp = jsonl(replay / "fallbacks.jsonl")
        report += ["## Replay check (pilot criterion 5)", "",
                   f"- live requests during the replay: **{replay_live if replay_live is not None else 'not measured (report only)'}** (must be 0)",
                   f"- revealed experiments identical to the paid run: **{'yes' if same.returncode == 0 else 'NO'}**",
                   f"- replay fallbacks: {len(rp)}", "", "```", (same.stdout + same.stderr).strip()[-1500:], "```", ""]
    if first.exists():
        report[4:4] = verdict(first, replay, replay_live, same_ok)
    fmt = [x for x in logs.lines if "json_schema" in x or "json_object" in x or "retry" in x.lower()]
    report += ["## Provider messages", "", f"- json_schema rejections / retries logged: {len(fmt)}"]
    report += [f"  - {x}" for x in fmt[:10]]
    report += ["", "Not measured here: whether the provider bills hidden reasoning tokens beyond the reported output "
               "tokens. Compare the run's USD with the billing console before setting the pilot caps.", ""]
    path = args.out / "plumbing_report.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(report) + "\n")
    print("\n".join(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
