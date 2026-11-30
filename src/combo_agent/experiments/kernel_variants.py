"""Experiment 3A: synergy kernel variants, scored with the M3 calibration harness.

Variants (optional main-effect terms in `models/gp.py`, synergy only; killing keeps its kernel):

    base       today's kernel: s_int * k_pair * k_cell
    pair       + s_pair_main * k_pair                    "this pair synergizes in general"
    drug       + s_drug_main * sum of k_drug terms       "this drug synergizes with many partners"
    pair+drug  both

Each variant runs `models/calibrate.py`'s low-data check (n = 32, 96, 320; 5 repeats; the same
splits and seeds for every variant, so the comparison is paired), the swap test on a fit at the
largest n, and the refit time at campaign size (352 rows). The 2,000-row sanity split of the M3
report is skipped: one fit takes about 15 minutes.

**Gate per variant:** coverage of the 80% interval at the largest n within [0.70, 0.90] for both
outcomes, swap difference < 1e-8, refit < 60 s.

**Selection rule for experiment 3B (fixed before any result):** among the non-base variants that
pass the gate, the one with the highest mean synergy Pearson r at the largest n (ties: higher top-1%
hit enrichment). If none passes, the highest-r non-base variant, flagged `gate_passed: False`.

Evaluation code: it reads the hidden outcomes through `calibrate.load_selectable` (allowlisted).
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd

from combo_agent.models import calibrate as cal
from combo_agent.models.gp import TARGETS, GPFeatures

VARIANTS: dict[str, dict[str, tuple[str, ...]]] = {
    "base": {},
    "pair": {"syn": ("pair",)},
    "drug": {"syn": ("drug",)},
    "pair+drug": {"syn": ("pair", "drug")},
}
SIZES = (32, 96, 320)
SWAP_ROWS = 5000


def model_kw(variant: str) -> dict:
    """GPModel keyword arguments for a variant (JSON-ready: lists, not tuples)."""
    if variant not in VARIANTS:
        raise ValueError(f"unknown kernel variant {variant!r}; known: {', '.join(VARIANTS)}")
    terms = VARIANTS[variant]
    return {"extra_terms": {t: list(v) for t, v in terms.items()}} if terms else {}


def slug(variant: str) -> str:
    """A folder-safe name: pair+drug -> pair_drug."""
    return variant.replace("+", "_")


def calibrate_variant(variant: str, df: pd.DataFrame | None = None, fs: GPFeatures | None = None,
                      sizes=SIZES, repeats: int = 5, refit_repeats: int = 3, eval_size: int = 20_000,
                      log: Callable[[str], None] = print, extra_kw: dict | None = None) -> dict:
    """Low-data scores, swap test and refit time for one variant, plus its gate. `extra_kw` (tests
    only) adds GPModel settings such as fewer restarts."""
    df = cal.load_selectable() if df is None else df
    fs = GPFeatures.from_cache() if fs is None else fs
    kw = {**model_kw(variant), **(extra_kw or {})}
    log(f"[3A {variant}] low data, n = {list(sizes)}, {repeats} repeats")
    low = cal.low_data(df, fs, sizes=sizes, repeats=repeats, eval_size=eval_size, log=log, **kw)
    n = max(sizes)
    idx = np.random.default_rng([n, 0]).permutation(len(df))  # the split of low_data's first repeat
    train, test = df.iloc[idx[:n]], df.iloc[idx[n:n + SWAP_ROWS]]
    m = cal._fit(fs, train, seed=0, **kw)
    swap = cal.swap_test(m, test)
    refit = cal.refit_time(df, fs, repeats=refit_repeats, **kw)
    top = low[str(n)]["metrics"]
    cov = {t: top[t]["coverage80"]["mean"] for t in TARGETS}
    checks = {**{f"coverage80_{t}": cal.GATE_COVERAGE[0] <= c <= cal.GATE_COVERAGE[1] for t, c in cov.items()},
              "swap": swap < 1e-8, "refit_under_60s": refit["max_fit_seconds"] < cal.GATE_REFIT_S}
    res = {"variant": variant, "model_kw": model_kw(variant), "sizes": list(sizes), "repeats": repeats, "low_data": low,
           "swap_max_abs_diff": swap, "refit": refit, "hypers_at_n": {t: m.fits[t].hypers for t in TARGETS},
           "gate": {"checks": checks, "pass": all(checks.values())},
           "syn_pearson": top["syn"]["pearson"]["mean"],
           "syn_enrichment": top["syn"]["enrich_top1pct_syn"]["mean"]}
    log(f"[3A {variant}] syn r = {res['syn_pearson']:.3f}, gate {'PASS' if res['gate']['pass'] else 'FAIL'} {checks}")
    return res


def select_variant(results: dict[str, dict]) -> tuple[str, dict]:
    """The variant experiment 3B runs (module docstring), and why."""
    cands = {v: r for v, r in results.items() if v != "base"}
    if not cands:
        raise ValueError("no non-base kernel variant was calibrated")
    passing = {v: r for v, r in cands.items() if r["gate"]["pass"]}
    pool = passing or cands
    best = max(sorted(pool), key=lambda v: (pool[v]["syn_pearson"], pool[v]["syn_enrichment"]))
    base_r = results["base"]["syn_pearson"] if "base" in results else float("nan")
    return best, {"variant": best, "gate_passed": bool(passing), "syn_pearson": pool[best]["syn_pearson"],
                  "base_syn_pearson": base_r, "candidates": {v: r["syn_pearson"] for v, r in cands.items()},
                  "passing": sorted(passing)}


def calibration_table(results: dict[str, dict]) -> str:
    """Markdown table of the variants at every n."""
    L = ["| Variant | n | syn r | syn coverage80 | syn enrichment top 1% | inh r | inh coverage80 | refit max s | swap | gate |",
         "|:--|--:|--:|--:|--:|--:|--:|--:|--:|:--|"]
    for v in VARIANTS:
        if v not in results:
            continue
        r = results[v]
        for n, block in r["low_data"].items():
            s, i = block["metrics"]["syn"], block["metrics"]["inh"]
            L.append(f"| {v} | {n} | {s['pearson']['mean']:.3f} ± {s['pearson']['sd']:.3f} | {s['coverage80']['mean']:.2f} | "
                     f"{s['enrich_top1pct_syn']['mean']:.2f} | {i['pearson']['mean']:.3f} | {i['coverage80']['mean']:.2f} | "
                     f"{r['refit']['max_fit_seconds']:.1f} | {r['swap_max_abs_diff']:.1e} | "
                     f"{'PASS' if r['gate']['pass'] else 'FAIL'} |")
    return "\n".join(L)
