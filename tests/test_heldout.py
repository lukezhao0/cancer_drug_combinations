"""combo-heldout: the visible data holds no held-out line, the parser reads answers, ablation switches work."""

from __future__ import annotations

import json

import pytest

from combo_agent import heldout
from combo_agent.data import paths

VISIBLE = paths.data_cache() / "heldout_eval" / "visible"
needs_data = pytest.mark.skipif(not VISIBLE.exists(), reason="run scripts/build_heldout_task.py first")


@needs_data
def test_visible_data_has_no_target_line():
    for task in json.loads(heldout.TASKS_FILE.read_text())["tasks"]:
        targets = {t["cellosaurus_ac"] for t in task["targets"]}
        vis = json.loads((VISIBLE / f"{task['id']}.json").read_text())
        seen = {r["cellosaurus_ac"] for rows in vis.values() if isinstance(rows, list) for r in rows}
        assert not targets & seen, task["id"]


def test_parse_prediction_takes_last_valid_json():
    text = ('draft {"CVCL_1": {"synergy": 9, "killing": 9}}\nfinal:\n```json\n'
            '{"CVCL_1": {"synergy": 1.5, "killing": 20}, "CVCL_2": {"synergy": "-2", "killing": 3}}\n```')
    assert heldout.parse_prediction(text) == {"CVCL_1": {"synergy": 1.5, "killing": 20.0},
                                              "CVCL_2": {"synergy": -2.0, "killing": 3.0}}
    assert heldout.parse_prediction("no json here") is None


@needs_data
def test_ablation_switches_remove_tools():
    full = heldout.ComboHeldout(literature=False)
    task = full.load(limit=1)[0]
    names = {p.name for p in full.probes(task)}
    assert "run_python" in names and "get_drug" in names and "search_literature" not in names
    bare = heldout.ComboHeldout(python=False, lookups=False, literature=False)
    assert bare.probes(task) == []
    assert "No measured combination outcomes" in bare.load(limit=1)[0].question
