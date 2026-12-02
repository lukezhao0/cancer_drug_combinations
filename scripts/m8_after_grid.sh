#!/usr/bin/env bash
# After the agent grid finishes: checks, the M8 report, M7, the literature audit, artifacts.
# No API cost. Run from the repo root in a normal terminal, once `scripts/m8_status.py` shows 80 of 80.
#
#   scripts/m8_after_grid.sh                 # every step, in order; stops at the first failure
#   scripts/m8_after_grid.sh status check    # chosen steps only
#
# Steps:
#   status   grid finished, no runner alive, no traceback (m8_status.py)
#   check    pilot criteria on all 80 campaigns: H8 share, fallbacks, caps, leak scans (m6_pilot_check.py)
#   replay   cached replay of two campaigns: identical picks, no replay fallback (H74: ignore "live requests")
#   ratelimit  provider fallbacks must be 0 (H47); any campaign with one is listed for a rerun
#   metrics  results.parquet and the M4-style report over agent + capped baselines
#   m7       held-out scoring of the frozen predictions (D-23)
#   m8       the M8 report and figures (D-24, D-25), then its trace check (the M8 gate)
#   lit      E1 literature audit of every abstract the agent was shown (D-18)
#   copy     reports into artifacts/m7 and artifacts/m8 (for git)
#
# Manual, not scripted: the billing-console check (console charge vs `Total spend` in report_m8.md);
# the commit (only when the team asks); moving the E1 rules into LeakageFilter (new runs only).
set -euo pipefail

GRID=${GRID:-runs/m8_agent_v3}
REF=${REF:-runs/m4_gp_cap5}
STANDINS=${STANDINS:-runs/endpoint_cap5/exp6_capped}
PY=${PY:-.venv/bin/python}
export MPLCONFIGDIR=${MPLCONFIGDIR:-${TMPDIR:-/tmp}/mpl}

steps=("$@")
[ ${#steps[@]} -eq 0 ] && steps=(status check replay ratelimit metrics m7 m8 lit copy)

for step in "${steps[@]}"; do
  echo "== $step"
  case "$step" in
    status)
      if pgrep -fl combo_agent.eval.runner; then echo "a runner is still alive: wait or stop it"; exit 1; fi
      $PY scripts/m8_status.py "$GRID"
      n=$(ls "$GRID"/runs/*.reveals.parquet 2>/dev/null | wc -l | tr -d ' ')
      [ "$n" -eq 80 ] || { echo "only $n of 80 campaigns finished"; exit 1; } ;;
    check)
      $PY scripts/m6_pilot_check.py "$GRID" --expect 80 || echo "criteria flagged something: read $GRID/grid_check_report.md (H73: model-written names are false alarms)"
      cp "$GRID/pilot_report.md" "$GRID/grid_check_report.md" ;;   # the replay step rewrites pilot_report.md
    replay)
      $PY scripts/m6_pilot_check.py "$GRID" --seeds 3 --selectors agent agent_no_lit --replay --expect 2 ;;
    ratelimit)
      bad=$(grep -li "rate.\?limit" "$GRID"/runs/*.agent/fallbacks.jsonl 2>/dev/null || true)
      if [ -n "$bad" ]; then echo "provider rate-limit fallbacks (rerun these campaigns, H47):"; echo "$bad"; exit 1; fi
      echo "no rate-limit fallbacks" ;;
    metrics)
      $PY -m combo_agent.eval.metrics "$GRID" --with "$REF" ;;
    m7)
      $PY -m combo_agent.eval.m7 "$GRID" ;;
    m8)
      $PY -m combo_agent.eval.m8_report "$GRID" --with "$REF" --standins "$STANDINS" --figures
      $PY -m combo_agent.eval.m8_report "$GRID" --with "$REF" --standins "$STANDINS" --check ;;
    lit)
      COMBO_OFFLINE=1 $PY scripts/audit_literature_leaks.py "$GRID" || echo "flagged or unchecked abstracts: read $GRID/literature_leak_audit.md" ;;
    copy)
      mkdir -p artifacts/m7 artifacts/m8/figures
      cp "$GRID/m7/report.md" artifacts/m7/m7_report.md
      cp "$GRID/report_m8.md" artifacts/m8/m8_report.md
      cp "$GRID/literature_leak_audit.md" artifacts/m8/literature_leak_audit.md
      [ -f "$GRID/grid_check_report.md" ] && cp "$GRID/grid_check_report.md" artifacts/m8/grid_check_report.md
      cp "$GRID"/figures/m8_*.png artifacts/m8/figures/ 2>/dev/null || true
      echo "copied into artifacts/m7 and artifacts/m8" ;;
    *) echo "unknown step $step"; exit 2 ;;
  esac
done
