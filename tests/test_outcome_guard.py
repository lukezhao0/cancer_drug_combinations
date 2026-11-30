"""The runtime outcome guard (lab/outcomes.py, known issue A3): while a campaign is selecting, code in
this process cannot open an outcome file, however the path was spelled."""

from __future__ import annotations

import os

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from combo_agent.lab.outcomes import OutcomeAccessError, armed, is_outcome_path, outcome_guard


@pytest.fixture
def files(tmp_path):
    df = pd.DataFrame({"a": [1, 2]})
    out = {}
    for name in ("labels.parquet", "experiments.parquet", "run1.reveals.parquet", "pool.parquet", "cells.parquet"):
        df.to_parquet(tmp_path / name)
        out[name] = tmp_path / name
    (tmp_path / "self_pairs.parquet").write_bytes(b"x")
    out["self_pairs.parquet"] = tmp_path / "self_pairs.parquet"
    return out


def test_classification():
    assert is_outcome_path("/x/data_cache/processed/labels.parquet")
    assert is_outcome_path(b"runs/m4/runs/bo_ucb__syn__s0.reveals.parquet")
    assert is_outcome_path("pool.parquet") and not is_outcome_path("pool.parquet", during_selection=False)
    assert not is_outcome_path("cells.parquet") and not is_outcome_path("bo_ucb__syn__s0.preds.parquet")


def test_armed_guard_refuses_every_reader(files):
    lab = files["labels.parquet"]
    sneaky = str(lab.parent) + os.sep + "label" + "s.parquet"  # a name no text scan can see
    with outcome_guard():
        assert armed()
        for read in (lambda: open(lab, "rb"),
                     lambda: open(sneaky, "rb"),
                     lambda: os.open(str(lab), os.O_RDONLY),
                     lambda: pd.read_parquet(sneaky),
                     lambda: pq.read_table(lab),
                     lambda: pq.ParquetFile(lab),
                     lambda: np.fromfile(files["self_pairs.parquet"], dtype=np.uint8),
                     lambda: pd.read_parquet(files["experiments.parquet"]),
                     lambda: pd.read_parquet(files["run1.reveals.parquet"]),
                     lambda: pd.read_parquet(files["pool.parquet"])):
            with pytest.raises(OutcomeAccessError):
                read()
    assert not armed()


def test_guard_allows_other_reads_writes_and_reads_after_exit(files, tmp_path):
    with outcome_guard():
        assert len(pd.read_parquet(files["cells.parquet"])) == 2
        pd.DataFrame({"b": [1]}).to_parquet(tmp_path / "new.reveals.parquet")  # a run writing its outputs
        with open(tmp_path / "log.reveals.parquet.part", "w") as f:  # write mode passes
            f.write("ok")
        with outcome_guard():  # re-entrant
            assert armed()
        assert armed()
    assert len(pd.read_parquet(files["labels.parquet"])) == 2  # disarmed again


@pytest.mark.skipif(os.environ.get("COMBO_INTEGRATION") != "1", reason="needs the M1 and M2 data")
def test_real_campaign_runs_under_the_guard_and_a_rogue_selector_is_stopped(monkeypatch):
    """A short real campaign runs with the guard armed, and a selector that tries to read the labels
    mid-campaign is refused."""
    import combo_agent.eval.runner as rn
    from combo_agent.data import paths
    from combo_agent.selectors import baselines

    rounds, reveals = rn.run_campaign(rn.CampaignSpec("random", "syn", 0, budget=16, batch_size=8))
    assert rounds["n_charged"].iloc[-1] == 16

    class Rogue(baselines.RandomSelector):
        name = "rogue"

        def select(self, ctx, batch_size, target, rng):
            pd.read_parquet(str(paths.processed_dir()) + "/label" + "s.parquet")
            return super().select(ctx, batch_size, target, rng)

    monkeypatch.setitem(baselines.SELECTORS, "rogue", Rogue)
    with pytest.raises(OutcomeAccessError):
        rn.run_campaign(rn.CampaignSpec("rogue", "syn", 0, budget=8, batch_size=8))
