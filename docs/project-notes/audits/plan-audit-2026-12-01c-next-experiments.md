# Plan audit: what to run after `runs/m8_agent_v3` (2026-12-01, evening)

Scope: the five proposals on the table: more seeds, fix the masking ablation, the LLM fills all 16 slots
(k = 0), `gemini-4-hydrogen`, and how to report results across runs. Evidence is from the live grid at
58 of 80 campaigns (`scripts/m8_status.py runs/m8_agent_v3`, 18:29 PST, $46.96 spent). No agent score
or held-out outcome was computed for this audit.

## 0. Summary (the order I recommend)

| # | What | Code state | Cost | Machine time (4 workers) |
|:-:|:--|:--|--:|--:|
| 0 | **Before `m8_after_grid.sh` runs:** write D-26 (seeds) and D-27 (the k = 0 and hydrogen experiments, each with its own single test). Fix the duplicate D-23 | docs only | $0 | – |
| 1 | `agent` synergy, seeds 10–19 (option: 10–39) into `runs/m8_agent_v3` | **frozen v3 code, before any `src/` edit** | $9 (40 seeds: $26) | 45 min (40 seeds: 2 h) |
| 2 | Masked fix → 4-campaign check → `agent_masked` synergy 0–19 on a new folder. Also: replay the v3 `agent` campaigns under the new code to show the fix never fires for them | new digest | $3 + $17 (+ killing 0–9: $9) | 1.5–2 h |
| 3 | `standin_k0` (16 random shortlist picks) seeds 0–39, the no-skill reference for k = 0 | baseline only | $0 | 1–2 h CPU |
| 4 | k = 0 capacity fixes → 4-campaign check → `agent` k = 0 synergy 0–19 | new digest | $5 + $25 | 1.5–2 h |
| 5 | Hydrogen: F-2 checklist (probe, price, caps, a calibration campaign) → `agent` k = 8 synergy 0–19 | new model | $10 + $85–95 | 3–5 h (rough) |
| – | **Core total** | | **about $160** | **about 10–12 h, run one after another** |
| opt | `agent_no_lit`, `agent_single_hyp` synergy 10–19 (frozen v3 code, with step 1) | frozen | +$18 | +1.3 h |
| opt | Hydrogen × k = 0, synergy 0–19 (completes a 2×2) | | +$120–160 | +4–6 h |
| ✗ | Rerun all 80 with the masked fix | | $65 | 5 h |

The last row is not recommended: it throws away the pre-registered grid, adds a fifth attempt to the
forking-paths record (A3 of the earlier audit), and gains nothing that the replay check (step 2) doesn't
already show.

## 1. Seeds

**Facts.** D-25 pre-registered one confirmatory test, `agent` > `bo_ucb` on synergy `capped3`, on 10 seeds.
Experiment 6 gives 55–74% power for a true +20% at 10 seeds, 82–94% at 20, 98–100% at 40. `bo_ucb` under
the 5-line rule already exists for seeds 10–39 (`runs/endpoint_cap5`, exp6), so new seeds cost only the
agent arm. D-26 is **not yet written** (the earlier audit's A4 asked for it before any v3 score).

**The main risk is optional stopping, not cost.** Adding seeds after the 10-seed test result is seen
invalidates the test. `scripts/m8_after_grid.sh` computes that result automatically, so **D-26 has to be
written and committed before that script runs** (about 1 h after this audit, when the grid ends). The
console log already prints raw hits per campaign; no `capped3` contrast with `bo_ucb` has been computed.
Say this in the disclosure.

**Recommendation (D-26):**

- Confirmatory set: `agent` vs `bo_ucb`, synergy `capped3`, **seeds 0–19** (one-sided Wilcoxon, α 0.05).
  The 10-seed result is reported as interim, not as a test. If the team prefers to keep D-25 as written,
  then pre-register seeds 10–19 as an independent replication with the same test (cleaner but two numbers).
- Optional: take `agent` synergy to 40 seeds. It costs about $26 and 2 h, and detects +10–15% rather
  than +20%. This is the cheapest power anywhere in the plan.
- Ablations (`no_lit`, `single_hyp`, fixed `masked`): synergy only, 20 seeds. They stay descriptive (Holm
  within the family), so their seed count is about precision, not validity.
- Killing: stays at 10 seeds (near its ceiling, descriptive).
- Keep the seeds-1–19 sensitivity result (seed 0 out, A3).

**Must run on the frozen v3 code.** The runner refuses a folder whose settings or prompt digest differ
(`runner.py:45`), so step 1 run into `runs/m8_agent_v3` is a built-in check. Run it **before** any
`src/` edit for steps 2 and 4 (or from a worktree at the v3 code snapshot). Prompts are read from disk at
every render. Also check that `m2/seed_sets.json` seeds 10–19 are byte-identical to
`runs/endpoint_cap5/seed_sets.json` (the `bo_ucb` reference).

    .venv/bin/python -m combo_agent.eval.runner --grid agent_main --agent-config configs/agent_report.yaml \
      --out runs/m8_agent_v3 --selectors agent --targets syn --seeds 10-19 --workers 4

## 2. The masked ablation

**The cause is narrower than "explore returns nothing" (H82/H83).** From the `rounds.jsonl` of the 15
finished masked campaigns:

- The arm is **bimodal**: 6 campaigns work (81–92%), 9 collapse (16–43%). The collapsed ones end with 0
  live hypotheses and 0 registrations.
- **Masked hypotheses cover 1 drug pair** ("registered hN: 1 drug pairs, 1 predictions frozen" is the
  common message), against 4–6 pairs in `agent`. With the 5-line rule, a 1-pair scope is used up in one
  round, so code sets it aside as exhausted the next round (`exhausted_set_aside`).
- When the pool is empty, explore answers with nothing (121 empty explore answers in 315 masked rounds)
  or with an invalid registration ("no drug in the screen targets 'MAPK1'", unknown lineage). The empty
  pool is then absorbing: `agent_masked__inh__s0` has 0 live from round 14 to 20.
- **The stale rule (D-22) is not the cause:** collapsed campaigns have 0 `stale_set_aside` events. The v2
  check's 91% was one seed (s0) of a bimodal arm.
- Mechanism: without names, the model scopes hypotheses by the drug codes it sees, not by a target class.
  Targets are still visible, so it could scope by class, but it doesn't.

**So the planned fix (one explore retry when nothing is live) is necessary but probably not enough.** A
retry that again registers a 1-pair hypothesis buys one round. Suggested fix, all on the empty or thin
pool path only:

1. When fewer than `ceil(slots / max_picks_per_hypothesis)` hypotheses are live after explore, make one
   retry call. Give it the open-pair index (top open pairs of the shortlist, with IDs and their visible
   targets, as H77 did for assemble) and state the arithmetic: "a hypothesis with 1 drug pair can supply
   at most 5 lines and is used up in one round".
2. In the invalid-registration message, list the targets that do occur in the screen (the "no drug
   targets 'MAPK1'" refusal currently gives the model nothing to fix it with).
3. Optional: code-side minimum scope (refuse a 1-pair registration while open pairs exist). This is
   stronger, but it changes the ablation's semantics more. Decide it as a design choice, and log it.

**Gate:** a 20-round check on 4 campaigns that collapsed (`syn` s0, s2, s4; `inh` s0). Pass: H8 ≥ 83%,
no round after round 3 with 0 live hypotheses, clean scan. Judge from capacity only (D-21 rule).

**Comparability.** Every fix changes the prompt digest, so fixed `masked` and v3 `agent` come from
different code. Make that difference provably irrelevant: **replay the 20 v3 `agent` synergy campaigns
(seeds 0–19, after step 1) from the LLM cache under the fixed code.** If every pick is identical, the fix
never fired for them, and the `agent` vs fixed-`masked` contrast is valid. If some campaign diverges,
rerun `agent` synergy on the new code for the masked contrast only (about $17). Report v3 masked in an
appendix, as the record of a failed arm with its per-campaign H8 shares.

Note on cost: masked's $0.51 per campaign is low because it collapsed. Don't report it as a cost
advantage. Expect about $0.85 once it works.

## 3. LLM fills all 16 slots (k = 0)

**This is a new experiment, not a fix.** O-12 / D-15 chose k = 8 from baseline-only evidence. The memory
rule "never tune from agent results" applies here. Changing k after seeing v3 must be framed and
pre-registered as a separate question: **"can the LLM replace the acquisition function, given the GP's
shortlist?"** v3 (k = 8) stays the primary confirmatory result. Write the rationale down before any v3
contrast is computed.

**What it buys and costs (exp6 linearity):** the no-skill cost per random slot is flat (1.5–1.9 `capped3`
per slot per campaign), so at k = 0 a no-skill LLM loses about 30–35% vs `bo_ucb`. Any real skill effect
doubles relative to k = 8 at the same noise, so power is better **if** the LLM has skill. It is a riskier
bet on flash-lite, which is why O-12 rejected k = 4. Run `standin_k0` on seeds 0–39 first ($0) to measure
the no-skill bar.

**What has to change for the LLM to actually fill 16** (measured at k = 8, `agent` arm):

| Constraint | Now | At 16 slots |
|:--|:--|:--|
| Capacity, rounds 1–3 | 6.4 / 7.9 / 8.0 of 8 (live 2 / 4 / 5) | Round 1 with 2 live × 6 picks = 12 max: below 16 by construction |
| `max_picks_per_hypothesis` | 6 | Needs ≥ 3 fully open hypotheses every round. Keep 6 (concentration); raise explore's round-1 ask instead |
| 5-line rule | 8 picks per round | Scopes are used up about twice as fast: more `exhausted_set_aside`, more stale cycling, `max_live` 20 reached sooner (H81 again) |
| Analyses | file about 8 results per round | about 16: more calls and input tokens |
| `calls_round` 40 | above the structural maximum of 39 at 8 slots | **recompute the structural maximum (H12) at 16**; a cap hit is a `bo_ucb` fallback |
| H8 bar | 83% of 8 | 83% of 16 = 13.3 picks per round |

Fixes, config-gated (`min_model_slots: 0` plus a flag), so k = 8 behaviour is unchanged (replay-verified
as in §2):

1. Explore states the target ("live hypotheses must supply 16 picks this round; capacity now N"). Use the
   empty or thin pool retry from §2 for all arms when capacity < slots.
2. Assemble: the code-issued open-pair IDs (H77) are already there; check the repair call can fill
   up to 16.
3. Recompute the call cap; keep the $ caps (flash-lite $6 per campaign is still about 4× the expected
   cost).
4. The `bo_ucb` top-up for refused slots stays. It bounds the downside, and H8 measures how much of the
   batch the LLM really chose.

**Gate:** 4-campaign check (four variants or `agent` × 4 seeds, synergy). Pass: H8 ≥ 83% of 16, 0
fallbacks, call cap never hit.

## 4. Gemini hydrogen

**Model choice probably matters most**, because flash-lite is a lower bound. But the F-2 checklist is
unfinished, and the current caps would break a hydrogen run.

- **Cost.** Measured tokens per `agent` campaign: 2.50 M input, 57 k output. **Input is 90%+ of the
  cost.** At the table's hydrogen price ($1.50 / $7.50; a 2026-11-29 proposal, never checked against
  billing) that is **$4.2–4.5 per campaign at k = 8** before hidden reasoning tokens, and about $6–8 at
  k = 0. Because input dominates, hidden reasoning output matters less than for flash-lite. What would
  matter is implicit prompt caching (`CACHE_READ_SHARE` 0.25 is unverified; the logged USD is within 6%
  of the uncached recompute, so little caching happens now).
- **The $6 per-campaign cap will bind** on a few campaigns at k = 8, and on most at k = 0. A cap hit is a
  silent `bo_ucb` fallback. Set the caps from the calibration campaign (the original M6-3 proposal was
  $25 / $2.50 per round). The caps are in the settings hash, so this is a new experiment anyway.
- **Time.** Unknown. Assume 2–3× flash-lite latency (30–45 min per campaign), and lower paid-tier rate
  limits: look them up and set `COMBO_LLM_RPM` if needed (H69 limiter).
- **Checklist (F-2):** (a) memory/leak probe on hydrogen (it knows more drugs, so masking is weaker);
  (b) one calibration campaign: temperature 0 accepted, schema compliance, real cost vs billing console,
  `reasoning_effort` default (O-9 found flash-lite stops answering at `low`; re-measure); (c) price table
  and caps; (d) cold LLM cache; (e) pilot criteria (H8, fallbacks, scan, replay).
- **Scope.** `agent` synergy, k = 8, seeds 0–19 (paired with v3 `agent` on the same seeds, and with
  `bo_ucb`). Leave the ablations on hydrogen until the main contrast is in: about $90 vs about $360 for
  the full 80-campaign grid.
- **Don't change k and model at the same time** in one arm: a hydrogen k = 0 result alone can't say which
  change mattered. Either run k = 8 on hydrogen (recommended first) or the full 2×2.

## 5. Comparability and reporting across runs

**Define an experiment as (code digest, model, k).** Within one experiment everything is paired with
`bo_ucb` on the same seeds. `bo_ucb` is deterministic per seed (exp6 reproduced `m4_gp_main`), so one
baseline serves every experiment.

| Experiment | Folder | Comparable with v3 how |
|:--|:--|:--|
| E1 = v3, k = 8, flash-lite, seeds 0–9 (+ 10–19 from step 1) | `runs/m8_agent_v3` | Is v3 (same digest, poolable) |
| E2 = masked fix, flash-lite | new | Masked contrast valid if the step-2 replay shows the v3 `agent` picks are unchanged |
| E3 = k = 0, flash-lite | new | Own contrast with `bo_ucb`; vs E1 descriptive only |
| E4 = hydrogen, k = 8 | new | Own contrast with `bo_ucb`; vs E1 is a paired same-seed model contrast, descriptive |

**How to report:**

1. **Primary:** E1's confirmatory test (D-25/D-26). Nothing else is confirmatory unless D-27 makes it so
   before the run (suggested: one one-sided test per new experiment vs `bo_ucb`, Holm across E3 and E4).
2. **One forest plot:** per experiment and arm, the paired Δ`capped3` vs `bo_ucb` with bootstrap 95% CI,
   and the H8 share printed beside each row.
3. **Skill above no-skill at the same share:** Δ vs the matched stand-in (`standin_k8` for E1/E2/E4,
   `standin_k0` for E3). This normalizes away the k effect, which a raw cross-k comparison cannot.
4. **Per-pick counterfactual (C1 of the earlier audit):** the hit rate of LLM picks vs the `bo_ucb` picks
   they displaced, per round. It is share-normalized, has about 80–160 paired picks per campaign, and is
   the most comparable number across k and model. Build it before E3/E4 report.
5. **Disclosure:** the attempt history (free tier, `m8_agent`, v2 check, v3, and now E2–E4), what
   triggered each change (capacity, never hits), and that raw hit counts were visible in the console log.

## 6. Other findings while reading

- `m6-decisions.md` has **two D-23 rows** (masked grid decision; M7 scoring). The masked failure is H82
  in HANDOFF §9o and H83 in §9p. Renumber before anything cites them.
- `agent_single_hyp__syn__s3` (82%) and `s4` (76%) also fail H8, so the H8-passing sensitivity analysis
  applies to that arm too, not only to masked.
- Literature in `agent`: 30–50% of searches return 0 papers (`lit 0/all`). `agent` vs `agent_no_lit`
  measures a weak literature tool, so say so when reading that contrast.
- `m8_status.py` reports cost from logs; reconcile with the billing console (HANDOFF step 2) **before**
  pricing hydrogen, since the same `PRICES` mechanism will set hydrogen's caps.
