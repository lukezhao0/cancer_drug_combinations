"""M3 calibration gate for the default surrogate, the Gaussian process (known issue G1).

Evaluation code: it reads the hidden outcomes (allowlisted in `tests/test_label_access.py`) to score
predictions. Selectors never import it. The legacy ensemble keeps its own report
(`models/legacy/calibrate.py`).

Checks (design §6), on selectable experiments only:

1. **Low data** (the regime a campaign runs in): fit on n = 32, 96, 320 random experiments (5
   repeats each), score a fixed-size random sample of the others.
2. **Sanity split**: a random 80/20 split of the selectable pool, the design's gate. An exact GP
   cannot be fit on 175k rows (it refuses above `MAX_EXACT` = 5,000, and fit time grows with the
   cube of the rows: about 20 s at 400 rows), so the fit uses a random `SANITY_TRAIN` = 2,000 rows
   of the 80%; the report says so. Scored on 40,000 rows of the 20%.
3. **Swap test**: predictions for (B, A, line) equal those for (A, B, line). The check builds the
   swapped index rows directly and calls the posterior, so it bypasses `GPFeatures.encode`, which
   would sort the pair and make the test pass by construction.
4. **Refit time** at campaign size (n = 352, the seed set plus 320): gate < 60 s.

Per outcome: Pearson r and Spearman rho; RMSE relative to predicting the training mean (< 1 is
better); coverage of the 80% interval (|truth - mean| <= 1.2816 predictive std; gate 70-90%) and of
±1 std (68% expected); mean std / RMSE (1 = error bars the right size on average); hit enrichment in
the top 1% by predicted mean (1 = no better than random). Synergy is also scored without low-kill
hits (M1 decision 20).

Outputs `data_cache/processed/m3/gp_calibration.json` and `gp_calibration.md`, and copies the report
to `artifacts/m3/gp_calibration.md`.

Run: python -m combo_agent.models.calibrate [--repeats 5] [--sanity-train 2000]
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from combo_agent.data import paths
from combo_agent.lab.oracle import KEY
from combo_agent.models.gp import MAX_EXACT, TARGETS, GPFeatures, GPModel

Z80 = 1.2815515655446004
SIZES = (32, 96, 320)
CAMPAIGN_ROWS = 352
GATE_COVERAGE = (0.70, 0.90)
GATE_REFIT_S = 60.0
SANITY_TRAIN = 2000


def load_selectable(root: Path | None = None) -> pd.DataFrame:
    """Selectable experiments with their outcomes, hit flags and n_reps (as the oracle reveals them)."""
    root = root or paths.processed_dir()
    pool = pd.read_parquet(root / "pool.parquet", columns=[*KEY, "split", "n_reps"])
    lab = pd.read_parquet(root / "labels.parquet",
                          columns=[*KEY, "y_syn", "y_inh", "is_hit_syn", "is_hit_inh", "syn_hit_low_kill"])
    df = pool.merge(lab, on=KEY, validate="1:1")
    df = df[df["split"] == "selectable"].drop(columns="split").sort_values(KEY).reset_index(drop=True)
    df["is_hit_syn_strict"] = (df["is_hit_syn"].astype(bool) & ~df["syn_hit_low_kill"].astype(bool)).astype(int)
    return df


def score(pred, test: pd.DataFrame, train: pd.DataFrame, top: float = 0.01) -> dict:
    out = {}
    k = max(1, int(round(top * len(test))))
    for t in TARGETS:
        y, mu, sd = test[f"y_{t}"].to_numpy(), pred.mean(t), pred.std(t)
        rmse = float(np.sqrt(np.mean((y - mu) ** 2)))
        const = float(np.sqrt(np.mean((y - train[f"y_{t}"].mean()) ** 2)))
        order = np.argsort(-mu, kind="stable")[:k]
        hits = ["is_hit_syn", "is_hit_syn_strict"] if t == "syn" else ["is_hit_inh"]
        out[t] = {
            "pearson": float(np.corrcoef(mu, y)[0, 1]),
            "spearman": float(spearmanr(mu, y).statistic),
            "rmse_vs_constant": rmse / const,
            "coverage80": float(np.mean(np.abs(y - mu) <= Z80 * sd)),
            "coverage68": float(np.mean(np.abs(y - mu) <= sd)),
            "mean_std_over_rmse": float(np.mean(sd) / rmse),
            **{f"enrich_top1pct_{h.removeprefix('is_hit_')}":
               float(test[h].to_numpy()[order].mean() / max(test[h].mean(), 1e-12)) for h in hits},
        }
    return out


def _agg(runs: list[dict]) -> dict:
    return {t: {m: {"mean": float(np.mean([r[t][m] for r in runs])), "sd": float(np.std([r[t][m] for r in runs]))}
                for m in runs[0][t]} for t in runs[0]}


def _fit(fs: GPFeatures, train: pd.DataFrame, seed: int, **model_kw) -> GPModel:
    return GPModel(fs, seed=seed, **model_kw).fit_frame(train[[*KEY, "y_syn", "y_inh", "n_reps"]])


def low_data(df: pd.DataFrame, fs: GPFeatures, sizes=SIZES, repeats: int = 5, eval_size: int = 20_000,
             log=print, **model_kw) -> dict:
    res = {}
    for n in sizes:
        runs, secs, ls = [], [], {t: [] for t in TARGETS}
        for rep in range(repeats):
            idx = np.random.default_rng([n, rep]).permutation(len(df))
            train, test = df.iloc[idx[:n]], df.iloc[idx[n:n + eval_size]]
            m = _fit(fs, train, seed=rep, **model_kw)
            secs.append(m.fit_seconds)
            for t in TARGETS:
                ls[t].append(float(np.median(m.fits[t].hypers["cell_lengthscales"])))
            runs.append(score(m.predict(test), test, train))
        res[str(n)] = {"metrics": _agg(runs), "fit_seconds": float(np.mean(secs)), "repeats": repeats,
                       "median_cell_lengthscale": {t: float(np.mean(v)) for t, v in ls.items()}}
        s = res[str(n)]["metrics"]
        log(f"  n={n}: syn r={s['syn']['pearson']['mean']:.3f} cov80={s['syn']['coverage80']['mean']:.2f} | "
            f"inh r={s['inh']['pearson']['mean']:.3f} cov80={s['inh']['coverage80']['mean']:.2f} | "
            f"fit {res[str(n)]['fit_seconds']:.1f}s")
    return res


def swap_test(m: GPModel, test: pd.DataFrame) -> float:
    """Max |difference| in posterior mean and variance between (a, b, c) and (b, a, c), on index rows
    built without the canonical sorting in `encode`."""
    q = m.features.encode(test)
    swapped = q[:, [1, 0, 2]]
    worst = 0.0
    for t in TARGETS:
        (m1, v1), (m2, v2) = m._posterior(t, q), m._posterior(t, swapped)
        worst = max(worst, float(np.abs(m1 - m2).max()), float(np.abs(v1 - v2).max()))
    return worst


def sanity(df: pd.DataFrame, fs: GPFeatures, train_rows: int = SANITY_TRAIN, eval_size: int = 40_000,
           log=print, **model_kw) -> dict:
    idx = np.random.default_rng(80).permutation(len(df))
    n_train = int(0.8 * len(df))
    tr = idx[:n_train][:min(train_rows, MAX_EXACT, n_train)]
    train, test = df.iloc[tr], df.iloc[idx[n_train:]][:eval_size]
    m = _fit(fs, train, seed=0, **model_kw)
    t0 = time.perf_counter()
    pred = m.predict(test)
    predict_s = time.perf_counter() - t0
    out = {"train_rows": len(train), "train_pool_rows": n_train, "test_rows": len(test),
           "fit_seconds": m.fit_seconds, "predict_seconds": predict_s,
           "swap_max_abs_diff": swap_test(m, test.iloc[:5000]), "metrics": score(pred, test, train),
           "hypers": {t: m.fits[t].hypers for t in TARGETS}}
    s = out["metrics"]
    log(f"  sanity ({len(train):,} train): syn r={s['syn']['pearson']:.3f} cov80={s['syn']['coverage80']:.2f} | "
        f"inh r={s['inh']['pearson']:.3f} cov80={s['inh']['coverage80']:.2f} | fit {m.fit_seconds:.0f}s | "
        f"swap {out['swap_max_abs_diff']:.2g}")
    return out


def refit_time(df: pd.DataFrame, fs: GPFeatures, repeats: int = 3, **model_kw) -> dict:
    secs = []
    for rep in range(repeats):
        idx = np.random.default_rng([CAMPAIGN_ROWS, rep]).permutation(len(df))[:CAMPAIGN_ROWS]
        secs.append(_fit(fs, df.iloc[idx], seed=rep, **model_kw).fit_seconds)
    return {"rows": CAMPAIGN_ROWS, "fit_seconds": secs, "max_fit_seconds": float(max(secs))}


def gate(res: dict) -> dict:
    s = res["sanity"]
    cov = {t: s["metrics"][t]["coverage80"] for t in TARGETS}
    checks = {
        **{f"coverage80_{t}": GATE_COVERAGE[0] <= c <= GATE_COVERAGE[1] for t, c in cov.items()},
        "swap": s["swap_max_abs_diff"] < 1e-8,
        "refit_under_60s": res["refit"]["max_fit_seconds"] < GATE_REFIT_S,
    }
    return {"checks": checks, "pass": all(checks.values())}


def report(res: dict) -> str:
    g, s = res["gate"], res["sanity"]
    L = ["# M3 calibration report: Gaussian-process surrogate", "",
         "Generated by `combo_agent.models.calibrate` (evaluation code; reads the hidden outcomes). "
         f"Cell kernel inputs: principal components scaled to [0, 1] (known issue C4). Run {res['started']}.", "",
         "Coverage80 = share of test experiments inside the 80% predictive interval (gate 70-90%); coverage68 = "
         "inside ±1 std (68% expected). std/RMSE = 1 means the error bars are the right size on average. "
         "Enrichment = hit rate in the top 1% by predicted mean / base hit rate (1.0 = random). "
         "RMSE ratio < 1 = better than predicting the training mean.", "",
         f"## Gate: {'PASS' if g['pass'] else 'FAIL'}", "", "| Check | Result | Value |", "|:--|:--|--:|"]
    for t in TARGETS:
        L.append(f"| 80% coverage, {t} (sanity split) | {'pass' if g['checks'][f'coverage80_{t}'] else 'FAIL'} | "
                 f"{s['metrics'][t]['coverage80']:.3f} |")
    L += [f"| Swap test (max abs difference) | {'pass' if g['checks']['swap'] else 'FAIL'} | {s['swap_max_abs_diff']:.2g} |",
          f"| Refit at n = {res['refit']['rows']} (max of {len(res['refit']['fit_seconds'])}) | "
          f"{'pass' if g['checks']['refit_under_60s'] else 'FAIL'} | {res['refit']['max_fit_seconds']:.1f} s |", "",
          "## Low data (fit on n random selectable experiments; mean ± sd over repeats)", "",
          "| n | Outcome | Pearson r | Spearman | RMSE ratio | Coverage80 | Coverage68 | std / RMSE | Enrichment top 1% | Median cell lengthscale | Fit s |",
          "|--:|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]
    for n, v in res["low_data"].items():
        for t in TARGETS:
            m = v["metrics"][t]
            f = lambda k: f"{m[k]['mean']:.3f} ± {m[k]['sd']:.3f}"  # noqa: E731
            enr = f(f"enrich_top1pct_{t}")
            if t == "syn":
                enr += f" (strict {m['enrich_top1pct_syn_strict']['mean']:.2f})"
            L.append(f"| {n} | {t} | {f('pearson')} | {f('spearman')} | {f('rmse_vs_constant')} | {f('coverage80')} | "
                     f"{f('coverage68')} | {f('mean_std_over_rmse')} | {enr} | {v['median_cell_lengthscale'][t]:.2f} | "
                     f"{v['fit_seconds']:.1f} |")
    L += ["", f"## Sanity: 80/20 split ({s['train_rows']:,} training rows, a random subset of the "
              f"{s['train_pool_rows']:,}-row 80%, because exact-GP fit time grows with the cube of the rows; "
              f"{s['test_rows']:,} scored)", "",
          "| Outcome | Pearson r | Spearman | RMSE ratio | Coverage80 | Coverage68 | std / RMSE | Enrichment top 1% |",
          "|:--|--:|--:|--:|--:|--:|--:|--:|"]
    for t in TARGETS:
        m = s["metrics"][t]
        L.append(f"| {t} | {m['pearson']:.3f} | {m['spearman']:.3f} | {m['rmse_vs_constant']:.3f} | {m['coverage80']:.3f} | "
                 f"{m['coverage68']:.3f} | {m['mean_std_over_rmse']:.3f} | {m[f'enrich_top1pct_{t}']:.2f} |")
    L += ["", f"Fit {s['fit_seconds']:.0f} s; predicting {s['test_rows']:,} rows {s['predict_seconds']:.1f} s.", ""]
    return "\n".join(L) + "\n"


def run(repeats: int = 5, sanity_train: int = SANITY_TRAIN, log=print, **model_kw) -> dict:
    df = load_selectable()
    fs = GPFeatures.from_cache()
    res = {"surrogate": "gp", "selectable_rows": len(df), "started": time.strftime("%Y-%m-%d %H:%M"),
           "versions": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__}}
    log("low data")
    res["low_data"] = low_data(df, fs, repeats=repeats, log=log, **model_kw)
    log("sanity split")
    res["sanity"] = sanity(df, fs, train_rows=sanity_train, log=log, **model_kw)
    log("refit time")
    res["refit"] = refit_time(df, fs, **model_kw)
    res["gate"] = gate(res)
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--sanity-train", type=int, default=SANITY_TRAIN,
                    help=f"training rows for the 80/20 check (at most {MAX_EXACT})")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--artifacts", type=Path, default=paths.REPO_ROOT / "artifacts" / "m3")
    args = ap.parse_args(argv)
    res = run(repeats=args.repeats, sanity_train=args.sanity_train, log=lambda s: print(s, flush=True))
    out = args.out or paths.processed_dir() / "m3"
    out.mkdir(parents=True, exist_ok=True)
    (out / "gp_calibration.json").write_text(json.dumps(res, indent=2, sort_keys=True, default=float) + "\n")
    (out / "gp_calibration.md").write_text(report(res))
    if args.artifacts:
        args.artifacts.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(out / "gp_calibration.md", args.artifacts / "gp_calibration.md")
    print(f"gate: {'PASS' if res['gate']['pass'] else 'FAIL'} {res['gate']['checks']}")
    print(f"wrote {out / 'gp_calibration.json'} and {out / 'gp_calibration.md'}")
    return 0 if res["gate"]["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
