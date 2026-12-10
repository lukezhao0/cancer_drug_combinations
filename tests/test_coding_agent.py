"""Checks for scientific input boundaries, executable validation, and generic-loop submission."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from combo_agent.coding_agent import runner
from combo_agent.coding_agent.runtime import taskkit
from combo_agent.coding_agent.workspace import prepare
from combo_agent.data import paths
from combo_agent.heldout import TASKS_FILE


def test_validation_removes_outcomes_from_all_sources():
    rows = [{"cellosaurus_ac": f"line{i}", "name": str(i), "lineage": "test", "synergy": i, "killing": i}
            for i in range(4)]
    visible = {"pair_training_outcomes": rows, "drug_a_other_pairs_by_line": rows,
               "drug_b_other_pairs_by_line": rows, "pair": {"drug_a": "a", "drug_b": "b"}}
    spec, fold = taskkit.fold_data({"id": "x", "targets": []}, visible, {"line1", "line3"})
    assert {t["cellosaurus_ac"] for t in spec["targets"]} == {"line1", "line3"}
    assert all(set(t) == {"cellosaurus_ac", "name", "lineage"} for t in spec["targets"])
    for key in ("pair_training_outcomes", "drug_a_other_pairs_by_line", "drug_b_other_pairs_by_line"):
        assert {r["cellosaurus_ac"] for r in fold[key]} == {"line0", "line2"}
    assert len(visible["pair_training_outcomes"]) == 4


@pytest.mark.parametrize("value", [float("nan"), float("inf"), True, "3"])
def test_submission_rejects_non_numeric_or_nonfinite_values(value):
    with pytest.raises(ValueError):
        taskkit.check({"x": {"synergy": value, "killing": 1}}, ["x"])


def test_submission_requires_exact_coverage():
    with pytest.raises(ValueError):
        taskkit.check({"x": {"synergy": 0, "killing": 1}}, ["x", "y"])


def test_unverified_prices_cannot_start_paid_run():
    config = {"model": "test", "image": "test", "max_calls": 3, "max_output_tokens": 20,
              "max_seconds": 20, "command_seconds": 10, "max_usd": 1,
              "input_usd_per_million": None, "output_usd_per_million": None}
    with pytest.raises(ValueError, match="prices must be verified"):
        runner.validate_config(config)


def test_generic_loop_repairs_submission_and_preserves_measured_output(tmp_path):
    folder = tmp_path
    (folder / "task/input").mkdir(parents=True)
    (folder / "task/input/task.json").write_text(json.dumps({"id": "test", "targets": [{"cellosaurus_ac": "x"}]}))
    (folder / "task/TASK.md").write_text("Predict the target.")
    calls = [
        ("submit", {"predictor": "/work/broken.py"}),
        ("run_command", {"command": "repair predictor"}),
        ("submit", {"predictor": "/work/predictor.py"}),
        None,
    ]
    predictions = {"x": {"synergy": 1.5, "killing": 2.5}}

    class Message:
        def __init__(self, action):
            self.content = json.dumps({"action": action[0] if action else "finish", "message": "",
                "argument": next(iter(action[1].values())) if action else ""})

    class Response:
        def __init__(self, action):
            self.usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5, prompt_tokens_details=None)
            self.choices = [SimpleNamespace(message=Message(action))]

        def model_dump(self, **_):
            return {"test_response": True}

    class FakeContainer:
        def __init__(self, *_):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def exec(self, command, seconds):
            if "broken.py" in " ".join(command):
                return 1, "predictor failed"
            return 0, json.dumps(predictions) if command[0] == "cat" else "ok"

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **_: Response(calls.pop(0)))))
    config = dict(model="test", image="test", max_calls=8, max_output_tokens=20,
                  max_seconds=30, command_seconds=10, max_usd=1,
                  input_usd_per_million=1, output_usd_per_million=1)
    record = runner.run_task(folder, config, client, FakeContainer)
    assert json.loads(record["answer"]) == predictions
    assert record["extra"]["stop"] == "submitted"
    assert record["usage"]["calls"] == 4


@pytest.mark.skipif(not (paths.data_cache() / "heldout_eval/visible").exists(), reason="frozen data unavailable")
def test_export_all_frozen_tasks_preserves_baseline_and_hides_targets(tmp_path):
    import pandas as pd

    original = TASKS_FILE.read_bytes()
    folders = prepare(tmp_path / "export")
    assert len(folders) == 30
    assert TASKS_FILE.read_bytes() == original
    module_spec = importlib.util.spec_from_file_location("scorer", Path(__file__).parents[1] / "scripts/score_heldout.py")
    scorer = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(scorer)
    expected = scorer.baseline_predictions()["knn_expr"]
    for folder in folders:
        inputs = folder / "task/input"
        spec = json.loads((inputs / "task.json").read_text())
        visible = json.loads((inputs / "training.json").read_text())
        targets = {r["cellosaurus_ac"] for r in spec["targets"]}
        for value in visible.values():
            if isinstance(value, list):
                assert not targets & {r["cellosaurus_ac"] for r in value}
        assert {p.name for p in inputs.iterdir()} == {"cells.json", "drugs.json", "training.json", "task.json"}
        cells = pd.DataFrame(json.loads((inputs / "cells.json").read_text())).set_index("cellosaurus_ac")
        assert not {"y_syn", "y_inh", "synergy", "killing"} & set(cells)
        expression = cells[[c for c in cells if c.startswith("expr_")]].astype(float)
        corr = expression.T.corr()
        train = pd.DataFrame(visible["pair_training_outcomes"]).set_index("cellosaurus_ac")
        for ac in targets:
            nn = corr.loc[ac, train.index].nlargest(5).index
            for outcome in taskkit.OUTCOMES:
                assert train.loc[nn, outcome].mean() == pytest.approx(expected[spec["id"]][ac][outcome], abs=1e-12)


def test_validation_executes_predictor_on_fold_specific_inputs(tmp_path):
    inputs = tmp_path / "input"
    inputs.mkdir()
    rows = [{"cellosaurus_ac": f"line{i}", "name": str(i), "lineage": "test", "synergy": i, "killing": i * 2}
            for i in range(20)]
    (inputs / "task.json").write_text(json.dumps({"id": "test", "targets": []}))
    (inputs / "training.json").write_text(json.dumps({"pair_training_outcomes": rows,
        "drug_a_other_pairs_by_line": rows, "drug_b_other_pairs_by_line": rows}))
    for name in ("cells.json", "drugs.json"):
        (inputs / name).write_text("[]")
    predictor = tmp_path / "predict.py"
    predictor.write_text('''import sys,json
from pathlib import Path
p=Path(sys.argv[1]); spec=json.loads((p/'task.json').read_text()); data=json.loads((p/'training.json').read_text())
targets={r['cellosaurus_ac'] for r in spec['targets']}
for rows in data.values():
 assert not targets & {r['cellosaurus_ac'] for r in rows}
values={k:sum(r[k] for r in data['pair_training_outcomes'])/len(data['pair_training_outcomes']) for k in ('synergy','killing')}
Path(sys.argv[2]).write_text(json.dumps({ac:values for ac in targets}))
''')
    result = taskkit.evaluate(predictor, inputs, tmp_path)
    assert len(result["folds"]) == 5
    assert all(r["n_targets"] == 4 for r in result["folds"])
    assert np.isfinite(list(result["mean"].values())).all()


@pytest.mark.skipif(os.environ.get("COMBO_CODING_DOCKER") != "1", reason="opt-in Docker integration")
def test_real_container_isolation_persistence_validation_and_submission(tmp_path, monkeypatch):
    # This predictor is a transport fixture, not a model-generated result or an agent hint.
    spec = json.loads(TASKS_FILE.read_text())["tasks"][0]
    folder = prepare(tmp_path / "export", [spec["id"]])[0]
    marker = tmp_path / "host-only-secret"
    marker.write_text("must not be visible")
    monkeypatch.setenv("CODING_AGENT_TEST_SECRET", "must-not-inherit")
    program = '''import sys,json
from pathlib import Path
p=Path(sys.argv[1]); d=json.loads((p/'training.json').read_text()); task=json.loads((p/'task.json').read_text())
values={k:sum(r[k] for r in d['pair_training_outcomes'])/len(d['pair_training_outcomes']) for k in ('synergy','killing')}
Path(sys.argv[2]).write_text(json.dumps({r['cellosaurus_ac']:values for r in task['targets']}))
'''
    # Install only this test fixture into a disposable workspace, never a reported task workspace.
    (folder / "work/predictor.py").write_text(program)
    with runner.Container(folder, "combo-coding-agent:v1") as sandbox:
        code, text = sandbox.exec(["python", "-c", "import os,pathlib,socket; "
            f"assert not pathlib.Path({str(marker)!r}).exists(); "
            "assert 'CODING_AGENT_TEST_SECRET' not in os.environ; "
            "assert not pathlib.Path('/var/run/docker.sock').exists(); "
            "assert not pathlib.Path('/task/input/heldout_answers.parquet').exists(); "
            "s=socket.socket();s.settimeout(1);assert s.connect_ex(('1.1.1.1',443)) != 0; "
            "pathlib.Path('/work/persistent').write_text('yes'); print('isolated')"], 20)
        assert code == 0, text
        code, text = sandbox.exec(["cat", "/work/persistent"], 10)
        assert (code, text) == (0, "yes")
        code, _ = sandbox.exec(["touch", "/task/should-not-write"], 10)
        assert code != 0
        code, text = sandbox.exec(["python", "/task/taskkit.py", "evaluate", "/work/predictor.py"], 60)
        assert code == 0, text
        assert len(json.loads(text)["folds"]) == 5
        code, text = sandbox.exec(["python", "/task/taskkit.py", "submit", "/work/predictor.py"], 30)
        assert code == 0, text
        taskkit.check(json.loads(text), [t["cellosaurus_ac"] for t in spec["targets"]])
