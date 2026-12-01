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
`min_model_slots: 12`. Both are team decisions and are not yet set in `configs/agent_pilot.yaml`.

| # | Question | Default for now | Decide by |
|:-:|:--|:--|:--|
| O-1 | **Decided 2026-12-01: D-6 (all synergy hits count).** Primary hit definition: all synergy hits or `syn_strict` (low-kill hits removed) | all hits (`hit_syn`), with `syn_strict` reported next to every score | before the pilot |
| O-2 | One- or two-sided test for "agent beats `bo_ucb`" | the design's paired Wilcoxon; one-sided only if written down before the full grid | before M8 |
| O-3 | Which contrasts are confirmatory (agent vs `bo_ucb` on `capped3`) and which are descriptive (ablations, killing, fame groups) | only agent vs `bo_ucb` on synergy `capped3` is confirmatory | before M8 |
| O-4 | **Decided 2026-12-01: D-7 (held-out lines only).** M7 scoring set: the 11 held-out lines only, or also each pair's never-revealed selectable lines | held-out lines only (design §9) | **before the pilot registers any prediction** |
| O-5 | Ablations on both targets or synergy only | both (affordable on flash-lite) | after the pilot's measured cost |
| O-6 | Code verdicts (Step 4): which basis drives exploit (residual vs the GP's saved prediction, absolute vs the hit threshold / seed-set median, or `agree`), and the residual margin `verdict_z` | `residual`, `verdict_z = 1.0`; both bases always logged | from the baseline-only verdict replay (`scripts/verdict_replay.py`, [`artifacts/m6/`](../../artifacts/m6/)), **before the Step 5 prompts are frozen** (Step 5 code can be built with the defaults); never from agent results. Suggested bar: neutral below 80% and supports, refutes each at least 10% at the chosen z0 **Audit input (2026-12-01, H24):** the residual basis is the same test for `hit` and `above_median`, so it can refute a hit and support a non-hit; `agree` closes both and meets the bar for `hit` (16 / 14 / 70 at z0 = 1) but not for `above_median` (refutes 6%). Option: `agree` for `hit`, `residual` for the median expectations. Also set the no-skill rates shown in the prompts from the capped replay (H30). **Audit 2 (2026-12-01): that option is built (`verdict_basis: per_expectation`), and the replay now covers `below_median` and every basis. Capped replay (`runs/m4_gp_cap5`, seeds 0–9, 3,200 picks, [`artifacts/m6/verdict_replay_m4_gp_cap5.md`](../../artifacts/m6/verdict_replay_m4_gp_cap5.md)) at z0 = 1: hit 17.6 / 14.8 / 67.6, above_median 18.8 / 16.3 / 64.9, below_median 16.3 / 18.8 / 64.9 (supports / refutes / neutral, %): the bar on every expectation; the GP is still about 24% overconfident on picked rows (sd(z) 1.235, 9.9% with \|z\| > 2). Recommendation: `verdict_basis: per_expectation`, `verdict_z: 1.0`, and its block `no_skill_rates: {hit: {supports: 0.176, refutes: 0.148}, above_median: {supports: 0.188, refutes: 0.163}, below_median: {supports: 0.163, refutes: 0.188}}`; no σ rescaling (the chance rates already absorb the overconfidence)** **Audit 3 (2026-12-01, H48): one rate per expectation is wrong under `per_expectation` (chance depends on each pick's prediction), so chance is now computed per pick (`verdicts.chance_of`) from the saved prediction, widened by `chance_inflation`. Recommendation: `verdict_basis: per_expectation`, `verdict_z: 1.0`, `chance_inflation: 1.07` (the factor that matches the observed z-tail at z0 = 1 on the 3,200 capped `bo_ucb` picks; the model then gives 15.8 / 16.4% for `hit` vs 17.6 / 14.8% observed), to be confirmed on the exp6 stand-in picks (H56) before the pilot; the `no_skill_rates` block then only feeds the one-line average** **Experiment 6 (H56, 2026-12-01 evening): on 3,200 `standin_k4` picks (seeds 0–9; 12 of 16 picks drawn at random from the shortlist, the agent's own candidate set), sd(z) is 1.21 and 9.3% have \|z\| > 2, as on `bo_ucb` picks, but the share with \|z\| ≥ 1 is 31.4%, which a factor of 0.99 matches (1.07 on `bo_ucb` picks). `per_expectation` at z0 = 1 gives hit 13.9 / 14.0, above_median 16.5 / 14.9, below_median 14.9 / 16.5 (supports / refutes, %): every expectation still meets the bar. So shortlist picks are no less calibrated than `bo_ucb` picks, and 1.07 is the conservative choice (it raises every chance rate a little, so a hypothesis has to beat a slightly higher bar). Recommendation unchanged: `verdict_basis: per_expectation`, `verdict_z: 1.0`, `chance_inflation: 1.07`** |
| O-7 | **Decided 2026-12-01: D-8 (required).** Pick scope (Step 5, H25): must a pick's drug pair be in the cited hypothesis' frozen scope? | yes (built): otherwise verdicts credit claims the experiment says nothing about, and H8's "cites a live hypothesis" is trivially met | before the pilot |
| O-8 | **Decided 2026-12-01: D-9 (drop that analysis only).** A candidate analysis that fails after its recovery call (Step 5, H28): drop that analysis, or fall the whole round back to bo_ucb as the plan said for stages | drop that analysis only (built); single-call stages keep the plan's rule | before the pilot |
| O-9 | Reasoning setting for flash-lite (H35): send `reasoning_effort` (none / low / medium / high) or leave the provider default | `null` (provider default) in `configs/agent_pilot.yaml` | before the pilot (it changes cost, and the pilot's cost sets the caps). A one-round calibration call on the real provider (cents) would show what each setting costs |
| O-10 | **Decided 2026-12-01: D-10 (required; on in both configs).** Literature observations without a retrieved paper (H34): must a `literature` observation cite a PMID that `search_literature` returned in that analysis? | not required (as built in Step 5); in `agent_no_lit` the LLM can still file "literature" observations from memory | before the pilot. Recommended: require it (refused with a note otherwise), so the literature ablation is clean. **Audit 2: built as `literature_needs_pmid` (default off); to adopt, set it to true in `configs/agent_pilot.yaml`** |
| O-11 | **Decided 2026-12-01: D-12 (as built).** `agent_single_hyp` semantics (H32): it now sees its own results and their code verdicts as notes on each hypothesis (latest 8), and exploit reviews them; it has no observation space (no surprises, no literature or database observations) | as built (Step 7 fix, 2026-12-01) | before the pilot |
| O-12 | The LLM's share of each batch: `min_model_slots = 4`, so the LLM fills up to 12 of 16 slots. The no-skill stand-in (4 `bo_ucb` picks + 12 random shortlist picks) scores about 24% below `bo_ucb` on `capped3` (H9), so the LLM's picks must be much better than random shortlist picks just to break even | 4 (the plan) | **before the pilot, from baseline-only evidence only**; never from agent results. **Audit 3: the experiment is built and running** (exp6: `standin_k4`, `k8`, `k12` under the rule on seeds 0–39, `bo_ucb` on 10–39; `runs/endpoint_cap5`; seeds 0–9 of the stand-ins first). Suggested rule: the smallest k whose no-skill loss on `capped3` is within about 10% of `bo_ucb`, unless the gap between k values is within noise **Experiment 6 result (2026-12-01 evening, 40 paired seeds, rule 5; `bo_ucb` 84.9 `capped3`): `standin_k4` 61.7 (−27%, p 5e-6), `standin_k8` 73.2 (−14%, p 0.001), `standin_k12` 78.5 (−8%, p 0.06). Confirmed pairs −38 / −18 / −11%. The loss per random slot is about the same at every k (1.9 / 1.5 / 1.6 `capped3` per slot per campaign), so the no-skill cost is close to linear in the LLM's share. By the suggested rule the answer is **k = 12** (the LLM fills 4 of 16 slots, replacing `bo_ucb`'s picks 13–16); k = 8 is the only alternative, at twice the no-skill cost but twice the room for a real gain. Recommendation: k = 12 for the pilot and M8, because a −14% floor at k = 8 would need the LLM to be clearly skilled just to tie, and the pilot cannot measure skill. The team decides; never revisit it from agent results** |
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
