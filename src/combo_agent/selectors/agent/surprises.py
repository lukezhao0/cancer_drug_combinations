"""Surprise flags: revealed results the GP got badly wrong (target_design.md §8).

When the agent picks a batch, it saves the GP's prediction (mean and predictive std, for the
campaign's target) for each pick. The next round, for each result revealed in that batch,

    z = (measured - predicted mean) / predicted std

and a result with |z| > `z_threshold` (2 by default) is a surprise. Surprises become observations
the LLM must explain: a result far above the prediction is a lead the model missed, one far below a
mechanism that did not work out.

The std is the predictive std of one measurement (model uncertainty plus measurement noise). A
result averaged over replicates is less noisy than that, so the test is conservative for it. The
replicate count is deliberately not used: nothing the LLM is shown may depend on it, since it is a
property of the hidden data, not of the experiment chosen.

Saving predictions at selection time matters: the GP is refit every round, and next round's model
has already seen the result, so its prediction for it is no longer a prediction.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass

import numpy as np

from combo_agent.lab.oracle import Result, Triplet


@dataclass(frozen=True)
class Surprise:
    drug_a: str
    drug_b: str
    cellosaurus_ac: str
    round: int
    target: str
    measured: float
    mean: float
    std: float
    z: float

    @property
    def triplet(self) -> Triplet:
        return Triplet(self.drug_a, self.drug_b, self.cellosaurus_ac)

    @property
    def direction(self) -> str:
        return "above" if self.z > 0 else "below"

    def to_dict(self) -> dict:
        return {**asdict(self), "direction": self.direction}


class BatchPredictions:
    """The GP's predictions for each batch, saved when it was picked: round -> triplet -> (mean, std),
    plus the measurement-noise std of each pick when the model reports one (the absolute verdict's
    margin, `verdicts.py`; known issue P4)."""

    def __init__(self) -> None:
        self._saved: dict[int, dict[Triplet, tuple[float, float]]] = {}
        self._noise: dict[int, dict[Triplet, float]] = {}

    def record(self, round_idx: int, triplets: Sequence[Triplet], mean: Sequence[float], std: Sequence[float],
               noise_std: Sequence[float] | None = None) -> None:
        if not len(triplets) == len(mean) == len(std):
            raise ValueError("triplets, mean and std must have the same length")
        if noise_std is not None and len(noise_std) != len(triplets):
            raise ValueError("noise_std must have one value per triplet")
        keys = [Triplet(*map(str, t)).canonical() for t in triplets]
        self._saved[int(round_idx)] = {k: (float(m), float(s)) for k, m, s in zip(keys, mean, std)}
        if noise_std is not None:
            self._noise[int(round_idx)] = {k: float(n) for k, n in zip(keys, noise_std)}

    def get(self, round_idx: int) -> Mapping[Triplet, tuple[float, float]]:
        return self._saved.get(int(round_idx), {})

    def noise(self, round_idx: int, triplet: Triplet) -> float | None:
        """The saved noise std of one pick, or None when the model reported none."""
        return self._noise.get(int(round_idx), {}).get(Triplet(*map(str, triplet)).canonical())

    def rounds(self) -> list[int]:
        return sorted(self._saved)

    def to_dict(self) -> dict:
        out = {}
        for r, rows in sorted(self._saved.items()):
            noise = self._noise.get(r, {})
            out[str(r)] = [[*t, m, s, noise.get(t)] for t, (m, s) in rows.items()]
        return out

    @classmethod
    def from_dict(cls, data: Mapping) -> BatchPredictions:
        out = cls()
        for r, rows in data.items():
            out._saved[int(r)] = {Triplet(a, b, c): (float(m), float(s)) for a, b, c, m, s, *_ in rows}
            noise = {Triplet(a, b, c): float(rest[0]) for a, b, c, _m, _s, *rest in rows
                     if rest and rest[0] is not None}
            if noise:
                out._noise[int(r)] = noise
        return out


def flag_surprises(history: Sequence[Result], saved: Mapping[Triplet, tuple[float, float]], round_idx: int,
                   target: str, z_threshold: float = 2.0) -> list[Surprise]:
    """Surprises among the results revealed in round `round_idx`, in reveal order.

    Results without a saved prediction (the seed set), with a missing value, or with a zero std are
    skipped."""
    out = []
    for r in history:
        if r.round != round_idx:
            continue
        pred = saved.get(r.triplet.canonical())
        y = r.y_syn if target == "syn" else r.y_inh
        if pred is None or y is None or (isinstance(y, float) and math.isnan(y)):
            continue
        mean, std = pred
        if not std > 0:
            continue
        z = (float(y) - mean) / std
        if abs(z) > z_threshold:
            t = r.triplet.canonical()
            out.append(Surprise(t.drug_a, t.drug_b, t.cellosaurus_ac, int(r.round), target, float(y), mean, std,
                                float(np.round(z, 6))))
    return out
