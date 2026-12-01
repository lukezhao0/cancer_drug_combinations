#!/usr/bin/env bash
# M6: the checks to run once the capped baseline grid runs/m4_gp_cap5 has finished (HANDOFF-m6 §9f).
# No LLM call, no cost. Run from a normal terminal (sandboxed shells can block worker processes).
#
#   scripts/m6_after_grid.sh            # every step, in order; stops at the first failure
#   scripts/m6_after_grid.sh report     # one step: check | report | replay | gate | tests | fake
#
# Steps:
#   check   100/100 campaigns, no traceback in the console log, the rule in the manifest is 5
#   report  eval.metrics -> runs/m4_gp_cap5/report.md, copied to artifacts/m4/gp_cap5_report.md
#   replay  the verdict replay on capped bo_ucb synergy reveals (seconds) -> O-6 and no_skill_rates
#   gate    the skeleton gate: agent (mode: ucb) seed 0 == capped bo_ucb seed 0, 352 reveals (4-13 min)
#   tests   the unit suite and the real-data agent suites
#   fake    the real-data FakeLLM dry run, one seed per variant (scripts/m6_fake_real.py, about 10 min)
#
# Not done here (decisions or git, for the team): commit; apply the runner patch (H14, H26, H36); the
# decisions O-1, O-4, O-6 to O-12; the one paid calibration call.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
GRID=${GRID:-runs/m4_gp_cap5}
export PYTHONUNBUFFERED=1

step_check() {
  local n
  n=$(ls "$GRID"/runs/*.reveals.parquet 2>/dev/null | grep -vc verdict_replay || true)
  [[ "$n" -eq 100 ]] || { echo "check: $n of 100 campaigns finished in $GRID" >&2; return 1; }
  if grep -qE "Traceback|Error" "$GRID.console.log" 2>/dev/null; then
    echo "check: errors in $GRID.console.log" >&2; return 1
  fi
  grep -q '"max_lines_per_pair": 5' "$GRID/manifest.json" || { echo "check: the manifest's rule is not 5" >&2; return 1; }
  echo "check: 100/100, no errors, rule 5"
}

step_report() {
  $PY -m combo_agent.eval.metrics "$GRID"
  cp "$GRID/report.md" artifacts/m4/gp_cap5_report.md
  echo "report: artifacts/m4/gp_cap5_report.md (the capped bo_ucb row is the bar the agent must beat)"
}

step_replay() {
  $PY scripts/verdict_replay.py "$GRID" --z0 0.5 1.0 1.5 --out artifacts/m6/verdict_replay_m4_gp_cap5.md > /dev/null
  echo "replay: artifacts/m6/verdict_replay_m4_gp_cap5.md (O-6; copy the chosen no_skill_rates block)"
}

step_gate() {
  PY=$PY scripts/m6_gate.sh runs/m6_gate_cap5 "$GRID"
  ls runs/m6_gate_cap5/runs/agent__syn__s0.agent/state_r20.json runs/m6_gate_cap5/runs/agent__syn__s0.agent/state_final.json
  echo "gate: skeleton == capped bo_ucb; memory state files written"
}

step_tests() {
  $PY -m pytest -q
  COMBO_INTEGRATION=1 COMBO_OFFLINE=1 $PY -m pytest -q tests/test_agent_skeleton.py tests/test_agent_shortlist.py \
    tests/test_agent_tools.py tests/test_agent_round.py tests/test_agent_safety.py tests/test_agent_variants.py \
    tests/test_agent_audit_fixes.py tests/test_label_access.py tests/test_outcome_guard.py \
    tests/test_endpoint_experiments.py tests/test_oracle.py tests/test_m4.py
}

step_fake() {
  $PY scripts/m6_fake_real.py --out runs/m6_fake_real
  echo "fake: runs/m6_fake_real/fake_real_report.md (prompt sizes per stage, wall time, scans)"
}

if [[ $# -gt 0 ]]; then
  "step_$1"
else
  for s in check report replay gate tests fake; do echo "== $s"; "step_$s"; done
fi
