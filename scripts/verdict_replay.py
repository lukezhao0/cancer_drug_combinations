"""Replay the agent's code-verdict rules on a finished baseline campaign (M6 Step 4 gate; H2, H11).

Before the verdict margin is frozen, check that verdicts carry signal: if nearly every verdict is
neutral, exploit would be steering on nothing. Baseline reveals only, so no setting is ever tuned
from agent results.

For each campaign (default: `bo_ucb`, synergy, seeds 0-9) and each round r >= 1, the GP's prediction
for that round's 16 picks, made before they were revealed, is taken from the campaign's diagnostics
file (`<run_id>.preds.parquet`, rows `set == "batch"`: exactly what the campaign's GP predicted).
Without that file (or with `--refit`), the GP is refit exactly as the runner fit it (seed =
1000 * seed + r, on the results revealed before round r): about 8 min per campaign. Each pick is then given a hypothetical expectation (`hit`, the
claim a value-seeking pick makes, and `above_median`) and judged by `selectors/agent/verdicts.py`:

    absolute  vs the hit threshold or the seed-set median, margin = the GP's noise std (H2)
    residual  vs the GP's own prediction, z = (y - mean) / std, at each margin z0 (H11)

Also reported: the z distribution of the picks (a mean below 0 is the winner's curse: rows picked
for a high UCB come in under their prediction, which biases residual verdicts toward refutes), and
how far the revealed-history median drifts from the seed-set median (H2's reason for a fixed one).

    python scripts/verdict_replay.py runs/m4_gp_main --seeds 0 1 2 --out artifacts/m6/verdict_replay.md

Evaluation code: it reads finished campaigns' reveals files. Never call it from a selector or from
anything that runs during a campaign.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from combo_agent.lab.oracle import KEY, Result, Triplet
from combo_agent.models.gp import GPFeatures
from combo_agent.models.surrogate import make_surrogate
from combo_agent.selectors.agent.records import SavedPrediction
from combo_agent.selectors.agent.verdicts import BASES, EXPECTATIONS, file_relation, seed_median, verdict

EXPECTED = EXPECTATIONS  # hit, above_median, below_median (a negative-control pick)


def _results(df: pd.DataFrame) -> list[Result]:
    return [Result(Triplet(r.drug_a, r.drug_b, r.cellosaurus_ac), float(r.y_syn), float(r.y_inh),
                   math.nan, math.nan, int(r.n_reps), int(r.round)) for r in df.itertuples()]


def replay_campaign(path: Path, seed: int, target: str, features: GPFeatures, model_kw: dict) -> pd.DataFrame:
    """One row per pick (round >= 1): the measured value and the GP prediction made before it."""
    rev = pd.read_parquet(path)
    hist_all = _results(rev)
    rows = []
    for rnd in sorted(r for r in rev["round"].unique() if r >= 1):
        hist = [r for r in hist_all if r.round < rnd]
        picks = rev[rev["round"] == rnd]
        model = make_surrogate("gp", features, seed=seed * 1000 + int(rnd), **model_kw).fit(hist)
        pred = model.predict(picks[KEY])
        y = picks["y_syn" if target == "syn" else "y_inh"].to_numpy(float)
        hist_y = [r.y_syn if target == "syn" else r.y_inh for r in hist]
        for i, t in enumerate(picks[KEY].itertuples(index=False)):
            rows.append({"seed": seed, "round": int(rnd), "drug_a": t.drug_a, "drug_b": t.drug_b,
                         "cellosaurus_ac": t.cellosaurus_ac, "y": y[i], "mean": pred.mean(target)[i],
                         "std": pred.std(target)[i], "noise_std": pred.noise_std(target)[i],
                         "history_median": float(np.median(hist_y))})
    return pd.DataFrame(rows)


def saved_campaign(reveals: Path, preds: Path, seed: int, target: str) -> pd.DataFrame:
    """As `replay_campaign`, from the predictions the campaign saved when it picked."""
    rev = pd.read_parquet(reveals)
    pr = pd.read_parquet(preds)
    pr = pr[pr["set"] == "batch"]
    cols = {f"mean_{target}": "mean", f"std_{target}": "std", f"noise_std_{target}": "noise_std"}
    pr = pr[["round", *KEY, *cols]].rename(columns=cols)
    picks = rev[rev["round"] >= 1].merge(pr, on=["round", *KEY], how="left", validate="one_to_one")
    if picks["mean"].isna().any():
        raise ValueError(f"{preds.name}: {int(picks['mean'].isna().sum())} picks have no saved prediction")
    y_col = "y_syn" if target == "syn" else "y_inh"
    med = {r: float(rev.loc[rev["round"] < r, y_col].median()) for r in picks["round"].unique()}
    return pd.DataFrame({"seed": seed, "round": picks["round"].astype(int), "drug_a": picks["drug_a"],
                         "drug_b": picks["drug_b"], "cellosaurus_ac": picks["cellosaurus_ac"],
                         "y": picks[y_col].astype(float), "mean": picks["mean"], "std": picks["std"],
                         "noise_std": picks["noise_std"], "history_median": picks["round"].map(med)})


def verdict_table(picks: pd.DataFrame, threshold: float, medians: dict[int, float], z0s: list[float]) -> pd.DataFrame:
    out = []
    for z0 in z0s:
        for expected in EXPECTED:
            counts = {(b, rel): 0 for b in BASES for rel in ("supports", "refutes", "neutral")}
            for r in picks.itertuples():
                saved = SavedPrediction(mean=r.mean, std=r.std, noise_std=r.noise_std)
                v = verdict("h", expected, r.y, saved, threshold, medians[r.seed], z0, "residual")
                for basis in BASES:
                    counts[(basis, file_relation(v.absolute, v.residual, basis, expected))] += 1
            n = len(picks)
            for basis in BASES:
                out.append({"z0": z0, "expected": expected, "basis": basis,
                            **{rel: counts[(basis, rel)] / n for rel in ("supports", "refutes", "neutral")}, "n": n})
    return pd.DataFrame(out)


def report(picks: pd.DataFrame, table: pd.DataFrame, threshold: float, medians: dict[int, float],
           source: str, target: str) -> str:
    z = (picks["y"] - picks["mean"]) / picks["std"]
    hits = picks["y"] >= threshold
    lines = [
        "# Verdict replay on baseline reveals (M6 Step 4 gate; H2, H11)", "",
        f"Source: `{source}`, target `{target}`, seeds {sorted(medians)}; {len(picks)} picks "
        f"({picks.groupby('seed').size().min()}-{picks.groupby('seed').size().max()} per campaign). "
        "Made by `scripts/verdict_replay.py`.", "",
        "## The picks against the GP's prediction made before them", "",
        "| Quantity | Value |", "|:--|--:|",
        f"| mean z = (y - mean) / std | {z.mean():+.3f} |",
        f"| sd of z (1 if calibrated) | {z.std():.3f} |",
        f"| share \\|z\\| > 2 (about 0.046 if calibrated) | {(z.abs() > 2).mean():.3f} |",
        f"| share z >= +1 / z <= -1 (0.159 each if calibrated) | {(z >= 1).mean():.3f} / {(z <= -1).mean():.3f} |",
        f"| hit rate of the picks | {hits.mean():.3f} |",
        f"| mean predicted value vs mean measured value | {picks['mean'].mean():.2f} vs {picks['y'].mean():.2f} |",
        f"| median noise std / predictive std | {picks['noise_std'].median():.2f} / {picks['std'].median():.2f} |",
        "",
        "## H2: the reference median", "",
        "| Seed | seed-set median | revealed-history median at round 10 | at the last round |", "|--:|--:|--:|--:|",
    ]
    for s, m in sorted(medians.items()):
        p = picks[picks.seed == s]
        r10 = p[p["round"] == 10]["history_median"]
        lines.append(f"| {s} | {m:.2f} | {r10.iloc[0] if len(r10) else float('nan'):.2f} | "
                     f"{p[p['round'] == p['round'].max()]['history_median'].iloc[0]:.2f} |")
    lines += ["", f"Hit threshold: {threshold:.4f}.", "",
              "## Verdict shares (each pick given the expectation in the column)", "",
              "| z0 | expected | basis | supports | refutes | neutral |", "|--:|:--|:--|--:|--:|--:|"]
    for r in table.itertuples():
        if r.basis == "absolute" and r.z0 != table.z0.iloc[0]:
            continue  # the absolute basis does not depend on z0
        z0 = "-" if r.basis == "absolute" else f"{r.z0:g}"
        lines.append(f"| {z0} | {r.expected} | {r.basis} | {r.supports:.3f} | {r.refutes:.3f} | {r.neutral:.3f} |")
    lines += ["", "Reading: a basis whose neutral share is near 1 carries no signal. Under the residual basis, "
              "a supports share well below the refutes share at the same z0 is the winner's curse (mean z < 0). "
              "These baseline picks have no hypothesis behind them, so each share is what a hypothesis with no "
              "skill collects by chance (H19, H30).", "",
              "## Chance rates for the agent's config (`no_skill_rates`, H30)", "",
              "Per basis and z0, the supports and refutes shares above, in the form `AgentConfig.no_skill_rates` "
              "takes. Copy the block of the basis and `verdict_z` the team chooses (O-6) into the agent config.", ""]
    for z0 in sorted(table.z0.unique()):
        for basis in BASES:
            sub = table[(table.z0 == z0) & (table.basis == basis)]
            lines += [f"`verdict_basis: {basis}`, `verdict_z: {z0:g}`:", "", "```yaml",
                      f"no_skill_basis: {basis}", f"no_skill_z: {z0:g}", "no_skill_rates:"]
            for r in sub.itertuples():
                lines.append(f"  {r.expected}: {{supports: {r.supports:.3f}, refutes: {r.refutes:.3f}}}")
            lines += ["```", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("folder", type=Path, help="a finished grid folder, e.g. runs/m4_gp_main")
    ap.add_argument("--selector", default="bo_ucb")
    ap.add_argument("--target", default="syn", choices=("syn", "inh"))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(10)))
    ap.add_argument("--refit", action="store_true", help="refit the GP even where saved predictions exist")
    ap.add_argument("--z0", type=float, nargs="+", default=[0.5, 1.0, 1.5])
    ap.add_argument("--threads", type=int, default=0, help="torch threads (0: torch default)")
    ap.add_argument("--out", type=Path, help="markdown report (aggregates only). The per-pick table, which holds "
                    "measured values, goes into the grid folder as a guarded *.reveals.parquet file")
    args = ap.parse_args(argv)

    if args.threads:
        import torch
        torch.set_num_threads(args.threads)
    manifest = json.loads((args.folder / "manifest.json").read_text())
    if manifest.get("surrogate", "gp") != "gp":
        raise SystemExit("the replay refits the GP; this grid used another surrogate")
    model_kw = manifest.get("model_kw") or {}
    features = GPFeatures.from_cache() if args.refit else None
    from combo_agent.data import paths

    # the public hit thresholds (95th percentile of selectable experiments), as the oracle reads them
    splits = json.loads((paths.processed_dir() / "splits.json").read_text())
    threshold = float(splits["thresholds"]["y_syn" if args.target == "syn" else "y_inh"])
    frames, medians = [], {}
    for seed in args.seeds:
        path = args.folder / "runs" / f"{args.selector}__{args.target}__s{seed}.reveals.parquet"
        if not path.exists():
            print(f"missing {path}", file=sys.stderr)
            return 1
        t0 = time.time()
        preds = path.with_name(path.name.replace(".reveals.parquet", ".preds.parquet"))
        if preds.exists() and not args.refit:
            frames.append(saved_campaign(path, preds, seed, args.target))
        else:
            features = features or GPFeatures.from_cache()
            frames.append(replay_campaign(path, seed, args.target, features, model_kw))
        medians[seed] = seed_median(_results(pd.read_parquet(path)), args.target)
        print(f"replayed {path.name} in {time.time() - t0:.0f}s", file=sys.stderr, flush=True)
    picks = pd.concat(frames, ignore_index=True)
    table = verdict_table(picks, threshold, medians, args.z0)
    text = report(picks, table, threshold, medians, str(args.folder), args.target)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    # outcome-bearing: the guarded suffix keeps it out of reach of any selection (lab/outcomes.py)
    tag = "refit" if args.refit else "saved"
    picks.to_parquet(args.folder / f"verdict_replay__{args.selector}__{args.target}__{tag}.reveals.parquet", index=False)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
