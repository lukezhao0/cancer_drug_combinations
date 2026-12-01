#!/usr/bin/env bash
# Commit the M6 work so far (Steps 3b-7, audits 2-3, experiment 6, the pre-pilot decisions D-6 to
# D-13, the plumbing round) to branch m6-agent as a few reviewable commits. Does NOT push.
#
#   scripts/commit_m6.sh import    # copy the working notes worth keeping into docs/ (see NOTES below)
#   scripts/commit_m6.sh check     # read-only: leftovers, ignored paths, secrets, mentions, frozen prompts
#   scripts/commit_m6.sh preview   # check, then what each commit would contain
#   scripts/commit_m6.sh tests     # the unit suite (about 10 min; slower while a grid runs)
#   scripts/commit_m6.sh commit    # check, then the commits (stops at the first problem)
#   scripts/commit_m6.sh all       # import, check, tests, commit
#
# Intermediate commits may not pass the tests on their own (later groups import earlier ones); the
# final tree is what `tests` checks. Run `tests` before `commit` unless the suite has just passed.
#
# NOTES: `import` reads a local working-notes folder ($NOTES_DIR, default ../cancer_drug_combinations_docs)
# and copies beginner explainers, guides and audit records into docs/explainers, docs/guides and
# docs/project-notes/audits. Without that folder it does nothing; the copies already in git stay.
set -euo pipefail
cd "$(dirname "$0")/.."

BRANCH=m6-agent
S=src/combo_agent
A=$S/selectors/agent
NOTES_DIR=${NOTES_DIR:-../cancer_drug_combinations_docs}
PY=${PY:-.venv/bin/python}
# terms that must not appear in committed files or messages (extended from the notes folder if present)
MENTIONS='coding[ ]agent|ai[ ]assistant'
[ -f "$NOTES_DIR/scripts/mention_terms.txt" ] && MENTIONS="$MENTIONS|$(tr -d '\n' < "$NOTES_DIR/scripts/mention_terms.txt")"

# Each commit: message | paths (space-separated files or folders).
COMMITS=(
  "M6 Step 3b: at most 5 lines per drug pair for every strategy; capped3 and confirmed-pair scores; runner gates for agent runs|$S/lab/oracle.py $S/selectors/base.py $S/selectors/baselines.py $S/selectors/experimental.py $S/eval/runner.py $S/eval/metrics.py $S/eval/leak_scan.py scripts/m6_gate.sh tests/test_pair_rule.py tests/test_runner_agent_gates.py tests/test_agent_skeleton.py"
  "M6 Steps 4-7: agent memory and code verdicts, the LLM round, safety rules, ablation variants, audit fixes|$A $S/tools $S/eval/agent_scan.py configs/agent_dev.yaml configs/agent_report.yaml configs/agent_pilot.yaml tests/test_agent_memory.py tests/test_agent_round.py tests/test_agent_safety.py tests/test_agent_variants.py tests/test_agent_audit_fixes.py tests/test_agent_audit3.py tests/test_agent_decisions.py tests/test_agent_tools.py tests/test_label_access.py"
  "M6 scripts: verdict replay, after-grid checks, real-data dry run, paid plumbing round, this commit script|scripts/verdict_replay.py scripts/m6_after_grid.sh scripts/m6_fake_real.py scripts/m6_plumbing.py scripts/commit_m6.sh"
  "Endpoint experiment 6: no-skill stand-ins under the 5-line rule (for O-12 and the seed count)|$S/experiments tests/test_endpoint_cap5.py"
  "Reports: capped baseline grid, experiment 6, verdict replays, plumbing round|artifacts/m4/gp_cap5_report.md artifacts/endpoint_exp/report_cap5.md artifacts/m6"
  "Docs: M6 status and handoff, decisions D-6 to D-13, audits, guides and beginner explainers|README.md docs/CHANGELOG.md docs/HANDOFF-m6.md docs/target_design.md docs/project-notes docs/guides docs/explainers"
)

# -- import: working notes -> docs/ ------------------------------------------------------------------

EXPLAINERS="api-cost-estimate-explained balancing-discovery-and-models critical-issues-explained
  endpoint-experiments-results-explained gp-surrogate-explained m2-explained m3-m4-explained
  m4-gp-baseline-results-explained m5-explained m6-agent-next-steps-explained m6-status-explained-2026-12-01
  sheldon-flow-explained synergy-endpoint-explained"
EXPLAINER_HTML_ONLY="m6-steps-6-7-walkthrough progress-through-m5"
GUIDES="collaborator-guide codebase-overview compute-plan gotchas sheldon-reference endpoint-experiments-howto"
AUDITS="m6-audit-2026-11-29 m6-audit-2026-11-30 m6-audit-2026-12-01 m6-audit-2026-12-01b pipeline-audit-2026-11-26
  m6-implementation-plan"

step_import() {
  local src="$NOTES_DIR/docs"
  if [ ! -d "$src" ]; then echo "import: no notes folder at $NOTES_DIR (nothing to do)"; return 0; fi
  mkdir -p docs/explainers/figures docs/guides docs/project-notes/audits
  local f
  for f in $EXPLAINERS; do cp "$src/$f.md" docs/explainers/; [ -f "$src/$f.html" ] && cp "$src/$f.html" docs/explainers/; done
  for f in $EXPLAINER_HTML_ONLY; do cp "$src/$f.html" docs/explainers/; done
  cp "$src"/figures/*.png "$src"/figures/*.json docs/explainers/figures/ 2>/dev/null || true
  for f in $GUIDES; do cp "$src/$f.md" docs/guides/; done
  for f in $AUDITS; do cp "$src/$f.md" docs/project-notes/audits/; done
  # Clean the copies (they were written as working notes): the rules live with the notes, in
  # $NOTES_DIR/scripts/clean_imported_notes.py (viewer-specific tags, private links, wording)
  if [ -f "$NOTES_DIR/scripts/clean_imported_notes.py" ]; then
    $PY "$NOTES_DIR/scripts/clean_imported_notes.py" docs/explainers docs/guides docs/project-notes/audits
  else
    echo "import: no cleaning rules at $NOTES_DIR/scripts/clean_imported_notes.py; review the copies by hand"
  fi
  echo "import: $(ls docs/explainers | wc -l | tr -d ' ') explainer files, $(ls docs/guides | wc -l | tr -d ' ') guides, $(ls docs/project-notes/audits | wc -l | tr -d ' ') audit records"
}

# -- checks ------------------------------------------------------------------------------------------

is_covered() {  # is_covered FILE -> success if FILE is, or is inside, a path of some commit
  local c p
  for c in "${COMMITS[@]}"; do
    read -ra ps <<< "${c#*|}"
    for p in "${ps[@]}"; do
      if [ "$1" = "$p" ] || [ "${1#"$p"/}" != "$1" ]; then return 0; fi
    done
  done
  return 1
}

all_paths() {
  local c
  for c in "${COMMITS[@]}"; do read -ra ps <<< "${c#*|}"; printf '%s\n' "${ps[@]}"; done
}

existing_paths() { all_paths | while read -r p; do [ -e "$p" ] && echo "$p"; done; }

step_check() {
  echo "== branch: $(git branch --show-current) (expected $BRANCH)"
  [ "$(git branch --show-current)" = "$BRANCH" ] || { echo "not on $BRANCH"; exit 1; }
  local f leftover=""
  while read -r f; do
    is_covered "$f" || leftover+="  $f"$'\n'
  done < <(git status --porcelain --untracked-files=all | awk '{print $2}' | grep -v -e __pycache__ -e '\.DS_Store$')
  if [ -n "$leftover" ]; then printf 'Not in any commit (left uncommitted; review):\n%s' "$leftover"; fi
  local missing=""
  while read -r f; do [ -e "$f" ] || missing+="  $f"$'\n'; done < <(all_paths)
  # a listed path may be missing only if it is the plumbing report's folder before the paid run
  [ -z "$missing" ] || printf 'Listed but missing (skipped):\n%s' "$missing"
  echo "== ignored paths (expect nothing: data, runs and .env are never committed)"
  if existing_paths | xargs git check-ignore -q 2>/dev/null; then
    existing_paths | xargs git check-ignore -v; exit 1
  fi
  echo "== secrets (expect nothing)"
  if existing_paths | xargs grep -rIlE 'AIza[0-9A-Za-z_-]{30,}|sk-[A-Za-z0-9]{20,}|NCBI_API_KEY=[0-9a-f]{20,}' 2>/dev/null; then
    echo "possible secrets above: fix before committing"; exit 1
  fi
  echo "== mentions (expect nothing)"
  local hits
  hits=$(existing_paths | xargs grep -rIliE "$MENTIONS" 2>/dev/null || true)
  if [ -n "$hits" ]; then echo "$hits"; echo "mentions found: fix before committing"; exit 1; fi
  echo "== messages (expect nothing)"
  local c
  for c in "${COMMITS[@]}"; do
    if grep -qiE "$MENTIONS" <<< "${c%%|*}"; then echo "message: ${c%%|*}"; exit 1; fi
  done
  echo "check done"
}

step_preview() {
  step_check
  local i=1 c
  for c in "${COMMITS[@]}"; do
    read -ra paths <<< "${c#*|}"
    local present=()
    for p in "${paths[@]}"; do [ -e "$p" ] && present+=("$p"); done
    echo; echo "== commit $i: ${c%%|*}"
    git add --dry-run -- "${present[@]}" | grep -v -e __pycache__ -e '\.DS_Store' | sed 's/^/   /'
    i=$((i+1))
  done
}

step_tests() {
  $PY -m pytest -q -p no:cacheprovider
}

step_commit() {
  step_check
  local c
  for c in "${COMMITS[@]}"; do
    read -ra paths <<< "${c#*|}"
    local present=()
    for p in "${paths[@]}"; do [ -e "$p" ] && present+=("$p"); done
    git add -- "${present[@]}"
    # unstage caches only; a bare `git reset --` (no paths) would unstage everything
    local junk
    junk=$(git diff --cached --name-only | grep -e __pycache__ -e '\.DS_Store' || true)
    [ -z "$junk" ] || git reset -q -- $junk
    if git diff --cached --quiet; then echo "nothing new for: ${c%%|*}"; continue; fi
    git commit -q -m "${c%%|*}"
    echo "committed: $(git log -1 --format='%h %s')"
  done
  git status --short | grep -v -e __pycache__ -e '\.DS_Store' || true
  echo "done; not pushed (git push origin $BRANCH when ready)"
}

case "${1:-}" in
  import) step_import ;;
  check) step_check ;;
  preview) step_preview ;;
  tests) step_tests ;;
  commit) step_commit ;;
  all) step_import; step_check; step_tests; step_commit ;;
  *) sed -n '2,19p' "$0"; exit 2 ;;
esac
