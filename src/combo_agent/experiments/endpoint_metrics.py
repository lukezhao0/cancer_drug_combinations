"""Candidate endpoint metrics, their noise and power, and the endpoint-experiment report.

Every metric is computed from one campaign's paid picks (round > 0, the first `budget` = 320):

    hits             hit experiments (the design's primary endpoint)
    log_hits         log(1 + hits): shrinks the weight of jackpot seeds
    capped3          sum over pairs of min(hits on the pair, 3): diminishing credit per pair
    distinct         drug pairs with at least one hit
    confirmed        drug pairs with at least two hit lines
    real_pairs       "real" synergy pairs (pool hit rate >= 20% of their selectable lines) with a hit
    recall_top100    share of the 100 pairs with the highest pool hit rate that got a hit
    lines            cell lines with at least one hit
    top_pair_share   share of the hits on the single most-hit pair
    broad_hits       hits on broad pairs (>= 20 hit lines in the pool)
    first_broad_round  round of the first hit on a broad pair (NaN: none)

Truth (pool hit rates, broad and real pairs, the top 100) comes from `calibrate.load_selectable`;
campaigns are read with `eval/metrics.py:load`. Both are allowlisted evaluation readers.

**Noise and power.** For a comparator pair (A, B) and a metric, the per-seed differences A - B over
their common seeds are centred and mirrored (so the null is symmetric and the test's false-positive
rate is right), resampled with replacement to n seeds, shifted by the true gain, and tested with
the one-sided paired Wilcoxon signed-rank test at 0.05 (as `eval/metrics.py:paired_p`). Power is the
share of draws that reject; gain 0 must give about 5%. A gain g means "g more of the metric":
`g x mean(A)` on every count metric, and `log(1 + g)` on `log_hits` (g more hits, on the log scale).
"""

from __future__ import annotations

import warnings
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from combo_agent.eval.metrics import load as load_campaigns

METRICS = ("hits", "log_hits", "capped3", "distinct", "confirmed", "real_pairs", "recall_top100")
EXTRA = ("lines", "top_pair_share", "broad_hits", "first_broad_round")
REAL_RATE = 0.20
BROAD_HITS = 20
TOP_K = 100
GAINS = (0.0, 0.10, 0.20, 0.35, 0.50)
N_SEEDS = (10, 20, 30, 40)
COMPARATORS = (("bo_ucb", "greedy"), ("bo_ucb", "bo_qei"), ("bo_ucb", "standin_k4"), ("bo_ucb", "standin_k8"),
               ("bo_ucb", "standin_k12"))
STANDINS = ("standin_k4", "standin_k8", "standin_k12")
GAMING = ("spreader", "sweeper")


@dataclass(frozen=True)
class Truth:
    real: frozenset
    broad: frozenset
    top: frozenset
    n_pairs: int


def truth_from(selectable: pd.DataFrame, target: str = "syn") -> Truth:
    """Pair-level truth from the selectable pool with its outcomes (`calibrate.load_selectable`)."""
    g = selectable.groupby(["drug_a", "drug_b"], sort=True)
    hits = g[f"is_hit_{target}"].sum()
    rate = hits / g.size()
    mean = g[f"y_{target}"].mean()
    order = pd.DataFrame({"rate": rate, "mean": mean}).sort_values(["rate", "mean"], ascending=False, kind="stable")
    return Truth(real=frozenset(rate[rate >= REAL_RATE].index), broad=frozenset(hits[hits >= BROAD_HITS].index),
                 top=frozenset(order.index[:TOP_K]), n_pairs=len(rate))


def load_truth(target: str = "syn") -> Truth:
    from combo_agent.models.calibrate import load_selectable

    return truth_from(load_selectable(), target)


def campaign_metrics(rv: pd.DataFrame, truth: Truth, target: str = "syn", budget: int = 320) -> dict:
    """All metrics for one campaign's reveals (module docstring)."""
    paid = rv[rv["round"] > 0].sort_values("round", kind="stable").head(budget)
    hit = paid[paid[f"hit_{target}"].astype(bool)]
    per_pair = hit.groupby(["drug_a", "drug_b"]).size()
    pairs = set(per_pair.index)
    n = len(hit)
    broad = hit[[p in truth.broad for p in zip(hit["drug_a"], hit["drug_b"])]]
    return {
        "hits": float(n),
        "log_hits": float(np.log1p(n)),
        "capped3": float(np.minimum(per_pair.to_numpy(), 3).sum()),
        "distinct": float(len(pairs)),
        "confirmed": float((per_pair >= 2).sum()),
        "real_pairs": float(len(pairs & truth.real)),
        "recall_top100": float(len(pairs & truth.top) / max(len(truth.top), 1)),
        "lines": float(hit["cellosaurus_ac"].nunique()),
        "top_pair_share": float(per_pair.max() / n) if n else 0.0,
        "broad_hits": float(len(broad)),
        "first_broad_round": float(broad["round"].min()) if len(broad) else float("nan"),
        "n_paid": float(len(paid)),
    }


def per_run(sources: Iterable[tuple[str, Path, str | None]], truth: Truth, target: str = "syn") -> pd.DataFrame:
    """One row per finished campaign. `sources`: (experiment, folder, arm suffix). The arm is the
    selector name, plus `[suffix]` when given (kernel variants). Missing folders are skipped."""
    rows = []
    for exp, folder, suffix in sources:
        folder = Path(folder)
        if not (folder / "runs").exists():
            continue
        try:
            rounds, reveals = load_campaigns(folder)
        except FileNotFoundError:
            continue
        meta = rounds.groupby("run_id")[["selector", "target", "seed"]].first()
        for run_id, rv in reveals.groupby("run_id", sort=True):
            if run_id not in meta.index or meta.loc[run_id, "target"] != target:
                continue
            sel = str(meta.loc[run_id, "selector"])
            rows.append({"experiment": exp, "arm": f"{sel}[{suffix}]" if suffix else sel, "selector": sel,
                         "seed": int(meta.loc[run_id, "seed"]), "run_id": run_id, "source": str(folder),
                         **campaign_metrics(rv, truth, target)})
    cols = ["experiment", "arm", "selector", "seed", "run_id", "source", *METRICS, *EXTRA, "n_paid"]
    df = pd.DataFrame(rows, columns=cols)
    # an arm/seed found in two folders (should not happen): keep the first source
    return df.drop_duplicates(["arm", "seed"], keep="first").sort_values(["arm", "seed"]).reset_index(drop=True)


# -- statistics -------------------------------------------------------------------------------------

def paired(runs: pd.DataFrame, a: str, b: str, metric: str) -> pd.DataFrame:
    """Common seeds of arms a and b with their metric values and the difference a - b."""
    x = runs[runs["arm"] == a].set_index("seed")[metric]
    y = runs[runs["arm"] == b].set_index("seed")[metric]
    common = x.index.intersection(y.index).sort_values()
    return pd.DataFrame({"a": x[common], "b": y[common], "diff": x[common] - y[common]})


def one_sided_p(d: np.ndarray) -> float:
    """One-sided Wilcoxon signed-rank p that the differences are > 0 (1.0 if all zero or < 2)."""
    d = np.asarray(d, dtype=float)
    if len(d) < 2 or np.all(d == 0):
        return 1.0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return float(wilcoxon(d, alternative="greater", zero_method="zsplit").pvalue)


def shift_for(metric: str, gain: float, base_mean: float) -> float:
    """The paired-difference shift that means "`gain` better" for this metric (module docstring)."""
    return float(np.log1p(gain)) if metric == "log_hits" else gain * base_mean


def power(diffs: np.ndarray, base_mean: float, gains=GAINS, n_seeds=N_SEEDS, draws: int = 2000,
          seed: int = 0, alpha: float = 0.05, metric: str = "hits") -> pd.DataFrame:
    """Simulated power (module docstring). One row per (gain, n)."""
    d = np.asarray(diffs, dtype=float)
    rows = []
    if len(d) < 3 or not np.isfinite(base_mean):
        return pd.DataFrame(columns=["gain", "n", "power"])
    centred = d - d.mean()
    null = np.concatenate([centred, -centred])
    rng = np.random.default_rng(seed)
    for n in n_seeds:
        idx = rng.integers(0, len(null), size=(draws, n))
        sample = null[idx]
        for g in gains:
            x = sample + shift_for(metric, g, base_mean)
            with warnings.catch_warnings(), np.errstate(all="ignore"):
                warnings.simplefilter("ignore")
                p = wilcoxon(x, alternative="greater", zero_method="zsplit", axis=1, method="approx").pvalue
            p = np.where(np.all(x == 0, axis=1), 1.0, np.nan_to_num(p, nan=1.0))
            rows.append({"gain": g, "n": n, "power": float(np.mean(p < alpha))})
    return pd.DataFrame(rows)


def seeds_for(pw: pd.DataFrame, gain: float, target: float = 0.8) -> float:
    """Smallest simulated n with power >= target at this gain (NaN: none of the simulated sizes)."""
    ok = pw[(np.isclose(pw["gain"], gain)) & (pw["power"] >= target)]
    return float(ok["n"].min()) if len(ok) else float("nan")


def summarize(runs: pd.DataFrame) -> pd.DataFrame:
    """Mean and sd of every metric per arm."""
    g = runs.groupby("arm")
    out = g[list(METRICS) + list(EXTRA)].agg(["mean", "std"])
    out.columns = [f"{m}_{s}" for m, s in out.columns]
    return out.assign(seeds=g.size()).reset_index()


def power_table(runs: pd.DataFrame, comparators=COMPARATORS, draws: int = 2000,
                n_seeds=N_SEEDS, gains=GAINS) -> pd.DataFrame:
    """Noise and simulated power for every metric x comparator with at least 3 common seeds."""
    rows = []
    for a, b in comparators:
        for m in METRICS:
            pr = paired(runs, a, b, m)
            if len(pr) < 3:
                continue
            base = float(pr["a"].mean())
            pw = power(pr["diff"].to_numpy(), base, gains=gains, n_seeds=n_seeds, draws=draws, metric=m)
            for r in pw.itertuples():
                rows.append({"a": a, "b": b, "metric": m, "common_seeds": len(pr), "mean_a": base,
                             "mean_diff": float(pr["diff"].mean()), "sd_diff": float(pr["diff"].std(ddof=1)),
                             "gain": r.gain, "n": r.n, "power": r.power})
    return pd.DataFrame(rows)


# -- the report ---------------------------------------------------------------------------------------

def _f(x: float, nd: int = 1) -> str:
    return "–" if x is None or not np.isfinite(x) else f"{x:.{nd}f}"


def _need(pw: pd.DataFrame, gain: float) -> str:
    n = seeds_for(pw, gain)
    return f">{int(pw['n'].max())}" if not np.isfinite(n) else f"{n:.0f}"


def _ms(s: pd.Series, arm: str, m: str, nd: int = 1) -> str:
    row = s[s["arm"] == arm]
    if not len(row):
        return "–"
    return f"{_f(row[f'{m}_mean'].iloc[0], nd)} ± {_f(row[f'{m}_std'].iloc[0], nd)}"


def report(runs: pd.DataFrame, pw: pd.DataFrame, calib: dict | None = None, chosen: dict | None = None,
           kernel_arm: str | None = None, progress: str = "") -> str:
    s = summarize(runs) if len(runs) else pd.DataFrame(columns=["arm"])
    nd = {m: (2 if m in ("log_hits", "recall_top100") else 1) for m in METRICS}
    L = ["# Endpoint experiments: report", "",
         "Generated by `combo_agent.experiments.endpoint analyze`. Synergy campaigns only; metrics over the "
         "320 paid experiments (the seed set excluded). Mean ± sd over seeds. Definitions: "
         "`src/combo_agent/experiments/endpoint_metrics.py`.", ""]
    if progress:
        L += [progress, ""]
    arms = list(s["arm"]) if len(s) else []
    L += ["## 1. Every arm, every metric", "",
          "| Arm | Seeds | " + " | ".join(METRICS) + " | lines | top-pair share |",
          "|:--|--:|" + "--:|" * (len(METRICS) + 2)]
    for arm in arms:
        seeds = int(s.loc[s["arm"] == arm, "seeds"].iloc[0])
        L.append(f"| {arm} | {seeds} | " + " | ".join(_ms(s, arm, m, nd[m]) for m in METRICS)
                 + f" | {_ms(s, arm, 'lines')} | {_ms(s, arm, 'top_pair_share', 2)} |")

    L += ["", "## 2. Validity: does each metric reward real discovery and resist gaming?", "",
          "Separation = mean paired difference / sd of differences (bo_ucb vs random; larger is better). "
          "Gaming: one-sided paired Wilcoxon p that bo_ucb beats each gaming strategy (< 0.05 = the metric "
          "resists it). A metric is **valid** here if bo_ucb clearly beats random and both gaming strategies.", "",
          "| Metric | bo_ucb − random (sep.) | bo_ucb vs spreader: diff (p) | bo_ucb vs sweeper: diff (p) | "
          "Best gaming arm, % of bo_ucb | Resists gaming |",
          "|:--|--:|--:|--:|--:|:--|"]
    for m in METRICS:
        cells, ok = [], True
        pr = paired(runs, "bo_ucb", "random", m)
        sep = pr["diff"].mean() / pr["diff"].std(ddof=1) if len(pr) > 2 and pr["diff"].std(ddof=1) > 0 else float("nan")
        cells.append(f"{_f(pr['diff'].mean(), nd[m])} ({_f(sep, 2)}, {len(pr)} seeds)" if len(pr) else "–")
        for g in GAMING:
            pg = paired(runs, "bo_ucb", g, m)
            if len(pg) < 2:
                cells.append("–")
                ok = False
                continue
            p = one_sided_p(pg["diff"].to_numpy())
            ok &= p < 0.05
            cells.append(f"{_f(pg['diff'].mean(), nd[m])} (p = {p:.2g}, {len(pg)} seeds)")
        ucb_mean = runs.loc[runs["arm"] == "bo_ucb", m].mean()
        game = max((runs.loc[runs["arm"] == g, m].mean() for g in GAMING), default=float("nan"))
        share = f"{100 * game / ucb_mean:.0f}%" if np.isfinite(game) and ucb_mean else "–"
        L.append(f"| {m} | " + " | ".join(cells) + f" | {share} | {'yes' if ok else 'no'} |")

    L += ["", "## 3. Noise and power", "",
          "sd of the paired difference, and the simulated chance of detecting a true gain (one-sided Wilcoxon, "
          "p < 0.05). The stand-in rows estimate the noise of the real agent-vs-bo_ucb comparison. "
          "Gain 0 should read about 5% (a check of the method). \"Seeds for 80%\" is the smallest simulated "
          "seed count reaching 80% power.", ""]
    if len(pw):
        L += ["| Comparison | Metric | Common seeds | Mean diff | sd diff | Gain 0 @ 40 | +20% @ 10 | @ 20 | @ 40 | "
              "Seeds for 80% (+20%) | Seeds for 80% (+35%) |",
              "|:--|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]
        for (a, b, m), g in pw.groupby(["a", "b", "metric"], sort=False):
            def at(gain, n, g=g):
                r = g[np.isclose(g["gain"], gain) & (g["n"] == n)]
                return f"{100 * r['power'].iloc[0]:.0f}%" if len(r) else "–"
            r0 = g.iloc[0]
            L.append(f"| {a} − {b} | {m} | {r0.common_seeds} | {_f(r0.mean_diff, nd[m])} | {_f(r0.sd_diff, nd[m])} | "
                     f"{at(0.0, max(g['n']))} | {at(0.2, 10)} | {at(0.2, 20)} | {at(0.2, 40)} | "
                     f"{_need(g, 0.2)} | {_need(g, 0.35)} |")
    else:
        L.append("Not enough paired seeds yet.")

    L += ["", "## 4. Kernel variants (experiment 3)", ""]
    if calib:
        from combo_agent.experiments.kernel_variants import calibration_table
        L += ["### 3A. Calibration (fit on n random experiments; mean ± sd over repeats)", "", calibration_table(calib), ""]
    if chosen:
        L += [f"Chosen for 3B by the fixed rule: **{chosen['variant']}** (synergy r {_f(chosen['syn_pearson'], 3)} vs base "
              f"{_f(chosen['base_syn_pearson'], 3)}; gate {'passed' if chosen['gate_passed'] else 'FAILED for every variant'}).", ""]
    if kernel_arm and kernel_arm in arms:
        L += ["### 3B. In campaigns: bo_ucb with the chosen kernel vs today's bo_ucb (paired seeds)", "",
              "| Metric | bo_ucb | " + kernel_arm + " | Mean diff | p (variant > base) |", "|:--|--:|--:|--:|--:|"]
        for m in (*METRICS, "broad_hits"):
            pr = paired(runs, kernel_arm, "bo_ucb", m)
            if not len(pr):
                continue
            L.append(f"| {m} | {_f(pr['b'].mean(), 2)} ± {_f(pr['b'].std(ddof=1), 2)} | {_f(pr['a'].mean(), 2)} ± "
                     f"{_f(pr['a'].std(ddof=1), 2)} | {_f(pr['diff'].mean(), 2)} | {one_sided_p(pr['diff'].to_numpy()):.2g} |")
        pr = paired(runs, kernel_arm, "bo_ucb", "first_broad_round")
        if len(pr):
            no_a, no_b = int(pr["a"].isna().sum()), int(pr["b"].isna().sum())
            L += ["", f"Seeds with no broad-pair hit: base {no_b} of {len(pr)}, variant {no_a} of {len(pr)}. "
                      f"Median first broad-pair round: base {_f(pr['b'].median(), 0)}, variant {_f(pr['a'].median(), 0)}."]
    elif not calib:
        L.append("Not run yet.")

    L += ["", "## 5. Per-pair cap (experiment 5)", ""]
    rows = []
    for capped, base in (("bo_ucb_cap5", "bo_ucb"), ("greedy_cap5", "greedy")):
        for m in ("hits", "distinct", "confirmed", "real_pairs"):
            pr = paired(runs, capped, base, m)
            if len(pr):
                rows.append(f"| {base} → {capped} | {m} | {_f(pr['b'].mean())} ± {_f(pr['b'].std(ddof=1))} | "
                            f"{_f(pr['a'].mean())} ± {_f(pr['a'].std(ddof=1))} | {_f(pr['diff'].mean())} | {len(pr)} |")
    L += (["| Change | Metric | Uncapped | Capped | Mean diff | Seeds |", "|:--|:--|--:|--:|--:|--:|", *rows]
          if rows else ["Not run yet."])

    L += ["", "## 6. No-skill stand-ins: how much a random LLM costs (experiments 4 and 6)", "",
          "standin_kN keeps bo_ucb's first N picks of each batch (the agent's safety-net slots, "
          "`AgentConfig.min_model_slots`) and fills the other 16 − N at random from the shortlist the LLM is "
          "shown. Its gap to bo_ucb is what an agent whose LLM has no skill would lose; the LLM must beat this "
          "to break even (O-12). Paired seeds; p: one-sided Wilcoxon that bo_ucb beats the stand-in.", ""]
    rows = []
    for k in STANDINS:
        for m in ("capped3", "confirmed", "hits"):
            pr = paired(runs, "bo_ucb", k, m)
            if len(pr) >= 2:
                gap = 100 * pr["diff"].mean() / pr["a"].mean() if pr["a"].mean() else float("nan")
                rows.append(f"| {k} | {m} | {len(pr)} | {_f(pr['a'].mean())} | {_f(pr['b'].mean())} ± "
                            f"{_f(pr['b'].std(ddof=1))} | {_f(-gap, 0)}% | {_f(pr['diff'].std(ddof=1))} | "
                            f"{one_sided_p(pr['diff'].to_numpy()):.2g} |")
    L += (["| Stand-in | Metric | Seeds | bo_ucb | Stand-in | vs bo_ucb | sd of diff | p |",
           "|:--|:--|--:|--:|--:|--:|--:|--:|", *rows] if rows else ["Not run yet."])
    return "\n".join(L) + "\n"
