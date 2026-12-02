#!/usr/bin/env bash
# Commit the work in progress on branch m6-agent as a few reviewable commits. Does NOT push.
# Current batch (2026-12-02): plumbing rounds v2-v4, pre-pilot decisions D-14 to D-22, the capacity
# fixes, the v3 agent grid and its M7/M8 reports, the k0-hydrogen build (D-26), docs and explainers.
#
#   scripts/commit_m6.sh import    # copy the working notes worth keeping into docs/ (see NOTES below)
#   scripts/commit_m6.sh check     # read-only: leftovers, ignored paths, secrets, unwanted mentions
#   scripts/commit_m6.sh preview   # check, then what each commit would contain
#   scripts/commit_m6.sh tests     # the unit suite (about 10 min; slower while a grid runs)
#   scripts/commit_m6.sh commit    # check, then the commits (stops at the first problem)
#   scripts/commit_m6.sh all       # import, check, tests, commit (stops if the tests fail)
#   git push origin m6-agent       # by hand, when the team agrees
#
# Rerunnable: each group commits only what changed under its paths, so after new work, add its paths
# to COMMITS (a new group at the top for a new batch) and run `commit` again. Intermediate commits may
# not pass the tests on their own (later groups import earlier ones); the final tree is what `tests`
# checks. Run `tests` before `commit` unless the suite has just passed.
#
# NOTES: `import` reads a local working-notes folder ($NOTES_DIR, default ../cancer_drug_combinations_docs)
# and copies beginner explainers, guides, audit records and the explainers' figure scripts into
# docs/explainers, docs/guides, docs/project-notes/audits and scripts/explainer_figures. Without that
# folder it does nothing; the copies already in git stay. runs/, data/, data_cache/ and .env are never
# committed (gitignored; `check` stops if a listed path is ignored).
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

# Each commit: message | paths (space-separated files or folders). Groups run in order; each one
# commits only what changed under its paths since the last commit, so a rerun after new work commits
# just the new changes. The groups below are the batch of 2026-12-02 (everything after 3393ee6:
# plumbing rounds v2-v4, the pre-pilot decisions, the capacity fixes, the v3 agent grid, M7/M8, the
# k0-hydrogen build). The earlier batches are in the history (3567c41..63535cf); `check` lists any
# changed file that no group covers, and such files are left uncommitted.
COMMITS=(
  "M6 agent: plumbing fixes H59-H68, capacity fixes (D-21), stale rounds (D-22), opt-in shared rate limit, the LLM filling every slot (D-26); pre-pilot decisions D-14 to D-18 in the configs|$A $S/tools/registry.py $S/selectors/baselines.py $S/selectors/experimental.py configs/agent_pilot.yaml configs/agent_report.yaml configs/agent_k0_hydrogen.yaml tests/test_agent_safety.py tests/test_agent_audit_fixes.py tests/test_agent_plumbing_fixes.py tests/test_agent_ratelimit.py tests/test_agent_capacity_fixes.py tests/test_agent_stale.py tests/test_agent_fill_slots.py"
  "Runner and scans for the agent grids: agent_main and agent_k0 grids, --seed-file, reference grids pooled in the metrics, held-out name scan fix (H68), prompt scan|$S/eval/runner.py $S/eval/leak_scan.py $S/eval/agent_scan.py $S/eval/metrics.py tests/test_runner_agent_gates.py"
  "M7 held-out scorer, M8 report, E1-E3 leakage tests and the strict literature audit; scoring pre-registered (D-23 to D-25)|$S/eval/m7.py $S/eval/m8_report.py $S/literature/leakage_strict.py tests/test_m7.py tests/test_m8_report.py tests/test_leakage.py tests/test_label_access.py scripts/audit_literature_leaks.py"
  "Scripts: pilot check, grid status monitor, after-grid steps for M8, H8 in the plumbing verdict, explainer figure scripts, this commit script|scripts/m6_pilot_check.py scripts/m8_status.py scripts/m8_after_grid.sh scripts/m6_plumbing.py scripts/m6_fake_real.py scripts/verdict_replay.py scripts/explainer_figures scripts/commit_m6.sh"
  "Reports: plumbing rounds v2-v4 and low reasoning, M7 and M8 reports of the v3 agent grid, grid and replay checks, literature leak audit, k0-hydrogen plumbing round|artifacts/m6 artifacts/m7 artifacts/m8"
  "Docs: M6-M8 status and handoff (9i-9s), decisions D-14 to D-26, known issues to H91, provider follow-ups, explainers, guides and audit records|README.md docs"
)

# -- import: working notes -> docs/ ------------------------------------------------------------------

EXPLAINERS="api-cost-estimate-explained balancing-discovery-and-models critical-issues-explained
  endpoint-experiments-results-explained gp-surrogate-explained m2-explained m3-m4-explained
  m4-gp-baseline-results-explained m5-explained m6-agent-next-steps-explained m6-status-explained-2026-12-01
  m6-plumbing-v2-explained-2026-12-01 m6-prompt-iterations-explained-2026-12-02
  m8-pre-grid-audit-explained-2026-12-01 m8-results-explained
  sheldon-flow-explained synergy-endpoint-explained"
EXPLAINER_HTML_ONLY="m6-steps-6-7-walkthrough progress-through-m5"
GUIDES="collaborator-guide codebase-overview compute-plan gotchas sheldon-reference endpoint-experiments-howto
  k0-hydrogen-run-steps"
AUDITS="m6-audit-2026-11-29 m6-audit-2026-11-30 m6-audit-2026-12-01 m6-audit-2026-12-01b pipeline-audit-2026-11-26
  m6-implementation-plan m8-plan-audit-2026-12-01 plan-audit-2026-12-01-while-m8-v3-runs
  plan-audit-2026-12-01c-next-experiments"
# figure scripts behind the explainers: copied to scripts/explainer_figures/, output folder rewritten
FIGURE_SCRIPTS="make_m8_results_figures plot_m6_prompt_iterations"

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
  mkdir -p scripts/explainer_figures
  for f in $FIGURE_SCRIPTS; do
    sed -e 's#Path("../cancer_drug_combinations_docs/docs/figures")#Path("docs/explainers/figures")#' \
        -e 's#Path(__file__).resolve().parents\[1\] / "docs" / "figures"#Path(__file__).resolve().parents[2] / "docs" / "explainers" / "figures"#' \
        -e 's#\.\./cancer_drug_combinations_docs/docs/figures/#docs/explainers/figures/#g' \
        -e 's#\.\./cancer_drug_combinations_docs/scripts/#scripts/explainer_figures/#g' \
        -e 's#docs/m8-results-explained#docs/explainers/m8-results-explained#' \
        -e 's#`docs/figures/#`docs/explainers/figures/#g' -e 's# in this docs repo##' \
        "$NOTES_DIR/scripts/$f.py" > "scripts/explainer_figures/$f.py"
  done
  # Clean the copies (they were written as working notes): the rules live with the notes, in
  # $NOTES_DIR/scripts/clean_imported_notes.py (viewer-specific tags, private links, wording)
  if [ -f "$NOTES_DIR/scripts/clean_imported_notes.py" ]; then
    $PY "$NOTES_DIR/scripts/clean_imported_notes.py" docs/explainers docs/guides docs/project-notes/audits
  else
    echo "import: no cleaning rules at $NOTES_DIR/scripts/clean_imported_notes.py; review the copies by hand"
  fi
  echo "import: $(ls docs/explainers | wc -l | tr -d ' ') explainer files, $(ls docs/guides | wc -l | tr -d ' ') guides, $(ls docs/project-notes/audits | wc -l | tr -d ' ') audit records, $(ls scripts/explainer_figures | wc -l | tr -d ' ') figure scripts"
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

# files this run would commit: changed or new, under a listed path, not caches (unchanged files already
# in git, e.g. the course's own docs, are not rescanned)
changed_files() {
  local f
  git status --porcelain --untracked-files=all | awk '{print $2}' | grep -v -e __pycache__ -e '\.DS_Store$' |
    while read -r f; do [ -f "$f" ] && is_covered "$f" && echo "$f"; done
}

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
  echo "== secrets in the $(changed_files | wc -l | tr -d ' ') files to commit (expect nothing)"
  if changed_files | xargs grep -IlE 'AIza[0-9A-Za-z_-]{30,}|sk-[A-Za-z0-9]{20,}|NCBI_API_KEY=[0-9a-f]{20,}' 2>/dev/null; then
    echo "possible secrets above: fix before committing"; exit 1
  fi
  echo "== mentions (expect nothing)"
  local hits
  hits=$(changed_files | xargs grep -IliE "$MENTIONS" 2>/dev/null || true)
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
