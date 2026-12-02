"""Real-data dry run of the LLM round on a scripted FakeLLM (no API call, no cost; HANDOFF-m6 §9e row 6).

What it measures, before any paid call:
- prompt size per stage (characters, and tokens estimated as characters / 4: an approximation, the
  provider's tokenizer differs), so the pilot's cost estimate rests on real prompts (H23);
- wall time per round (GP fit + prediction + the round's code; the FakeLLM answers instantly);
- that registration, scope, the per-pair rule and pick validation work on real drug names (and on
  codes in `agent_masked`), and how often the scripted picks are refused;
- the leak scan of each run folder (`eval/agent_scan.py`: tool log, prompts, and in masked runs every
  LLM-facing text for a real name).

The FakeLLM is scripted from the prompts it is shown: explore proposes one hypothesis per shortlist
pair (first rows first), select takes the first five, each analysis calls `query_model` on its pair
and submits one database observation, assemble picks shortlist rows whose pair a live hypothesis
covers (plus one out-of-scope pick, to exercise the refusal). It says nothing about the agent's
quality. `agent` runs with an offline fake literature backend (E1-E3 are open, so no real search).

Run after `runs/m4_gp_cap5` has finished (it fits the GP on real data, like a baseline campaign):

    .venv/bin/python scripts/m6_fake_real.py --out runs/m6_fake_real            # 4 variants, seed 0
    .venv/bin/python scripts/m6_fake_real.py --variants agent_masked --budget 48 --out runs/m6_fake_real
    .venv/bin/python scripts/m6_fake_real.py --config configs/agent_pilot.yaml --out runs/m6_fake_pilot

Writes `<out>/runs/<run_id>.agent/` per campaign and `<out>/fake_real_report.md`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

STAGES = ("exploit", "explore", "select", "analysis", "analysis_recovery", "comparative", "assemble", "assemble_repair", "critic")
PAIR = re.compile(r"^Pair \d+: (.+?) \+ (.+?)\s*$")
CID = re.compile(r"\bC\d{3,}\b")
HYP = re.compile(r"^- \[(h\d+)\]")
SCOPE = re.compile(r"^\s+scope: \[(.+?)\] x \[(.+?)\] ->")


def shortlist_rows(text: str) -> list[tuple[str, tuple[str, str]]]:
    """(candidate ID, (name, name)) for every row of a rendered shortlist, in order."""
    out, pair = [], None
    for line in text.splitlines():
        m = PAIR.match(line.strip())
        if m:
            pair = (m.group(1), m.group(2))
        elif pair and (c := CID.search(line)):
            out.append((c.group(0), pair))
    return out


def live_scopes(text: str) -> dict[str, tuple[set[str], set[str]]]:
    """hid -> (side a names, side b names), from a rendered list of live hypotheses."""
    out, hid = {}, None
    for line in text.splitlines():
        if m := HYP.match(line):
            hid = m.group(1)
        elif hid and (m := SCOPE.match(line)):
            out[hid] = ({x.strip() for x in m.group(1).split(",")}, {x.strip() for x in m.group(2).split(",")})
    return out


def covered(scopes, pair) -> str | None:
    a, b = pair
    for hid, (sa, sb) in scopes.items():
        if (a in sa and b in sb) or (a in sb and b in sa):
            return hid
    return None


def make_responder(S):
    def responder(prompt: str, schema):
        if schema is S.ExploreOutV1:
            pairs = list(dict.fromkeys(p for _, p in shortlist_rows(prompt.split("## The shortlist", 1)[-1])))
            return {"hypotheses": [{"statement": f"{a} and {b} synergize through complementary pathway blockade",
                                    "drugs_a": [a], "drugs_b": [b], "level": "statistical",
                                    "mechanism": "scripted", "region": "scripted"} for a, b in pairs[:5]],
                    "revive": []}
        hids = list(dict.fromkeys(re.findall(r"\[(h\d+)\]", prompt)))
        if schema is S.SelectOutV1:
            return {"chosen": hids[:5]}
        if schema is S.ExploitOutV1:
            return {"decisions": [{"hypothesis": h, "op": "keep", "reason": "scripted"} for h in hids]}
        if schema is S.ComparativeOutV1:
            return {"requests": []}
        if schema is S.AssembleOutV1:
            scopes = live_scopes(prompt.split("## Live hypotheses", 1)[-1].split("## What the analyses found", 1)[0])
            picks, outside = [], None
            for cid, pair in shortlist_rows(prompt.split("## The shortlist", 1)[-1]):
                hid = covered(scopes, pair)
                if hid:
                    picks.append({"candidate_id": cid, "hypothesis_id": hid, "expected": "hit", "reason": "scripted"})
                elif outside is None and scopes:
                    outside = {"candidate_id": cid, "hypothesis_id": next(iter(scopes)), "expected": "hit",
                               "reason": "scripted: out of scope, must be refused"}
            return {"picks": ([outside] if outside else []) + picks[:12]}
        if schema is S.CriticOutV1:
            return {"flags": [], "revise": False}
        if schema is S.AnalysisOutV1:
            return {"observations": [], "candidates": CID.findall(prompt)[:3], "summary": "recovered"}
        return {}

    def tool_responder(prompt: str, tools):
        if "candidate analysis of" in prompt:
            scopes = live_scopes(prompt)
            if scopes:
                sa, sb = next(iter(scopes.values()))
                return {"name": "query_model", "input": {"drug_a": sorted(sa)[0], "drug_b": sorted(sb)[0]}}
            return {"name": "get_history", "input": {}}
        if "tool calls used" in prompt:
            return {"name": "submit_analysis", "input": {
                "observations": [{"content": "scripted: the model's predictions for this pair were read",
                                  "kind": "database", "sources": ["query_model"], "verdicts": []}],
                "candidates": CID.findall(prompt)[:3], "summary": "scripted analysis"}}
        return None

    return responder, tool_responder


class OfflineLiterature:
    def search(self, query: str, k: int = 8) -> dict:
        doc = {"pmid": "1", "year": 2000, "journal": "J", "title": "scripted", "abstract": "scripted"}
        return {"summary": f"1 abstract(s) for {query!r}.\n[PMID 1, 2000, J] scripted\nscripted", "evidence": [doc]}


def jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=Path("runs/m6_fake_real"))
    ap.add_argument("--variants", nargs="+", default=["agent", "agent_no_lit", "agent_single_hyp", "agent_masked"])
    ap.add_argument("--target", default="syn", choices=("syn", "inh"))
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--budget", type=int, default=48, help="paid experiments (48 = 3 rounds of 16)")
    ap.add_argument("--config", type=Path, default=None,
                    help="agent settings file (e.g. configs/agent_pilot.yaml); default: mode llm, code defaults")
    args = ap.parse_args(argv)
    selector_kw = {"mode": "llm"}
    if args.config is not None:
        from combo_agent.selectors.agent import load_config_file

        selector_kw = {**load_config_file(args.config), "mode": "llm"}

    from sheldon.core.llm import FakeLLM

    from combo_agent.eval import agent_scan
    from combo_agent.eval import runner as rn
    from combo_agent.lab.oracle import CAMPAIGN_MAX_LINES_PER_PAIR
    from combo_agent.selectors.agent import llm as agent_llm
    from combo_agent.selectors.agent import schemas as S
    from combo_agent.selectors.agent import selector as agent_selector

    responder, tool_responder = make_responder(S)

    def no_provider(*a, **k):  # never a real call from this script
        raise RuntimeError("m6_fake_real.py must not build a real provider")

    agent_llm.build_llm = no_provider
    agent_selector.build_llm = lambda cfg: FakeLLM(responder=responder, tool_responder=tool_responder, model=cfg.model)
    agent_selector.default_literature = lambda d: OfflineLiterature()

    features = rn._gp_features()
    scanner = agent_scan.LeakScanner.from_cache()
    from combo_agent.selectors.agent.masking import default_terms, drug_terms
    from combo_agent.tools.store import FeatureStore

    terms = drug_terms(FeatureStore(), default_terms())
    report = ["# Real-data FakeLLM dry run (no API call)", "",
              f"Seed {args.seed}, target {args.target}, budget {args.budget}, batch 16, at most "
              f"{CAMPAIGN_MAX_LINES_PER_PAIR} lines per pair. Tokens are estimated as characters / 4.", ""]
    for variant in args.variants:
        spec = rn.CampaignSpec(variant, args.target, args.seed, budget=args.budget, batch_size=16,
                               max_lines_per_pair=CAMPAIGN_MAX_LINES_PER_PAIR)
        folder = args.out / "runs" / f"{spec.run_id}.agent"
        if folder.exists():
            print(f"{folder} exists: delete it or pick another --out", file=sys.stderr)
            return 2
        t0 = time.time()
        # the runner writes the run folder, the settings and the reveals file the scan exempts
        print(rn.run_one(spec, args.out, "full", {}, features, surrogate="gp", diagnostics=False,
                         selector_kw=selector_kw), flush=True)
        wall = time.time() - t0
        prompts = jsonl(folder / "prompts.jsonl")
        size = defaultdict(list)
        for p in prompts:
            size[p["stage"]].append(len(p.get("system", "")) + len(p.get("user", "")))
        rr = jsonl(folder / "rounds.jsonl")
        fb = jsonl(folder / "fallbacks.jsonl")
        rep = agent_scan.scan_folder(folder, scanner, terms)
        n_rounds = max(len(rr), 1)
        report += [f"## {variant}", "",
                   f"- wall time {wall:.0f} s for {len(rr)} rounds ({wall / n_rounds:.0f} s per round, GP included)",
                   f"- fallbacks: {len(fb)}" + (f" ({', '.join(sorted({f['kind'] for f in fb}))})" if fb else ""),
                   f"- slots per round (model / llm / top-up): "
                   + ", ".join(f"{r.get('n_model')}/{r.get('n_llm')}/{r.get('n_topup')}" for r in rr),
                   f"- refused picks per round: {[r.get('n_refused') for r in rr]}",
                   f"- empty answers: {sorted({s for r in rr for s in r.get('empty_answers', [])}) or 'none'}",
                   f"- leak scan: {'clean' if rep.flagged == 0 else f'{rep.flagged} FLAGGED'}", "",
                   "| stage | prompts | mean tokens (est.) | max tokens (est.) |", "|:--|--:|--:|--:|"]
        for st in STAGES:
            if size.get(st):
                v = np.array(size[st]) / 4
                report.append(f"| {st} | {len(v)} | {v.mean():,.0f} | {v.max():,.0f} |")
        per_round = sum(sum(v) for v in size.values()) / 4 / n_rounds
        report += ["", f"Prompt tokens per round, first turns only (est.): {per_round:,.0f}. Candidate-analysis "
                   "conversations re-send their transcript each turn, so a real round sends more.", ""]
        print("\n".join(rep.lines()))
    (args.out / "fake_real_report.md").write_text("\n".join(report) + "\n")
    print("\n".join(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
