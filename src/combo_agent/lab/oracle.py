"""The oracle: a simulated lab over the frozen NCI-ALMANAC pool (target_design.md §5).

Every selector (random, BO, the agent) chooses experiments, and only the oracle can say what they
measured. It holds the hidden outcomes from `labels.parquet` and reveals one row per experiment
run, charging the budget for each.

Rules (design §5):
* `run(batch)` refuses, as a whole, a batch that is empty or larger than `batch_size`, repeats a
  triplet inside the batch, re-runs one already revealed, names one not in the pool, names a
  held-out line, or would exceed the budget. A refused batch changes nothing.
* Drug order does not matter: (B, A, line) is the same experiment as (A, B, line).
* With `max_lines_per_pair` set (the campaign's game rule; team decision 2026-11-30), `run` also
  refuses a batch that would take a drug pair past that many revealed lines, seed set included, and
  the candidates leave out pairs already at the limit. `None` means no limit. The runner applies
  `CAMPAIGN_MAX_LINES_PER_PAIR` (5) to every campaign it runs by default.
* The seed set (design §5.2) is revealed at construction, free of budget, as round 0. The same seed
  gives every selector the same seed set.
* Every reveal is appended to an optional JSONL log: round, selector, triplets, values.

What a reveal contains: y_syn (mean Bliss), y_inh (mean CSS), their replicate SDs (NaN with one
replicate) and n_reps. `n_reps` is held back from the candidate table: experiments NCI measured twice
are not a random sample (their mean synergy is far higher), so showing it before a run would leak. No hit flags: the hit thresholds are public (`thresholds`), so a selector can
derive them, and evaluation code reads the labels itself.

Label access: this module and the build/evaluation code on the allowlist in
`tests/test_label_access.py` are the only readers of `labels.parquet`.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd

from combo_agent.data import paths

KEY = ["drug_a", "drug_b", "cellosaurus_ac"]
DEFAULT_BUDGET = 320  # design §11: 20 rounds x 16
DEFAULT_BATCH_SIZE = 16
#: The game rule every campaign plays by (team decision 2026-11-30): at most 5 cell lines tested per
#: drug pair, seed set included, for every strategy. The runner applies it; the oracle enforces it.
#: Without it, a score that caps credit per pair rewards simply not sweeping one pair across many lines.
CAMPAIGN_MAX_LINES_PER_PAIR = 5
#: Pool columns that carry outcome information. The oracle keeps them private and returns them only
#: in a reveal (`Result.n_reps`); `candidate_frame()` never shows them.
REVEAL_ONLY = ("n_reps",)
#: The only columns a candidate row may carry: the triplet keys, the split and cell-line metadata.
CANDIDATE_COLUMNS = (*KEY, "split", "lineage", "depmap_id", "depmap_is_proxy", "family_id", "study_id")
LABELS_FILE = "labels.parquet"
SEED_SETS_FILE = "m2/seed_sets.json"


class Triplet(NamedTuple):
    """One experiment: a drug pair in one cell line. Drugs are ChEMBL IDs, the line a Cellosaurus
    accession. Canonical order is drug_a < drug_b."""

    drug_a: str
    drug_b: str
    cellosaurus_ac: str

    def canonical(self) -> Triplet:
        a, b = sorted((self.drug_a, self.drug_b))
        return Triplet(a, b, self.cellosaurus_ac)


@dataclass(frozen=True)
class Result:
    """One revealed experiment."""

    triplet: Triplet
    y_syn: float
    y_inh: float
    y_syn_sd: float
    y_inh_sd: float
    n_reps: int
    round: int

    def to_dict(self) -> dict:
        d = asdict(self)
        d["triplet"] = list(self.triplet)
        return {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in d.items()}


def is_hit_value(value: float, threshold: float) -> bool:
    """The one hit rule: a measured value at or above the public threshold (`>=`; known issue H7).
    NaN is never a hit."""
    return bool(value >= threshold)


class OracleError(ValueError):
    """A request the oracle refuses. The message says why; nothing was revealed or charged."""


def _as_triplet(x: Triplet | Sequence[str]) -> Triplet:
    if isinstance(x, Triplet):
        return x.canonical()
    if len(x) != 3:
        raise OracleError(f"a triplet is (drug_a, drug_b, cellosaurus_ac), got {x!r}")
    return Triplet(*map(str, x)).canonical()


class Oracle:
    """The simulated lab. See the module docstring for the rules."""

    def __init__(
        self,
        pool: pd.DataFrame,
        budget: int = DEFAULT_BUDGET,
        batch_size: int = DEFAULT_BATCH_SIZE,
        seed: int | None = 0,
        seed_sets: dict[str, list[Sequence[str]]] | None = None,
        labels_path: Path | str | None = None,
        thresholds: dict[str, float] | None = None,
        log_path: Path | str | None = None,
        selector: str = "unknown",
        max_lines_per_pair: int | None = None,
    ) -> None:
        if budget < 0 or batch_size < 1:
            raise ValueError("budget must be >= 0 and batch_size >= 1")
        if max_lines_per_pair is not None and int(max_lines_per_pair) < 1:
            raise ValueError("max_lines_per_pair must be >= 1 (or None for no limit)")
        self.max_lines_per_pair = None if max_lines_per_pair is None else int(max_lines_per_pair)
        missing = {*KEY, "split"} - set(pool.columns)
        if missing:
            raise ValueError(f"pool is missing columns {sorted(missing)}")
        self.budget, self.batch_size, self.seed, self.selector = int(budget), int(batch_size), seed, selector
        self.thresholds = dict(thresholds or {})
        pool = pool.reset_index(drop=True)
        # `n_reps` predicts the outcome (NCI re-tested promising experiments), so it is part of what a
        # reveal returns, never of the public candidate table (known issue A1, design §5).
        self.__n_reps = (pool["n_reps"].to_numpy(dtype=int) if "n_reps" in pool
                         else np.ones(len(pool), dtype=int))
        self._pool = pool.drop(columns=[c for c in REVEAL_ONLY if c in pool])
        keys = self._pool[KEY].astype(str)
        if not (keys["drug_a"] < keys["drug_b"]).all():
            raise ValueError("pool keys must be canonical (drug_a < drug_b)")
        self._row: dict[Triplet, int] = {Triplet(*t): i for i, t in enumerate(keys.itertuples(index=False, name=None))}
        if len(self._row) != len(self._pool):
            raise ValueError("pool has duplicate triplets")
        self._selectable = (self._pool["split"] == "selectable").to_numpy()
        self._revealed = np.zeros(len(self._pool), dtype=bool)
        # drug pair of every row, and how many of each pair's lines are revealed (the per-pair rule)
        pair_idx = pd.MultiIndex.from_frame(keys[["drug_a", "drug_b"]])
        self._pair_code, pair_uniques = pd.factorize(pair_idx)
        self._pair_of: dict[tuple[str, str], int] = {tuple(p): i for i, p in enumerate(pair_uniques)}
        self._pair_n = np.zeros(len(pair_uniques), dtype=int)
        self.__load_labels(Path(labels_path) if labels_path else paths.processed_dir() / LABELS_FILE)
        self._history: list[Result] = []
        self._spent = 0
        self._round = 0
        self._log = Path(log_path) if log_path else None

        if seed is not None:
            if seed_sets is None or str(seed) not in seed_sets:
                raise ValueError(f"no seed set for seed {seed!r}; build them with "
                                 "`python -m combo_agent.lab.splits` or pass seed=None")
            seeds = [_as_triplet(t) for t in seed_sets[str(seed)]]
            self._check(seeds, size_limit=None, check_budget=False)
            self._reveal(seeds, charge=False)

    # -- labels (private) ---------------------------------------------------------------------------

    def __load_labels(self, path: Path) -> None:
        cols = [*KEY, "y_syn", "y_inh", "bliss_sd", "css_sd"]
        labels = pd.read_parquet(path, columns=cols)
        if len(labels) != len(self._pool) or not labels[KEY].astype(str).equals(self._pool[KEY].astype(str)):
            labels = self._pool[KEY].merge(labels, on=KEY, how="left", validate="1:1")
            if labels["y_syn"].isna().any():
                raise ValueError("labels do not cover every pool triplet")
        self.__y = {c: labels[c].to_numpy(dtype=float) for c in ("y_syn", "y_inh", "bliss_sd", "css_sd")}

    # -- public API ---------------------------------------------------------------------------------

    @classmethod
    def from_cache(cls, root: Path | str | None = None, **kwargs) -> Oracle:
        """Build from the frozen tables in `data_cache/processed/` (pool, labels, splits, seed sets)."""
        root = Path(root) if root else paths.processed_dir()
        pool = pd.read_parquet(root / "pool.parquet")
        splits = json.loads((root / "splits.json").read_text())
        seed_path = root / SEED_SETS_FILE
        if "seed_sets" not in kwargs and seed_path.exists():
            kwargs["seed_sets"] = json.loads(seed_path.read_text())["seed_sets"]
        kwargs.setdefault("thresholds", splits.get("thresholds"))
        return cls(pool, labels_path=root / LABELS_FILE, **kwargs)

    def _open(self) -> np.ndarray:
        """Rows that can still be run: selectable, untested and (under the per-pair rule) on a pair
        below its limit."""
        ok = self._selectable & ~self._revealed
        if self.max_lines_per_pair is not None:
            ok &= self._pair_n[self._pair_code] < self.max_lines_per_pair
        return ok

    def lines_left(self, drug_a: str, drug_b: str) -> int | None:
        """How many more lines of this pair may be run under the per-pair rule (None: no rule)."""
        if self.max_lines_per_pair is None:
            return None
        a, b = sorted((str(drug_a), str(drug_b)))
        i = self._pair_of.get((a, b))
        return 0 if i is None else max(self.max_lines_per_pair - int(self._pair_n[i]), 0)

    def candidates(self) -> list[Triplet]:
        """Untested, selectable triplets (on pairs below the per-pair limit, if one is set)."""
        idx = np.flatnonzero(self._open())
        keys = self._pool[KEY].to_numpy()[idx]
        return [Triplet(*map(str, k)) for k in keys]

    def candidate_frame(self) -> pd.DataFrame:
        """The same candidates as pool rows: keys, split and line metadata only (`CANDIDATE_COLUMNS`),
        no outcomes and nothing that predicts them (no `n_reps`). Faster than `candidates()`."""
        cols = [c for c in self._pool.columns if c in CANDIDATE_COLUMNS]
        return self._pool.loc[self._open(), cols].copy()

    def run(self, batch: Iterable[Triplet | Sequence[str]]) -> list[Result]:
        """Run a batch and reveal its outcomes, or raise OracleError and change nothing."""
        triplets = [_as_triplet(t) for t in batch]
        self._check(triplets, size_limit=self.batch_size, check_budget=True)
        self._round += 1
        return self._reveal(triplets, charge=True)

    def history(self) -> list[Result]:
        """Everything revealed so far, seed set first, in order."""
        return list(self._history)

    def budget_left(self) -> int:
        return self.budget - self._spent

    @property
    def round(self) -> int:
        """Rounds run so far (the seed set is round 0)."""
        return self._round

    def is_hit(self, result: Result, target: str) -> bool:
        """Whether a revealed result clears the public hit threshold for `syn` or `inh`."""
        value = result.y_syn if target == "syn" else result.y_inh
        return is_hit_value(value, self.thresholds[f"y_{target}"])

    def __repr__(self) -> str:
        return (f"Oracle(pool={len(self._pool)}, selectable={int(self._selectable.sum())}, "
                f"revealed={int(self._revealed.sum())}, budget_left={self.budget_left()}, round={self._round})")

    # -- internals ----------------------------------------------------------------------------------

    def _check(self, triplets: list[Triplet], size_limit: int | None, check_budget: bool) -> None:
        if not triplets:
            raise OracleError("empty batch")
        if size_limit is not None and len(triplets) > size_limit:
            raise OracleError(f"batch of {len(triplets)} exceeds batch_size {size_limit}")
        if len(set(triplets)) != len(triplets):
            dupes = sorted({t for t in triplets if triplets.count(t) > 1})
            raise OracleError(f"batch repeats triplets: {dupes}")
        for t in triplets:
            i = self._row.get(t)
            if i is None:
                raise OracleError(f"{t} is not in the pool")
            if not self._selectable[i]:
                raise OracleError(f"{t} is on a held-out cell line and can never be run")
            if self._revealed[i]:
                raise OracleError(f"{t} was already revealed; re-runs are not allowed")
        if check_budget and len(triplets) > self.budget_left():
            raise OracleError(f"batch of {len(triplets)} exceeds the remaining budget {self.budget_left()}")
        if check_budget and self.max_lines_per_pair is not None:
            batch_n: dict[int, int] = {}
            for t in triplets:
                c = int(self._pair_code[self._row[t]])
                batch_n[c] = batch_n.get(c, 0) + 1
            over = sorted(c for c, n in batch_n.items() if self._pair_n[c] + n > self.max_lines_per_pair)
            if over:
                t = next(t for t in triplets if int(self._pair_code[self._row[t]]) == over[0])
                raise OracleError(f"batch takes the pair {t.drug_a} + {t.drug_b} past the limit of "
                                  f"{self.max_lines_per_pair} tested lines per drug pair "
                                  f"({int(self._pair_n[over[0]])} already, {batch_n[over[0]]} in this batch)")

    def _reveal(self, triplets: list[Triplet], charge: bool) -> list[Result]:
        y = self.__y
        out = []
        for t in triplets:
            i = self._row[t]
            self._revealed[i] = True
            self._pair_n[self._pair_code[i]] += 1
            out.append(Result(t, float(y["y_syn"][i]), float(y["y_inh"][i]), float(y["bliss_sd"][i]),
                              float(y["css_sd"][i]), int(self.__n_reps[i]), self._round))
        if charge:
            self._spent += len(triplets)
        self._history.extend(out)
        if self._log is not None:
            self._log.parent.mkdir(parents=True, exist_ok=True)
            with self._log.open("a") as f:
                f.write(json.dumps({"round": self._round, "selector": self.selector, "seed": self.seed,
                                    "charged": charge, "budget_left": self.budget_left(),
                                    "results": [r.to_dict() for r in out]}, sort_keys=True) + "\n")
        return out
