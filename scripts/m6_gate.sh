#!/usr/bin/env bash
# M6 skeleton gate on real data: while the agent runs in `mode: ucb` (Steps 1-3: no LLM picks yet),
# its campaign must reveal exactly what bo_ucb reveals on the same seed.
#
#   scripts/m6_gate.sh [OUT] [REFERENCE]
#     OUT        where the agent campaign goes        (default runs/m6_gate)
#     REFERENCE  a finished GP baseline grid folder   (default runs/m4_gp_cap5)
#
# Both campaigns play by the same per-pair rule (the runner's default: at most 5 lines per drug pair).
# The reference must be a grid made under that rule (runs/m4_gp_cap5); runs/m4_gp_main has no rule
# and no longer matches.
#
# Takes 4-13 minutes (one GP campaign, synergy, seed 0; 4 min on an idle M-series Mac). Needs the m1-data-v1 and m2m5-addon-v1
# bundles, and a REFERENCE grid made from the same code: if you have none, make one first with
#   uv run python -m combo_agent.eval.runner --grid main --selectors bo_ucb --targets syn --seeds 0 --out runs/m4_gp_cap5_ref
# and pass runs/m4_gp_cap5_ref as REFERENCE.
#
# Python: `uv run python` by default; set PY to use another, e.g. PY=.venv/bin/python scripts/m6_gate.sh
#
# Use a fresh OUT whenever the code or configs/agent_dev.yaml changes: the runner refuses to resume
# an agent campaign whose settings differ, and skips one that already finished.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=${1:-runs/m6_gate}
REF=${2:-runs/m4_gp_cap5}
PY=${PY:-uv run python}
export PYTHONUNBUFFERED=1

if [[ ! -f "$REF/runs/bo_ucb__syn__s0.reveals.parquet" ]]; then
  echo "no reference campaign $REF/runs/bo_ucb__syn__s0.reveals.parquet (see the header of $0)" >&2
  exit 2
fi
if ! grep -qE '^mode: *ucb' configs/agent_dev.yaml; then
  echo "configs/agent_dev.yaml is not in 'mode: ucb'; this gate only holds for the skeleton" >&2
  exit 2
fi

echo "$(date '+%F %T') agent campaign -> $OUT"
$PY -m combo_agent.eval.runner --grid agent_gate --selectors agent --targets syn --seeds 0 \
  --agent-config configs/agent_dev.yaml --out "$OUT"
echo "$(date '+%F %T') compare with $REF"
$PY -I scripts/compare_reveals.py "$OUT" "$REF" --map agent=bo_ucb
