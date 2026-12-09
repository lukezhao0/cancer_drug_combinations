"""M8 report: the agent grid against the capped baselines (design §11; decisions D-23 to D-25).

Builds on `eval/metrics.py` (unchanged) and adds what an agent grid needs:

- the **one confirmatory test** (D-25): `agent` > `bo_ucb` on synergy `capped3`, one-sided paired
  Wilcoxon signed-rank over the shared seeds, α = 0.05; printed first, with its verdict;
- every other contrast, descriptive: each agent arm vs `bo_ucb` (both targets, three scores), the
  ablation family `agent` vs `agent_masked` / `agent_no_lit` / `agent_single_hyp` (one-sided,
  Holm within the family), and the no-skill stand-in from experiment 6 as a reference row;
- **agent operations** per campaign from its `.agent/` logs: LLM slot share and the H8 bar (83%,
  fallback rounds excluded, as `scripts/m6_pilot_check.py`), fallback rounds and provider
  fallbacks (H47), spend and tokens, cost per hit and per `capped3` (D-24: every agent-arm score is
  shown next to its share);
- the fame split (famous / middle / obscure) of `capped3`, confirmed pairs and hits;
- hit diversity by drug-target class pair (class = a drug's ChEMBL target genes, or the target
  name for DNA-type targets; `selectors/agent/memory.ScopeResolver`; 7 drugs have none, H22);
- the M7 summary when `<grid>/m7/` exists (`python -m combo_agent.eval.m7 <grid>` first).

Traceability (the M8 gate): every number in `report_m8.md` is computed from `per_run_m8.parquet`
and `agent_ops.parquet`, which are computed from the campaign files. `--check` recomputes both from
the campaign files, checks the hit curves against `results.parquet` (written by `metrics`), rebuilds
the report text from the saved tables and fails on any difference.

    python -m combo_agent.eval.metrics runs/m8_agent_v3 --with runs/m4_gp_cap5     # results.parquet
    python -m combo_agent.eval.m8_report runs/m8_agent_v3 --with runs/m4_gp_cap5 \
        --standins runs/endpoint_cap5/exp6_capped --figures
    python -m combo_agent.eval.m8_report runs/m8_agent_v3 --with runs/m4_gp_cap5 \
        --standins runs/endpoint_cap5/exp6_capped --check
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from combo_agent.data import paths
from combo_agent.eval import metrics as mx

ALPHA = 0.05
H8_SHARE = 0.83
PRIMARY_ARM, COMPARATOR = "agent", "bo_ucb"
ABLATIONS = ("agent_masked", "agent_no_lit", "agent_single_hyp")
AGENT_ARMS = (PRIMARY_ARM, *ABLATIONS)
STANDIN = "standin_k8"          # the no-skill stand-in at the decided share (D-15: 8 LLM slots)
SCORES = ("capped3_at_320", "confirmed_at_320", "hits_at_320")
SCORE_NAMES = {"capped3_at_320": "capped3", "confirmed_at_320": "confirmed pairs", "hits_at_320": "hits"}
CAP_KINDS = {"campaign_cap", "round_cap"}
PROVIDER_KINDS = {"exception"}


# -- per campaign ----------------------------------------------------------------------------------


def _jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def agent_ops(folder: Path) -> dict:
    """Operations of one finished agent campaign, from its `.agent/` logs."""
    rounds, fb = _jsonl(folder / "rounds.jsonl"), _jsonl(folder / "fallbacks.jsonl")
    calls = _jsonl(folder / "llm_calls.jsonl")
    fb_rounds = {f["round"] for f in fb}
    kinds = Counter(f.get("kind", "?") for f in fb)
    ok = [r for r in rounds if r["round"] not in fb_rounds]
    slots = sum(r.get("llm_slots", 0) for r in ok)
    llm = sum(r.get("n_llm", 0) for r in ok)
    rate_limit = sum(1 for f in fb if re.search(r"rate.?limit", json.dumps(f), flags=re.I))
    spend = max([r.get("spend_campaign", {}).get("usd", 0.0) for r in rounds]
                + [f.get("spend_campaign", {}).get("usd", 0.0) for f in fb] + [0.0])
    live = [c for c in calls if not c.get("cached")]
    return {
        "run_id": folder.name.removesuffix(".agent"),
        "rounds": len({r["round"] for r in rounds} | fb_rounds),
        "fallback_rounds": len(fb_rounds), "cap_fallbacks": sum(kinds[k] for k in CAP_KINDS),
        "provider_fallbacks": sum(kinds[k] for k in PROVIDER_KINDS), "rate_limit_fallbacks": rate_limit,
        "llm_slots": slots, "llm_picks": llm, "llm_share": llm / slots if slots else 0.0,
        "h8_pass": bool(slots and llm / slots >= H8_SHARE and len(fb_rounds) <= 2),
        "low_capacity_rounds": sum(1 for r in ok if r.get("llm_capacity", 0) < r.get("llm_slots", 0)),
        "usd": float(spend), "llm_calls": len(calls), "llm_calls_live": len(live),
        "input_tokens": int(sum(c.get("input_tokens", 0) for c in calls)),
        "output_tokens": int(sum(c.get("output_tokens", 0) for c in calls)),
        "cache_read_tokens": int(sum(c.get("cache_read_tokens", 0) for c in calls)),
    }


def drug_classes(store=None) -> dict[str, str]:
    """drug ID -> class key: its sorted ChEMBL target genes (or DNA-type target name), else unknown."""
    from combo_agent.selectors.agent.memory import ScopeResolver
    from combo_agent.tools.store import FeatureStore

    genes = ScopeResolver.from_store((store or FeatureStore()).view()).drug_genes
    return {d: ("|".join(sorted(g)) if g else "unknown") for d, g in genes.items()}


def extra_scores(reveals: pd.DataFrame, run_id: str, target: str, fame_of: dict, classes: dict,
                 budget: int = 320) -> dict:
    """Fame split of the three scores and target-class diversity, from one campaign's reveals."""
    rv = reveals[reveals["run_id"] == run_id]
    paid = rv[rv["round"] > 0].sort_values("round", kind="stable").head(budget)
    hits = paid[paid[f"hit_{target}"].astype(bool)]
    out = {}
    fame = pd.Series([fame_of.get((a, b), "unknown") for a, b in zip(hits["drug_a"], hits["drug_b"])],
                     index=hits.index, dtype=object)
    for f in mx.FAME:
        h = hits[fame == f]
        per_pair = h.groupby(["drug_a", "drug_b"]).size()
        out[f"capped3_{f}"] = float(np.minimum(per_pair, 3).sum())
        out[f"confirmed_{f}"] = float((per_pair >= 2).sum())
    cls = {frozenset((classes.get(a, "unknown"), classes.get(b, "unknown")))
           for a, b in zip(hits["drug_a"], hits["drug_b"])}
    out["hit_class_pairs_at_320"] = float(len(cls))
    return out


def build_per_run(grid: Path, refs: list[Path], standins: Path | None = None,
                  fame_path: Path | None = None, classes: dict | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(per-run scores, agent operations): the two tables every number in the report comes from."""
    rounds, reveals = mx.load_with(grid, refs)
    seeds = set(rounds.loc[rounds["selector"].isin(AGENT_ARMS), "seed"]) or set(rounds["seed"])
    if standins is not None and (standins / "runs").exists():
        if mx.rule_of(standins) != mx.rule_of(grid):
            raise ValueError(f"{standins} was run under {mx.rule_of(standins)!r}, {grid} under {mx.rule_of(grid)!r}")
        r2, v2 = mx.load(standins)
        keep = r2[(r2["selector"] == STANDIN) & r2["seed"].isin(seeds)]
        rounds = pd.concat([rounds, keep], ignore_index=True)
        reveals = pd.concat([reveals, v2[v2["run_id"].isin(set(keep["run_id"]))]], ignore_index=True)
    fame_path = fame_path or paths.processed_dir() / "m2" / "pair_fame.parquet"
    fame = pd.read_parquet(fame_path, columns=["drug_a", "drug_b", "fame"]) if fame_path.exists() else None
    runs = mx.per_run(rounds, reveals, fame)
    fame_of = {} if fame is None else {(a, b): f for a, b, f in fame.itertuples(index=False)}
    classes = drug_classes() if classes is None else classes
    extra = [{"run_id": r.run_id, **extra_scores(reveals, r.run_id, r.target, fame_of, classes)}
             for r in runs.itertuples()]
    runs = runs.merge(pd.DataFrame(extra), on="run_id", how="left")
    ops = [agent_ops(f) for f in sorted((grid / "runs").glob("*.agent"))
           if (grid / "runs" / f"{f.name.removesuffix('.agent')}.parquet").exists()]
    ops = pd.DataFrame(ops) if ops else pd.DataFrame(columns=["run_id", "llm_share", "h8_pass", "usd"])
    if len(ops):
        runs = runs.merge(ops[["run_id", "llm_share", "h8_pass", "usd"]], on="run_id", how="left")
        runs["h8_pass"] = runs["h8_pass"].astype("boolean")
        for s in ("hits_at_320", "capped3_at_320"):
            runs[f"usd_per_{s.split('_at')[0]}"] = runs["usd"] / runs[s].where(runs[s] > 0)
    runs = runs.sort_values(["target", "selector", "seed"]).reset_index(drop=True)
    return runs, ops.sort_values("run_id").reset_index(drop=True) if len(ops) else ops


# -- statistics ------------------------------------------------------------------------------------


def paired(runs: pd.DataFrame, a: str, b: str, target: str, score: str) -> dict:
    """One-sided paired test that arm `a` beats arm `b` on `score`, over their shared seeds."""
    x = runs[(runs.selector == a) & (runs.target == target)].set_index("seed")[score]
    y = runs[(runs.selector == b) & (runs.target == target)].set_index("seed")[score]
    s = sorted(x.index.intersection(y.index))
    if not s:
        return {"n": 0, "mean_a": np.nan, "mean_b": np.nan, "diff": np.nan, "lo": np.nan, "hi": np.nan,
                "p": np.nan, "wins": 0}
    d = x[s].to_numpy(float) - y[s].to_numpy(float)
    lo, hi = mx.bootstrap_ci(d)
    return {"n": len(s), "mean_a": float(x[s].mean()), "mean_b": float(y[s].mean()), "diff": float(d.mean()),
            "lo": lo, "hi": hi, "p": mx.paired_p(x[s].to_numpy(), y[s].to_numpy()), "wins": int((d > 0).sum())}


def confirmatory(runs: pd.DataFrame, expected_seeds: int = 10) -> dict:
    r = paired(runs, PRIMARY_ARM, COMPARATOR, "syn", "capped3_at_320")
    if r["n"] < expected_seeds:
        verdict = f"INCOMPLETE ({r['n']} of {expected_seeds} paired seeds): no verdict"
    elif r["p"] < ALPHA and r["diff"] > 0:
        verdict = f"`agent` beats `bo_ucb` (one-sided p < {ALPHA})"
    else:
        verdict = f"not shown: `agent` does not beat `bo_ucb` at α = {ALPHA}"
    return {**r, "verdict": verdict}


# -- report ----------------------------------------------------------------------------------------


def _f(x, nd: int = 1) -> str:
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{nd}f}"


def _p(x) -> str:
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.3g}"


def _mean_ci(v: pd.Series, nd: int = 1) -> str:
    v = v.dropna()
    if not len(v):
        return "—"
    lo, hi = mx.bootstrap_ci(v.to_numpy())
    return f"{v.mean():.{nd}f} ({_f(lo, nd)}–{_f(hi, nd)})"


def power_text(n: int) -> str:
    if n == 10:
        return ("At 10 seeds the power to detect a true +20% gain is 55–74% (experiment 6, "
                "`artifacts/endpoint_exp/report_cap5.md` §3), so \"not shown\" is weak evidence of no effect (F-1).")
    if n == 20:
        return ("At 20 seeds experiment 6 simulated 82–94% power for a true +20% gain with 4-12 LLM slots "
                "(`artifacts/endpoint_exp/report_cap5.md` §3); 16 LLM slots were not simulated.")
    return f"{n} paired seeds; see experiment 6 (`artifacts/endpoint_exp/report_cap5.md` §3) for power."


def standin_text() -> str:
    if STANDIN == "standin_k8":
        return ("`standin_k8`: the no-skill stand-in of experiment 6 (8 `bo_ucb` slots + 8 random shortlist picks, "
                "same rule): the score an LLM with no skill would get at the decided share (D-15).")
    k = int(STANDIN.removeprefix("standin_k"))
    return (f"`{STANDIN}`: the no-skill stand-in ({k} `bo_ucb` slots + {16 - k} random shortlist picks, same rule): "
            "the score an LLM with no skill would get at this grid's share.")


def seeds_model_caveat(grid: Path, n: int) -> str:
    model, slots = "gemini-3.5-flash-lite", None
    cfg = grid / "agent_config.yaml"
    if cfg.exists():
        import yaml

        body = yaml.safe_load(cfg.read_text()) or {}
        model, slots = body.get("model", model), body.get("min_model_slots")
    if n == 10 and model == "gemini-3.5-flash-lite" and slots in (None, 8):
        return "- 10 seeds (D-1; F-1 flags 20 for a confirmatory claim); one model, `gemini-3.5-flash-lite` (D-2)."
    share = "" if slots is None else f"; `bo_ucb` keeps {slots} of 16 slots, the LLM chooses the rest"
    return f"- {n} seeds; one model, `{model}`{share}."


def report(runs: pd.DataFrame, ops: pd.DataFrame, grid: Path, m7_dir: Path | None = None,
           expected_seeds: int = 10) -> str:
    arms = [a for a in (*AGENT_ARMS, COMPARATOR, STANDIN) if a in set(runs.selector)]
    others = sorted(set(runs.selector) - set(arms))
    c = confirmatory(runs, expected_seeds)
    L = [f"# M8 report: the agent vs the capped baselines (`{grid}`)", "",
         "Generated by `combo_agent.eval.m8_report` from `per_run_m8.parquet` and `agent_ops.parquet`. Scores at 320 "
         "charged experiments under the 5-lines-per-pair rule; mean over seeds with bootstrap 95% CIs. "
         "Pre-registration: `docs/project-notes/m6-decisions.md` D-3, D-4, D-23 to D-25.", "",
         "## 1. Confirmatory test (D-25)", "",
         "`agent` > `bo_ucb` on synergy `capped3`, one-sided paired Wilcoxon signed-rank over seeds, α = 0.05.", "",
         "| Paired seeds | `agent` | `bo_ucb` | Difference (95% CI) | Seeds `agent` ahead | p | Verdict |",
         "|--:|--:|--:|--:|--:|--:|:--|",
         f"| {c['n']} | {_f(c['mean_a'])} | {_f(c['mean_b'])} | {_f(c['diff'])} ({_f(c['lo'])}–{_f(c['hi'])}) | "
         f"{c['wins']} of {c['n']} | {_p(c['p'])} | {c['verdict']} |", "",
         power_text(expected_seeds), ""]
    if PRIMARY_ARM in set(runs.selector) and "llm_share" in runs:
        a = runs[(runs.selector == PRIMARY_ARM) & (runs.target == "syn")]
        L += [f"`agent` synergy campaigns: LLM slot share {_f(100 * a['llm_share'].mean(), 0)}% on average; "
              f"{int((~a['h8_pass'].astype(bool)).sum())} of {len(a)} below the H8 bar (D-24).", ""]

    L += ["## 2. All arms (descriptive)", ""]
    for target in ("syn", "inh"):
        t = runs[runs.target == target]
        if not len(t):
            continue
        L += [f"### `{target}`", "",
              "| Arm | Seeds | capped3 | confirmed pairs | hits | Δ capped3 vs `bo_ucb` (p) | LLM share | below H8 | USD / campaign |",
              "|:--|--:|--:|--:|--:|--:|--:|--:|--:|"]
        for arm in [*arms, *others]:
            g = t[t.selector == arm]
            if not len(g):
                continue
            pr = paired(runs, arm, COMPARATOR, target, "capped3_at_320") if arm != COMPARATOR else None
            share = g["llm_share"].dropna() if "llm_share" in g else pd.Series(dtype=float)
            below = int((~g["h8_pass"].dropna().astype(bool)).sum()) if "h8_pass" in g and len(share) else None
            L.append(f"| {arm} | {len(g)} | {_mean_ci(g['capped3_at_320'])} | {_mean_ci(g['confirmed_at_320'])} | "
                     f"{_mean_ci(g['hits_at_320'])} | "
                     + (f"{_f(pr['diff'])} ({_p(pr['p'])})" if pr and pr["n"] else "—") + " | "
                     + (f"{_f(100 * share.mean(), 0)}%" if len(share) else "—") + " | "
                     + (f"{below} of {len(share)}" if below is not None else "—") + " | "
                     + (_f(g["usd"].mean(), 2) if "usd" in g and g["usd"].notna().any() else "—") + " |")
        L += [""]
        if STANDIN in set(t.selector):
            L += [standin_text(), ""]

    L += ["## 3. Ablations (descriptive; one-sided, Holm within the family)", ""]
    fam = {v: paired(runs, PRIMARY_ARM, v, "syn", "capped3_at_320") for v in ABLATIONS}
    ps = {k: v["p"] for k, v in fam.items() if v["n"] and not np.isnan(v["p"])}
    adj = mx.holm(ps) if ps else {}
    L += ["`agent` vs each variant on synergy `capped3`.", "",
          "| Contrast | Paired seeds | Difference (95% CI) | p | Holm p | Reading |", "|:--|--:|--:|--:|--:|:--|"]
    reading = {"agent_masked": "> 0: names help (memory or name-based reasoning)",
               "agent_no_lit": "> 0: the literature tool helps",
               "agent_single_hyp": "> 0: several competing hypotheses help"}
    for v, r in fam.items():
        L.append(f"| `agent` − `{v}` | {r['n']} | {_f(r['diff'])} ({_f(r['lo'])}–{_f(r['hi'])}) | {_p(r['p'])} | "
                 f"{_p(adj.get(v, np.nan))} | {reading[v]} |")
    L += [""]
    for target in ("syn", "inh"):
        rows = [(arm, s, paired(runs, arm, COMPARATOR, target, s)) for arm in AGENT_ARMS for s in SCORES]
        rows = [x for x in rows if x[2]["n"]]
        if not rows:
            continue
        L += [f"Each agent arm vs `bo_ucb`, `{target}` (one-sided p, uncorrected):", "",
              "| Arm | Score | Paired seeds | Difference (95% CI) | p |", "|:--|:--|--:|--:|--:|"]
        L += [f"| {a} | {SCORE_NAMES[s]} | {r['n']} | {_f(r['diff'])} ({_f(r['lo'])}–{_f(r['hi'])}) | {_p(r['p'])} |"
              for a, s, r in rows]
        L += [""]

    if "capped3_famous" in runs:
        L += ["## 4. By pair fame (LLM memory check, design §10)", "",
              "Mean per campaign at 320. If the agent's gain over `bo_ucb` sits on famous pairs only, and vanishes "
              "in `agent_masked`, it came from memory. The zero-shot probe (`artifacts/m5/memory_probe.md`) found "
              "synergy guesses at chance and killing guesses informative.", ""]
        for target in ("syn", "inh"):
            t = runs[runs.target == target]
            if not len(t):
                continue
            L += [f"`{target}`:", "", "| Arm | capped3 famous / middle / obscure | confirmed famous / middle / obscure | "
                  "hits famous / middle / obscure |", "|:--|--:|--:|--:|"]
            for arm in [*arms, *others]:
                g = t[t.selector == arm]
                if not len(g):
                    continue
                trip = lambda p: " / ".join(_f(g[f"{p}{f}"].mean()) for f in mx.FAME)  # noqa: E731
                L.append(f"| {arm} | {trip('capped3_')} | {trip('confirmed_')} | {trip('hits_')} |")
            L += [""]

    L += ["## 5. Discovery speed and diversity (descriptive)", ""]
    for target in ("syn", "inh"):
        t = runs[runs.target == target]
        if not len(t):
            continue
        L += [f"`{target}`:", "", "| Arm | Hits @80 | @160 | @320 | AUC | Exp. to 10 hits | Distinct hit pairs | "
              "Target-class pairs | Lines with hits | Cross-outcome hits |", "|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]
        for arm in [*arms, *others]:
            g = t[t.selector == arm]
            if len(g):
                L.append(f"| {arm} | {_f(g.hits_at_80.mean())} | {_f(g.hits_at_160.mean())} | {_f(g.hits_at_320.mean())} | "
                         f"{_f(g.auc.mean(), 3)} | {_f(g.exp_to_10.mean(), 0)} | {_f(g.hit_pairs_at_320.mean())} | "
                         f"{_f(g.hit_class_pairs_at_320.mean())} | {_f(g.hit_lines_at_320.mean())} | "
                         f"{_f(g.cross_hits_at_320.mean())} |")
        L += [""]

    if len(ops):
        o = ops.copy()
        o["selector"] = o["run_id"].str.split("__").str[0]
        o["target"] = o["run_id"].str.split("__").str[1]
        L += ["## 6. Agent operations (D-24)", "",
              "LLM share = valid LLM picks / LLM slots in rounds that did not fall back (H8 bar: 83%, at most 2 fallback "
              "rounds). Provider fallbacks must be 0 for a campaign to count as run as designed (H47).", "",
              "| Arm | Target | Campaigns | LLM share | below H8 | Fallback rounds | Provider / rate-limit fallbacks | "
              "USD / campaign | USD / hit | USD / capped3 | Input / output tokens per campaign (M) |",
              "|:--|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]
        r2 = runs.set_index("run_id")
        for (sel, tgt), g in o.groupby(["selector", "target"], sort=True):
            idx = g["run_id"][g["run_id"].isin(r2.index)]
            uh = r2.loc[idx, "usd_per_hits"].mean() if len(idx) else np.nan
            uc = r2.loc[idx, "usd_per_capped3"].mean() if len(idx) else np.nan
            L.append(f"| {sel} | {tgt} | {len(g)} | {_f(100 * g.llm_share.mean(), 0)}% | {int((~g.h8_pass.astype(bool)).sum())} | "
                     f"{int(g.fallback_rounds.sum())} | {int(g.provider_fallbacks.sum())} / {int(g.rate_limit_fallbacks.sum())} | "
                     f"{_f(g.usd.mean(), 2)} | {_f(uh, 3)} | {_f(uc, 3)} | "
                     f"{_f(g.input_tokens.mean() / 1e6, 2)} / {_f(g.output_tokens.mean() / 1e6, 3)} |")
        L += ["", f"Total spend over {len(o)} campaigns: ${_f(o.usd.sum(), 2)} (from `llm_calls.jsonl` prices; compare "
              "with the billing console).", ""]

    m7_dir = m7_dir or grid / "m7"
    if (m7_dir / "hypotheses.parquet").exists():
        H = pd.read_parquet(m7_dir / "hypotheses.parquet")
        P = pd.read_parquet(m7_dir / "predictions.parquet")
        L += ["## 7. Held-out tests of the agent's mechanisms (M7, D-23)", "",
              f"Full report: `{m7_dir / 'report.md'}`.", "",
              "| Arm | Target | Predictions | testable | confirmed | Hypotheses | testable (pooled) | confirmed (pooled) | "
              "median pooled AUROC | beats mined rule (b) |", "|:--|:--|--:|--:|--:|--:|--:|--:|--:|--:|"]
        for (sel, tgt), h in H.groupby(["selector", "target"], sort=True):
            p = P[(P.selector == sel) & (P.target == tgt)]
            ht = h[h["testable"].astype(bool)]
            beats = (ht["auroc"] > ht["null_b_auroc"]).where(ht["null_b_auroc"].notna()) if len(ht) else pd.Series(dtype=float)
            L.append(f"| {sel} | {tgt} | {len(p)} | {int(p['testable'].astype(bool).sum())} | "
                     f"{int(p['confirmed'].fillna(False).astype(bool).sum())} | {len(h)} | {len(ht)} | "
                     f"{int(ht['confirmed'].fillna(False).astype(bool).sum())} | "
                     f"{_f(ht['auroc'].median(), 2) if len(ht) else '—'} | {int(beats.sum())} of {int(beats.notna().sum())} |")
        L += [""]

    L += ["## Caveats", "",
          seeds_model_caveat(grid, expected_seeds),
          "- E1–E3 (leakage-filter spellings and tests) must be done before the literature arms (`agent`, "
          "`agent_single_hyp`) are reported (D-18); see `scripts/audit_literature_leaks.py`.",
          "- Killing is near its ceiling for every model-based arm; synergy is the primary target.", ""]
    return "\n".join(L)


# -- figures ---------------------------------------------------------------------------------------


def figures(grid: Path, runs: pd.DataFrame, out: Path) -> list[Path]:
    """Discovery curves (bootstrap bands) for every arm, and paired capped3 per seed vs `bo_ucb`."""
    import os

    os.environ.setdefault("MPLCONFIGDIR", str(out / ".mpl"))
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {"bo_ucb": "#2a78d6", "agent": "#d6402a", "agent_masked": "#8e44ad", "agent_no_lit": "#1baf7a",
              "agent_single_hyp": "#eda100", STANDIN: "#898781"}
    results = pd.read_parquet(grid / "results.parquet")
    keep = set(colors)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for target in ("syn", "inh"):
        r = results[(results.target == target) & results.selector.isin(keep)]
        if not len(r):
            continue
        fig, ax = plt.subplots(figsize=(7.5, 4.6))
        for sel, g in r.groupby("selector", sort=True):
            wide = g.pivot_table(index="seed", columns="n_charged", values=f"hits_{target}")
            x, v = wide.columns.to_numpy(), wide.to_numpy()
            rng = np.random.default_rng(0)
            means = v[rng.integers(0, len(v), size=(2000, len(v)))].mean(1)
            ax.fill_between(x, np.quantile(means, 0.025, 0), np.quantile(means, 0.975, 0),
                            color=colors[sel], alpha=0.14, linewidth=0)
            ax.plot(x, v.mean(0), color=colors[sel], label=f"{sel} ({len(v)} seeds)")
        ax.set_xlabel("Experiments run (seed set excluded)")
        ax.set_ylabel("Cumulative hits")
        ax.set_title(f"Discovery curves, {target}, 5 lines per pair", loc="left")
        ax.legend(frameon=False, fontsize=8)
        p = out / f"m8_curves_{target}.png"
        fig.savefig(p, dpi=160, bbox_inches="tight")
        plt.close(fig)
        written.append(p)
    s = runs[(runs.target == "syn") & runs.selector.isin(keep)]
    if COMPARATOR in set(s.selector):
        base = s[s.selector == COMPARATOR].set_index("seed")["capped3_at_320"]
        fig, ax = plt.subplots(figsize=(7.5, 4.2))
        arms = [a for a in (*AGENT_ARMS, STANDIN) if a in set(s.selector)]
        for i, arm in enumerate(arms):
            g = s[s.selector == arm].set_index("seed")["capped3_at_320"]
            seeds = g.index.intersection(base.index)
            d = (g[seeds] - base[seeds]).to_numpy()
            ax.scatter(d, np.full(len(d), i) + np.linspace(-0.12, 0.12, len(d)), color=colors[arm], s=26, zorder=3)
            if len(d):
                ax.plot([d.mean()] * 2, [i - 0.3, i + 0.3], color="#0b0b0b", lw=2)
        ax.axvline(0, color="#c3c2b7", lw=1)
        ax.set_yticks(range(len(arms)), arms)
        ax.set_xlabel("synergy capped3 minus bo_ucb, same seed (dots: seeds; tick: mean)")
        ax.set_title("Paired difference from bo_ucb", loc="left")
        p = out / "m8_paired_capped3.png"
        fig.savefig(p, dpi=160, bbox_inches="tight")
        plt.close(fig)
        written.append(p)
    return written


# -- build and check -------------------------------------------------------------------------------


def files_of(out: Path) -> dict[str, Path]:
    return {"per_run": out / "per_run_m8.parquet", "ops": out / "agent_ops.parquet", "report": out / "report_m8.md"}


def build(grid: Path, refs: list[Path], standins: Path | None = None, fame_path: Path | None = None,
          classes: dict | None = None, expected_seeds: int = 10, out: Path | None = None) -> dict[str, Path]:
    runs, ops = build_per_run(grid, refs, standins, fame_path, classes)
    (out or grid).mkdir(parents=True, exist_ok=True)
    f = files_of(out or grid)
    runs.to_parquet(f["per_run"], index=False)
    ops.to_parquet(f["ops"], index=False)
    # the report is rendered from the saved tables, so it carries exactly what they hold
    f["report"].write_text(report(pd.read_parquet(f["per_run"]), pd.read_parquet(f["ops"]), grid,
                                  expected_seeds=expected_seeds))
    return f


def check(grid: Path, refs: list[Path], standins: Path | None = None, fame_path: Path | None = None,
          classes: dict | None = None, expected_seeds: int = 10, out: Path | None = None) -> list[str]:
    """The M8 gate: problems found (empty = every number traces to the campaign files)."""
    f = files_of(out or grid)
    problems = []
    saved_runs, saved_ops = pd.read_parquet(f["per_run"]), pd.read_parquet(f["ops"])
    runs, ops = build_per_run(grid, refs, standins, fame_path, classes)
    try:
        pd.testing.assert_frame_equal(saved_runs.reset_index(drop=True), runs.reset_index(drop=True),
                                      check_dtype=False, check_like=True)
    except AssertionError as e:
        problems.append(f"per_run_m8.parquet differs from a recomputation: {str(e).splitlines()[0]}")
    if len(saved_ops) or len(ops):
        try:
            pd.testing.assert_frame_equal(saved_ops.reset_index(drop=True), ops.reset_index(drop=True),
                                          check_dtype=False, check_like=True)
        except AssertionError as e:
            problems.append(f"agent_ops.parquet differs from a recomputation: {str(e).splitlines()[0]}")
    res_path = grid / "results.parquet"
    if res_path.exists():
        res = pd.read_parquet(res_path)
        for r in saved_runs.itertuples():
            c = res[res["run_id"] == r.run_id].sort_values("round")
            if not len(c):
                if r.selector != STANDIN:
                    problems.append(f"{r.run_id}: not in results.parquet")
                continue
            if mx.hits_at(c, 320, f"hits_{r.target}") != r.hits_at_320:
                problems.append(f"{r.run_id}: hits at 320 differ from results.parquet")
    else:
        problems.append(f"{res_path} missing: run `python -m combo_agent.eval.metrics {grid} --with ...` first")
    if f["report"].read_text() != report(saved_runs, saved_ops, grid, expected_seeds=expected_seeds):
        problems.append("report_m8.md is not what the saved tables produce")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="M8 report for an agent grid")
    ap.add_argument("grid", type=Path)
    ap.add_argument("--with", dest="refs", type=Path, nargs="*", default=[])
    ap.add_argument("--standins", type=Path, help="experiment 6 grid folder, e.g. runs/endpoint_cap5/exp6_capped")
    ap.add_argument("--expected-seeds", type=int, default=10)
    ap.add_argument("--standin", default="standin_k8",
                    help="the no-skill stand-in arm to pair with (standin_k0 for a grid where the LLM fills every slot)")
    ap.add_argument("--out", type=Path, help="where the report files go (default: the grid folder)")
    ap.add_argument("--figures", action="store_true")
    ap.add_argument("--check", action="store_true", help="the M8 gate: recompute and compare; no file written")
    a = ap.parse_args(argv)
    global STANDIN
    STANDIN = a.standin
    if a.check:
        problems = check(a.grid, a.refs, a.standins, expected_seeds=a.expected_seeds, out=a.out)
        print("M8 trace check:", "PASS" if not problems else "FAIL")
        for p in problems:
            print(" -", p)
        return 1 if problems else 0
    f = build(a.grid, a.refs, a.standins, expected_seeds=a.expected_seeds, out=a.out)
    print("wrote", ", ".join(str(p) for p in f.values()))
    if a.figures:
        for p in figures(a.grid, pd.read_parquet(f["per_run"]), (a.out or a.grid) / "figures"):
            print("wrote", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
