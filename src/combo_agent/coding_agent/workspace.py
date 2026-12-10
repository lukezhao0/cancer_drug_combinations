"""Export only permitted inputs. This module never opens hidden outcomes."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from combo_agent.heldout import ComboHeldout, TASKS_FILE

RUNTIME = Path(__file__).parent / "runtime"

TASK_TEXT = """Predict the response to {name_a} + {name_b} in the target cancer cell lines.

Predict two numbers for every target accession:
- synergy: mean Bliss excess (0 = independent action, positive = synergy).
- killing: mean combination sensitivity score, CSS (higher = more killing).

Evaluation measures how your predictions rank the target lines (Spearman correlation)
and their mean absolute error, separately for each outcome. Target outcomes are unavailable.
For scale, the original task gives panel training-data summaries: synergy median 0.0,
middle 50% -2.9 to 3.0, 5th-95th percentiles -8.9 to 9.3; killing median 19,
middle 50% 4.9 to 37.9, 5th-95th percentiles -3.8 to 63.

You have measured outcomes for this pair in other cell lines, drug-specific response
summaries on training lines, and molecular features of training and target lines.
Use Python to inspect these data, develop predictors, and evaluate approaches using
training-only validation. You choose the methods and experiments.

Files and code persist in /work. /task is read-only. There is no network access.
Read /task/DATA_DICTIONARY.md and /task/taskkit.py for the input and program interface.
The installed environment includes numpy, pandas, scipy, and scikit-learn.

Deliver an executable /work/predictor.py and /work/explanation.md describing your
approach, validation results, and limitations. Call submit with the predictor path;
it will run your program to produce /work/predictions.json and check its format.
You may repair and resubmit within your resource limits. No final-test accuracy
feedback is supplied. A submission is final when you end the conversation.
"""

DICTIONARY = """# Input contract

Run your program as: python predictor.py INPUT_DIRECTORY OUTPUT_JSON
Use the supplied input directory, including during validation; do not hardcode /task/input.
The output maps each target accession to {"synergy": number, "killing": number}.
Every requested target must appear exactly once; values must be finite.

INPUT_DIRECTORY contains:
- task.json: drug-pair identity and target accessions, names, and lineages.
- training.json: pair_training_outcomes, drug_a_other_pairs_by_line, and
  drug_b_other_pairs_by_line, copied from the existing permitted inputs. Pair
  outcomes are measured synergy and killing. Other-pair summaries are per-line
  means for other pairs containing the named drug; n_pairs is their count.
- cells.json: outcome-free processed cell features. expr_* are log2(FPKM+1)
  expression; mut_* are mutation indicators; cn_* are copy-number features.
  Metadata includes lineage, source, missingness, and proxy/imputation flags.
  Missing values are null, not evidence of absence. Preserve provenance caveats.
- drugs.json: drug identities, targets, and mechanisms.

Expression features use the same processed columns and precision as the numerical
baseline. Feature availability does not imply a causal relationship with response.

Validation: python /task/taskkit.py evaluate /work/predictor.py
This executes your program on five fixed folds over visible training lines and
reports mean per-fold Spearman and MAE for each outcome. Validation-line outcomes
are removed from the pair table AND both drug-specific response summaries.
Target-line outcomes are never present. This is a development utility, not a
hidden validation service: original training data remain visible in the workspace.
Preprocessing and model fitting should use each fold's training data. The choice
of modeling approach is yours. You can also perform your own training-only analyses.

Submission: use the submit tool; no final-test outcomes or scores are returned.
"""


def write_json(path: Path, obj: object) -> None:
    path.write_text(json.dumps(obj, allow_nan=False, indent=1) + "\n")


def prepare(root: Path, task_ids: list[str] | None = None) -> list[Path]:
    """Create fresh per-task input bundles without changing the frozen task list."""
    benchmark = ComboHeldout(literature=False)
    specs = benchmark.spec
    ids = task_ids if task_ids is not None else list(specs)
    if set(ids) - specs.keys():
        raise ValueError("unknown task IDs")
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate task IDs")
    # DataFrame JSON handles NaN as null while retaining baseline feature precision.
    cells = json.loads(benchmark.store.cells.to_json(orient="records", double_precision=15))
    drugs = benchmark.features_context["drugs"]
    root.mkdir(parents=True, exist_ok=True)
    manifest = {"tasks_sha256": hashlib.sha256(TASKS_FILE.read_bytes()).hexdigest(), "tasks": []}
    folders = []
    for tid in ids:
        folder = root / hashlib.sha256(tid.encode()).hexdigest()[:16]
        folder.mkdir()  # fail on existing workspace; never overwrite a previous run
        task_dir = folder / "task"
        input_dir = task_dir / "input"
        input_dir.mkdir(parents=True)
        (folder / "work").mkdir()
        spec = specs[tid]
        write_json(input_dir / "task.json", spec)
        write_json(input_dir / "training.json", benchmark.visible(tid))
        write_json(input_dir / "cells.json", cells)
        write_json(input_dir / "drugs.json", drugs)
        (task_dir / "TASK.md").write_text(TASK_TEXT.format(**spec))
        (task_dir / "DATA_DICTIONARY.md").write_text(DICTIONARY)
        shutil.copy(RUNTIME / "taskkit.py", task_dir / "taskkit.py")
        hashes = {str(p.relative_to(task_dir)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in sorted(task_dir.rglob("*")) if p.is_file()}
        manifest["tasks"].append({"id": tid, "folder": folder.name, "input_sha256": hashes})
        folders.append(folder)
    write_json(root / "manifest.json", manifest)
    return folders
