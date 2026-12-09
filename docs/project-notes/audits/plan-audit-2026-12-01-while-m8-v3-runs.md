# Plan audit while `runs/m8_agent_v3` runs (2026-12-01, 16:30 PST)

Grid state at the time of the audit: 28 of 80 campaigns finished, $22.51 spent, 0 provider errors, 0
tracebacks. H8 fails in 6 finished campaigns: `agent_masked` syn s0–s3 and inh s0, and
`agent_single_hyp__syn__s3` (82%). No agent hit score was computed or read for this audit.

The engineering is in good shape. Leakage is controlled at the code level, every setting has a
recorded reason, and the comparator is pinned. A reviewer would push hardest on three points:
**(1) whether the pre-registration can be verified, (2) whether the masked control can be read, and
(3) power, for both M8 and M7.** Most of the work below can be done before the grid ends, and some
of it has to be.

## A. Time-sensitive: do these before anyone computes a score on v3

| # | Item | Why a reviewer cares | Action |
|:-:|:--|:--|:--|
| A1 | **The agent grid's code was not pinned.** `runs/m8_agent_v3/manifest.json` has `git_dirty: True` and no `code.diff`. Everything since `3393ee6` is uncommitted, and `selectors/agent/ratelimit.py` is untracked. (`runs/m4_gp_cap5` and `runs/endpoint_cap5` do have snapshots.) | "Every number traces to code" fails if the run's code can't be reconstructed | **Done 16:27:** `runs/m8_agent_v3.code_snapshot/` holds the commit, `code.diff`, `code.status`, the untracked files as a tgz, and `SHA256SUMS`. The only files changed since the grid started are `eval/m7.py`, `eval/m8_report.py` and `literature/leakage_strict.py`. All three are new, and nothing the runner loads imports them (checked by grep). Add the same snapshot step to the runner for agent grids (D2/H16) after the grid |
| A2 | **D-23 to D-25 are "pre-registered" only in uncommitted files** | A pre-registration nobody can date isn't one | Commit the docs (`m6-decisions.md`, `target_design.md` §9/§11, HANDOFF §9p) and the M7/M8 code **before** `scripts/m8_after_grid.sh` runs, so the commit time comes before any score. If the team doesn't want to commit yet, at least `shasum` those files and send the hashes to the advisor by email |
| A3 | **Forking paths across the four grid attempts.** `runs/m8_agent/pilot_report.md` and `runs/m8_agent_v2/pilot_report.md` have a `capped3` / confirmed / hits column (agent vs `bo_ucb`) for seed 0. D-21 and D-22 were taken after those reports existed | A reviewer will ask whether the agent was changed after its scores were seen. The written rationale (capacity, never hits) is credible, but the scores existed | Disclose it in the report: list the attempts (freetier, `m8_agent`, v2 check, v3), when each stopped, the trigger metric, and that seed-0 scores were printed. **Pre-register a sensitivity result now:** the confirmatory test on seeds 1–9 only (seed 0 out, because its v2 score was seen) |
| A4 | **Power of the one confirmatory test.** D-25 uses 10 seeds, and experiment 6 gives 55–74% power for a true +20%. F-1 suggests 20 | A null at 10 seeds can't be read either way; adding seeds after seeing the scores is optional stopping | **Decide now, before any v3 score:** either keep 10 (and say a null is uninformative), or pre-register 20 seeds (0–19) as the confirmatory set. The cost of 20 is low: only `agent__syn` seeds 10–19 (about $8, about 1.5 h). `bo_ucb` under the rule already exists for seeds 10–39 in `runs/endpoint_cap5` (check that its code matches `m4_gp_cap5` for `bo_ucb`; the exp6 preflight reproduced `m4_gp_main`). Write the rule down in m6-decisions as D-26 and commit it (A2) |
| A5 | **Don't peek.** `scripts/m8_status.py` shows no scores. Nobody should run `eval.metrics` or `m8_report` on the partial grid | Same as A3 | Note it in HANDOFF §9p |

## B. The masked arm (H82/H83) is the weakest part of the design

The masked ablation is the planned main control for LLM memory (design §10). As it stands it can't be
read:

- 5 of its 7 finished campaigns fail H8 (19–40% of LLM slots). Its "agent" is therefore mostly
  `bo_ucb`, so a campaign-level `agent` vs `agent_masked` gap mixes "names help" with "the LLM picked
  4–5 times fewer experiments". The H8-passing subset (D-23) is chosen by an outcome of the run
  itself, so it is a biased subset.
- Masking leaks anyway for well-known drugs (M5 §4: the mechanism text identifies them).

What makes the memory question defensible regardless:

1. **Lead with the memory probe** (M5): on flash-lite, Spearman ρ ≈ 0 with no famous > obscure
   gradient. That is direct evidence that flash-lite's memory of these screens is weak, and it doesn't
   depend on masking. Report it as the primary memory control and treat masking as secondary.
2. **A per-pick comparison instead of a per-campaign one** (see C1): the hit rate of LLM picks in
   masked vs unmasked arms, which doesn't depend on how many slots the LLM filled. Pre-register it now
   as descriptive.
3. **A fame signature for memory:** the share of famous pairs among LLM picks, compared with the
   shortlist's base rate and with `bo_ucb`'s picks. If memory drives the picks, LLM picks lean famous
   in the unmasked arms and not in the masked one. This needs no labels.
4. **After the grid, a masked v2 at little cost** (the explore retry when nothing is live, H83): run
   all four arms on a fresh `--out`. If the retry only triggers when nothing is live, the unchanged
   arms' prompts are byte-identical and their calls replay from the LLM cache for about $0, so all four
   arms end up on one code version. Confirm it: the unchanged arms should replay with identical picks.
   Only the masked campaigns cost money (about $16).

## C. Analyses to build now (new modules only; nothing the grid loads)

| # | Analysis | Why | Notes |
|:-:|:--|:--|:--|
| C1 | **A within-round counterfactual:** in each round, the hit rate of the LLM's picks vs the `bo_ucb` picks they displaced (what the UCB ranking would have put in slots 9–16 under the per-pair rule). Also the realized vs model-expected hits per pick source (`p_hit` is in `shortlist.jsonl`) | It answers the direct question (does the LLM choose better than the model it replaces?) with about 80 paired picks per campaign instead of 10 paired seeds. It is also unaffected by H8 share, and it is the per-pick quality measure for B2 | `shortlist.jsonl` has the UCB ranks per round and `picks.jsonl` the source per slot. It reads labels after the run, so add it to the `tests/test_label_access.py` allowlist with a reason. Bootstrap by campaign. Read `p_hit` with H19 in mind (the GP is about 24% overconfident on picked rows): compare sources against each other, not against 1.0 |
| C2 | **Agent vs `standin_k8`** (8 `bo_ucb` + 8 random shortlist picks) as the main descriptive contrast after the confirmatory test | It separates the LLM's reasoning from "shortlist diversity". A reviewer's first question will be whether a random pick from the shortlist does as well | Already wired (`m8_report.STANDIN`). Promote it in the report text, and match seeds |
| C3 | **Whether the hypotheses beat chance on their own picks:** per campaign, code-verdict supports and refutes against the per-pick chance rates (D-14, `chance_inflation` 1.07) | Within-campaign evidence that the mechanisms predict something, independent of M7's tiny held-out set | Check how much of this m8_report's "agent operations" section already covers. Present it as calibration, not as a hit-count claim |
| C4 | **Literature leak audit on finished campaigns now:** `scripts/audit_literature_leaks.py` over each finished `literature_audit.jsonl` | D-18: E1–E3 must be done before any literature-arm result is reported. An early look finds problems while there's still time to fix them | It reads audit logs only, not labels. It is safe while the grid runs if kept light (one process) |

## D. M7 (explanations) will be underpowered: say so in advance

- The per-prediction test is close to 0% testable (lineage rules, at most 2 held-out lines per
  lineage). The pooled test runs on 11 lines and gives at most 462 permutation subsets per hypothesis.
  Expect few or no BH-significant hypotheses even if the mechanisms are right.
- **Pre-register now (no held-out outcome has been read yet):** an exploratory second scoring set, the
  pair's never-revealed *selectable* lines. D-7 kept it out of the confirmatory score for a good reason
  (the agent saw other pairs on those lines), so present it as exploratory. It has many more lines per
  lineage. Also state the minimum detectable AUROC at 11 lines, so a null M7 reads as "untestable at
  this scale" rather than "the mechanisms are wrong".
- Frame M7 in the write-up as a **feasibility and methods** contribution: the frozen rule grammar, a
  permutation test with shared lines, and two null rules. Don't frame it as a validation result.

## E. Threats to validity to state up front (no work needed, only text)

| Threat | Status | What to write |
|:--|:--|:--|
| One LLM (flash-lite) | F-2 deferred | It is a lower bound on agent quality. Optional after the grid: `agent` syn seeds 0–2 on a stronger model, descriptive, with the probe rerun on that model first (F-2 a) |
| One dataset (NCI-ALMANAC), one budget/batch/seed set | F-5, OncoPolyPharmacology deferred | The budget and rules were set from baseline-only evidence; list them with their sources |
| Settings tuned on the benchmark | every knob decided from baseline or plumbing runs | **Add a provenance table to the report:** each knob (k = 8, `verdict_z`, `chance_inflation`, `stale_rounds`, `min_results_set_aside`, cap 5, `capped3`), its value, its evidence (baseline / plumbing / capacity), its date, and whether that date falls before or after any agent score existed (A3) |
| `run_python` can read labels (A2) | never offered | Cite the `tools_offered` check in `rounds.jsonl` and the label-access test |
| A 50/50 model/LLM batch dilutes any effect | D-15 | Effect sizes are per 8 LLM slots. C1 reports per-pick effects |
| GP overconfidence (H19) | accepted | Absorbed into the chance rates; state it |

## F. Order of work

**Before the grid ends:** A2 → A4 (decide and record D-26) → A3 (disclosure text and the seeds 1–9
sensitivity) → B1–B3, C1–C3 pre-registered in m6-decisions, then built and unit-tested on
`runs/m6_plumbing_v4` → C4 → D (pre-register the exploratory M7 set) → E (the provenance table draft).

**After it ends:** `scripts/m8_after_grid.sh` as planned, plus C1–C3, then the seed extension if
D-26 says so, then masked v2 (B4) as a separate, clearly labelled run.
