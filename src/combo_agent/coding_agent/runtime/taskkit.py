"""Visible-data validation and submission checks. Contains no baseline or hidden labels."""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

OUTCOMES = ("synergy", "killing")


def check(pred: dict, targets: list[str]) -> dict:
    if not isinstance(pred, dict) or set(pred) != set(targets):
        raise ValueError("prediction keys must match the requested target accessions exactly")
    for ac, values in pred.items():
        if not isinstance(values, dict) or set(values) != set(OUTCOMES):
            raise ValueError(f"{ac}: expected synergy and killing")
        for value in values.values():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{ac}: predictions must be finite numbers")
    return pred


def fold_data(spec: dict, visible: dict, held: set[str]) -> tuple[dict, dict]:
    """Remove validation lines from EVERY outcome-derived input."""
    rows = visible["pair_training_outcomes"]
    validation = [r for r in rows if r["cellosaurus_ac"] in held]
    fold_spec = {**spec, "targets": [{k: r[k] for k in ("cellosaurus_ac", "name", "lineage")}
                                   for r in validation]}
    fold_visible = {k: ([r for r in v if r["cellosaurus_ac"] not in held]
                        if isinstance(v, list) else v) for k, v in visible.items()}
    return fold_spec, fold_visible


def execute(predictor: Path, inputs: Path, output: Path) -> dict:
    output.unlink(missing_ok=True)
    subprocess.run([sys.executable, str(predictor), str(inputs), str(output)],
                   check=True, timeout=120)
    spec = json.loads((inputs / "task.json").read_text())
    return check(json.loads(output.read_text()), [t["cellosaurus_ac"] for t in spec["targets"]])


def evaluate(predictor: Path, inputs: Path, scratch: Path) -> dict:
    spec = json.loads((inputs / "task.json").read_text())
    visible = json.loads((inputs / "training.json").read_text())
    ids = sorted(r["cellosaurus_ac"] for r in visible["pair_training_outcomes"])
    rng = np.random.default_rng(0)
    folds = np.array_split(rng.permutation(ids), 5)
    results = []
    with tempfile.TemporaryDirectory(dir=scratch, prefix="validation-") as tmp:
        for i, fold in enumerate(folds):
            folder = Path(tmp) / str(i)
            folder.mkdir()
            fold_spec, fold_visible = fold_data(spec, visible, set(fold))
            for name, value in [("task.json", fold_spec), ("training.json", fold_visible)]:
                (folder / name).write_text(json.dumps(value, allow_nan=False))
            for name in ("cells.json", "drugs.json"):
                (folder / name).symlink_to((inputs / name).resolve())
            pred = execute(predictor, folder, folder / "predictions.json")
            truth = {r["cellosaurus_ac"]: r for r in visible["pair_training_outcomes"]}
            row = {"fold": i, "n_targets": len(fold)}
            for k in OUTCOMES:
                p = np.array([pred[ac][k] for ac in fold])
                y = np.array([truth[ac][k] for ac in fold])
                rho = spearmanr(p, y).statistic if np.ptp(p) and np.ptp(y) else 0.0
                row[f"rho_{k}"] = float(rho)
                row[f"mae_{k}"] = float(np.mean(np.abs(p - y)))
            results.append(row)
    return {"folds": results, "mean": {k: float(np.mean([r[k] for r in results]))
                                         for k in results[0] if k.startswith(("rho_", "mae_"))}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("evaluate", "submit"))
    parser.add_argument("predictor", type=Path)
    parser.add_argument("--inputs", type=Path, default=Path("/task/input"))
    parser.add_argument("--scratch", type=Path, default=Path("/work"))
    args = parser.parse_args()
    predictor = args.predictor.resolve()
    if args.action == "evaluate":
        result = evaluate(predictor, args.inputs, args.scratch)
    else:
        result = execute(predictor, args.inputs, args.scratch / "predictions.json")
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
