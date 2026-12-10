"""Score combo-heldout predictions against the hidden held-out outcomes (run after the runs finish).

Per task (drug pair): Spearman correlation between predicted and measured values across its held-out
lines (does it rank the lines?) and mean absolute error, separately for synergy (Bliss) and killing
(CSS). Condition summary: mean over tasks with a 95% bootstrap CI over tasks. A task whose answer is
missing or unparseable scores Spearman 0 and is counted in `n_failed` (so failures are not dropped).

Also computes no-cost baselines from the same visible data the agent sees:
  shuffled      random permutation of the pair's training values (chance)
  pair_mean     the pair's mean over training lines (MAE reference; Spearman undefined -> 0)
  lineage_mean  mean of the pair's training lines with the same lineage, else pair mean
  knn_expr      mean of the pair's 5 training lines most correlated in expression

    uv run python scripts/score_heldout.py --baselines
    uv run python scripts/score_heldout.py runs/<run_dir> [runs/<run_dir> ...] [--ref runs/<ref_dir>]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from combo_agent.data import paths
from combo_agent.heldout import parse_prediction

ROOT = Path(__file__).resolve().parents[1]
OUTCOMES = ("synergy", "killing")
COL = {"synergy": "y_syn", "killing": "y_inh"}
N_BOOT = 2000
#: Real $ per million tokens (input, output). SHELDON's own cost_usd prices unknown (Gemini) models at
#: $2.50/$15, so cost is recomputed from tokens here. Add a model before quoting its cost.
PRICES = {"gemini-3.5-flash-lite": (0.30, 2.50)}


def answers() -> pd.DataFrame:
    return pd.read_parquet(paths.data_cache() / "heldout_eval" / "heldout_answers.parquet")


def score_task(truth: pd.DataFrame, pred: dict | None) -> dict:
    row = {"task_id": truth.task_id.iloc[0], "parsed": pred is not None, "coverage": 0.0}
    for k in OUTCOMES:
        row[f"rho_{k}"], row[f"mae_{k}"] = 0.0, np.nan
    if not pred:
        return row
    got = truth[truth.cellosaurus_ac.isin(pred)]
    row["coverage"] = len(got) / len(truth)
    if len(got) < 3:
        return row
    for k in OUTCOMES:
        p = np.array([pred[ac][k] for ac in got.cellosaurus_ac])
        y = got[COL[k]].to_numpy()
        rho = spearmanr(p, y).statistic if np.ptp(p) > 0 else 0.0
        row[f"rho_{k}"] = 0.0 if np.isnan(rho) else float(rho)
        row[f"mae_{k}"] = float(np.mean(np.abs(p - y)))
    return row


def summarize(name: str, rows: pd.DataFrame, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    out = {"condition": name, "n_tasks": len(rows), "n_failed": int((rows.coverage < 1).sum())}
    for col in [c for c in rows if c.startswith(("rho_", "mae_"))]:
        v = rows[col].dropna().to_numpy()
        boots = [rng.choice(v, len(v)).mean() for _ in range(N_BOOT)] if len(v) else [np.nan]
        out[col] = round(float(v.mean()), 3) if len(v) else np.nan
        out[col + "_ci"] = (round(float(np.percentile(boots, 2.5)), 3), round(float(np.percentile(boots, 97.5)), 3))
    return out


def paired(ref: pd.DataFrame, other: pd.DataFrame, seed: int = 0) -> dict:
    """Mean per-task difference (other - ref) in Spearman, with bootstrap CI."""
    m = ref.merge(other, on="task_id", suffixes=("_ref", ""))
    rng = np.random.default_rng(seed)
    out = {}
    for k in OUTCOMES:
        d = (m[f"rho_{k}"] - m[f"rho_{k}_ref"]).to_numpy()
        boots = [rng.choice(d, len(d)).mean() for _ in range(N_BOOT)]
        out[f"d_rho_{k}"] = round(float(d.mean()), 3)
        out[f"d_rho_{k}_ci"] = (round(float(np.percentile(boots, 2.5)), 3), round(float(np.percentile(boots, 97.5)), 3))
    return out


def score_predictions(preds: dict[str, dict | None]) -> pd.DataFrame:
    truth = answers()
    return pd.DataFrame([score_task(g, preds.get(tid)) for tid, g in truth.groupby("task_id", sort=True)])


def score_run(run_dir: Path) -> tuple[pd.DataFrame, dict]:
    cfg = json.loads((run_dir / "config.json").read_text())
    settings = cfg.get("config", cfg)
    model = settings.get("model", "")
    inp, out = PRICES.get(model, (np.nan, np.nan))
    explicit_prices = all(isinstance(settings.get(k), (int, float))
                          for k in ("input_usd_per_million", "output_usd_per_million"))
    if explicit_prices:
        inp, out = settings["input_usd_per_million"], settings["output_usd_per_million"]
    preds, cost, calls, elapsed = {}, [], [], []
    for line in (run_dir / "predictions.jsonl").read_text().splitlines():
        rec = json.loads(line)
        preds[rec["task_id"]] = parse_prediction(rec.get("answer"))
        u = rec.get("usage") or {}
        if explicit_prices:
            # The coding runner records charged usage, including conservative reservations
            # for requests whose provider usage is unavailable. Do not erase that charge.
            cost.append(u.get("cost_usd", np.nan))
        else:
            tokens_in = u.get("input_tokens", 0) + 0.1 * u.get("cache_read_tokens", 0)
            cost.append((tokens_in * inp + u.get("output_tokens", 0) * out) / 1e6)
        calls.append(u.get("calls", np.nan))
        elapsed.append(rec.get("wall_s", np.nan))
    rows = score_predictions(preds)
    rows = rows[rows.task_id.isin(preds)]  # a --limit run scores only the tasks it ran
    meta = {"model": model, "cost_per_task": round(float(np.mean(cost)), 4) if cost else np.nan,
            "calls_per_task": round(float(np.nanmean(calls)), 1) if calls else np.nan,
            "wall_s_per_task": round(float(np.nanmean(elapsed)), 1) if elapsed and np.isfinite(elapsed).any() else np.nan}
    return rows, meta


# -- baselines ------------------------------------------------------------------------------------

def baseline_predictions(seed: int = 0) -> dict[str, dict[str, dict]]:
    vis_dir = paths.data_cache() / "heldout_eval" / "visible"
    cells = pd.read_parquet(paths.data_cache() / "processed" / "cells.parquet").set_index("cellosaurus_ac")
    expr = cells[[c for c in cells if c.startswith("expr_")]].astype(float)
    corr = expr.T.corr()
    truth = answers()
    rng = np.random.default_rng(seed)
    out: dict[str, dict] = {b: {} for b in ("shuffled", "pair_mean", "lineage_mean", "knn_expr")}
    for tid, g in truth.groupby("task_id"):
        vis = json.loads((vis_dir / f"{tid}.json").read_text())
        tr = pd.DataFrame(vis["pair_training_outcomes"]).set_index("cellosaurus_ac")
        mean = tr[list(OUTCOMES)].mean()
        for b in out:
            out[b][tid] = {}
        for ac in g.cellosaurus_ac:
            out["shuffled"][tid][ac] = {k: float(rng.choice(tr[k])) for k in OUTCOMES}
            out["pair_mean"][tid][ac] = {k: float(mean[k]) for k in OUTCOMES}
            same = tr[tr.lineage == cells.at[ac, "lineage"]]
            src = same if len(same) else tr
            out["lineage_mean"][tid][ac] = {k: float(src[k].mean()) for k in OUTCOMES}
            nn = corr.loc[ac, tr.index].nlargest(5).index
            out["knn_expr"][tid][ac] = {k: float(tr.loc[nn, k].mean()) for k in OUTCOMES}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="*", type=Path)
    ap.add_argument("--baselines", action="store_true")
    ap.add_argument("--ref", type=Path, help="reference run for paired differences")
    ap.add_argument("--out", type=Path, default=ROOT / "artifacts" / "heldout_eval" / "scores.csv")
    args = ap.parse_args(argv)

    summaries, per_task = [], []
    if args.baselines:
        for name, preds in baseline_predictions().items():
            rows = score_predictions(preds)
            summaries.append(summarize(name, rows) | {"cost_per_task": 0.0})
            per_task.append(rows.assign(condition=name))
    ref_rows = score_run(args.ref)[0] if args.ref else None
    for run in args.runs:
        rows, meta = score_run(run)
        s = summarize(run.name, rows) | meta
        if ref_rows is not None and run != args.ref:
            s |= paired(ref_rows, rows)
        summaries.append(s)
        per_task.append(rows.assign(condition=run.name))
    table = pd.DataFrame(summaries)
    pd.set_option("display.width", 250, "display.max_columns", 30)
    print(table.to_string(index=False))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(args.out, index=False)
    if per_task:
        pd.concat(per_task).to_csv(args.out.with_name(args.out.stem + "_per_task.csv"), index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
