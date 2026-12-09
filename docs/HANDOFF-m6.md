# Handoff: M6 in progress (Steps 1–7 built and gated without a real LLM; capped grid done; audit 3 fixes; exp6 running; pre-pilot decisions open)

> **Closed 2026-12-09: the project reports its results as they stand.** The v3 grid (`runs/m8_agent_v3`) and its
> M7 and M8 reports are the final results. The k0-hydrogen experiment (§9q, §9r) was not run beyond its plumbing
> round, and H87–H91 stay open as written. Summary: [`../README.md`](../README.md#results-reported-as-is). The
> rest of this page is kept as the record of how the work was done.

| Field | Answer |
|:--|:--|
| **Date** | 2026-11-30 |
| **Milestone / task** | Fixes before M6 (A1, A3, A4, C4, D1, G1, G2); the 10-seed GP baseline grid; M6 agent Steps 0–3; endpoint experiments; the endpoint decision and Step 3b (per-pair rule, new scores) ([`target_design.md`](target_design.md) §8–11) |
| **Branch / PR** | `m6-agent` (from `m2-m5`) |
| **Status** | **Partial.** Update 2026-12-02 (§9s): **everything up to the k0-hydrogen plumbing round is committed** (six commits after `3393ee6`, not pushed); no code changed since §9r, so H87-H91 are still the next work. Update 2026-12-01, late night (§9r): **v3 done (D-25 not shown); the k0-hydrogen plumbing round failed H8 (69%) because critic drops go to `bo_ucb` (H87); fix H87-H91 before the k0 check.** Update 2026-12-01, evening (§9p): **plan audit while `runs/m8_agent_v3` runs; M7 scorer, M8 report, E1–E3 tests and a literature audit built; D-23 to D-25 pre-registered; after the grid run `scripts/m8_after_grid.sh`.** Update 2026-12-01, 14:50 PST (§9o): **the full grid is running on `runs/m8_agent_v3`** (80 campaigns, started 14:31; `stale_rounds: 3`, D-22). Seed 0 synergy: three variants pass H8 (86-98%); **`agent_masked` fails (34%, H82)**, accepted for this grid (D-23): report it with per-campaign H8 shares and an H8-passing sensitivity analysis. Do not edit `src/` while it runs. Update 2026-12-01, afternoon (§9o): **the paid grid `runs/m8_agent` was stopped at seed 0 and is abandoned**: the LLM filled only 24-45% of its slots (H77-H78), one literature query looped (H79), and a stale free-tier process wrote into the folder (H80). **`capacity_fixes` built (D-21), tested; next: a 20-round check of 4 campaigns, then the grid on `runs/m8_agent_v2`.** Update 2026-12-01, 13:17 PST: **the full grid is running** (`runs/m8_agent`, 80 campaigns, 4 workers, AI Studio paid key, H71 fix in; literature round v2 PASS). **Do not edit `src/` while it runs** (prompts are read from disk at every render); what to check and what to fix after: **§9n**. Update 2026-12-01, night: **the provider quota is solved: AI Studio paid plan, new key (D-20, H70 resolved)**; 30 parallel requests answered in 1.1 s. Vertex AI support removed; the shared rate limit (H69) is now opt-in, so nothing is paced by default. `runs/m8_agent` (free tier) has rate-limit fallbacks in all 6 started campaigns: **restart the grid on a fresh `--out`** ([`project-notes/llm-provider-followups.md`](project-notes/llm-provider-followups.md)). Update 2026-12-01, midday (§9m): **every pre-pilot question is decided** (D-14 to D-18: `per_expectation` / z 1.0 / inflation 1.07, `min_model_slots: 8`, provider-default reasoning, H8 as a share, no set-aside before 8 results; E1–E3 deferred); H52, H55 fixed; **H68 found and fixed** (the held-out scan missed names at the start of a line; earlier runs rescanned clean); `scripts/m6_pilot_check.py` and `--grid agent_main` built. **Next: one literature plumbing round, then the pilot, then the full grid (§9m).** Update 2026-12-01, evening: **O-9 measured: `low` reasoning collapses the agent (1 of 36 LLM slots); keep the provider default.** The plumbing verdict now includes H8 (v4 PASS, v3 and `low` FAIL). **Next: billing check, the team sets O-6 / O-9 / O-12 / H8, H52 / H55, freeze, commit, pilot.** Update 2026-12-01, later (§9l): **plumbing round v4 passed and met H8** (32 of 36 LLM slots, 89%; capacity 34; $0.028 per round). The plumbing phase is done. **Next: the `low` reasoning round (O-9), the billing-console check, the team sets O-6 / O-9 / O-12 / the H8 share, H52 / H55, freeze the prompts, commit, pilot.** Update 2026-12-01 (§9k): **plumbing round v3 passed** ($0.024 per round); H63–H65 confirmed fixed (7 observations filed, 0 invalid registrations); H66 fixed; **H67 open: the live hypotheses could supply only 5 / 9 / 3 of 12 LLM picks** (the model filled all of it), so H8 would fail. **Next: plumbing round v4, then H67 / O-6 / O-9 / O-12 / H8 for the team, then the pilot.** Update 2026-12-01 (late night, §9j): **plumbing round v2 passed** ($0.036 per round); the audit of it found and fixed H63 (stale repair index), **H64 (v2 filed no LLM observation, v1 only 8 of 24: `content` missing)** and H65; unit 470 passed / 37 skipped. **Next: plumbing round v3 (the prompts changed), the `low` rerun (O-9), the team sets O-6/O-9/O-12, then the pilot.** Update 2026-12-01 (night, §9i): **the plumbing round passed** ($0.042 per round); four defects it exposed are fixed (H59–H62, `plumbing_fixes`); O-12 recommendation revised to 8. **Next: plumbing round v2, the team sets O-6/O-9/O-12, then the pilot.** Update 2026-12-01 (evening, §9h): **experiment 6 done** (no-skill loss on `capped3` under the rule: −27 / −14 / −8% for k = 4 / 8 / 12; 20 seeds give 80% power for +20%); **H56 measured** (shortlist picks calibrated like `bo_ucb` picks); **the paid plumbing round has not reached the provider yet** (sandbox; $0 spent; run it from a normal terminal, §9h); unit suite 459 passed / 37 skipped. **Next: plumbing round, then the team sets O-6, O-9, O-12, then the pilot.** Update 2026-12-01 (morning, audit 3, §9g): **the capped grid finished (100/100) and every after-grid check passed** (skeleton gate 352/352 identical, unit 445 passed / 37 skipped, real-data 205 / 1, FakeLLM real-data dry run clean for all four variants); **the runner patch is applied** (one `bo_ucb` seed rerun: 352/352 identical); an independent audit found no leak and no fairness break, and **4 defects were fixed** (H48 per-pick chance, H49 critic revision, H50 reworded set-aside hypothesis, H51 settings digest), 4 left open (H52, H54–H56); **experiment 6 (no-skill stand-ins under the rule, for O-12 and F-1) is running** in `runs/endpoint_cap5`. **Next: commit (team), restart exp6 with 4 workers, decide O-1, O-4, O-6–O-14, E1–E3, one paid call, then the pilot.** Earlier, 2026-12-01 (01:40, audit 2): an independent audit of Steps 5–7 found and fixed 5 defects (H39–H43; the worst: a schema retry replayed its own failure from the cache, H41; an LLM observation could overwrite a code verdict, H40) and logged 4 open minor ones (H44–H47); options for O-6 (`per_expectation`), H30 (chance rates per expectation) and O-10 (`literature_needs_pmid`) are built; the runner changes H14/H26/H36 are a tested patch waiting for the grid; **what to run when the grid ends is §9f** (`scripts/m6_after_grid.sh`). Earlier, 2026-12-01 (01:00): **Steps 6 (safety) and 7 (variants) are built and gated on a scripted provider and FakeLLM** (§9e); no real call has been made. Two bugs found and fixed on the way (H31 a refused label read became a quiet fallback; H32 `agent_single_hyp` got no feedback). Earlier on 2026-12-01: **Step 5 (the LLM round) is built and gated on FakeLLM** (`mode: llm`; §9c). The capped baseline grid `runs/m4_gp_cap5` is **running** (51/100 at 00:23, no errors, about 02:10 to finish; code pinned, H18, and the baseline modules still byte-identical to the pin). **Next: when the grid ends, §9c; decide O-6, O-7, O-8 before the prompts are frozen; then Step 6.** |
| **Committed?** | Steps 0–3 and the endpoint experiments: `e5cc2a4`. Step 3b to experiment 6, decisions D-6 to D-13, the first plumbing report, guides and explainers: `3567c41`..`5afe71d` (2026-12-01). **Everything since (plumbing rounds v2-v4, D-14 to D-26, the capacity fixes, the code the v3 grid ran, M7/M8 and their reports, the k0-hydrogen build, H59-H91 in the docs, new explainers and audits): committed 2026-12-02 on `m6-agent` with `scripts/commit_m6.sh` (six commits after `3393ee6`, not pushed; §9s).** Not in git by design: `runs/`, `data/`, `data_cache/` (including the LLM answer cache), `.env` |
| **Read first** | this page (**§9r: the latest state and the order of work**; §9s: how to commit; §9q: the k0-hydrogen commands; §9i: the plumbing rounds; §9f: the audit of 2026-12-01 and the order of work after the grid**; §9d: every open item) → [`project-notes/m6-decisions.md`](project-notes/m6-decisions.md) (the decisions, what is deferred and what is open) → [`project-notes/m6-agent.md`](project-notes/m6-agent.md) (plan, status, corrections) → [`project-notes/known-issues.md`](project-notes/known-issues.md) (rules, section H) |

## 1. Goal of this piece of work

Build the M6 agent on top of M2–M5 in gated steps, each proven against `bo_ucb` before the next,
and make sure the comparison the agent will be judged on (design §11) can actually detect a
difference.

## 2. What was done

| Item | Where | Verified how |
|:--|:--|:--|
| **Fixes A1, A3, A4, C4, D1, G1, G2** (A2 left open by decision) | `lab/oracle.py`, `lab/outcomes.py`, `tools/probes.py`, `eval/leak_scan.py`, `models/gp.py`, `models/calibrate.py`, `selectors/baselines.py`, `eval/runner.py`, `eval/metrics.py` | unit 224 passed; real data 131 passed; GP calibration gate PASS (`artifacts/m3/gp_calibration.md`) |
| **GP baseline grid, 10 seeds** (5 selectors × 2 targets, after C4/D1) | `runs/m4_gp_main` (not in git); report copy [`artifacts/m4/gp_main_report.md`](../artifacts/m4/gp_main_report.md) | 100/100 campaigns; M4 gate PASS on both targets |
| **M6 Step 1:** skeleton `AgentSelector` (= `bo_ucb`), `--agent-config`, settings digest, `.agent/` artifacts, `agent_pilot` grid | `selectors/agent/{config,selector}.py`, `selectors/baselines.py`, `eval/runner.py`, `configs/agent_*.yaml` | synthetic world: agent == `bo_ucb` row for row; real seed 0: all 352 reveals identical |
| **M6 Step 2:** shortlist (300 rows, per-pair cap) and surprise flags | `selectors/agent/{shortlist,surprises,assemble}.py` | unit gate; real seed 0 still identical to `bo_ucb` |
| **M6 Step 3:** `query_model`, `resolve`, `get_history`; held-out lines hidden (A5); reveal-aware leak scan with held-out check | `tools/campaign.py`, `tools/{store,registry,omics,probes}.py`, `eval/leak_scan.py` | 100 random real-data tool calls scan clean; a planted leak is caught |
| **Endpoint experiments** (5 baseline-only experiments, 254 jobs, 300 campaigns) | `experiments/`, `selectors/experimental.py`, `models/gp.py` (`extra_terms`, off by default) | preflight reproduces `m4_gp_main`; 0 failed; report [`artifacts/endpoint_exp/report.md`](../artifacts/endpoint_exp/report.md) |
| **Plan review** of Steps 4–8 | [`project-notes/known-issues.md`](project-notes/known-issues.md) H1–H8 | 8 findings, each assigned to a step |
| Gate scripts | `scripts/m6_gate.sh`, `scripts/compare_reveals.py` | rerun 2026-11-30: agent seed 0 == `bo_ucb` seed 0 (352 reveals, rounds file) |
| **Second plan review** (2026-11-30) | [`project-notes/known-issues.md`](project-notes/known-issues.md) H9–H17 | the endpoint metrics independently recomputed from all 300 reveals files (exact); `capped3` vs plain `bo_ucb` shown to reward not sweeping (`bo_ucb_cap5` +40%, 9 of 10 seeds) |
| **Endpoint decision recorded** (team, 2026-11-30) | [`project-notes/m6-decisions.md`](project-notes/m6-decisions.md), `target_design.md` §11–13 | `capped3` → confirmed pairs → all hits; at most 5 lines per drug pair for every strategy; 10 seeds and flash-lite for now; kernel unchanged |
| **Step 3b:** the per-pair rule in the oracle, every selector and the runner (default 5); `capped3`/confirmed in the metrics; one hit rule (`>=`); the agent's shortlist and tools state the rule; prompt/schema hash in agent settings; `agent_report.yaml` → flash-lite | `lab/oracle.py`, `selectors/{base,baselines,experimental}.py`, `eval/{runner,metrics}.py`, `selectors/agent/{shortlist,config}.py`, `tools/campaign.py` | unit 332 passed / 36 skipped (`tests/test_pair_rule.py`, 31 new); real data 153 passed / 1 skipped; **real seed 0: capped `bo_ucb`/`greedy` == `bo_ucb_cap5`/`greedy_cap5` (352 reveals identical), `capped3` 110/119 and confirmed 32/37 equal the endpoint metrics** |
| **Step 4:** memory (hypotheses, observations, code verdicts on two bases, frozen per-pair predictions); verdict replay | `selectors/agent/{records,verdicts,memory}.py`, `scripts/verdict_replay.py`, `artifacts/m6/verdict_replay_m4_gp_main.md` | `tests/test_agent_memory.py` (44); replay on `m4_gp_main`: residual at z0 = 1 gives 17 / 18 / 65% (supports / refutes / neutral); the GP's sd(z) is 1.26 on picked rows (H19) |
| **Third plan audit** (2026-12-01) | [`project-notes/known-issues.md`](project-notes/known-issues.md) H24–H30; [`project-notes/audits/m6-audit-2026-12-01.md`](project-notes/audits/m6-audit-2026-12-01.md) | each Step 0–4 item checked against the code; stale plan text corrected; the residual verdict shown to ignore the expectation for `hit` (H24); picks outside a hypothesis' scope found in the toy run (H25) |
| **Step 6:** provider with temperature 0 in request and cache key (E4), schema content in the cache key and an explicit cache file outside run folders (H13), call log with cache keys and template hashes, prompt leak scan (`eval/agent_scan.py`), label access stops the campaign (H31), literature backend required (H29), `configs/agent_pilot.yaml` | `selectors/agent/{llm,selector,round}.py`, `eval/agent_scan.py`, `configs/agent_pilot.yaml`, `tests/test_agent_safety.py` | 7 passed: cache replay of a whole toy campaign = 0 calls and identical picks; rogue label read stops the campaign; planted leak caught in a prompt and a tool output |
| **Step 7:** `agent_masked` (codes at the source, H33; neutral schemas H15; mask-aware scan H4), `agent_no_lit`, `agent_single_hyp` (feedback fix H32) | `selectors/agent/{masking,memory,round,selector}.py`, `tools/{store,omics,campaign}.py`, prompts, `tests/test_agent_variants.py` | 8 passed: a FakeLLM campaign per variant; masked text shows no real name; planted masked value caught (the plain scanner misses it) |
| **Step 5:** the LLM round on FakeLLM (`mode: llm`): seven stages, analyses one after another, assembly with the H7 top-up and the scope rule, stage schemas, prompts v1, price table and cost meter, fallback with memory restore, noise std saved (P4), call cap 40 (H12) | `selectors/agent/{round,assemble,schemas,llm,selector,surprises,config}.py`, `selectors/agent/prompts/`, `configs/agent_*.yaml` (`calls_round`), `tests/test_agent_round.py` | 18 passed (synthetic world, toy store, FakeLLM): top-up = `bo_ucb` with and without the rule; toy campaign end to end; one broken answer → one fallback round; all rounds capped = the `bo_ucb` campaign; identical replay; rule holds. Agent and guard suites 178 passed, 6 skipped. **Not yet run on real data** |
| **Audit 2 of Steps 5–7** (2026-12-01, while the grid ran) | `selectors/agent/{round,memory,verdicts,config}.py`, `prompts/{system,exploit,analysis}_v1*`, `scripts/{verdict_replay.py,m6_fake_real.py,m6_after_grid.sh}`, `tests/test_agent_audit_fixes.py` | 18 new tests pass; agent, guard and tool suites 194 passed, 6 skipped; frozen baseline modules still byte-identical to `runs/m4_gp_cap5/code.diff`; runner patch: 6 new tests + the touched suites pass in a copy of the tree |

## 3. Decisions taken

| # | Decision | Alternatives | Why | Decided by |
|:-:|:--|:--|:--|:--|
| M6-1 | Batch 16, budget 320, seed set 32 kept "for now" | sweep first ([`open-parameters.md`](project-notes/open-parameters.md)) | unblock M6; change only from baseline-only sweeps, never from agent results | team, 2026-11-29 |
| M6-2 | SHELDON as a library (State, LLM, FakeLLM, Budget, prompt format); our runner is the loop | SHELDON's own loop | our oracle, budget and leakage rules must own the loop | team, 2026-11-29 |
| M6-3 | `gemini-3.5-flash-lite` for development, `gemini-4-hydrogen` for reported results; caps $6 / $25 per campaign, $0.60 / $2.50 per round, pilot $40 | one model | cost; the pilot replaces estimates with measured cost | team, 2026-11-29 |
| M6-4 | Held-out lines hidden from the agent (A5) | show and document | design §9: predictions frozen before held-out lines are looked at | team, 2026-11-29 |
| M6-5 | Pilot on the NCI-ALMANAC pool, not OncoPolyPharmacology | — | OncoPolyPharmacology was deferred in M1 (no Bliss/CSS) | team, 2026-11-29 |
| M6-6 | Agent names in `AGENT_SELECTORS`, not `SELECTORS` | lazy factories in `SELECTORS` | `tests/test_m4.py` loops over `SELECTORS`; the LLM agent can't run there | built in Step 1 |
| M6-7 | Shortlist caps 10 lines per pair in its UCB/std sections | uncapped | uncapped top 200 covered only 7 pairs on real data | built in Step 2 |

## 4. Results and key numbers

| Quantity | Value | Source |
|:--|--:|:--|
| Synergy hits @320, seeds 0–9: `greedy` / `bo_qei` / `bo_ucb` / `random` | 123.8 / 118.6 / 118.1 / 16.2 | `artifacts/m4/gp_main_report.md` |
| … distinct hit pairs | 15.0 / 15.4 / 31.8 / 16.0 | same |
| Killing hits @320, seeds 0–9: `bo_ucb` / `bo_qei` / `greedy` / `random` | 232.5 / 226.9 / 204.5 / 17.0 | same |
| Synergy hits @320 over **40 seeds**: `bo_ucb` / `greedy` / `random` | 102.5 ± 56 / 106.4 ± 62 / 15.6 ± 3.5 | `artifacts/endpoint_exp/report.md` §1 |
| `bo_ucb` beats `greedy` on raw hits | 23 of 40 seeds (p = 0.54) | [`endpoint-experiments.md`](project-notes/endpoint-experiments.md) §3 |
| Model-free sweeper as % of `bo_ucb`: hits / `capped3` / confirmed | 67% / 27% / 29% | report §2 |
| Seeds for 80% power to detect +20% (`capped3`) | 30–40 | report §3 |
| GP calibration gate (80% coverage, sanity split): syn / inh | 0.858 / 0.819 (PASS) | `artifacts/m3/gp_calibration.md` |
| Under the 5-line rule, synergy seed 0: `bo_ucb` / `greedy` hits, `capped3`, confirmed pairs | 143 / 149, 110 / 119, 32 / 37 (plain `bo_ucb` seed 0: 238 hits) | real-data gate, 2026-11-30; full 10-seed numbers come from `runs/m4_gp_cap5` |
| Surprises on real seed 0 (\|z\| > 2) | 28 of 304 results (9%; about 5% if calibrated) | Step 2 gate, one seed |

## 5. Caveats and known problems

- **H1 is decided** (2026-11-30, [`project-notes/m6-decisions.md`](project-notes/m6-decisions.md)): `capped3`, then
  confirmed pairs, then all hits, under the 5-lines-per-pair rule for every strategy.
- **Step 5 is gated on FakeLLM only.** No real model has run the round, the prompts are
  provisional (O-6, O-7, O-8), no literature backend is wired (H29), and the agent doesn't know how
  many rounds are left (H26). Nothing about the agent's quality is known yet.
- **The prompts count as frozen when the pilot starts** (they are hashed into its settings). Any
  edit after that needs a new `prompt_version` and new schema names (`...V2`, H13).
- **A2 is still open:** `run_python` can reach the labels. Never offer it in scored runs.
- **The plan for Steps 4–8 has known problems** (H2–H8). Each is assigned to the step that must fix it.
- **Baseline numbers made before 2026-11-29 are out of date** (C4, D1). Use `runs/m4_gp_main`
  (seeds 0–9) or the endpoint experiments (seeds 0–39, synergy).
- **Seeds 0–9 were lucky** for raw synergy hits (118 vs 97 on seeds 10–39). Don't quote the 10-seed
  synergy hit numbers as typical.
- The surprise rate (9% vs about 5%) suggests the GP is mildly overconfident on the rows it picks;
  one seed only.
- The M1 caveats still apply: SR's expression is imputed; SNB-19, NCI-H322M and HL-60(TB) mutations
  come from parent lines; report synergy with and without the low-kill hits (decision 20).

## 6. How to reproduce

### 6.0 What to run now (2026-11-30): the capped baseline grid and the skeleton gate

The 5-lines-per-pair rule changes every selector's picks, so the comparator has to be rerun under
it. No LLM, no API cost. Run from the repo root in a normal terminal: sandboxed shells can block
worker processes.

```bash
# 1. The capped baseline grid: 5 selectors x 2 targets x seeds 0-9 = 100 campaigns,
#    about 3 h on 4 workers (about 8.5 min per model-based campaign). The rule (5) is the default.
caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid main --workers 4 \
    --out runs/m4_gp_cap5 > runs/m4_gp_cap5.console.log 2>&1 &

# 2. When it has finished: the report (pre-registered scores first), and a copy for git
.venv/bin/python -m combo_agent.eval.metrics runs/m4_gp_cap5
cp runs/m4_gp_cap5/report.md artifacts/m4/gp_cap5_report.md

# 3. The skeleton gate under the rule: agent seed 0 == capped bo_ucb seed 0 (4-13 min)
PY=.venv/bin/python scripts/m6_gate.sh runs/m6_gate_cap5 runs/m4_gp_cap5
```

**Monitoring the grid:**

| What | Command |
|:--|:--|
| Campaigns finished, out of 100 | `ls runs/m4_gp_cap5/runs/*.reveals.parquet 2>/dev/null \| wc -l` |
| One line per finished campaign (`done <run_id> in <s>: hits …`) | `tail -f runs/m4_gp_cap5.console.log` |
| Any error | `grep -nE "Traceback\|Error" runs/m4_gp_cap5.console.log` |
| Still running? | `pgrep -fl combo_agent.eval.runner` |
| The rule it runs under | `grep max_lines_per_pair runs/m4_gp_cap5/manifest.json` (5) |
| Report from what has finished so far | `.venv/bin/python -m combo_agent.eval.metrics runs/m4_gp_cap5` (any time) |
| Stop | `pkill -f combo_agent.eval.runner` (finished campaigns are kept) |
| Resume | rerun command 1 unchanged: finished campaigns are skipped. Don't change code between resumes: baseline campaigns are skipped without a settings check (D3). A different `--max-lines-per-pair` is refused |

Nothing else needs rerunning.
- `runs/m4_gp_main` (no rule) stays as an uncapped reference.
- The endpoint experiments stay valid as the evidence behind the decision. Their campaigns build
  specs without a rule, and their preflight still reproduces `runs/m4_gp_main`.
- Rerunning the stand-ins under the rule (F-1) needs a small option in `experiments/endpoint.py`
  first.

### 6.1 Earlier runs

Data: `m1-data-v1` and `m2m5-addon-v1` as in [`HANDOFF-m2-m5.md`](HANDOFF-m2-m5.md) §6. No new data
bundle: none of this changed a data file. `runs/` isn't in git; the reports are copied into
`artifacts/`.

```bash
uv sync
uv run pytest -q                                         # unit: 301 passed, 36 skipped

# 10-seed GP baseline grid (about 8.5 min per model-based campaign: about 3 h on 4 workers;
# resumable; a fresh --out per code version)
uv run python -m combo_agent.eval.runner --grid main --workers 4 --out runs/m4_gp_main
uv run python -m combo_agent.eval.metrics runs/m4_gp_main  # -> runs/m4_gp_main/report.md

# M6 skeleton gate: agent seed 0 == bo_ucb seed 0 (needs a reference grid from the same code)
scripts/m6_gate.sh runs/m6_gate runs/m4_gp_main

# endpoint experiments (about 5 h on 4 workers; needs runs/m4_gp_main)
caffeinate -i nohup .venv/bin/python -m combo_agent.experiments.endpoint run \
    --out runs/endpoint_exp --workers 4 > runs/endpoint_exp.console.log 2>&1 &
.venv/bin/python -m combo_agent.experiments.endpoint status  --out runs/endpoint_exp
.venv/bin/python -m combo_agent.experiments.endpoint analyze --out runs/endpoint_exp
```

Notes:
- The runner refuses to resume an agent campaign whose settings differ (D3, agent runs only);
  baseline campaigns are still skipped without a check, so give every code version its own `--out`.
- Sandboxed shells may block uv's cache or worker processes; run long jobs in a normal terminal, or
  use the venv directly (`PY=.venv/bin/python scripts/m6_gate.sh`).

## 7. Tests

- **Unit** (no data, no key): `uv run pytest -q` → **375 passed, 37 skipped** (2026-11-30 late,
  with Step 4; `tests/test_agent_memory.py` is new; before it: 332 / 36).
- **Step 5** (2026-12-01; synthetic and FakeLLM, run while the grid ran): `tests/test_agent_round.py`
  18 passed; with `test_agent_{skeleton,shortlist,tools,memory}.py`, `test_pair_rule.py`,
  `test_label_access.py`, `test_outcome_guard.py`, `test_tools.py`: 178 passed, 6 skipped. The full
  unit suite (expect 393 passed, 37 skipped) and the real-data suites were **not** rerun: §9c step 4.
- **Real data, agent and guards** (both bundles installed, no key):

  ```bash
  COMBO_INTEGRATION=1 COMBO_OFFLINE=1 uv run pytest -q tests/test_agent_skeleton.py \
    tests/test_agent_shortlist.py tests/test_agent_tools.py tests/test_label_access.py \
    tests/test_outcome_guard.py tests/test_endpoint_experiments.py
  ```

  Expect 95 passed, plus 1 more where worker processes are allowed (2026-11-30: 95 passed, 1 skipped
  in a sandboxed shell). With `tests/test_oracle.py tests/test_m4.py` added: 153 passed, 1 skipped
  (after the per-pair rule).

- The M2–M5 real-data set and the M1 rebuild tests are as in [`HANDOFF-m2-m5.md`](HANDOFF-m2-m5.md) §7.
- `tests/test_label_access.py` allowlists every file that names an outcome file. New this round:
  `scripts/compare_reveals.py` (reads finished campaigns' reveals for the gate; never run during a
  campaign). Review any further addition.

## 8. Decisions of 2026-11-30, and what is still open

**Decided (team):**
- scores in order: `capped3` (primary), confirmed hit pairs (secondary), all hits (tertiary);
- game rule: **at most 5 cell lines per drug pair** for every strategy;
- **10 seeds** and **`gemini-3.5-flash-lite` for the full runs, for now** (raising both is flagged
  for later);
- kernel unchanged.

Details, the items deliberately left unchanged, the flagged-for-later register (F-1 to F-5) and the
open questions with their defaults (O-1 to O-5): [`project-notes/m6-decisions.md`](project-notes/m6-decisions.md).
Recorded in `target_design.md` §11–13.

The table below is the question list as it stood before the decision, kept for the record.

### Before the decision

| Question | Options | Recommendation |
|:--|:--|:--|
| **Primary synergy endpoint (H1)** | raw hits / `capped3` / distinct / confirmed | **`capped3` primary, confirmed hit pairs secondary**; raw hits and distinct descriptive only |
| Seed count for agent comparisons | 10 / 20 / 30 / 40 | **40** (30 at least) on synergy; decide the M8 budget with it (up to $1,000 per agent variant at the $25 cap) |
| Per-pair cap as a campaign rule | none / 5 lines per pair for every strategy | **Consider 5**: +45% distinct, +35% confirmed, half the noise for `bo_ucb`. If adopted: rerun the baselines with the cap ($0, about 5 h) and enforce it in the agent's assembly |
| Synergy kernel terms | keep / pair+drug | **Keep today's kernel** |
| Ablations on both targets or synergy only | both / synergy only | decide after the pilot's measured cost |

Write the outcome into `target_design.md` §11/§13 and the CHANGELOG **before** the Step 5 prompts.

## 9. Next steps

Status as of 2026-11-30 evening. Details per step: [`project-notes/m6-agent.md`](project-notes/m6-agent.md) §3;
issue IDs: [`project-notes/known-issues.md`](project-notes/known-issues.md); deferred and open
items: [`project-notes/m6-decisions.md`](project-notes/m6-decisions.md) §3–4.

| # | Step | Who / cost | What | Done when |
|:-:|:--|:--|:--|:--|
| 0 | **Commit today's work** | team | Step 3b and Step 4 code, tests, `scripts/verdict_replay.py`, `project-notes/m6-decisions.md`, doc updates (branch `m6-agent`). The running grid's code is pinned in `runs/m4_gp_cap5/code.*` (H18): the Step 3b part of the commit must match `code.diff` | committed |
| 1 | **Capped baseline grid** (🟨 running since 2026-11-30 23:00) | anyone, $0, about 3 h on 4 workers | §6.0: `runs/m4_gp_cap5`, report, copy to `artifacts/m4/gp_cap5_report.md`, then `scripts/m6_gate.sh runs/m6_gate_cap5 runs/m4_gp_cap5`; then `.venv/bin/python scripts/verdict_replay.py runs/m4_gp_cap5 --out artifacts/m6/verdict_replay_m4_gp_cap5.md` (seconds) | 100/100 campaigns; M4 gate passes; skeleton agent == capped `bo_ucb` (352 reveals). The report's capped `bo_ucb` numbers are the bar the agent must beat |
| 2 | ~~Step 4: memory~~ ✅ built 2026-11-30 | build | `records.py`, `verdicts.py`, `memory.py`; skeleton writes `state_rNN.json`; `tests/test_agent_memory.py`; replay on `m4_gp_main` (H19, H20) | round trip, cap, cooldown, provisional-can't-refute, invalid rule: tested. Neutral share at z0 = 1 (residual): 65% on 3,200 `bo_ucb` picks ([`artifacts/m6/verdict_replay_m4_gp_main.md`](../artifacts/m6/verdict_replay_m4_gp_main.md)) |
| 2b | **Decide O-6** | team | which verdict basis drives exploit (default `residual`) and `verdict_z` (default 1.0); optionally rescale σ by the replay's sd(z) (H19). Baseline-only evidence: the replay on `m4_gp_main`, and on `m4_gp_cap5` when it has finished | written into `m6-decisions.md` **before the Step 5 prompts are frozen** (§9b) |
| 3 | E1–E3 (independent) | a second person | leakage-filter spellings, pair-and-line gate positives and hard negatives, `tests/test_leakage.py` | tests pass; gate set re-run |
| 4 | ~~Step 5: the LLM round on `FakeLLM`~~ ✅ built 2026-12-01 | build | §9c; [`project-notes/m6-agent.md`](project-notes/m6-agent.md) Step 5 "Built" | toy campaign end to end; every LLM pick cites a live hypothesis covering it; one scripted failure → one fallback round; identical replay (`tests/test_agent_round.py`, 18 passed) |
| 5 | **Step 6: safety** | build | `AgentBackend`/`AgentLLM` (temperature 0, E4); flash-lite price table; `CostMeter` with a call cap above the structural maximum (H12); `llm_calls.jsonl`; leak scan over prompts; `SHELDON_CACHE` set, outside `*.agent/` (H13); close E7, E9, C13, D2–D4 | rogue read stopped; planted leak caught in tools and prompts; cache replay sends no calls |
| 6 | **Step 7: variants** | build | `no_lit`, `single_hyp`, `masked`; mask-aware leak scan (H4); neutral schema examples in masked runs (H15) | `FakeLLM` campaign per variant; planted masked leak caught |
| 7 | **Decide before the pilot** | team | O-1 hit definition (default: all synergy hits, strict reported alongside; H10); O-4 the M7 scoring set (H17) | written into `m6-decisions.md` |
| 8 | **Step 8: pilot** | flash-lite, cap $40 | 6 campaigns (`agent_pilot`, seeds 0–2, both targets) with the H8 limits; then set `agent_report.yaml` caps from measured cost | the plan's 5 criteria + H8 |
| 9 | M7, then M8 | flash-lite; M8 at 10 seeds about $200–280 (at most $480) | held-out scoring with tertile cuts from selectable lines; the full grid; decide O-2, O-3 before M8 | every number traces to `results.parquet` |
| later | F-1 more seeds, F-2 a stronger model | baseline-only first | F-1: add `--max-lines-per-pair` to `experiments/endpoint.py`, rerun the stand-ins on seeds 10–39 under the rule, redo the power table, then choose 30–40 seeds. F-2: memory probe, calibration campaign, prices and caps on the new model | see `m6-decisions.md` §3 |

## 9b. Step 4 review and Step 5 readiness (2026-11-30, 23:20)

### Is Step 4 finished?

**The code is finished; the gate is not.** Step 4's gate (`m6-agent.md` Step 4) has six items:

| Gate item | Status |
|:--|:--|
| JSON round trip identical | ✅ `tests/test_agent_memory.py` (memory with hypotheses, results, a surprise, literature, a set-aside; ids and cooldown survive a restore) |
| Cap of 20 live, 3-round cooldown, provisional can't refute | ✅ tested |
| Invalid rule rejected | ✅ tested (grammar, gene lists, unknown lineage, a rule constant on the selectable lines, real-data integration test) |
| Neutral-verdict share reported **on capped `bo_ucb` reveals** | 🟨 reported on **uncapped** `runs/m4_gp_main` (10 seeds, 3,200 picks; 65% neutral at z0 = 1). Rerun on `runs/m4_gp_cap5` when the grid finishes (seconds) |
| Verdict basis and margin fixed | ⬜ O-6, a team decision; defaults `residual`, 1.0 |
| Skeleton + memory on real data | ⬜ only on the synthetic world so far; the skeleton gate `scripts/m6_gate.sh runs/m6_gate_cap5 runs/m4_gp_cap5` exercises it (check that `state_r01..r20.json` are written and picks still equal capped `bo_ucb`) |

Tests: full unit suite 375 passed, 37 skipped; agent and per-pair-rule tests 78 passed, 2 skipped
with the memory wired in; memory integration test passes on real data.

### Problems found in the build and the audit

| # | Problem | Effect | What to do |
|:-:|:--|:--|:--|
| P1 | The capped grid was started from an uncommitted tree with no code snapshot (H18) | provenance only; pinned at 23:03 in `runs/m4_gp_cap5/code.*` | commit Step 3b + 4; the Step 3b part must match `code.diff` |
| P2 | **Resolved 2026-11-30 23:40.** A refit run of the verdict replay (seeds 0–2) wrote to the same report path as the 10-seed run | none left | done: the refit's 960 picks match the campaigns' saved pick-time predictions (max \|Δ\| mean 0.005, std 0.001; measured values identical: thread-count float noise), so the replay is faithful. The 10-seed report was regenerated; the refit table is `runs/m4_gp_main/verdict_replay__bo_ucb__syn__refit.reveals.parquet` |
| P3 | The gate asks for a neutral share but sets no pass bar | 65% looks informative, but "informative" was never defined | suggested bar for O-6: neutral below 80% and supports, refutes each at least 10% at the chosen z0 |
| P4 | The selector saves only mean and std at pick time (`BatchPredictions`), not the noise std | in Step 5, absolute verdicts would fall back to the predictive std as margin | Step 5: save the noise std with each pick (agent code only) |
| P5 | Under the residual basis, `expected = hit` and `expected = above_median` are the same test (z ≥ z0) | the LLM's choice between them changes only the absolute verdict | say so in the Step 5 prompt, or drop one expectation; `below_median` picks (negative controls) support when z ≤ −z0 |
| P6 | Residual verdicts have a no-skill base rate of about 1 in 6 each way, and the GP's σ on picked rows is about 26% too small (H19) | a hypothesis can look supported by chance | Step 5 prompts show the base rate; O-6 may rescale σ (baseline-only) |
| P7 | `scripts/verdict_replay.py` was added to the label-access allowlist | it reads finished campaigns' reveals (like `compare_reveals.py`); its per-pick table is written with the guarded `.reveals.parquet` suffix | **review** (agent-builder rule 4) |
| P8 | The replay and the test suite ran during the grid | the grid ran slightly slower (model campaigns ~515 s, vs ~510 s expected); nothing else | keep heavy jobs off the machine until the grid ends |
| P9 | The audit read H1–H17 and the code paths Step 4 touches; it did not re-run the endpoint experiments or recheck the stand-in numbers (−24% for `standin_k4`) | those numbers are taken from the earlier independent recheck | none now |

### Can Step 5 start before the capped grid finishes?

**Yes, as code on `FakeLLM`, under four conditions.** Nothing in Step 5's own gate (a toy campaign,
pick validation, one scripted fallback, an identical replay) needs the grid.

1. **Don't edit any module a baseline worker has loaded** until the grid ends: `eval/runner.py`,
   `eval/diagnostics.py`, `lab/oracle.py`, `lab/outcomes.py`, `models/*`, `selectors/__init__.py`,
   `selectors/base.py`, `selectors/baselines.py`, `data/paths.py`. Running workers keep their imports,
   but a resume after a crash would run the remaining baseline campaigns on new code without a check
   (D3). `tools/` and `selectors/agent/` are safe. Consequences for Step 5:
   - the H7 top-up ("`bo_ucb`'s diverse pick given the picks already made") can't extend
     `baselines.capped_diverse_greedy` now: write it in `assemble.py`, and test that with no LLM picks it
     equals `UCBSelector().select` exactly;
   - the runner's pilot refusal of `mode: ucb` (H14) waits until the grid ends (a few lines).
2. **Commit Step 3b + 4 first**, so Step 5 lands on a known base (P1).
3. **O-6 before the prompts are frozen, not before coding starts.** Build Step 5 with `verdict_basis`
   and `verdict_z` as settings; the prompt text that states the no-skill rate (P6) is filled in once O-6
   is decided. `prompts/*_v1` count as frozen when the pilot starts (they are hashed into its settings).
4. **Keep test runs light while the grid runs:** `FakeLLM` and synthetic tests only; real-data GP
   tests after it ends.

**What does need the grid:** the comparator numbers (`artifacts/m4/gp_cap5_report.md`), the skeleton
gate under the rule (which also checks the memory on real data), the verdict replay on capped reveals,
and so the Step 8 pilot.

## 9c. Step 5 build (2026-12-01) and what to do when the grid ends

### What was built while the grid ran

The LLM round (`selectors/agent/round.py`), batch assembly with the H7 top-up and the new scope rule
(`assemble.py`, H25), stage schemas (`schemas.py`), prompts (`prompts/system_v1.txt` and seven
`*_v1.prompt`), our price table and cost meter (`llm.py`), and `mode: llm` in the selector (results of
LLM picks filed with both verdicts and the saved noise std, fallback with memory restore, persistent
event loop). Details: CHANGELOG 2026-12-01; [`project-notes/m6-agent.md`](project-notes/m6-agent.md)
Step 5. Only agent modules, configs, tests and docs changed; the baseline modules are byte-identical to
`runs/m4_gp_cap5/code.diff` (checked 00:20).

Tests (synthetic and FakeLLM only, as §9b condition 4 asks): `tests/test_agent_round.py` 18 passed;
with the agent, memory, tools, pair-rule, label-access and guard suites, 178 passed, 6 skipped. The
full unit suite and the real-data tests were **not** rerun (they wait for the grid).

### To do when `runs/m4_gp_cap5` has finished (in order)

| # | What | Command / where | Done when |
|:-:|:--|:--|:--|
| 1 | Report and copy | `.venv/bin/python -m combo_agent.eval.metrics runs/m4_gp_cap5`; `cp runs/m4_gp_cap5/report.md artifacts/m4/gp_cap5_report.md` | 100/100; M4 gate passes; capped `bo_ucb` numbers recorded as the bar |
| 2 | Skeleton gate under the rule (also checks the memory and the new noise-std saving on real data) | `PY=.venv/bin/python scripts/m6_gate.sh runs/m6_gate_cap5 runs/m4_gp_cap5` | 352 reveals identical; `state_r01..r20.json` and `state_final.json` written |
| 3 | Verdict replay on capped reveals | `.venv/bin/python scripts/verdict_replay.py runs/m4_gp_cap5 --out artifacts/m6/verdict_replay_m4_gp_cap5.md` | report written; feeds O-6 (H24, H30) |
| 4 | Full unit suite and real-data suite | `uv run pytest -q`; the real-data command in §7 plus `tests/test_agent_round.py` | all pass (expect 393 passed / 37 skipped unit) |
| 5 | Commit (when the team asks) | branch `m6-agent`; Step 3b + Step 4 + Step 5 | the Step 3b part still matches `code.diff` (it does as of 00:20) |
| 6 | Runner and base, now unfrozen: pilot refuses `mode: ucb` (H14); optional `budget_left` on `SelectionContext` for "round r of R" in the prompts (H26) | `eval/runner.py`, `selectors/base.py` | baseline grids reproduce unchanged (rerun one `bo_ucb` seed: 352 reveals identical) |
| 7 | A real-data FakeLLM campaign (one seed, no API cost): prompt sizes, wall time per round (H23), rule and scope refusals on real names | `make` an `agent` with `mode: llm` and a FakeLLM; run_campaign on seed 0 | prompt tokens per stage measured; no fallback |

### Decisions still open before the prompts are frozen (`m6-decisions.md` §4)

- **O-6** verdict basis and margin, with the audit's input H24 (consider `agree` for `hit`) and H30
  (shown no-skill rates from the capped replay).
- **O-7** the scope rule for picks (built as "required", H25).
- **O-8** a failed candidate analysis drops that analysis only (built), not the round (H28).
- Before the pilot, as before: O-1 (hit definition), O-4 (M7 scoring set).

### Step 6 (next build step after the grid)

`AgentBackend`/`AgentLLM` (temperature 0 in request and cache key, E4), `SHELDON_CACHE` outside any
`*.agent/` folder (H13), leak scan over `prompts.jsonl` with the reveal-aware exemption, the literature
backend with E1–E3, E7, E9 (H29), then replace `selector.build_llm`'s refusal. A pilot config
(`mode: llm`) goes with it; `configs/agent_dev.yaml` stays `mode: ucb` for the skeleton gate.

## 9e. Steps 6–7 (2026-12-01, built while the grid ran) and the order of work after it

Details: [`project-notes/m6-agent.md`](project-notes/m6-agent.md) Steps 6 and 7 "Built"; new issues
H31–H38 in [`project-notes/known-issues.md`](project-notes/known-issues.md); new open questions
O-9 to O-12 in [`project-notes/m6-decisions.md`](project-notes/m6-decisions.md). No module a
baseline worker imports was edited (checked against `runs/m4_gp_cap5/code.diff` at 00:40);
`tools/`, `selectors/agent/`, a new `eval/agent_scan.py`, configs, tests and docs only.

Tests run (synthetic, no data, no key, no network): `test_agent_{round,safety,variants}.py` 34 passed;
with `test_agent_{skeleton,shortlist,tools,memory}.py`, `test_pair_rule.py`, `test_label_access.py`,
`test_outcome_guard.py`, `test_tools.py`: all pass (the label-access allowlist gained
`eval/agent_scan.py`, H37, to review). The full unit suite and the real-data suites wait for the grid.

### After `runs/m4_gp_cap5` finishes, in order (no API cost unless marked)

| # | What | Command / where | Done when |
|:-:|:--|:--|:--|
| 1 | Report and copy; the bar to beat | §9c rows 1 | 100/100; M4 gate passes |
| 2 | Skeleton gate under the rule | `PY=.venv/bin/python scripts/m6_gate.sh runs/m6_gate_cap5 runs/m4_gp_cap5` | 352 reveals identical; `state_rNN.json` written |
| 3 | Capped verdict replay → O-6, and the shown no-skill rates per basis and expectation (H30) | `.venv/bin/python scripts/verdict_replay.py runs/m4_gp_cap5 --out artifacts/m6/verdict_replay_m4_gp_cap5.md` | team decides O-6 |
| 4 | Full unit suite and real-data suites | `uv run pytest -q`; §7 real-data command plus `tests/test_agent_{round,safety,variants}.py` | all pass |
| 5 | Runner and base, now unfrozen: pilot refuses `mode: ucb` (H14); `budget_left` → "round r of R" (H26); `LeakScanner.add_terms` (H36); C13 refusals in the oracle log; D2 (code hash in the manifest, untracked files too, H16) | `eval/{runner,leak_scan}.py`, `selectors/base.py`, `lab/oracle.py` | one `bo_ucb` seed rerun reproduces 352 reveals |
| 6 | Real-data FakeLLM campaigns, one seed per variant (incl. `agent_masked` on the 122 real drugs and their synonyms), then `python -m combo_agent.eval.agent_scan` on each folder | a short script (FakeLLM, real store, `runs/m6_fake_real/`) | prompt tokens per stage and wall time per round measured (H23); scans clean; no fallback |
| 7 | Build the literature backend on real data inside `outcome_guard()` (does `LeakageFilter.from_build` read only allowed files?) | `selector.default_literature` | builds; one cached search works offline |
| 8 | **E1–E3** (leakage-filter spellings, gate positives and hard negatives, `tests/test_leakage.py`) | a second person | before any run with literature |
| 9 | **Real calibration call ($, cents; needs the team's OK):** one round of `agent_no_lit` on seed 0 with `configs/agent_pilot.yaml`: Gemini accepts `temperature`, the stage schemas in `json_schema` mode (or SHELDON's json_object fallback), the tool loop with thought signatures, and what a round costs under each O-9 setting | `--grid` not needed: one `run_campaign` with `budget=48` | cost per round recorded; caps checked |
| 10 | Commit (when the team asks) | branch `m6-agent` | Step 3b part still matches `code.diff` |
| 11 | Decisions before the pilot: O-1, O-4, O-6, O-7, O-8, O-9, O-10, O-11, O-12; review H37; H38 (count empty stage answers) | `m6-decisions.md` | written down |
| 12 | Step 8: the pilot | `--grid agent_pilot --agent-config configs/agent_pilot.yaml --out runs/m6_pilot` | the 6 criteria (with H8) |

## 9f. Audit 2 (2026-12-01, 01:00–01:45) and the order of work after the grid

An independent review of the Step 5–7 code, plus a check of the plan against the code. Details:
[`project-notes/known-issues.md`](project-notes/known-issues.md) H39–H47 and rule 12;
[`project-notes/m6-decisions.md`](project-notes/m6-decisions.md) O-6, O-10, O-13. Only agent modules,
scripts, tests and docs were changed (the baseline modules still match `runs/m4_gp_cap5/code.diff`).

**Fixed (agent code, tested in `tests/test_agent_audit_fixes.py`):**

| # | What was wrong | Effect if not fixed |
|:-:|:--|:--|
| H41 | a schema retry re-sent the same request, so the real cache replayed the failed answer | every unparsable answer → a whole bo_ucb round, plus a phantom charged call |
| H40 | an LLM observation with a result's text folded into it and overwrote the code's verdict | "only code judges results" broken; tallies steerable by the LLM |
| H39 | tallies mixed the code's result verdicts with the LLM's own evidence, against a results-only chance rate | the LLM could keep its own hypotheses "above chance" |
| H42 | the memory snapshot shared its events list | a rolled-back round's refusals shown to the model next round |
| H43 | pick refusals never shown; `single_hyp` asked for observations it can't file; a critic revision could drop every LLM pick; the analysis prompt was saved only after the conversation | the model can't learn from refusals; noise in `single_hyp`; silent loss of LLM slots; a prompt unscanned after a failure |
| H38 | empty stage answers were invisible | now `empty_answers` per round in `rounds.jsonl` |

**Built as options, waiting for a decision:** `verdict_basis: per_expectation` (O-6; the 10-seed capped
replay meets the bar on every expectation, recommended), `no_skill_rates` per expectation with each
hypothesis' own chance expectation in the prompt (H30), `literature_needs_pmid` (O-10, recommended
on), "round r of R" (H26, shown once the runner patch is applied).

**Staged patch for the frozen modules** (H14, H26, H36; **applied 2026-12-01**, §9g): `m6-after-grid.patch` (kept outside the repo; the changes are in the tree)
(`selectors/base.py`: `SelectionContext.budget_left`; `eval/runner.py`: the runner fills it, grid
`agent_gate` for the skeleton gate, `--grid agent_pilot` refuses a config that is not `mode: llm`;
`eval/leak_scan.py`: `LeakScanner.add_terms`, used by `eval/agent_scan.py`; `scripts/m6_gate.sh` uses
`agent_gate`; `tests/test_agent_skeleton.py` updated; `tests/test_runner_agent_gates.py` new). Tested in
a copy of the tree; `git apply --check` passes on the current tree.

**When `runs/m4_gp_cap5` has finished, in order** (no API cost unless marked):

| # | What | Command | Done when |
|:-:|:--|:--|:--|
| 1 | Check, report, full verdict replay, skeleton gate, test suites | `scripts/m6_after_grid.sh check report replay gate tests` (or no argument for all, incl. row 4) | 100/100; report copied; replay written; 352 reveals identical; all tests pass. **Check, report and replay done 2026-12-01 01:45** (grid 100/100, no errors; capped `bo_ucb` synergy `capped3` 85.7, confirmed 23.7, hits 99.1 = the endpoint experiments' `bo_ucb_cap5` exactly; [`../artifacts/m4/gp_cap5_report.md`](../artifacts/m4/gp_cap5_report.md), [`../artifacts/m6/verdict_replay_m4_gp_cap5.md`](../artifacts/m6/verdict_replay_m4_gp_cap5.md)) |
| 2 | Commit Step 3b–7 and the audit fixes (when the team asks) | branch `m6-agent`; the baseline modules must still match `code.diff` | committed |
| 3 | Apply the runner patch, then rerun one `bo_ucb` seed | (applied 2026-12-01); `uv run pytest -q tests/test_runner_agent_gates.py tests/test_agent_skeleton.py`; rerun `bo_ucb__syn__s3` into a scratch `--out` and compare with `scripts/compare_reveals.py` | 352 reveals identical to `runs/m4_gp_cap5`; a separate commit |
| 4 | Real-data FakeLLM dry run, one seed per variant, scanned | `scripts/m6_after_grid.sh fake` | `runs/m6_fake_real/fake_real_report.md`: no fallback, scans clean, prompt tokens per stage recorded (H23) |
| 5 | Decide O-6 (recommended `per_expectation`, z0 1.0, rates from row 1's replay), O-10 (recommended on), O-13, and the rest of the pre-pilot list (O-1, O-4, O-7, O-8, O-9, O-11, O-12); review H37 | `m6-decisions.md`; then set them in `configs/agent_pilot.yaml` | written down; the prompts count as frozen from here |
| 6 | E1–E3 (leakage filter) before any run with literature | a second person | tests pass |
| 7 | **One paid calibration round ($, cents; team OK)** | `agent_no_lit`, seed 0, `configs/agent_pilot.yaml`, `budget=48` | temperature accepted, schemas parse, cost per round measured under the O-9 setting |
| 8 | Step 8: the pilot | `--grid agent_pilot --agent-config configs/agent_pilot.yaml --out runs/m6_pilot` | the 6 criteria (H8), with provider fallbacks excluded from the replay check (H47) |

Still open from the review (minor, before the pilot): H44 (observation kind not checked, O-13), H45
(tool exceptions other than `ToolError` unlogged), H46 (token cap ignores provider-cached tokens).

## 9g. Audit 3 and the after-grid work (2026-12-01, morning)

Beginner walkthrough with diagrams: [`explainers/m6-status-explained-2026-12-01.md`](explainers/m6-status-explained-2026-12-01.md) (and `.html`).

**After-grid checks (§9f row 1), all passed:** grid 100/100, no errors, rule 5; report copied
(`artifacts/m4/gp_cap5_report.md`: capped `bo_ucb` synergy `capped3` 85.7, confirmed 23.7, hits 99.1);
capped verdict replay written; skeleton gate 352/352 identical with `state_r01..r20.json` and
`state_final.json`; unit 427 passed / 37 skipped and real-data 205 passed / 1 skipped (before the fixes
below); FakeLLM real-data dry run (`runs/m6_fake_real`): no fallback, scans clean, about 25k prompt
tokens per round (first turns only).

**Done after the grid:**

| # | What | Verified |
|:-:|:--|:--|
| 1 | Runner patch applied (H14, H26, H36) | its tests (49 with the agent suites); `bo_ucb__syn__s3` rerun into `runs/m6_repro_s3`: 352/352 reveals and the rounds file identical to `runs/m4_gp_cap5` |
| 2 | Literature backend on real data (§9e row 7) | `default_literature` builds inside `outcome_guard()` (the leakage filter reads only allowed files) and a cached query returns 8 abstracts offline (2 cache hits, 0 misses) |
| 3 | **Experiment 6** (`experiments/endpoint.py --only exp6`; `standin_k12` added): `standin_k4/k8/k12` under the rule on seeds 0–39, `bo_ucb` on 10–39 (0–9 from `runs/m4_gp_cap5`); report §6 "No-skill stand-ins"; code snapshot now includes untracked files (H16) | `tests/test_endpoint_cap5.py` (5); real-data preflight passed (capped reference reproduced); **running** in `runs/endpoint_cap5`, 1 worker (the sandbox blocks worker processes) |
| 4 | Audit 3 fixes: H48 (chance per pick, `chance_inflation`), H49 (critic revision limited to the assembled picks; an unreadable critic keeps them), H50 (a reworded set-aside hypothesis is refused), H51 (digest covers the text-writing modules), H53 (prompt text) | `tests/test_agent_audit3.py` (3), `tests/test_agent_memory.py` (+3); full unit suite 445 passed / 37 skipped |

**Open from audit 3:** H52 (rates not tied to basis/z0), H54 (correlated results in tallies), H55 (scan
flags held-out names the model wrote), H56 (chance measured on `bo_ucb` picks, not shortlist picks),
plus H44–H46 from audit 2.

**Order of work now:**

| # | What | Cost |
|:-:|:--|:--|
| 1 | Commit (team asks): Steps 3b–7, audits 2–3, the runner patch, exp6 | — |
| 2 | Restart exp6 with 4 workers in a normal terminal: `pkill -f "combo_agent.experiments.endpoint run"`, then `caffeinate -i nohup .venv/bin/python -m combo_agent.experiments.endpoint run --only exp6 --out runs/endpoint_cap5 --workers 4 > runs/endpoint_cap5.console.log 2>&1 &` (finished campaigns are kept) | $0, ~5 h |
| 3 | When the stand-ins' seeds 0–9 are done: `endpoint analyze --out runs/endpoint_cap5` (O-12) and `scripts/verdict_replay.py runs/endpoint_cap5/exp6_capped --selector standin_k4 --out artifacts/m6/verdict_replay_standin_k4.md` (H56, `chance_inflation`) | $0 |
| 4 | Decide O-1, O-4, O-6 (with `chance_inflation`), O-7–O-14; set them in `configs/agent_pilot.yaml` | — |
| 5 | H52, H55 (small), E1–E3 (second person) | $0 |
| 6 | One paid calibration round (`agent_no_lit`, seed 0, budget 48) | cents |
| 7 | Step 8 pilot: `--grid agent_pilot --agent-config configs/agent_pilot.yaml --out runs/m6_pilot` | ≤ $40 |

## 9s. Committing work in progress (2026-12-02)

**State.** Nothing is running and no code changed after §9r. The tree was committed as it stood after the
k0-hydrogen plumbing round, so the next run's manifest records a clean commit (until the H87 and H89 fixes are
made, which need a new commit before step 2a is repeated). Unit suite on the committed tree: 591 passed, 37 skipped,
6 xfailed (the strict E1 leakage tests, H89), 5 min.

**What the six commits hold** (`scripts/commit_m6.sh`, the `COMMITS` list at the top):

| # | Commit | Paths |
|:-:|:--|:--|
| 1 | M6 agent: plumbing fixes H59-H68, capacity fixes (D-21), stale rounds (D-22), opt-in rate limit (H69), the LLM filling every slot (D-26); D-14 to D-18 in the configs | `src/combo_agent/selectors/agent/` (incl. `ratelimit.py`, prompts), `tools/registry.py`, `selectors/{baselines,experimental}.py`, `configs/agent_{pilot,report,k0_hydrogen}.yaml`, the agent tests |
| 2 | Runner and scans: `agent_main` / `agent_k0` grids, `--seed-file`, `metrics --with`, H68 | `eval/{runner,leak_scan,agent_scan,metrics}.py`, `tests/test_runner_agent_gates.py` |
| 3 | M7, M8, E1-E3, strict literature audit (D-23 to D-25) | `eval/{m7,m8_report}.py`, `literature/leakage_strict.py`, `tests/test_{m7,m8_report,leakage,label_access}.py`, `scripts/audit_literature_leaks.py` |
| 4 | Scripts | `scripts/{m6_pilot_check,m8_status,m6_plumbing,m6_fake_real,verdict_replay}.py`, `scripts/m8_after_grid.sh`, `scripts/explainer_figures/`, `scripts/commit_m6.sh` |
| 5 | Reports | `artifacts/m6/plumbing_report_{v2,v3,v4,low}.md`, `artifacts/m7/`, `artifacts/m8/` (v3 grid: M7, M8, grid check, one-thread replay check (H86), literature audit, figures; the k0-hydrogen plumbing report `k0_hydrogen_plumbing_report.md`) |
| 6 | Docs | `README.md`, `docs/` (this page, CHANGELOG, decisions, known issues, new explainers, guides and audit records) |

Intermediate commits are grouped by topic, not built to pass the tests one by one (commit 1 needs the runner of
commit 2); the tip of the batch is what the suite checks.

**How to commit the next batch** (from the repo root, on `m6-agent`; the script never pushes):

```bash
scripts/commit_m6.sh check     # read-only: changed files no group covers, ignored paths, secrets, unwanted mentions
scripts/commit_m6.sh preview   # check + the files each commit would take
scripts/commit_m6.sh tests     # the unit suite (about 10 min; slower while a grid runs)
scripts/commit_m6.sh commit    # check, then one commit per group with changes; stops at the first problem
scripts/commit_m6.sh all       # import notes (if the folder exists), check, tests, commit
git push origin m6-agent       # by hand, when the team agrees
```

- Each group commits only what changed under its paths, so rerunning `commit` after new work is safe. For a new
  batch, put a new group at the top of `COMMITS` (message | paths); `check` lists any changed file that no group
  covers and leaves it uncommitted.
- `check` stops on: a listed path that git ignores, an API-key pattern, or an unwanted mention (in files or
  messages). Fix the file, then rerun.
- `import` is optional: it copies explainers, guides, audit records and their figure scripts from a local
  working-notes folder (`NOTES_DIR`, default `../cancer_drug_combinations_docs`). Without the folder it does
  nothing.
- Do not commit while a grid writes into a folder you are about to copy into `artifacts/`; committing never edits
  `src/`, so it is safe while a grid runs otherwise.

**Next (unchanged from §9r):** fix H87 (critic refill under `fill_slots`) and H89 (E1 rules in the live filter)
with tests; the H88 memory probe on hydrogen; commit; then step 2a again on a new `--out` together with step 2b
(`standin_k0`) and the H90 billing check; then steps 2c and 3 (§9q).

## 9r. Plan audit of the k0-hydrogen experiment: what to do before the check (2026-12-01, late night)

**Where it stands.** Step 2a (the hydrogen plumbing round) was run: `runs/m8_k0_hydrogen_plumbing` (report copied to [`../artifacts/m8/k0_hydrogen_plumbing_report.md`](../artifacts/m8/k0_hydrogen_plumbing_report.md)),
**verdict FAIL on H8** (33 of 48 LLM slots, 69%). Everything else passed: 0 fallbacks, temperature 0 and
schemas accepted, $0.247 per round (well under the $0.50 bar), identical replay, clean scan. Step 2b never
ran (`runs/standin_k0` does not exist). Steps 2c and 3 have not started. **Do not start step 2c until the
steps below are done**: with the current code it would fail H8 the same way.

**Findings** (details in [`project-notes/known-issues.md`](project-notes/known-issues.md)):

| # | Finding | Planned step |
|:-:|:--|:--|
| H87 | The critic drops 3-6 picks a round and `bo_ucb` fills them; `fill_slots` does not cover the critic's revision. D-26 allows `bo_ucb` only in empty or refused slots, so this is a gap between code and the pre-registered design, not a design change | refill critic-freed slots with one repair call; k0 critic wording; `calls_round` 43; a test |
| H88 | No memory probe on hydrogen (F-2 a) | run it (< $1) |
| H89 | The v3 strict audit flagged 5 abstracts shown to the agent; the E1 rules are not in the live filter | move them into `LeakageFilter`; report the 5 in the M8 report |
| H90 | Reasoning tokens may be missing from the logged cost and the caps | billing console vs the plumbing round's logged $0.74; log total tokens |
| H91 | `standin_k0` never launched | relaunch step 2b from a normal terminal |

**Expectations to note before any k0 result.**
- Cost: v3 campaigns cost 1.34x their rounds 1-3 rate, so hydrogen is about $6.6 per campaign, about $130 logged
  for 20 (more if H90 is real). Time: about 340 s a round, about 2 h a campaign.
- Outcome risk: at k8, flash-lite's picks scored below random shortlist picks (`agent` 62.0 vs `standin_k8` 80.3).
  At k0 the LLM's per-pick skill decides everything, so a null on the confirmatory test is the likely result
  unless hydrogen is much better. **For the team to decide before any k0 data:** whether to pre-register
  `agent_k0` > `standin_k0` as a secondary (descriptive or tested) contrast, and whether to extend to seeds
  20-39 (`bo_ucb` comparators already exist in `runs/endpoint_cap5/exp6_capped`).
- Optional, $0: rerun one `exp6_capped` `bo_ucb` seed (e.g. 10) on the current code to confirm the comparator
  from the older code still reproduces.

**Order of work (all still to do):**

1. Fix H87 (critic refill under `fill_slots`) with a test; full unit suite.
2. Fix H89 (E1 rules into the live filter); `tests/test_leakage.py` strict xfails become passes.
3. H88: memory probe on hydrogen.
4. Commit when the team asks (clean manifest hash for the new run).
5. Step 2a again on a new `--out` (e.g. `runs/m8_k0_hydrogen_plumbing_v2`); pass bar now includes H8 >= 83%.
   At the same time, step 2b (`standin_k0`) and the H90 billing check.
6. Step 2c, then step 3, as in §9q, on a fresh `--out` if the digest changed.

## 9q. v3 checked; the k0-hydrogen experiment built and ready to run (2026-12-01, night)

**v3 (`runs/m8_agent_v3`):** 80 of 80, $62.52. `scripts/m8_after_grid.sh` ran; M8 trace check PASS. D-25 test
**not shown**: `agent` 62.0 vs `bo_ucb` 85.7 synergy `capped3` (1 of 10 seeds ahead, p 0.99), below
`standin_k8` (80.3). The replay check first failed on 3 of 4 campaigns (H86: multi-threaded BLAS in the
replay); with one thread all 4 are identical (`runs/m8_agent_v3/replay_report_1thread.md`).

**Built (D-26):** `agent` x synergy x seeds 0-19, `gemini-4-hydrogen`, the LLM choosing all 16 slots
(`configs/agent_k0_hydrogen.yaml`, `AgentConfig.fill_slots`, runner `--seed-file` + grid `agent_k0`,
`standin_k0`, `m8_report.py --standin`). Tests: `tests/test_agent_fill_slots.py` (15); full suite 591 passed.

**Run it (normal terminal; nothing else running).** Steps 2a and 2b run in parallel; 2c after 2a passes.

    # 0. preflight (< $0.05)
    pgrep -fl combo_agent.eval.runner                       # expect nothing
    .venv/bin/python scripts/gemini_smoke.py --model gemini-4-hydrogen

    # 2a. hydrogen calibration: 3 rounds, about $1-2 (cost per round, schemas, temperature 0, replay)
    .venv/bin/python scripts/m6_plumbing.py --yes --variant agent --config configs/agent_k0_hydrogen.yaml \
      --usd-campaign 5 --out runs/m8_k0_hydrogen_plumbing

    # 2b. in parallel, $0: the no-skill reference on seeds 0-19
    caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid main --selectors standin_k0 \
      --targets syn --seeds 0-19 --seed-file runs/endpoint_cap5/seed_sets.json \
      --out runs/standin_k0 --workers 4 > runs/standin_k0.console.log 2>&1 &
    echo $! > runs/standin_k0.pid

    # 2c. after 2a passes: the 2-campaign check in the final folder (reused by the grid if it passes)
    caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid agent_k0 \
      --agent-config configs/agent_k0_hydrogen.yaml --seed-file runs/endpoint_cap5/seed_sets.json \
      --out runs/m8_k0_hydrogen --seeds 0-1 --workers 2 > runs/m8_k0_hydrogen.check.console.log 2>&1 &
    echo $! > runs/m8_k0_hydrogen.pid
    .venv/bin/python scripts/m8_status.py runs/m8_k0_hydrogen --every 60
    .venv/bin/python scripts/m6_pilot_check.py runs/m8_k0_hydrogen --seeds 0 1 --expect 2

    # 3. if 2c passes: the grid (seeds 0-1 reused, 18 run at once)
    caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid agent_k0 \
      --agent-config configs/agent_k0_hydrogen.yaml --seed-file runs/endpoint_cap5/seed_sets.json \
      --out runs/m8_k0_hydrogen --workers 18 > runs/m8_k0_hydrogen.console.log 2>&1 &
    echo $! > runs/m8_k0_hydrogen.pid

    # monitor / stop
    .venv/bin/python scripts/m8_status.py runs/m8_k0_hydrogen --every 60
    grep -c "provider error" runs/m8_k0_hydrogen.console.log        # 429s: stop, restart with COMBO_LLM_RPM=<n>
    cat runs/m8_k0_hydrogen/runs/*.agent/fallbacks.jsonl 2>/dev/null | wc -l   # must stay 0
    kill -TERM -- -$(cat runs/m8_k0_hydrogen.pid)

    # 4. report
    .venv/bin/python -m combo_agent.eval.metrics runs/m8_k0_hydrogen --with runs/m4_gp_cap5 runs/endpoint_cap5/exp6_capped
    .venv/bin/python -m combo_agent.eval.m8_report runs/m8_k0_hydrogen --with runs/m4_gp_cap5 \
      runs/endpoint_cap5/exp6_capped --standins runs/standin_k0 --standin standin_k0 --expected-seeds 20 --figures

**Pass bars (capacity and cost only, never hits):** 2a: no fallback, schemas and temperature accepted, cost per
round at most $0.50, identical replay. 2c: 0 fallbacks, LLM share at least 83% of 16 slots, call cap never hit,
`explore_retry` events where capacity was short, at most about $10 per campaign, clean scans. A failure: stop, keep
the folder, a new attempt needs a new `--out`.

**Expected:** about $115-150 (hard ceiling 20 x $20), about 2-3.5 h of wall time; hydrogen's latency and rate
limit are unknown until 2a.

## 9p. Plan audit while `runs/m8_agent_v3` runs; M7 and M8 built; what to run when it ends (2026-12-01, evening)

The grid `runs/m8_agent_v3` started 14:31 (80 campaigns, about 5 h). Nothing it loads was edited: the
new code is in new modules (`eval/m7.py`, `eval/m8_report.py`, `literature/leakage_strict.py`) and
scripts; `eval/metrics.py`, `tools/*` and `selectors/agent/*` are unchanged.

**Audit findings:**

| # | Finding | What was done |
|:-:|:--|:--|
| H82 | Every frozen prediction is a lineage rule; no lineage has more than 2 of the 11 held-out lines, so design §9's per-prediction test (at least 3 lines a side) is almost never testable. The pooled test is testable only for rules on lineages with 2 held-out lines (Kidney, Lung, Skin) | **D-23** (pre-registered before any held-out outcome was read): §9 score kept and its testable fraction reported; a pooled per-hypothesis score with an exact permutation test added |
| H83 | `agent_masked__syn__s0` filled 34% of its LLM slots (v2 check 91%); by 15:15 `agent_masked__inh__s0` had also failed and `agent_masked__syn__s1` stood at 41%, so the masked arm is systematically under the H8 bar; the other arms are at 81-99% | **D-24**: the grid keeps running; every agent-arm score is reported next to its LLM share and H8 status |
| H84 | `eval/metrics.py` has no agent costs or shares, splits only all hits by fame, applies Holm to the wrong comparison, and is titled M4 | `eval/m8_report.py` builds on it |
| H85 | No per-hit explanation; no `statistical` level appears | M7 attributes each hit to the level of the hypothesis its pick cites |
| O-2, O-3 | not pre-registered | **D-25**: one confirmatory test, `agent` > `bo_ucb` on synergy `capped3`, one-sided Wilcoxon over 10 seeds; everything else descriptive |
| E1–E3 | open (D-18: before any literature-arm result) | `tests/test_leakage.py` (gate set, audit record, pair-and-line positives, hard negatives; E1 spellings `xfail(strict)` on the live filter); `StrictLeakageFilter` and `scripts/audit_literature_leaks.py` re-check every abstract the agent was shown (literature round v2: 34 shown, 0 flagged) |

**Built:**

| What | Where | Verified |
|:--|:--|:--|
| M7 scorer: §9 per-prediction score, pooled per-hypothesis score, null (a) random rules, null (b) mined rule, hits by level, fame/level/variant splits | `src/combo_agent/eval/m7.py` | `tests/test_m7.py` (the M7 gate: planted rule confirmed and beats nulls, null rule not, OOV rejected, exact p = brute force, tertiles cut on selectable lines); real-data smoke on `runs/m6_plumbing_v4` and `runs/m6_plumbing_lit2` (32 predictions: 0 testable per prediction; 1 of 7 hypotheses testable pooled) |
| M8 report: confirmatory test with verdict, all arms with LLM share and cost, ablation family (Holm), fame split, speed and diversity (incl. target-class pairs), agent operations, M7 summary, figures, `--check` (the M8 gate) | `src/combo_agent/eval/m8_report.py` | `tests/test_m8_report.py`; smoke on `runs/m4_gp_cap5` + exp6 stand-ins: `bo_ucb` 85.7 / 23.7 / 99.1 reproduced, trace check PASS |
| After-grid runbook | `scripts/m8_after_grid.sh` | syntax only (runs when the grid ends) |

Tests: `tests/test_m7.py tests/test_m8_report.py tests/test_leakage.py tests/test_label_access.py`: all pass
(6 strict xfails = the E1 gaps of the live filter). The full unit suite waits for the grid (keep the machine light).

**When the grid has finished (80 of 80), in order:**

1. `scripts/m8_after_grid.sh` (all steps: status, criteria on 80 campaigns, a two-campaign replay, rate-limit
   fallbacks, `metrics --with runs/m4_gp_cap5`, M7, the M8 report + figures + trace check, the literature
   audit, copies into `artifacts/m7` and `artifacts/m8`).
2. Billing console vs `Total spend` in `report_m8.md`.
3. Full unit suite (`uv run pytest -q`).
4. Commit when the team asks (`scripts/commit_m6.sh check`; the new files are in its first group).
5. Poster: R7 / R8 from `artifacts/m8/m8_report.md` §1–4 and §7 (`../cancer_drug_combinations_docs/poster`).
6. Later, new runs only: move the E1 rules into `LeakageFilter`; an explore fix for the masked arm (H83).

## 9o. The paid grid stopped at seed 0; capacity fixes built; what to run next (2026-12-01, afternoon)

**What happened.** `runs/m8_agent` (started 13:17) was stopped at 13:29:47. Two problems, both found from its
seed-0 files:

| Problem | Evidence | Fix |
|:--|:--|:--|
| The LLM barely picked (H77, H78) | LLM picks / LLM slots: `agent` 43/152 (28%), `agent_masked` 33/136 (24%), `agent_no_lit` 58/128 (45%), `agent_single_hyp` 64/144 (44%); H8 needs 83%. Live hypotheses had no IDs to cite, the live set filled with untestable hypotheses (29 `full` refusals in `agent_no_lit`), and `agent` held four rewordings of one full scope | `capacity_fixes: true` (D-21): code issues IDs for open scope pairs before assemble, sets aside hypotheses with no open pair, refuses exhausted or duplicate-scope registrations |
| Literature loop (H79) | `agent`: 29 of 35 searches returned 0 papers; one query ran 16 times | a query whose words already returned 0 papers is answered by code, not rerun |
| Contaminated folder (H80) | the free-tier process, still alive after its folder was renamed, wrote `agent_single_hyp__inh__s0` into `runs/m8_agent` with the old tool text | `runs/m8_agent` abandoned; `pgrep` before every launch |
| Step-3 check crashed mid-grid (H75) | `FileNotFoundError: ...agent__syn__s0.reveals.parquet` | unfinished campaigns listed, not scanned; `--seeds` / `--selectors` filters |

Tests: `tests/test_agent_capacity_fixes.py` (12 new); full unit suite 503 passed, 37 skipped.
The fixes change the prompt-source digest: new `--out` only.

**What to run next (normal terminal; all uncommitted, so consider committing first so the manifest has a clean hash):**

1. No runner left alive: `pgrep -fl combo_agent.eval.runner` prints nothing (else `pkill -f combo_agent.eval.runner`).
2. **The 20-round check** (4 campaigns: the four variants, synergy, seed 0; about 15-20 min, about $3-4), into the
   grid's final folder so they are reused if they pass:

       caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid agent_main \
         --agent-config configs/agent_report.yaml --out runs/m8_agent_v2 --seeds 0 --targets syn --workers 4 \
         > runs/m8_agent_v2.check.console.log 2>&1 &

3. Judge it: `.venv/bin/python scripts/m6_pilot_check.py runs/m8_agent_v2 --seeds 0 --expect 4`.
   **Pass:** every campaign finished, 0 fallbacks, H8 share at least 83%, scans clean (open any flag by hand,
   H73), cost about $1 per campaign. Also read (descriptive): rounds with `llm_capacity` under 8, the
   `exhausted_set_aside` events, the `scope` share in `llm_pick_sources`, and for `agent` the searches with 0
   papers in `literature_audit.jsonl`. Replay one (free): `... --seeds 0 --selectors agent_no_lit --replay --expect 1`.
   Judge only from capacity and share, never from hits.
4. **If it passes, the full grid** in the same folder (the 4 finished campaigns are reused; 76 left, about 5 h,
   about $60-80):

       caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid agent_main \
         --agent-config configs/agent_report.yaml --out runs/m8_agent_v3 --workers 4 \
         > runs/m8_agent_v3.console.log 2>&1 &

   Do not edit `src/` while it runs. About 45 min in: `scripts/m6_pilot_check.py runs/m8_agent_v2 --seeds 0 --expect 8`.
   **If it fails:** stop, keep the folder for the record, bring the capacity numbers to the team; a new attempt
   needs a new `--out`.
   **Check result (14:14 PST): PASS.** 4 of 4 finished, 0 fallbacks, scans clean, LLM share 95 / 91 / 95 / 88%
   (`agent` / `agent_masked` / `agent_no_lit` / `agent_single_hyp`), $0.82-1.03 per campaign, about 15 min each.
   Open item for the team (H81): the live set reaches 20 by rounds 10-13 and 12-27 registrations per campaign are
   then refused as `full`; up to 6 live hypotheses were never picked. Exploit reviews only hypotheses with results
   last round and D-17 refuses a set-aside before 8 results, so few hypotheses ever leave. A fix changes the digest.
   **Then (D-22): H81 fixed with `stale_rounds: 3`**; the settings digest changed, so the full grid runs on a new
   folder, `runs/m8_agent_v3` (the check campaigns in `runs/m8_agent_v2` stay as the record of the check). In the
   seed-0 check mid-grid, also read the `stale`, `rev` and `full` columns of `scripts/m8_status.py`: `full` should
   stay near 0 and the live count under 20.
   **Full grid running (14:31 PST): `runs/m8_agent_v3`, 80 campaigns, PID file `runs/m8_agent_v3.pid`.** Seed 0,
   synergy (14:48): `agent` 98%, `agent_no_lit` 98%, `agent_single_hyp` 86%, **`agent_masked` 34% (H8 FAIL, H82)**;
   0 fallbacks, 0 provider errors; $0.36-0.94 per campaign; `full` refusals 0-5 (H81 fix works). Masked fails because
   flash-lite answers explore with nothing when no hypothesis is live (9 of 20 rounds). **D-23: the grid keeps
   running**; report masked with per-campaign H8 shares and an H8-passing sensitivity analysis. Watch with
   `scripts/m8_status.py runs/m8_agent_v3 --every 60`; stop with `kill -TERM -- -$(cat runs/m8_agent_v3.pid)`.
5. After the grid: replay one or two campaigns (`--seeds 3 --selectors agent --replay --expect 2`), then
   `python -m combo_agent.eval.metrics runs/m8_agent_v2 --with runs/m4_gp_cap5`, then §9n items 6-9.

## 9n. The full grid is running; what to check and what to fix after it (2026-12-01, 13:17 PST)

**Done before the start (all uncommitted on `m6-agent`):**

| Item | Result |
|:--|:--|
| Provider | AI Studio, **paid plan, new key** (D-20, H70 resolved): 30 parallel requests answered in 1.1 s. Vertex AI removed; the shared limiter (H69) opt-in, so nothing is paced; the stale 11.6-h pause file deleted ([`project-notes/llm-provider-followups.md`](project-notes/llm-provider-followups.md)) |
| H71 (literature queries too long) | fixed in the `search_literature` description: 2-4 key terms, retry with fewer if nothing comes back |
| Literature round v2 (`runs/m6_plumbing_lit2`) | **PASS**: 3 rounds, no fallback, 70 calls, $0.130 ($0.043 a round), 22 of 24 LLM slots (92%), clean scan, identical replay. **6 searches (v1: 1), 5 returned papers.** The one with 0 (`topoisomerase inhibitor microtubule stabilizer synergy`) was followed by a shorter retry that found 4 |
| Old grid | the free-tier run moved to `runs/m8_agent_freetier` (6 campaigns, 60 rate-limit fallbacks: not usable) |
| Unit suite | 491 passed, 37 skipped (before H71); the agent, tool and safety tests 127 passed, 3 skipped after it |

**The run:** `python -m combo_agent.eval.runner --grid agent_main --agent-config configs/agent_report.yaml --out
runs/m8_agent --workers 4`, started 13:17 PST, log `runs/m8_agent.console.log`. Expected about 7 h and $50-80;
resumable with the same command. Stop: `pkill -f combo_agent.eval.runner`.

**While it runs:**

1. **Do not edit anything under `src/` (prompts included).** `round.py` reads each prompt template from disk
   when it renders it, so an edit would change the rest of the grid partway through. Docs and scripts are
   safe. Work on the fixes below on another branch or worktree, or after the grid.
2. **The seed-0 check, about 45 min in:** `.venv/bin/python scripts/m6_pilot_check.py runs/m8_agent --expect 80`.
   Read only the seed-0 rows: no cap hits, at most 2 fallback rounds, an LLM share of at least 83%, clean
   scans, cost per campaign; for `agent`, `literature_audit.jsonl` has searches. **If criterion 4 flags
   something, open the flagged line first:** a name the model itself wrote in the previous round is the
   known false alarm (H73), not a leak, so keep the grid running.
3. Now and then: `grep -c "provider error" runs/m8_agent.console.log` (expected 0 on the paid plan; if it
   climbs, set `COMBO_LLM_RPM` for a restart) and `cat runs/m8_agent/runs/*.agent/fallbacks.jsonl | wc -l`.

**After it ends:**

4. The replay check on one or two campaigns only (H75: `--replay` replays every campaign in the folder).
   Ignore its "live requests" count (H74, always 0); judge by identical picks and no replay fallbacks. A
   mismatch: check H72 first.
5. `python -m combo_agent.eval.metrics runs/m8_agent --with runs/m4_gp_cap5`.
6. **H82 (masked):** list each `agent_masked` campaign's H8 share and empty-explore rounds
   (`scripts/m6_pilot_check.py runs/m8_agent_v3 --selectors agent_masked --expect 20`); report the masked
   comparison on all 20 and on the H8-passing subset.
6b. Every fallback: `cat runs/m8_agent/runs/*.agent/fallbacks.jsonl | grep -c RateLimit` must be 0; rerun
   any campaign where it is not (H47).
7. Literature use in the `agent` variant: searches per campaign and the share with 0 papers, from each
   `literature_audit.jsonl` (H71 follow-up). Descriptive only, never a reason to change a setting.
8. The billing-console check: the console's charge vs the USD in `llm_calls.jsonl` (hidden reasoning
   tokens, `llm.PRICES`).
9. Commit the code the grid ran from (everything since `3393ee6` is uncommitted), then the fixes below.

**To fix later (none blocks the grid; found by the review of 2026-12-01, night; known-issues H72-H76):**

| ID | What | Matters for |
|:--|:--|:--|
| H72 | a salvaged observation (H64) is lost on cache replay: the recovered text is a private attribute that the cache's `model_dump` drops (analysis recovery path only; rare) | replay = identical picks (criterion 5) |
| H73 | the leak scan's model-text exemption (H55) is one round off: `state_rNN.json` is the memory *going into* round NN, not after it; and the text it searches is raw JSON (the H68 boundary bug). Over-flags only, never under-flags | false failures in criterion 4 |
| H74 | `m6_pilot_check.py` criterion 5 always reports 0 live requests (counted after the refusal is raised; the selector turns the error into a fallback) | the replay check's evidence |
| H75 | `m6_pilot_check.py` has no campaign or seed filter (`--replay` replays all 80, about 4 h of GP) and hard-codes budget 320, batch 16, 5 lines per pair | step 4 |
| H76 | minor: the analysis recovery call asks for the bare schema (H64's required fields only on the tool path); `test_a_set_aside_waits_for_a_fair_test[need=8]` checks nothing specific to 8; `calls_round` comment says 37 calls worst case, it is 39 of the cap of 40; `metrics.load_with` checks only the per-pair rule of the reference grid | small |

H72 and H76's recovery-schema item change the prompt-source digest: after the grid they apply only to new runs.

## 9m. Pre-pilot audit and decisions; what to run next (2026-12-01, midday)

**Audit of M6 so far.** Steps 0–7 match the plan; the plumbing phase met its criteria (v4 PASS, H8 89%).
Found and fixed here:

| # | What | Effect if not fixed |
|:-:|:--|:--|
| H68 | the held-out and masked-name scans matched JSON-escaped text, so a name at the start of a line was never flagged | a held-out-line leak in a table-like prompt or tool output would pass criterion 4. All earlier runs rescanned: clean |
| D-17 log | a set-aside refused by the new rule would have been logged as `exploit_set_aside` | wrong set-aside counts in the pilot report |
| configs | `agent_pilot.yaml` still had `min_model_slots: 4` and no verdict settings (residual default) | the pilot would have run settings nobody chose |
| dates | entries dated 2026-12-02 were written on 2026-12-01 | re-dated; time-of-day labels in older entries are unreliable |

Also: H52 and H55 fixed; the pilot grid runs `agent` (with literature), which has **never run on the real
provider** (every plumbing round was `agent_no_lit`). Hence the literature plumbing round below.

**Decided (team, 2026-12-01; `project-notes/m6-decisions.md` D-14 to D-18):** O-6 `per_expectation`, z 1.0,
inflation 1.07; O-12 `min_model_slots: 8`, H8 as ≥ 83% of the LLM's slots; O-9 provider default; H67 (b)
at least 8 results before a set-aside; **E1–E3 deferred** (to-do before any literature result is reported);
seeds stay at 10.

**Built:** `scripts/m6_pilot_check.py` (criteria 1–6; `--replay` for 5); `--grid agent_main` (4 variants ×
2 targets × seeds 0–9, LLM only); `metrics <out> --with runs/m4_gp_cap5`. Tests: see CHANGELOG.

**What to run next, in order, from a normal terminal** (the sandbox blocks the provider's TLS check, H58):

| # | What | Command | Done when | Cost |
|:-:|:--|:--|:--|:--|
| 1 | Literature plumbing round (`agent`, 3 rounds, final settings) | `.venv/bin/python scripts/m6_plumbing.py --yes --variant agent --out runs/m6_plumbing_lit` | Verdict PASS; `literature_audit.jsonl` has searches; literature observations filed with PMIDs; no PubMed errors | cents |
| 2 | Billing console vs logged spend (v1–v4, `low`, step 1) | provider console | hidden reasoning tokens ruled out, or the price table corrected | — |
| 3 | Pilot (6 campaigns) | `caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid agent_pilot --agent-config configs/agent_pilot.yaml --out runs/m6_pilot --workers 3 > runs/m6_pilot.console.log 2>&1 &` | 6 finished | ≈ $4 (cap $6 each) |
| 4 | Judge it | `.venv/bin/python scripts/m6_pilot_check.py runs/m6_pilot --replay` | `runs/m6_pilot/pilot_report.md` PASS | $0 |
| 5 | Report config for M8 | `configs/agent_report.yaml`: `mode: llm`, caps ≈ 2× the pilot's max per campaign and round | set | — |
| 6 | Full grid (80 campaigns) | `caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid agent_main --agent-config configs/agent_report.yaml --out runs/m8_agent --workers 4 > runs/m8_agent.console.log 2>&1 &` (resumable) | 80/80; `python -m combo_agent.eval.metrics runs/m8_agent --with runs/m4_gp_cap5` | ≈ $50–80 |
| later | M7 scorer (frozen predictions on the 11 held-out lines, D-7); E1–E3; O-2, O-3 before the M8 report | — | — | $0 |

## 9l. Plumbing round v4 passed; H8 met (2026-12-01, later)

**v4: PASS** ([`../artifacts/m6/plumbing_report_v4.md`](../artifacts/m6/plumbing_report_v4.md)):
$0.028 per round, about $0.57 per campaign.

| | v1 | v2 | v3 | v4 |
|:--|:--|:--|:--|:--|
| LLM picks of 36 LLM slots | 20 | 29 | 17 | **32 (89%)** |
| capacity (r1 / r2 / r3) | — | 12 / 9 / 12 | 5 / 9 / 3 | 10 / 12 / 12 |
| refused picks | 14 | 7 | 5 | 1 (repaired) |
| LLM observations filed | 8 | 0 | 7 | 6 |
| invalid registrations | 0 | 2 | 0 | 0 |
| USD per round | 0.042 | 0.036 | 0.024 | 0.028 |

Watch in the pilot (not a reason to change anything now): later hypotheses narrow (rounds 2–3:
`lineage == Lymphoid` only, the last two with one drug pair), and 3 of 6 were set aside after one
round. Per-round `llm_capacity` is in `rounds.jsonl`.

**Order of work now:**

| # | What | Cost |
|:-:|:--|:--|
| 1 | ✅ O-9 `low` round done: 1 of 36 LLM slots, 4 empty answers; keep the default (`artifacts/m6/plumbing_report_low.md`) | $0.04 |
| 2 | Billing console vs logged spend ($0.392 over v1–v4) for hidden reasoning tokens | — |
| 3 | Team: O-6 (`per_expectation`, z 1.0, inflation 1.07), O-12 (8), O-9, the H8 rule as a share (≥ 83% of LLM slots); set them in both configs; FakeLLM dry run | $0 |
| 4 | H52, H55; freeze the prompts | $0 |
| 5 | Commit (`scripts/commit_m6.sh check`, then `commit`) | — |
| 6 | Pilot: `--grid agent_pilot` (6 campaigns), about $0.6–0.9 each at the measured rate | ≤ $40 cap |

## 9k. Plumbing round v3 passed; H66 fixed; H67 open (2026-12-01)

**v3: PASS** ([`../artifacts/m6/plumbing_report_v3.md`](../artifacts/m6/plumbing_report_v3.md)), $0.024
per round. Confirmed: H64 (7 LLM observations filed; v2 0), H65 (5 of 5 registrations valid), H63
(the repair index recounted lines after the accepted picks).

| | v2 | v3 |
|:--|:--|:--|
| live hypotheses at assembly (r1 / r2 / r3) | 5 / 4 / 4 | 1 / 3 / 2 |
| capacity: LLM picks the live set could supply (of 12) | 12 / 9 / 12 | 5 / 9 / 3 |
| LLM picks | 9 / 9 / 11 | 5 / 9 / 3 |
| H8 (mean valid LLM picks, need ≥ 10 of 12) | 9.7 | 5.7 |

**H66 (fixed):** the repair index ignored the per-hypothesis cap; it now shows each hypothesis' picks
left. Prompts now also rule out `!=`. H65's explore wording no longer says "the hypothesis is lost".
**H67 (open, design):** see known-issues. The explore prompt now states that LLM picks can come only
from live hypotheses. v4 shows whether that is enough. Tests: 12 in `test_agent_plumbing_fixes.py`.

**Order of work now:**

| # | What | Cost |
|:-:|:--|:--|
| 1 | Plumbing round v4: `.venv/bin/python scripts/m6_plumbing.py --yes --out runs/m6_plumbing_v4`. Check PASS, capacity and LLM picks per round (H67), no refusals after repair | cents |
| 2 | If capacity is still well under 12: team picks an H67 option (known-issues), then one more plumbing round | cents |
| 3 | O-9 `low` rerun on the final prompts | cents |
| 4 | Team: O-6, O-12, O-9, the H8 rule; set them in both configs; FakeLLM dry run | $0 |
| 5 | H52, H55; freeze prompts; commit; pilot | — |

## 9j. Plumbing round v2 passed; audit fixes H63-H65 (2026-12-01, late night)

**v2: PASS** ([`../artifacts/m6/plumbing_report_v2.md`](../artifacts/m6/plumbing_report_v2.md)):
no fallback, replay identical with 0 live requests, leak scan clean, $0.036 per round. H59 and H62
worked (no scope refusals, no failed `resolve`, no reserved-slot picks). Beginner walkthrough with diagrams:
[`explainers/m6-plumbing-v2-explained-2026-12-01.md`](explainers/m6-plumbing-v2-explained-2026-12-01.md) (and `.html`).

**What the audit of v2 found** (`known-issues.md`):

| Issue | Seen in v2 | Fix (behind `plumbing_fixes`) |
|:--|:--|:--|
| H63 | round 2: the repair call still listed pairs the accepted picks had used up; 3 of its 4 picks refused, 3 slots to the top-up | repair index rebuilt after the accepted picks; "N line(s) left, so at most N of these" |
| H64 | 13 "blank" observations: none had a `content` key (the text was in `title`/`why` or in the verdict reasons). **v2 filed no LLM observation; v1 filed 8 of 24 (most of the other 16 had the same fault)** | `content` etc. marked required in the offered tool schema; prompt names `content`; blank `content` salvaged (`observation_salvaged`) |
| H65 | 2 of 9 registrations lost to `or` in a rule; one reserved slot shown without "taken" | explore prompt: there is no `or`; marker on every reserved slot |

Seen, not changed (watch in the pilot): exploit sets hypotheses aside after one round of picks when
supports minus refutes is not clearly above chance. That is the rule its prompt states, so
hypotheses churn fast. The LLM's batches carried fewer expected hits than `bo_ucb`'s by the GP's own
estimate (4.0 vs 4.3, 6.0 vs 7.9, 7.7 vs 10.4). That is plumbing-scale agent behaviour: per D-1 and
the O-12 rule it is **not** evidence for any setting.

Verified at $0: `tests/test_agent_plumbing_fixes.py` 11 passed (the H63 test fails on the old code);
unit suite 470 passed / 37 skipped; `scripts/m6_fake_real.py --config configs/agent_pilot.yaml
--variants agent_no_lit --out runs/m6_fake_pilot_v3`: no fallback, leak scan clean, repair runs.

**Order of work now:**

| # | What | Cost |
|:-:|:--|:--|
| 1 | Plumbing round v3, from a normal terminal: `.venv/bin/python scripts/m6_plumbing.py --yes --out runs/m6_plumbing_v3`. Check: Verdict PASS; observations filed > 0; `observation_salvaged` and `observation_blank` near 0; repair adds picks; no "no lines left" refusals after repair | cents |
| 2 | O-9: `scripts/m6_plumbing.py --yes --reasoning-effort low --out runs/m6_plumbing_low` (after v3) | cents |
| 3 | Compare the billing console with the reports' USD (v1 $0.127, v2 $0.109, then v3) for hidden reasoning tokens | — |
| 4 | Team: O-6, O-12 (8 recommended), O-9; set them in both configs; rerun the FakeLLM dry run | $0 |
| 5 | H52, H55; freeze the prompts | $0 |
| 6 | Commit (`scripts/commit_m6.sh check`, then `commit`) | — |
| 7 | Step 8 pilot | about $1 per campaign at the measured rate |

## 9i. The plumbing round passed; fixes H59-H62; O-12 revised (2026-12-01, night)

**Plumbing round: PASS** ([`../artifacts/m6/plumbing_report.md`](../artifacts/m6/plumbing_report.md);
run from a normal terminal). Every stage parsed, there was no fallback, the replay from the cache
reproduced the batches with 0 live requests, and the leak scan was clean. Cost: $0.042 per round, so
about $0.85 per 20-round campaign (cap $6). Compare the run's $0.127 with the billing console for
hidden reasoning tokens.

**What it exposed, and the fixes** (all behind `plumbing_fixes: true`, set in both agent configs;
off in code, where every prompt renders exactly as before):

| Issue | Seen | Fix |
|:--|:--|:--|
| H59 | round 2: all 12 LLM picks refused, mostly "not in the scope of h2/h5/h8"; the round became plain `bo_ucb` | the assemble prompt lists, per live hypothesis, the in-scope IDs with each pair's lines left |
| H60 | a refused pick's slot went straight to the top-up | one `assemble_repair` call, shown the reasons; accepted + new picks revalidated together |
| H61 | 14 "empty observation" refusals (blank entries) | skipped (`observation_blank`); the analysis prompt says to leave the list empty |
| H62 | 4 picks of reserved slots; 4 comparative `resolve` failures (`line_type == 'Lung'`) | reserved slots shown by ID; the comparative prompt states the rule grammar |

Tests: `tests/test_agent_plumbing_fixes.py` (5). The scope rule (D-8) and every validation rule are
unchanged: the fixes only show the model what the rules need.

**O-12 revised: recommend `min_model_slots: 8`** (not 12; reasons in
[`project-notes/m6-decisions.md`](project-notes/m6-decisions.md) O-12). In short: the bar per pick
is the same at every k, but the detectable effect scales with the LLM's share. At 12 the LLM gets 4
slots a round and the comparison could barely tell a skilled LLM from `bo_ucb`.

**Order of work now:**

| # | What | Cost |
|:-:|:--|:--|
| 1 | Plumbing round v2 with the fixes, from a normal terminal: `.venv/bin/python scripts/m6_plumbing.py --yes --out runs/m6_plumbing_v2`. Check the Verdict and that refused picks drop and `repair` events add picks | cents |
| 2 | O-9: `scripts/m6_plumbing.py --yes --reasoning-effort low --out runs/m6_plumbing_low` (after v2, so both use the fixed prompts) | cents |
| 3 | Team: O-6 (`per_expectation`, `verdict_z: 1.0`, `chance_inflation: 1.07`), O-12 (8), O-9; set them in both configs; `scripts/m6_fake_real.py --config configs/agent_pilot.yaml --out runs/m6_fake_pilot2` ($0) | — |
| 4 | H52, H55; freeze the prompts (no prompt change after the pilot starts) | $0 |
| 5 | Commit: `scripts/commit_m6.sh check`, then `commit` (the first group takes these fixes) | — |
| 6 | Step 8 pilot (3 seeds) | well under $40 at the measured rate |

## 9h. Experiment 6 done; H56 measured; the plumbing round still to make; how to commit (2026-12-01, evening)

**Done:**

| # | What | Result |
|:-:|:--|:--|
| 1 | Experiment 6 (150/150, 0 failed; [`../artifacts/endpoint_exp/report_cap5.md`](../artifacts/endpoint_exp/report_cap5.md)) | under the 5-line rule, 40 paired seeds, synergy `capped3`: `bo_ucb` 84.9; `standin_k4` 61.7 (−27%), `standin_k8` 73.2 (−14%), `standin_k12` 78.5 (−8%, p 0.06). Each random slot costs about 1.6 `capped3` per campaign at any k |
| 2 | F-1 power under the rule (same report §3) | paired sd of a no-skill agent vs `bo_ucb` on `capped3`: 23–27. Power for a true +20% gain: 55–74% at 10 seeds, 82–94% at 20. **20 seeds reach 80% at every k.** Seeds 0–9 are no longer lucky under the rule (85.7 vs 84.6 on 10–39) |
| 3 | H56 replay on `standin_k4` picks ([`../artifacts/m6/verdict_replay_standin_k4.md`](../artifacts/m6/verdict_replay_standin_k4.md)) | shortlist picks are no worse calibrated than `bo_ucb` picks (fitted inflation 0.99 vs 1.07 at z0 = 1); every expectation meets the verdict bar under `per_expectation` |
| 4 | Plumbing script fixed (H58) | PASS/FAIL verdict at the top of the report; the provider is checked with the run's own SDK client before any paid call |
| 5 | Unit suite | 459 passed, 37 skipped |

**Not done: the paid plumbing round.** Two attempts never reached the provider: 15 connection
errors each, every round fell back to `bo_ucb`, **$0 spent**, nothing measured. Both ran inside a
macOS sandbox. In the first the provider host was blocked. In the second the host was allowed, but
the OpenAI SDK checks TLS through the macOS keychain (`truststore` in `httpcore2`), and the sandbox
blocks that (`SSLCertVerificationError OSStatus -26276`). The attempts are kept in
`runs/m6_plumbing_failed_no_network` and `runs/m6_plumbing_failed_tls`. **Run it from a normal
terminal:**

```bash
.venv/bin/python scripts/m6_plumbing.py --yes      # ~17 min, a few cents, cap $1; then a free replay
# exit 3 = provider unreachable (nothing spent). Read runs/m6_plumbing/plumbing_report.md: Verdict must be PASS.
cp runs/m6_plumbing/plumbing_report.md artifacts/m6/plumbing_report.md   # then commit (below)
# O-9: the same round with a reasoning setting, to compare cost (another few cents)
.venv/bin/python scripts/m6_plumbing.py --yes --reasoning-effort low --out runs/m6_plumbing_low
```

**How to commit (`scripts/commit_m6.sh`, branch `m6-agent`, never pushes):**

```bash
scripts/commit_m6.sh check     # read-only: files left out, ignored paths, secrets, unwanted mentions
scripts/commit_m6.sh preview   # check + what each of the six commits would hold
scripts/commit_m6.sh tests     # the unit suite (~4-10 min)
scripts/commit_m6.sh commit    # check, then the six commits; stops at the first problem
scripts/commit_m6.sh all       # import notes, check, tests, commit
git push origin m6-agent       # by hand, when the team agrees
```

The six commits are: Step 3b; Steps 4–7; scripts; experiment 6; reports; docs. Edit the `COMMITS` list
at the top of the script to add paths. `check` prints any changed file that no commit covers.
`import` copies explainers, guides and audit records from a local notes folder (`$NOTES_DIR`) into
`docs/`; without that folder it does nothing. `runs/`, `data/`, `data_cache/` and `.env` are never
committed. Rerun `commit` after adding the plumbing report: only new changes are committed.

**Order of work now:**

| # | What | Who / cost |
|:-:|:--|:--|
| 1 | The plumbing round, from a normal terminal (above); Verdict PASS; copy the report into `artifacts/m6/` and commit | anyone, cents |
| 2 | Decide **O-6**: recommended `verdict_basis: per_expectation`, `verdict_z: 1.0`, `chance_inflation: 1.07` | team |
| 3 | Decide **O-12**: recommended `min_model_slots: 12` (the only k with a no-skill loss within 10%; k = 8 costs −14%) | team |
| 4 | Decide **O-9** from the plumbing round's cost and the `low` rerun | team |
| 5 | Set 2–4 in `configs/agent_pilot.yaml` and `configs/agent_report.yaml`; rerun `scripts/m6_fake_real.py` (FakeLLM, $0) to check the configs load and the scans stay clean | $0 |
| 6 | H52 (drop `no_skill_rates` or record its basis and z0) and H55 (don't flag held-out names the model wrote) | $0, small |
| 7 | E1–E3 (second person) for the variants with literature; the pilot's `agent_no_lit` arm does not need them | second person |
| 8 | Step 8 pilot: `--grid agent_pilot --agent-config configs/agent_pilot.yaml --out runs/m6_pilot` (3 seeds), judged by the H8 criteria; set the caps from measured cost | ≤ $40 |
| 9 | Before M8: O-2, O-3, and the seed count (F-1: 20 seeds for the confirmatory contrast) | team |

## 9d. Carried forward: every open item, in one place (2026-12-01)

Issue IDs are in [`project-notes/known-issues.md`](project-notes/known-issues.md); O- and F- items in
[`project-notes/m6-decisions.md`](project-notes/m6-decisions.md).

**Waiting on the capped grid** (§9c): the report and the bar to beat; the skeleton gate under the rule
(with the memory and the noise std on real data); the capped verdict replay; full unit and real-data
suites; the commit (P1/H18: the baseline modules match `code.diff` as of 00:20); runner changes H14,
H26; a real-data FakeLLM campaign (prompt tokens per stage, wall time per round, H23).

**Team decisions:**

| When | Items |
|:--|:--|
| before the prompts are frozen | O-6 verdict basis and margin (with H24: `agree` for `hit`?; H30: chance rates from the capped replay); O-7 the scope rule (H25); O-8 failed analysis drops only itself (H28) |
| before the pilot | O-1 hit definition (H10); O-4 M7 scoring set (H17) |
| before M8 | O-2 one- or two-sided test; O-3 confirmatory contrasts |
| after the pilot | O-5 ablations on both targets; the caps in `configs/agent_report.yaml` from measured cost |
| later, baseline-only | F-1 30–40 seeds (H9; needs `--max-lines-per-pair` in `experiments/endpoint.py`), F-2 a stronger model, F-3 kernel terms, F-4 the cap size, F-5 budget/batch/seed-set sweeps |

**To build:**

| Step | Items |
|:--|:--|
| 6 | ✅ built 2026-12-01 (§9e). Left: C13, D2–D4 (runner, after the grid); E1–E3; the literature backend on real data; one real calibration call |
| 7 | ✅ built 2026-12-01 (§9e). Left: real-data masked campaign and scan (after the grid); O-10, O-11 |
| 8 | the pilot with the H8 criteria; then the caps |
| with D2 | snapshot untracked source files too (H16) |

**Known, accepted for now:** A2 (`run_python` can reach the labels: never offered, checked by
`tools_offered` in `rounds.jsonl`); H19 (the GP is about 26% overconfident on picked rows; σ
rescaling is an O-6 option); H22 (7 drugs have no class key; `target:DNA` has 42 members); H27
(seed-set hits use a line but don't score).

## 10. Files added or changed

| Path | Change |
|:--|:--|
| `src/combo_agent/lab/{oracle,outcomes}.py` | A1 (`n_reps` private), A3 (`OUTCOME_FILES`, `outcome_guard()`, `*.agent/` folders guarded) |
| `src/combo_agent/eval/{leak_scan,runner,metrics}.py` | A4 leak scan (reveal-aware, held-out check); runner: agent config, settings digest, `.agent/` folder, `agent_pilot`; G2 diversity metrics |
| `src/combo_agent/models/{gp,calibrate}.py` | C4 (cell inputs in [0, 1]); G1 calibration gate; optional `extra_terms` (off by default) |
| `src/combo_agent/selectors/` | D1 hit-aware `bo_qei` (`bo_qei_best` = old); `make(name, **settings)`; `agent/`; `experimental.py` |
| `src/combo_agent/tools/` | `campaign.py` (new); store view (A5); hidden args; call logging |
| `src/combo_agent/experiments/` | endpoint experiments (new) |
| `configs/agent_{dev,report}.yaml` | agent settings (new) |
| `tests/` | `test_agent_{skeleton,shortlist,tools}.py`, `test_outcome_guard.py`, `test_endpoint_experiments.py` (new); label-access, oracle, GP, M4, tools tests updated |
| `scripts/{m6_gate.sh,compare_reveals.py}` | M6 gate check (new) |
| `artifacts/m3/gp_calibration.md`, `artifacts/m4/`, `artifacts/endpoint_exp/` | reports copied from `runs/` (new) |
| `docs/` | this handoff; `project-notes/{m6-agent,endpoint-experiments,open-parameters}.md` (new); known-issues section H; CHANGELOG; README status |

**Since `e5cc2a4` (not committed yet).** Step 4 (late 2026-11-30) adds:
`selectors/agent/{records,verdicts,memory}.py` (new), `selectors/agent/{selector,config}.py`,
`tests/test_agent_memory.py` (new), `tests/test_label_access.py` (allowlist), `scripts/verdict_replay.py`
(new), `artifacts/m6/` (new), and doc updates (known issues H18–H23, `m6-decisions.md` O-6,
`m6-agent.md`, CHANGELOG, this page). Step 3b:

| Path | Change |
|:--|:--|
| `src/combo_agent/lab/oracle.py` | per-pair rule (`max_lines_per_pair`, refusals, candidates, `lines_left`), `CAMPAIGN_MAX_LINES_PER_PAIR = 5`, `is_hit_value` |
| `src/combo_agent/selectors/{base,baselines,experimental}.py` | `SelectionContext.max_lines_per_pair`, allowance helpers, `capped_diverse_greedy` moved to `baselines.py`; every selector within the rule |
| `src/combo_agent/eval/{runner,metrics}.py` | `--max-lines-per-pair` (default 5), manifest guard, clean stop; `capped3`/confirmed (+ strict), pre-registered-scores report section; summary without a `random` arm |
| `src/combo_agent/selectors/agent/{shortlist,config}.py`, `tools/campaign.py` | shortlist within each pair's allowance; rule stated in shortlist and tools; "at or above"; prompt/schema hash in settings |
| `configs/agent_report.yaml`, `scripts/m6_gate.sh` | flash-lite and its caps; reference `runs/m4_gp_cap5` |
| `tests/test_pair_rule.py` (new), `tests/test_agent_{skeleton,tools}.py` | the rule's tests; flash-lite report config; a value at the threshold is a hit |
| `docs/project-notes/m6-decisions.md` (new); `target_design.md`, known-issues (H1 decided, H7/H13/H14 partly fixed, H9–H17), `m6-agent.md` (Step 3b), `endpoint-experiments.md`, `open-parameters.md`, CHANGELOG, README, notes index, this handoff | the decisions, the second review, Step 3b |

**Step 5 (2026-12-01, not committed):**

| Path | Change |
|:--|:--|
| `src/combo_agent/selectors/agent/round.py` (new) | the LLM round: seven stages, prompt rendering, call and prompt logs, failure rules |
| `src/combo_agent/selectors/agent/assemble.py` | `validate_picks` (with the scope rule, H25), `ucb_topup` (H7) |
| `src/combo_agent/selectors/agent/schemas.py` (new) | stage-output schemas `...V1`, `submit_analysis` |
| `src/combo_agent/selectors/agent/llm.py` (new) | price table, `CostMeter`, `CapReached` |
| `src/combo_agent/selectors/agent/prompts/` (new) | `system_v1.txt` and seven `*_v1.prompt` |
| `src/combo_agent/selectors/agent/selector.py` | `mode: llm`, result filing, fallback and restore, event loop, `build_llm` refusal, `state_final.json` |
| `src/combo_agent/selectors/agent/{config,surprises,verdicts}.py` | Step 5 settings and `calls_round` 40; noise std saved; verdict text rounding |
| `configs/agent_{dev,report}.yaml` | `calls_round: 40` (still `mode: ucb`) |
| `tests/test_agent_round.py` (new) | the Step 5 gate |
| `docs/` | CHANGELOG; known issues H3/H7/H12/H14 updated, H24–H30 new, agent-builder rules 9–10; `m6-agent.md` Step 5; `m6-decisions.md` O-6 input, O-7, O-8; this page §2, §5, §7, §9c, §9d, §10; README and notes index status |
