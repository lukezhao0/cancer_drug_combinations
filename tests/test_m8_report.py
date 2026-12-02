"""M8 report (decisions D-24, D-25) on a synthetic grid: agent operations, the confirmatory test's
direction and completeness rule, and the trace check (the M8 gate). No data bundle, no key."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from combo_agent.eval import m8_report as m8

PAIRS = [(f"D{i:02d}", f"D{j:02d}") for i in range(12) for j in range(i + 1, 12)]
LINES = [f"CVCL_{i:04d}" for i in range(20)]


def _campaign(runs: Path, sel: str, target: str, seed: int, hit_rate: float) -> None:
    rng = np.random.default_rng(hash((sel, target, seed)) % 2**32)
    run_id = f"{sel}__{target}__s{seed}"
    rows = []
    for rnd in range(21):
        for _ in range(32 if rnd == 0 else 16):
            a, b = PAIRS[rng.integers(len(PAIRS))]
            hit = rng.random() < hit_rate
            rows.append({"run_id": run_id, "round": rnd, "drug_a": a, "drug_b": b,
                         "cellosaurus_ac": LINES[rng.integers(len(LINES))], "y_syn": 0.0, "y_inh": 0.0, "n_reps": 1,
                         "hit_syn": hit if target == "syn" else rng.random() < 0.05,
                         "hit_syn_strict": hit if target == "syn" else False,
                         "hit_inh": hit if target == "inh" else rng.random() < 0.05})
    rv = pd.DataFrame(rows)
    rv.to_parquet(runs / f"{run_id}.reveals.parquet")
    cur = []
    for rnd in range(21):
        upto = rv[(rv["round"] <= rnd) & (rv["round"] > 0)]
        seed_set = rv[rv["round"] == 0]
        row = {"run_id": run_id, "selector": sel, "target": target, "seed": seed, "round": rnd,
               "n_charged": 16 * rnd, "n_revealed": 32 + 16 * rnd, "top_line_share": 0.1}
        for col, h in (("syn", "hit_syn"), ("syn_strict", "hit_syn_strict"), ("inh", "hit_inh")):
            hh = upto[upto[h]]
            row.update({f"hits_{col}": int(len(hh)), f"hit_pairs_{col}": hh.groupby(["drug_a", "drug_b"]).ngroups,
                        f"hit_lines_{col}": hh["cellosaurus_ac"].nunique(), f"seed_hits_{col}": int(seed_set[h].sum())})
        cur.append(row)
    pd.DataFrame(cur).to_parquet(runs / f"{run_id}.parquet")


def _agent_logs(runs: Path, run_id: str, n_llm: int, fallback_round: int | None = None, rate_limit: bool = False):
    d = runs / f"{run_id}.agent"
    d.mkdir()
    rounds = [{"round": r, "llm_slots": 8, "n_llm": n_llm, "llm_capacity": 8,
               "spend_campaign": {"usd": 0.05 * r}} for r in range(1, 21) if r != fallback_round]
    (d / "rounds.jsonl").write_text("\n".join(json.dumps(r) for r in rounds))
    if fallback_round:
        fb = {"round": fallback_round, "kind": "exception",
              "error": "RateLimitError: 429" if rate_limit else "bad", "spend_campaign": {"usd": 0.0}}
        (d / "fallbacks.jsonl").write_text(json.dumps(fb))
    calls = [{"round": r, "input_tokens": 1000, "output_tokens": 10, "cache_read_tokens": 0, "cached": False,
              "usd": 0.05} for r in range(1, 21)]
    (d / "llm_calls.jsonl").write_text("\n".join(json.dumps(c) for c in calls))


def _grid(tmp: Path, agent_rate: float, n_agent_seeds: int = 10) -> tuple[Path, Path]:
    grid, ref = tmp / "agent_grid", tmp / "baselines"
    for g in (grid, ref):
        (g / "runs").mkdir(parents=True)
        (g / "manifest.json").write_text(json.dumps({"grid": {"max_lines_per_pair": 5}}))
    for seed in range(10):
        for target in ("syn", "inh"):
            _campaign(ref / "runs", "bo_ucb", target, seed, 0.25)
    for seed in range(n_agent_seeds):
        for sel in m8.AGENT_ARMS:
            _campaign(grid / "runs", sel, "syn", seed, agent_rate)
            _agent_logs(grid / "runs", f"{sel}__syn__s{seed}", n_llm=8 if sel != "agent_masked" else 3)
    pd.DataFrame(columns=["drug_a", "drug_b", "fame"]).to_parquet(tmp / "fame.parquet")
    return grid, ref


def test_agent_ops_share_excludes_fallback_rounds_and_counts_rate_limits(tmp_path):
    _agent_logs(tmp_path, "agent__syn__s0", n_llm=7, fallback_round=5, rate_limit=True)
    o = m8.agent_ops(tmp_path / "agent__syn__s0.agent")
    assert o["llm_slots"] == 8 * 19 and o["llm_picks"] == 7 * 19
    assert o["llm_share"] == pytest.approx(7 / 8)
    assert o["h8_pass"] is True                     # 87.5% >= 83%, 1 fallback round
    assert o["fallback_rounds"] == 1 and o["provider_fallbacks"] == 1 and o["rate_limit_fallbacks"] == 1
    assert o["usd"] == pytest.approx(1.0) and o["input_tokens"] == 20_000


def _build(tmp, grid, ref):
    return m8.build(grid, [ref], fame_path=tmp / "fame.parquet", classes={})


def test_confirmatory_test_direction_and_trace_check(tmp_path):
    grid, ref = _grid(tmp_path, agent_rate=0.45)
    files = _build(tmp_path, grid, ref)
    text = files["report"].read_text()
    assert "`agent` beats `bo_ucb`" in text
    runs = pd.read_parquet(files["per_run"])
    masked = runs[runs.selector == "agent_masked"]
    assert np.allclose(masked["llm_share"], 3 / 8) and not masked["h8_pass"].any()
    # the gate: metrics' results.parquet first, then the check passes; any edit fails it
    from combo_agent.eval import metrics as mx
    rounds, _ = mx.load_with(grid, [ref])
    rounds.to_parquet(grid / "results.parquet", index=False)
    kw = {"fame_path": tmp_path / "fame.parquet", "classes": {}}
    assert m8.check(grid, [ref], **kw) == []
    files["report"].write_text(text.replace("Confirmatory", "Confirmatory!"))
    assert any("report_m8.md" in p for p in m8.check(grid, [ref], **kw))
    files["report"].write_text(text)
    runs.loc[0, "capped3_at_320"] += 1
    runs.to_parquet(files["per_run"], index=False)
    assert any("per_run_m8" in p for p in m8.check(grid, [ref], **kw))


def test_no_verdict_for_a_worse_or_incomplete_agent(tmp_path):
    grid, ref = _grid(tmp_path / "worse", agent_rate=0.05)
    assert "not shown" in _build(tmp_path / "worse", grid, ref)["report"].read_text()
    grid, ref = _grid(tmp_path / "short", agent_rate=0.45, n_agent_seeds=3)
    assert "INCOMPLETE (3 of 10" in _build(tmp_path / "short", grid, ref)["report"].read_text()
