# M6 decisions (2026-11-30) and the register of deferred items

> Team decisions of 2026-11-30, taken from the baseline-only endpoint experiments
> ([`endpoint-experiments.md`](endpoint-experiments.md)) and a review of the M6 plan against the code.
> This page is the one place that records:
>
> - what was decided;
> - what was deliberately left unchanged;
> - what is flagged for later, and what has to happen before it can change;
> - what is still open, and the default we build with until it is decided.
>
> Updated 2026-12-01 (Steps 6–7 built): O-9 to O-12 added. Updated 2026-12-01 (audit 2): O-6 has
> preliminary capped evidence and a recommendation; O-10 has a built option; O-13 added. Updated
> 2026-12-01 (audit 3, after the grid): O-6 gains `chance_inflation` (H48); O-12 and F-1 get their
> experiment (exp6, running); O-14 added.
>
> Updated 2026-12-01 (afternoon): **eight pre-pilot questions decided** (D-6 to D-13 below: O-1, O-4,
> O-7, O-8, O-10, O-11, O-13, O-14). Still open before the pilot: O-6 and O-12 (from experiment 6) and
> O-9 (from the plumbing round).
>
> Updated 2026-12-01 (evening): **experiment 6 finished** (150/150, 0 failed;
> [`../../artifacts/endpoint_exp/report_cap5.md`](../../artifacts/endpoint_exp/report_cap5.md)) and the
> H56 replay on the stand-in picks is written
> ([`../../artifacts/m6/verdict_replay_standin_k4.md`](../../artifacts/m6/verdict_replay_standin_k4.md)).
> O-6 and O-12 now have their evidence and a recommendation each (rows below); they wait only for the
> team. F-1 has its power numbers under the rule. O-9 waits for the plumbing round.
>
> Updated 2026-12-01 (midday): **the last pre-pilot questions are decided** (D-14 to D-18: O-6, O-12,
> O-9, H8 as a share, H67 b; E1–E3 deferred). Nothing is open before the pilot. Before M8: O-2, O-3.
> After the pilot: O-5 and the caps.
>
> When any item here changes, update this page, [`../target_design.md`](../target_design.md) §11/§13
> and the CHANGELOG together.

## 1. Decisions

| # | Decision | Replaces | Why (evidence) | What it changes in the build |
|:-:|:--|:--|:--|:--|
| D-1 | **Seeds: keep 10 per selector and target for now** (seeds 0–9). The M6 pilot stays at 3 seeds (0–2) | the recommendation of 30–40 synergy seeds | keeps the cost of the first full grid low while the agent is built | M8 runs 10 seeds. **Flagged for later (F-1):** results at 10 seeds are provisional; see §3 |
| D-2 | **Model: `gemini-3.5-flash-lite` for development *and* for the full runs, for now** | flash-lite for development, `gemini-4-hydrogen` for reported results | cost; build and tune once, on one model | `configs/agent_report.yaml` uses flash-lite and the flash-lite caps. The hydrogen calibration campaign is dropped from the M6 gate. **Flagged for later (F-2):** a stronger model; see §3 |
| D-3 | **Scores, in order: (1) hits capped at 3 per drug pair (`capped3`), primary; (2) confirmed hit pairs (pairs with at least 2 hit lines), secondary; (3) all hits, tertiary** | design §11: raw hits at 320 as the single primary endpoint | raw hits can't rank our baselines (`bo_ucb` beats `greedy` in 23 of 40 seeds, p = 0.54) and a model-free sweeper gets 67% of `bo_ucb`'s hits. `capped3` and confirmed pairs resist both gaming strategies and rank `bo_ucb` above `greedy` in 33 and 30 of 40 seeds | `eval/metrics.py` reports `capped3` and confirmed pairs (they exist so far only in `experiments/endpoint_metrics.py`). The agent's prompts state the endpoint |
| D-4 | **Game rule: at most 5 cell lines per drug pair** in a campaign, for **every** strategy (baselines and agent, both targets), counting the seed set | no limit | without the rule, `capped3` rewards simply not sweeping: `bo_ucb` capped at 5 lines per pair beats plain `bo_ucb` on `capped3` by +24.5 (+40%, 9 of 10 seeds) with no reasoning at all. With the rule for everyone, only better choices separate the methods. Also +45% distinct and +35% confirmed pairs for `bo_ucb`, with half the seed-to-seed sd of raw hits | a rule of the lab, enforced for all selectors; **every baseline grid is rerun under it**; the agent's shortlist, tools and batch assembly respect it. See §6 |
| D-5 | **Kernel: keep today's GP kernel** (no pair or per-drug synergy terms) | the optional `extra_terms` | prediction r 0.185 vs 0.171 (within noise); in campaigns +30 hits but −4.8 distinct pairs: more sweeping, less discovery | none (`extra_terms` stays off by default) |

**Decided 2026-12-01 (team, before the pilot):**

| # | Question (open item) | Decision | What it changes in the build |
|:-:|:--|:--|:--|
| D-6 | Do synergy hits that barely kill cells count? (O-1, H10) | **Yes.** The primary hit definition is all synergy hits (`hit_syn`). Every synergy score is still reported without the low-kill hits too (`syn_strict`, decision 20), descriptively | none: the metrics already score `hit_syn` first and `strict_*` next to it |
| D-7 | Where are the agent's explanations tested (M7 scoring set)? (O-4, H17) | **On the 11 held-out lines only** (design §9). Never-revealed selectable lines are not part of the confirmatory M7 score | M7 scores frozen per-pair predictions on the held-out lines; the tertile cuts come from selectable lines |
| D-8 | Must a pick lie inside its hypothesis' declared scope? (O-7, H25) | **Yes.** A pick whose drug pair is outside the cited hypothesis' frozen scope is refused | none: built in Step 5 (`assemble.validate_picks`, "its drug pair is not in the scope of …") |
| D-9 | If one of the five candidate analyses in a round fails, drop that one or the whole round? (O-8, H28) | **Drop just that analysis.** The other analyses and the round go on; single-call stages keep the plan's rule (two unreadable answers → that round falls back to `bo_ucb`) | none: built in Step 5 |
| D-10 | Must a literature claim cite a paper the search actually returned in that analysis? (O-10, H34) | **Yes.** A `literature` observation is filed only if its sources name a PMID that `search_literature` returned in the same analysis; otherwise it is refused with a note the model sees | `literature_needs_pmid: true` in `configs/agent_pilot.yaml` and `configs/agent_report.yaml` (the code default stays off, so older tests and runs are unchanged) |
| D-11 | Must the evidence label match the tool used? (O-13, H44) | **Yes.** `literature` only after a successful `search_literature` call in the same analysis; `database` only after a successful drug or cell-line tool call (`get_drug`, `get_cell`, `find_lines`, `gene_expression`, `drug_targets_in_line`, `shared_targets`). The campaign tools (`query_model`, `resolve`, `get_history`) are not evidence | **built 2026-12-01:** `kind_matches_tools` (`selectors/agent/config.py`), `round.EVIDENCE_TOOLS` / `round.kind_refusal`, the analysis prompt states the rule when it is on; on in both configs; `tests/test_agent_decisions.py` |
| D-12 | What exactly is the one-hypothesis variant? (O-11, H32) | **As built:** `agent_single_hyp` sees its own results and their code verdicts as notes on each hypothesis (latest 8), exploit reviews them, and it has no observation space (no surprises, no literature or database observations) | none |
| D-13 | If the critic's answer is unreadable, keep the assembled picks? (O-14, H49) | **Keep them.** The critic only reviews; an unreadable review is logged (`critic_failed`) and the assembled picks stand | none: built in audit 3 |
| D-14 | Which code verdict drives exploit, at what margin? (O-6, H24, H48, H56) | **`verdict_basis: per_expectation`** (`agree` for `hit`, residual for the median expectations), **`verdict_z: 1.0`**, **`chance_inflation: 1.07`**; the capped replay's per-expectation rates as `no_skill_rates`, recorded with the basis and z0 they were measured at (H52) | set in `configs/agent_pilot.yaml` and `configs/agent_report.yaml` |
| D-15 | The LLM's share of each batch (O-12) | **`min_model_slots: 8`**: `bo_ucb` fills 8 of 16 slots, the LLM up to 8. Experiment 6: no-skill loss −14% on `capped3` (k = 12: −8%, k = 4: −27%); the detectable effect scales with the LLM's share, so k = 8 has twice the room of k = 12. **H8 as a share:** at least 83% of the LLM's slots hold valid LLM picks in non-fallback rounds | both configs; `scripts/m6_pilot_check.py` checks the share |
| D-16 | Reasoning setting (O-9, H35) | **Provider default** (`reasoning_effort: null`): `low` collapsed the agent (1 of 36 LLM slots) | both configs (unchanged) |
| D-17 | May exploit set a hypothesis aside after one round? (H67 b) | **No: at least 8 code-filed results first**, unless none of its drug pairs has lines left. One round (about 5 results) can't tell a hypothesis from chance (sd of supports − refutes ≈ 1.3); plumbing v4 set 3 of 6 aside after one round. Decided from plumbing behaviour, not from hits | `min_results_set_aside: 8` (code default 0); refused set-asides are kept, logged (`exploit_set_aside_too_early`) and shown next round; the exploit prompt states the rule; `tests/test_agent_plumbing_fixes.py` |
| D-18 | E1–E3 (leakage-filter spellings, gate positives and hard negatives, M5 unit tests) before the literature variants run? | **Deferred: the pilot and the full grid go ahead without them.** They stay to-dos, to finish before any `agent` / `agent_single_hyp` result is reported; the report must say whether they were done | none now; see known-issues E1–E3 |
| D-19 | Run a separate 6-campaign pilot before the full grid? | **No (team, 2026-12-01).** The full grid (`--grid agent_main`, `configs/agent_report.yaml`, now `mode: llm` with the pilot's settings and caps) starts directly; its seed-0 campaigns (all four variants, both targets) are checked with `scripts/m6_pilot_check.py` as they finish. A failure there means a fresh `--out` | `configs/agent_report.yaml` `mode: llm` |
| D-20 | Which provider for the full grid: AI Studio on a paid plan, or Vertex AI (H70)? | **AI Studio, paid plan, new API key (team, 2026-12-01, evening). Vertex AI support is removed** (it was built but never run). Requests are not paced: the shared limiter (H69) is opt-in (`COMBO_LLM_RPM`). The free-tier grid `runs/m8_agent` is not resumed (every started campaign has rate-limit fallbacks); the grid restarts on a fresh `--out` | `.env` (`OPENAI_API_KEY`), `selectors/agent/{llm,ratelimit}.py`; [`llm-provider-followups.md`](llm-provider-followups.md) |
| D-21 | The seed-0 campaigns of the first paid grid gave the LLM 24-45% of its slots (H8: 83%). Change the agent before the grid? (H77-H79) | **Yes (team, 2026-12-01, afternoon): `capacity_fixes: true`.** Code issues candidate IDs for the open pairs of every live hypothesis before assemble (H77); sets aside a hypothesis with no open pair, refuses its revival, and refuses a new hypothesis with no open pair or with a live hypothesis' scope and rule (H78); does not rerun a literature query that already returned 0 papers (H79). Decided from capacity and slot share (plumbing behaviour), never from hits. `runs/m8_agent` is abandoned (also H80); a 20-round check of the four variants on synergy, seed 0 precedes the grid on a fresh `--out` (HANDOFF §9o) | both configs; new prompt-source digest |
| D-22 | The 20-round check passed, but the live set reached 20 by rounds 10-13 and then refused every new hypothesis (H81). Fix before the grid? | **Yes (team, 2026-12-01, afternoon): `stale_rounds: 3`.** Code sets aside a live hypothesis no LLM pick has cited for 3 rounds (fallback rounds don't count); it may be revived after the cooldown. Raising `max_live` to 30 was considered and rejected: it delays the saturation by 3-6 rounds without letting unpicked hypotheses leave. Decided from pool behaviour, not hits. The check campaigns in `runs/m8_agent_v2` are not reused (new digest); the grid runs on `runs/m8_agent_v3` | both configs; new prompt-source digest |
| D-23 | Seed 0 of the full grid (`runs/m8_agent_v3`): `agent_masked__syn__s0` failed H8 (34%) through empty explore answers with an empty pool (H82). Stop and fix, or let the grid run? | **Let the grid run (team, 2026-12-01, 14:50).** No code change mid-grid. The masked results are reported with each campaign's H8 share, the cause, and a sensitivity analysis on the H8-passing masked campaigns; the other three variants passed seed 0 (86-98%). The fix (one explore retry when nothing is live) is for a later run | none (no code change) |

**Decided 2026-12-01 (evening, team; pre-registered while `runs/m8_agent_v3` runs, before any agent score
or held-out outcome was computed):**

| # | Question | Decision | What it changes in the build |
|:-:|:--|:--|:--|
| D-23 | M7 scoring when the frozen rules are lineage rules (H82): no lineage has more than 2 of the 11 held-out lines, so design §9's "at least 3 lines on each side" makes almost every prediction untestable | **Keep §9's per-prediction score as the primary M7 score and report its testable fraction honestly. Add a pooled score per hypothesis:** all of the hypothesis' frozen pairs on the held-out lines, outcome = the hypothesis' outcome; statistic = mean within-pair AUROC (rule-true vs rule-false lines); p-value = exact one-sided permutation test over every subset of the measured held-out lines of the rule-true set's size (the same line subset for every pair, so the correlation between pairs through shared lines is kept; at most C(11,5) = 462 subsets); testable if at least 1 rule-true and 1 rule-false line and at least 20 subsets; BH at 10% FDR across hypotheses. **Nulls, scored identically for both scores:** (a) 200 random rules with the same number of terms from the rule vocabulary, not constant on the selectable lines; (b) the best single-feature rule mined by code from that campaign's revealed selectable rows for the same pairs. Expression tertile cuts from the selectable lines (D-7). Splits: level, fame, variant, target | `src/combo_agent/eval/m7.py`; `tests/test_m7.py` |
| D-24 | `agent_masked__syn__s0` filled 34% of its LLM slots (H8 bar 83%; H83). Stop the grid? | **No: keep running.** Every agent-arm score is reported next to its LLM share and H8 status; the masked arm's contrast is descriptive. A low share is itself a finding (without names the model registers few, narrow hypotheses) | `src/combo_agent/eval/m8_report.py` reports the share and flags |
| D-25 | O-2 and O-3: test direction and confirmatory contrasts | **One confirmatory test: `agent` > `bo_ucb` on synergy `capped3`, one-sided paired Wilcoxon signed-rank over seeds 0–9, α = 0.05.** Everything else is descriptive with bootstrap 95% CIs: the other agent arms vs `bo_ucb`, confirmed pairs, all hits, killing, fame groups, and the paired ablation contrasts `agent` vs `agent_masked` / `agent_no_lit` / `agent_single_hyp` (one-sided Wilcoxon, Holm within this secondary family only). At 10 seeds the power for a true +20% is 55–74% (exp6), so a null result is weak evidence (F-1) | `src/combo_agent/eval/m8_report.py` |
| D-26 | A new experiment after v3: the LLM fills all 16 slots, on a stronger model, with more seeds? (team, 2026-12-01, evening; scope chosen before any v3 score was computed; v3's confirmatory result was read afterwards and did not change it) | **Yes: the k0-hydrogen experiment, a new pre-registered experiment, not a change to v3.** `agent` only, synergy only, seeds 0–19 (`--grid agent_k0`, seeds 10–19 from `runs/endpoint_cap5/seed_sets.json`, whose seeds 0–9 equal the published file), `gemini-4-hydrogen`, `min_model_slots: 0` (the LLM chooses all 16 slots; `bo_ucb` only tops up empty or refused slots), `fill_slots: true`, caps $20 / campaign, $2 / round, 42 calls / round. **One confirmatory test: `agent` (k0, hydrogen) > `bo_ucb` on synergy `capped3`, one-sided paired Wilcoxon over seeds 0–19, α = 0.05** (`bo_ucb` from `runs/m4_gp_cap5` seeds 0–9 and `runs/endpoint_cap5/exp6_capped` seeds 10–19). Descriptive: vs `standin_k0` (16 random shortlist picks, the no-skill reference at this share), confirmed pairs, all hits, LLM share. **vs v3 `agent` (k8, flash-lite): descriptive only**, since the model and the share both changed. Pass bars for the 2-campaign check (seeds 0–1): 0 fallbacks, LLM share ≥ 83% of 16 slots, the call cap never hit, about $10 or less per campaign, clean scans; judged from capacity and cost, never hits | `configs/agent_k0_hydrogen.yaml`; `AgentConfig.fill_slots`; `runner.py` `--seed-file`, grid `agent_k0`; `standin_k0`; `m8_report.py --standin`; `tests/test_agent_fill_slots.py` |

Seeds stay at 10 for the full grid (D-1 confirmed 2026-12-01; F-1's 20-seed option stays flagged for later).

The earlier decisions still stand (team, 2026-11-29):

- batch 16, budget 320, seed set 32;
- SHELDON as a library;
- held-out lines hidden from the agent;
- the pilot on the NCI-ALMANAC pool.

## 2. What did not change (kept as is, on purpose)

| Item | Value kept | Note |
|:--|:--|:--|
| Batch, budget, seed-set size | 16 / 320 / 32 | sweeps T1–T3 still open ([`open-parameters.md`](open-parameters.md)) |
| Hit thresholds | synergy y_syn ≥ 9.2989, killing y_inh ≥ 62.9453 (95th percentile of selectable experiments) | `>=` everywhere, the campaign tools included (`lab.oracle.is_hit_value`; H7 fixed in Step 3b) |
| Hit definition behind the scores | `hit_syn` (all synergy hits). Every synergy score is **also reported without the low-kill hits** (`syn_strict`, decision 20) | which of the two is primary is still open (O-1) |
| Primary target | synergy. Killing campaigns report the same three scores, descriptively (killing is near its ceiling: `bo_ucb` 232 of 320) | |
| Comparator | `bo_ucb` (diverse UCB, β = 2), **now under the 5-line rule** | plain `bo_ucb` results stay as references only |
| Statistics | design §11: paired Wilcoxon across seeds, bootstrap 95% CIs, Holm across the baseline comparisons for the primary score | one- vs two-sided is still open (O-2) |
| Seed sets | seeds 0–9 from `splits.json`; seeds 10–39 exist (endpoint experiments) for later use | |
| Held-out lines | 11, hidden from the agent | |
| GP surrogate | default GP; calibration gate passed (80% coverage syn 0.858 / inh 0.819) | |
| Agent design | Steps 4–8 as in [`m6-agent.md`](m6-agent.md), with the corrections in [`known-issues.md`](known-issues.md) H2–H8 and H9–H17 | |
| Ablations | `agent_no_lit`, `agent_single_hyp`, `agent_masked`, both targets | synergy-only remains an option if cost requires it |
| Second benchmark | OncoPolyPharmacology deferred (no Bliss or CSS) | |
| `run_python` | not offered in scored runs (A2 open) | |

## 3. Flagged for later (deliberate, temporary choices)

| # | What will change | Why it must change | Before changing it |
|:-:|:--|:--|:--|
| F-1 | **Raise the seed count to 30–40 for reported comparisons** | At 10 seeds, power to detect a true +20% gain is about 30–60% on any score. On synergy, seeds 0–9 were also lucky (`bo_ucb` 118 raw hits vs 97 on seeds 10–39). A null result at 10 seeds says little | Rerun the power analysis **under the 5-line rule**, with the no-skill stand-ins (`standin_k4`, `standin_k8`) on seeds 10–39 ($0, about 1–2 h). The current agent-like noise estimate comes from 10 seeds only (95% interval of its sd about 16–42), and the analysis adds the same +20% to every seed, which is optimistic. Then pick the count and the budget **Experiment 6 (2026-12-01 evening): done under the rule.** The paired sd of a no-skill agent vs `bo_ucb` on `capped3` is 23–27 (k = 12 / 8 / 4), half the plain-run noise. Simulated power for a true +20% `capped3` gain: 55–74% at 10 seeds, 82–94% at 20, 98–100% at 40; **20 seeds reach 80% at every k** (10 suffice for +35%). Under the rule seeds 0–9 are no longer lucky (`bo_ucb` `capped3` 85.7 on 0–9 vs 84.6 on 10–39). Suggested: 20 seeds for the confirmatory agent-vs-`bo_ucb` contrast; 10 stay for the ablations |
| F-2 | **Move the full runs to a stronger Gemini model** | Reported results on the strongest affordable model | (a) run the memory probe on that model, since today's probe covers flash-lite only; (b) one calibration campaign: real cost, accepts temperature 0, schema compliance; (c) add it to our price table and reset the caps; (d) expect a cold LLM cache, since every call is new; (e) rerun the pilot criteria on it. Never compare agent results across models |
| F-3 | Revisit the kernel terms | They might help under the 5-line rule, where sweeping no longer pays | Only on capped baseline campaigns, never from agent results |
| F-4 | Revisit the cap size (5) | Chosen from one tested value (`bo_ucb_cap5`); 3 or 10 were not tried | Baseline-only, before any scored agent run, or leave it |
| F-5 | Budget, batch and seed-set sweeps (T1–T3) | Admitted guesses | [`open-parameters.md`](open-parameters.md); baseline-only |

## 4. Still open (the default we build with until decided)

**Still open before the pilot (2026-12-01, afternoon):** O-6 (verdict basis, z0 and
`chance_inflation`; needs the H56 replay on experiment 6's stand-in picks), O-9 (reasoning setting;
the plumbing round measures the default), O-12 (`min_model_slots`; needs experiment 6). Before M8:
O-2, O-3. After the pilot: O-5. Rows marked "Decided" below are kept for the record; the decision is
in §1.

**Evening update:** the evidence for O-6 and O-12 is in (experiment 6 and the H56 replay; see their
rows). Recommended: O-6 `per_expectation` / `verdict_z: 1.0` / `chance_inflation: 1.07`; O-12
`min_model_slots: 8` (revised from 12, see its row). Both are team decisions and are not yet set in `configs/agent_pilot.yaml`.

| # | Question | Default for now | Decide by |
|:-:|:--|:--|:--|
| O-1 | **Decided 2026-12-01: D-6 (all synergy hits count).** Primary hit definition: all synergy hits or `syn_strict` (low-kill hits removed) | all hits (`hit_syn`), with `syn_strict` reported next to every score | before the pilot |
| O-2 | **Decided 2026-12-01: D-25 (one-sided).** One- or two-sided test for "agent beats `bo_ucb`" | the design's paired Wilcoxon; one-sided only if written down before the full grid | before M8 |
| O-3 | **Decided 2026-12-01: D-25 (only `agent` vs `bo_ucb` on synergy `capped3`).** Which contrasts are confirmatory (agent vs `bo_ucb` on `capped3`) and which are descriptive (ablations, killing, fame groups) | only agent vs `bo_ucb` on synergy `capped3` is confirmatory | before M8 |
| O-4 | **Decided 2026-12-01: D-7 (held-out lines only).** M7 scoring set: the 11 held-out lines only, or also each pair's never-revealed selectable lines | held-out lines only (design §9) | **before the pilot registers any prediction** |
| O-5 | Ablations on both targets or synergy only | both (affordable on flash-lite) | after the pilot's measured cost |
| O-6 | Code verdicts (Step 4): which basis drives exploit (residual vs the GP's saved prediction, absolute vs the hit threshold / seed-set median, or `agree`), and the residual margin `verdict_z` | `residual`, `verdict_z = 1.0`; both bases always logged | from the baseline-only verdict replay (`scripts/verdict_replay.py`, [`artifacts/m6/`](../../artifacts/m6/)), **before the Step 5 prompts are frozen** (Step 5 code can be built with the defaults); never from agent results. Suggested bar: neutral below 80% and supports, refutes each at least 10% at the chosen z0 **Audit input (2026-12-01, H24):** the residual basis is the same test for `hit` and `above_median`, so it can refute a hit and support a non-hit; `agree` closes both and meets the bar for `hit` (16 / 14 / 70 at z0 = 1) but not for `above_median` (refutes 6%). Option: `agree` for `hit`, `residual` for the median expectations. Also set the no-skill rates shown in the prompts from the capped replay (H30). **Audit 2 (2026-12-01): that option is built (`verdict_basis: per_expectation`), and the replay now covers `below_median` and every basis. Capped replay (`runs/m4_gp_cap5`, seeds 0–9, 3,200 picks, [`artifacts/m6/verdict_replay_m4_gp_cap5.md`](../../artifacts/m6/verdict_replay_m4_gp_cap5.md)) at z0 = 1: hit 17.6 / 14.8 / 67.6, above_median 18.8 / 16.3 / 64.9, below_median 16.3 / 18.8 / 64.9 (supports / refutes / neutral, %): the bar on every expectation; the GP is still about 24% overconfident on picked rows (sd(z) 1.235, 9.9% with \|z\| > 2). Recommendation: `verdict_basis: per_expectation`, `verdict_z: 1.0`, and its block `no_skill_rates: {hit: {supports: 0.176, refutes: 0.148}, above_median: {supports: 0.188, refutes: 0.163}, below_median: {supports: 0.163, refutes: 0.188}}`; no σ rescaling (the chance rates already absorb the overconfidence)** **Audit 3 (2026-12-01, H48): one rate per expectation is wrong under `per_expectation` (chance depends on each pick's prediction), so chance is now computed per pick (`verdicts.chance_of`) from the saved prediction, widened by `chance_inflation`. Recommendation: `verdict_basis: per_expectation`, `verdict_z: 1.0`, `chance_inflation: 1.07` (the factor that matches the observed z-tail at z0 = 1 on the 3,200 capped `bo_ucb` picks; the model then gives 15.8 / 16.4% for `hit` vs 17.6 / 14.8% observed), to be confirmed on the exp6 stand-in picks (H56) before the pilot; the `no_skill_rates` block then only feeds the one-line average** **Experiment 6 (H56, 2026-12-01 evening): on 3,200 `standin_k4` picks (seeds 0–9; 12 of 16 picks drawn at random from the shortlist, the agent's own candidate set), sd(z) is 1.21 and 9.3% have \|z\| > 2, as on `bo_ucb` picks, but the share with \|z\| ≥ 1 is 31.4%, which a factor of 0.99 matches (1.07 on `bo_ucb` picks). `per_expectation` at z0 = 1 gives hit 13.9 / 14.0, above_median 16.5 / 14.9, below_median 14.9 / 16.5 (supports / refutes, %): every expectation still meets the bar. So shortlist picks are no less calibrated than `bo_ucb` picks, and 1.07 is the conservative choice (it raises every chance rate a little, so a hypothesis has to beat a slightly higher bar). Recommendation unchanged: `verdict_basis: per_expectation`, `verdict_z: 1.0`, `chance_inflation: 1.07`** |
| O-7 | **Decided 2026-12-01: D-8 (required).** Pick scope (Step 5, H25): must a pick's drug pair be in the cited hypothesis' frozen scope? | yes (built): otherwise verdicts credit claims the experiment says nothing about, and H8's "cites a live hypothesis" is trivially met | before the pilot |
| O-8 | **Decided 2026-12-01: D-9 (drop that analysis only).** A candidate analysis that fails after its recovery call (Step 5, H28): drop that analysis, or fall the whole round back to bo_ucb as the plan said for stages | drop that analysis only (built); single-call stages keep the plan's rule | before the pilot |
| O-9 | **`low` rerun done (2026-12-01, `artifacts/m6/plumbing_report_low.md`): with `reasoning_effort: low` the model all but stopped answering: explore proposed 1 hypothesis in round 1 and none after, assemble returned no picks in rounds 2–3 (4 empty answers), 1 of 36 LLM slots used (default, v4: 32 of 36). It was cheaper ($0.013 vs $0.028 per round) only because it said almost nothing. Recommendation: keep `reasoning_effort: null` (provider default), as in both configs; check the billing console for hidden reasoning tokens before the caps are set.** **Plumbing rounds v3 / v4 (2026-12-01): $0.024 / $0.028 per round on the final prompts.** **Plumbing round v2 (2026-12-01, late night): $0.036 per round (20.7 calls, ~100k input / 3.0k output tokens), about $0.73 per campaign; v3 (after H63-H65) and the `low` rerun are still to run.** **Plumbing round (2026-12-01): the provider default costs $0.042 per round (24 calls, about 116k input and 3.5k output tokens), so about $0.85 per 20-round campaign; compare the billing console for hidden reasoning tokens, and rerun with `--reasoning-effort low` to compare.** Reasoning setting for flash-lite (H35): send `reasoning_effort` (none / low / medium / high) or leave the provider default | `null` (provider default) in `configs/agent_pilot.yaml` | before the pilot (it changes cost, and the pilot's cost sets the caps). A one-round calibration call on the real provider (cents) would show what each setting costs |
| O-10 | **Decided 2026-12-01: D-10 (required; on in both configs).** Literature observations without a retrieved paper (H34): must a `literature` observation cite a PMID that `search_literature` returned in that analysis? | not required (as built in Step 5); in `agent_no_lit` the LLM can still file "literature" observations from memory | before the pilot. Recommended: require it (refused with a note otherwise), so the literature ablation is clean. **Audit 2: built as `literature_needs_pmid` (default off); to adopt, set it to true in `configs/agent_pilot.yaml`** |
| O-11 | **Decided 2026-12-01: D-12 (as built).** `agent_single_hyp` semantics (H32): it now sees its own results and their code verdicts as notes on each hypothesis (latest 8), and exploit reviews them; it has no observation space (no surprises, no literature or database observations) | as built (Step 7 fix, 2026-12-01) | before the pilot |
| O-12 | The LLM's share of each batch: `min_model_slots = 4`, so the LLM fills up to 12 of 16 slots. The no-skill stand-in (4 `bo_ucb` picks + 12 random shortlist picks) scores about 24% below `bo_ucb` on `capped3` (H9), so the LLM's picks must be much better than random shortlist picks just to break even | 4 (the plan) | **before the pilot, from baseline-only evidence only**; never from agent results. **Audit 3: the experiment is built and running** (exp6: `standin_k4`, `k8`, `k12` under the rule on seeds 0–39, `bo_ucb` on 10–39; `runs/endpoint_cap5`; seeds 0–9 of the stand-ins first). Suggested rule: the smallest k whose no-skill loss on `capped3` is within about 10% of `bo_ucb`, unless the gap between k values is within noise **Experiment 6 result (2026-12-01 evening, 40 paired seeds, rule 5; `bo_ucb` 84.9 `capped3`): `standin_k4` 61.7 (−27%, p 5e-6), `standin_k8` 73.2 (−14%, p 0.001), `standin_k12` 78.5 (−8%, p 0.06). Confirmed pairs −38 / −18 / −11%. The loss per random slot is about the same at every k (1.9 / 1.5 / 1.6 `capped3` per slot per campaign), so the no-skill cost is close to linear in the LLM's share. By the suggested rule the answer is **k = 12** (the LLM fills 4 of 16 slots, replacing `bo_ucb`'s picks 13–16); k = 8 is the only alternative, at twice the no-skill cost but twice the room for a real gain. ~~Recommendation: k = 12~~ **Revised the same evening: recommend k = 8.** The 10% rule measured the downside if the LLM has no skill, not the difficulty: the break-even bar per pick is the same at every k (each LLM pick must beat the `bo_ucb` pick it replaces; the no-skill cost per slot is flat), and the noise of the comparison is the same (paired sd ≈ 23), while any real gain or loss scales with the LLM's share (16 − k). So k = 12 cuts the detectable effect to a third of k = 4's, and to half of k = 8's. A refused pick already falls back to `bo_ucb`'s next pick, so a careless LLM drifts toward `bo_ucb` rather than below it. And the code verdicts and M7 need picks: at k = 12 about 9 hypotheses share 80 picks per campaign. k = 4 (no-skill −27%) is too large a risk on flash-lite. This is a design choice, made before the pilot; the team decides; never revisit it from agent results** |
| O-14 | **Decided 2026-12-01: D-13 (keep the assembled picks).** An unreadable critic answer (Step 5, H49): keep the assembled picks, or fall the round back to bo_ucb as the plan said for single-call stages | keep the assembled picks (built, audit 3): the critic only reviews, and a fallback throws away every valid LLM pick | before the pilot |
| O-13 | **Decided 2026-12-01: D-11 (required; built and on in both configs).** Must an observation's `kind` match the tools its analysis called (H44)? A paper's finding labelled `database` can refute today | not checked (as built) | before the pilot, with O-10. Recommended: `literature` only after a `search_literature` call (O-10), `database` only after a feature-tool call |

## 5. Results that carry forward

**Endpoint experiments** (synergy, 320 paid experiments, 2026-11-30; full report
`artifacts/endpoint_exp/report.md`):

| Arm | Seeds | hits | `capped3` | distinct pairs | confirmed pairs |
|:--|--:|--:|--:|--:|--:|
| `bo_ucb` | 40 | 102.5 ± 56.2 | 58.6 ± 21.5 | 31.4 ± 10.5 | 16.3 ± 6.9 |
| `greedy` | 40 | 106.4 ± 61.5 | 31.7 ± 16.3 | 13.7 ± 6.9 | 9.9 ± 5.4 |
| `bo_qei` | 40 | 97.5 ± 64.1 | 31.2 ± 12.3 | 14.0 ± 5.5 | 9.5 ± 4.0 |
| `random` | 40 | 15.6 ± 3.5 | 15.6 ± 3.5 | 15.5 ± 3.4 | 0.1 ± 0.2 |
| `bo_ucb_cap5` | 10 | 99.1 ± 37.2 | 85.7 ± 26.3 | 46.1 ± 8.3 | 23.7 ± 9.7 |
| `greedy_cap5` | 10 | 87.0 ± 42.3 | 76.3 ± 34.3 | 38.9 ± 14.1 | 22.2 ± 12.2 |
| `standin_k4` (no-skill agent) | 10 | 83.0 ± 42.7 | 46.7 ± 15.9 | 27.1 ± 10.9 | 11.9 ± 4.7 |

- On seeds 0–9, plain `bo_ucb` has `capped3` 61.2. Under the 5-line rule `bo_ucb` reaches 85.7: that
  is the bar the agent now has to beat.
- The no-skill stand-in scores about 24% below plain `bo_ucb` on `capped3`. An agent that keeps 4
  `bo_ucb` picks and chooses the rest badly loses ground, so the LLM's picks must be better than
  random shortlist picks just to break even.
- All numbers above recompute exactly from the campaigns' reveals files (independent recheck,
  2026-11-30). Reusing seeds 0–9 from `runs/m4_gp_main` is valid: `bo_ucb` seed 3 rerun on the
  current code reproduces all 352 reveals.
- `capped3` was tested against only two gaming strategies; "3 lines per pair, then move on" is
  exactly the behaviour it rewards. Under the 5-line rule this is accepted as legitimate.

**Review of the M6 plan (2026-11-30):** findings H9–H17 in [`known-issues.md`](known-issues.md).
The ones that shape the next steps are:

- residual-based verdicts (H11);
- the per-round call cap below the structural maximum (H12);
- the LLM cache keying on the schema's name, not its content (H13);
- both agent configs pinning `mode: ucb` (H14).

## 6. What the decisions require in the code

**Built 2026-11-30** (tests: `tests/test_pair_rule.py`, plus the existing suites):

1. **The 5-line rule as a rule of the lab:**
   - `lab/oracle.py`: `Oracle(max_lines_per_pair=...)` refuses a batch that takes a pair past the
     limit (seed set included) and changes nothing;
   - `candidate_frame()` and `candidates()` leave out pairs at the limit, and `lines_left(a, b)`
     reports what is left;
   - `CAMPAIGN_MAX_LINES_PER_PAIR = 5`;
   - `is_hit_value` is the one hit rule (`>=`, H7).
2. **Every selector respects each pair's remaining allowance within a batch** (`selectors/base.py`:
   `SelectionContext.max_lines_per_pair`, `pair_allowance`, `capped_order`;
   `baselines.capped_diverse_greedy`):
   - `random` walks a random permutation;
   - `greedy`, `uncertainty` and `bo_qei` take their score ranking in order (`bo_qei` is closed-form
     EI ranked top-k, so it caps like `greedy`);
   - `bo_ucb` runs its diverse greedy pick within the allowances;
   - `bo_qei_best` and `bo_ts` close a pair once its allowance is used;
   - the experimental selectors keep each pair within the smaller of their own cap and the
     campaign's.
   - With no rule, every selector is exactly what it was.
   - **Gate (synthetic):** `bo_ucb` and `greedy` under the rule reveal exactly what the endpoint
     experiments' `bo_ucb_cap5`/`greedy_cap5` reveal, in a world where the rule binds.
3. **The runner:**
   - `CampaignSpec.max_lines_per_pair` is `None` by default, so directly built specs, the tests and
     the endpoint experiments are unchanged;
   - grids and the CLI default to 5 (`--max-lines-per-pair`, 0 = no rule);
   - the rule is written into the manifest, and a folder made under a different rule is refused;
   - a campaign stops cleanly if the rule leaves nothing to run.
4. **Scores in `eval/metrics.py`:**
   - `capped3_at_320`, `confirmed_at_320` (and `strict_*` for synergy), from the reveals, so older
     grids can be re-scored;
   - paired p vs `bo_ucb` for each of the three scores;
   - a "Pre-registered scores" section at the top of `report.md`, which also states the grid's rule.
5. **Agent:**
   - the shortlist's per-pair limit is the smaller of its own (10) and the pair's remaining
     allowance;
   - the shortlist header states the rule;
   - `query_model` and `resolve` say how many more lines of the pair can be run, or that it is at the
     limit;
   - tool and prompt text say "at or above" the threshold;
   - the agent's settings carry a hash of `prompts/` and `records.py` (H7, part of H13).
6. **Configs and scripts:**
   - `configs/agent_report.yaml` uses flash-lite with $6 / $0.60 caps;
   - `scripts/m6_gate.sh` compares against `runs/m4_gp_cap5`.

**To run (no API cost):**
- the capped baseline grid `runs/m4_gp_cap5`, which replaces `runs/m4_gp_main` as the comparator;
- then the skeleton gate against it.

Commands: [`../HANDOFF-m6.md`](../HANDOFF-m6.md) §6.

**Built 2026-12-01 (audit 3):** experiment 6 in `experiments/endpoint.py` (`--only exp6`, its own
`--out`, refused together with exp1–exp5): the stand-ins under the rule, for F-1 and O-12; preflight
checks the capped reference `runs/m4_gp_cap5`; tests `tests/test_endpoint_cap5.py`. Running in
`runs/endpoint_cap5` (150 campaigns).
