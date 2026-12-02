# Plan audit while the agent grid runs (2026-12-01, evening)

The audit covered the whole plan against the proposal's quarter goal. That goal has three parts: a working agent; efficiency curves against the baselines for both outcomes; and a held-out test of the agent's mechanisms.

M1–M6 are done. The grid `runs/m8_agent_v3` is running: 80 campaigns, started 14:31, about 5 h. What was left was M7 (nothing built), M8 (only partly covered by `eval/metrics.py`) and E1–E3.

## Findings

| # | Finding | Severity | Outcome |
|:-:|:--|:--|:--|
| 1 (H82) | The held-out test as designed can almost never run. Every frozen prediction is a lineage rule (122 in `agent__syn__s0` by round 17). Each pair has 11 held-out lines, but no lineage has more than 2 of them (Myeloid, Pleura and Prostate have none), and §9 needs at least 3 lines on each side | Major | **D-23:** the §9 score is kept and its testable fraction reported. A pooled per-hypothesis score is added: mean within-pair AUROC, with an exact permutation p over the subsets of held-out lines. It was pre-registered before any held-out outcome was read. Even pooled, only rules on lineages with 2 held-out lines (Kidney, Lung, Skin) are testable (C(11,2) = 55 subsets; one line gives 11, under the bar of 20) |
| 2 (H83) | `agent_masked__syn__s0` filled 34% of its LLM slots (v2 check: 91%). Explore returned nothing in 9 of 20 rounds, and every hypothesis was a single pair, exhausted after one round | Major | **D-24:** the grid keeps running. Every arm's score is shown next to its LLM share and H8 status. A fix would change the digest and waits for new runs |
| 3 | By 15:15 the masked arm's failure is systematic: `agent_masked__inh__s0` also failed and `agent_masked__syn__s1` stood at 41%. The other arms are at 81-99%; `agent_single_hyp__syn__s0` finished at 86% | Major for the masked ablation | Its comparison with `agent` can't separate memory from mechanism reasoning, because the arm mostly ran as `bo_ucb`. Say so in the report |
| 4 (H84) | `metrics.py` lacks what an agent grid needs:<br>• no agent costs, tokens, LLM share or fallbacks;<br>• the fame split covers all hits only;<br>• Holm is applied to "vs random" on hits, not to the primary score;<br>• the M4 title and gate;<br>• no target-class diversity | Medium | `eval/m8_report.py` adds all of it on top of `metrics.py`, which is unchanged |
| 5 (H85) | Explanation levels are set per hypothesis, never per hit, and no `statistical` level has appeared | Minor | M7 gives each hit the level of the hypothesis its pick cites |
| 6 | O-2 and O-3 (test direction, confirmatory contrasts) were still open with the grid running | Major (pre-registration) | **D-25:** one confirmatory test, `agent` > `bo_ucb` on synergy `capped3`, one-sided paired Wilcoxon over 10 seeds; the rest is descriptive |
| 7 | 10 seeds give 55–74% power for a true +20% (experiment 6) | Known | Stated in the report; F-1 stays flagged |
| 8 | E1–E3 open, and D-18 requires them before any literature-arm result | Major | Tests added. A stricter filter and a post-hoc audit of every abstract the agent saw were also added. The live filter is unchanged while the grid runs |

## What was built (no module the running grid loads was edited)

- **`src/combo_agent/eval/m7.py`**: the held-out scorer.
  - Rules are parsed with `tools/rules.py` unchanged.
  - Expression tertiles are cut on the selectable lines and applied to the held-out lines.
  - Scores: the §9 per-prediction score (Mann-Whitney, BH 10%) and the pooled per-hypothesis score (exact permutation, BH 10%).
  - Nulls: (a) 200 random rules with the same number of terms; (b) the best single-term rule mined from the campaign's revealed rows.
  - Also reports hits by explanation level and splits by level, fame, variant and target.
  - Tests: `tests/test_m7.py`, which is the M7 gate (planted rule).
- **`src/combo_agent/eval/m8_report.py`**: the M8 report.
  - The confirmatory test and its verdict (INCOMPLETE under 10 paired seeds).
  - All arms with their LLM share and cost, plus the experiment-6 no-skill stand-in at 8 slots.
  - The ablation family with Holm, the fame split, speed and diversity, agent operations and the M7 summary.
  - Figures: discovery curves and paired differences.
  - `--check`, which is the M8 gate: it recomputes everything and compares it with `results.parquet` and the report text.
  - Tests: `tests/test_m8_report.py`. Smoke run on the capped baselines: `bo_ucb` 85.7 / 23.7 / 99.1, matching the reference report.
- **E1–E3:**
  - `tests/test_leakage.py`: the gate set, the audit record, pair-and-line positives, hard negatives, and the E1 spellings as strict xfails on the live filter.
  - `src/combo_agent/literature/leakage_strict.py`: catches hyphen suffixes, NCI-H names without the prefix, Unicode hyphens, brand names and abbreviations.
  - `scripts/audit_literature_leaks.py`: replays each logged search from the cache and re-checks every abstract the agent was shown. On literature round v2: 34 shown, 0 flagged.
- **`scripts/m8_after_grid.sh`**: every after-grid step, in order.
- **Docs:**
  - D-23 to D-25 in `m6-decisions.md`, mirrored in `target_design.md` §9 and §11 and in the CHANGELOG;
  - H82 to H85 in known issues;
  - HANDOFF §9p;
  - the new files' commit group in `scripts/commit_m6.sh`;
  - the poster script now picks up the agent arms from `runs/m8_agent_v3` once `metrics` has run there.

## Remaining steps

1. When the grid has finished: `scripts/m8_after_grid.sh`.
2. Compare the billing console with the report's total spend.
3. Run the full unit suite.
4. Commit, when the team asks.
5. Fill poster R7 and R8 from `artifacts/m8/m8_report.md` and `artifacts/m7/m7_report.md`.
6. Later, for new runs only:
   - move the E1 rules into the live filter;
   - fix explore for the masked arm;
   - 20 seeds (F-1) and a stronger model (F-2) for a confirmatory claim.
