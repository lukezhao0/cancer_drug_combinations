"""Freeze the held-out-line prediction task (combo-heldout) from the M1 data bundle.

Task: for one drug pair, predict synergy (mean Bliss) and killing (mean CSS) in each held-out cell
line. The agent may see that pair's outcomes on the selectable (training) lines, and per-line averages
of other pairs that share a drug, also on training lines only. No outcome measured on a held-out line
is visible, so the held-out lines can only be predicted from their features, the literature, and what
the training lines show.

Only the raw measurements (`y_syn`, `y_inh`) and the held-out split are used. Hit flags, hit thresholds
and the 5-lines-per-pair rule are not.

Writes:
  artifacts/heldout_eval/tasks.json                 frozen pair list and target lines (no outcomes; committed)
  <data_cache>/heldout_eval/visible/<task_id>.json  what a run may see (training-line outcomes only)
  <data_cache>/heldout_eval/heldout_answers.parquet hidden targets, read only by scripts/score_heldout.py

    uv run python scripts/build_heldout_task.py [--n 30] [--seed 0]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from combo_agent.data import paths

ROOT = Path(__file__).resolve().parents[1]
TASKS_FILE = ROOT / "artifacts" / "heldout_eval" / "tasks.json"
OUT_SUBDIR = "heldout_eval"
MIN_HELDOUT = 10  # of 11 held-out lines, measured for the pair
MIN_TRAIN = 35    # selectable lines measured for the pair


def _r(x: float) -> float | None:
    return None if pd.isna(x) else round(float(x), 3)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)

    cache = paths.data_cache()
    pool = pd.read_parquet(cache / "processed" / "pool.parquet", columns=["drug_a", "drug_b", "cellosaurus_ac", "split"])
    lab = pd.read_parquet(cache / "processed" / "labels.parquet", columns=["drug_a", "drug_b", "cellosaurus_ac", "y_syn", "y_inh"])
    df = pool.merge(lab, on=["drug_a", "drug_b", "cellosaurus_ac"], validate="one_to_one")
    df = df.dropna(subset=["y_syn", "y_inh"])
    names = pd.read_parquet(cache / "interim" / "drugs.parquet", columns=["drug_id", "preferred_name"]).set_index("drug_id")["preferred_name"]
    cells = pd.read_parquet(cache / "processed" / "cells.parquet", columns=["cellosaurus_ac", "cellosaurus_name", "lineage"]).set_index("cellosaurus_ac")

    counts = df.groupby(["drug_a", "drug_b", "split"]).size().unstack(fill_value=0)
    ok = counts[(counts.get("heldout", 0) >= MIN_HELDOUT) & (counts.get("selectable", 0) >= MIN_TRAIN)]
    ok = ok[[a in names.index and b in names.index for a, b in ok.index]]
    rng = np.random.default_rng(args.seed)
    picks = sorted(ok.index[i] for i in rng.choice(len(ok), size=args.n, replace=False))
    print(f"{len(ok)} eligible pairs; sampled {len(picks)} (seed {args.seed})")

    train = df[df.split == "selectable"]
    out_dir = cache / OUT_SUBDIR / "visible"
    out_dir.mkdir(parents=True, exist_ok=True)
    tasks, hidden = [], []
    for a, b in picks:
        tid = f"{names[a]}+{names[b]}".lower().replace(" ", "-")
        mine = df[(df.drug_a == a) & (df.drug_b == b)]
        held = mine[mine.split == "heldout"].sort_values("cellosaurus_ac")
        hidden.append(held.assign(task_id=tid)[["task_id", "drug_a", "drug_b", "cellosaurus_ac", "y_syn", "y_inh"]])
        targets = [{"cellosaurus_ac": ac, "name": cells.at[ac, "cellosaurus_name"], "lineage": cells.at[ac, "lineage"]}
                   for ac in held.cellosaurus_ac]
        tasks.append({"id": tid, "drug_a": a, "drug_b": b, "name_a": names[a], "name_b": names[b], "targets": targets})

        pair_train = mine[mine.split == "selectable"].sort_values("cellosaurus_ac")
        visible = {
            "task_id": tid,
            "pair": {"drug_a": a, "drug_b": b, "name_a": names[a], "name_b": names[b]},
            "pair_training_outcomes": [
                {"cellosaurus_ac": r.cellosaurus_ac, "name": cells.at[r.cellosaurus_ac, "cellosaurus_name"],
                 "lineage": cells.at[r.cellosaurus_ac, "lineage"], "synergy": _r(r.y_syn), "killing": _r(r.y_inh)}
                for r in pair_train.itertuples()],
        }
        # per training line: mean outcome over OTHER pairs that contain drug a (resp. b)
        others = train[~((train.drug_a == a) & (train.drug_b == b))]
        for key, d in (("drug_a_other_pairs_by_line", a), ("drug_b_other_pairs_by_line", b)):
            sub = others[(others.drug_a == d) | (others.drug_b == d)]
            g = sub.groupby("cellosaurus_ac").agg(synergy=("y_syn", "mean"), killing=("y_inh", "mean"), n_pairs=("y_syn", "size"))
            visible[key] = [{"cellosaurus_ac": ac, "synergy": _r(r.synergy), "killing": _r(r.killing), "n_pairs": int(r.n_pairs)}
                            for ac, r in g.iterrows()]
        assert not set(visible_lines(visible)) & set(held.cellosaurus_ac), "held-out line leaked into visible data"
        (out_dir / f"{tid}.json").write_text(json.dumps(visible, allow_nan=False))

    pd.concat(hidden, ignore_index=True).to_parquet(cache / OUT_SUBDIR / "heldout_answers.parquet", index=False)
    TASKS_FILE.parent.mkdir(parents=True, exist_ok=True)
    TASKS_FILE.write_text(json.dumps({"seed": args.seed, "min_heldout": MIN_HELDOUT, "min_train": MIN_TRAIN,
                                      "tasks": tasks}, indent=1) + "\n")
    print(f"wrote {len(tasks)} tasks, {sum(len(h) for h in hidden)} hidden targets")
    return 0


def visible_lines(visible: dict) -> list[str]:
    return [r["cellosaurus_ac"] for k, rows in visible.items() if isinstance(rows, list) for r in rows]


if __name__ == "__main__":
    raise SystemExit(main())
