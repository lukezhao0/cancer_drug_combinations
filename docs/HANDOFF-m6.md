# Handoff: M6 in progress (Steps 1–7 built and gated without a real LLM; capped grid done; audit 3 fixes; exp6 running; pre-pilot decisions open)

| Field | Answer |
|:--|:--|
| **Date** | 2026-11-30 |
| **Milestone / task** | Fixes before M6 (A1, A3, A4, C4, D1, G1, G2); the 10-seed GP baseline grid; M6 agent Steps 0–3; endpoint experiments; the endpoint decision and Step 3b (per-pair rule, new scores) ([`target_design.md`](target_design.md) §8–11) |
| **Branch / PR** | `m6-agent` (from `m2-m5`) |
| **Status** | **Partial.** Update 2026-12-01 (evening, §9h): **experiment 6 done** (no-skill loss on `capped3` under the rule: −27 / −14 / −8% for k = 4 / 8 / 12; 20 seeds give 80% power for +20%); **H56 measured** (shortlist picks calibrated like `bo_ucb` picks); **the paid plumbing round has not reached the provider yet** (sandbox; $0 spent; run it from a normal terminal, §9h); unit suite 459 passed / 37 skipped. **Next: plumbing round, then the team sets O-6, O-9, O-12, then the pilot.** Update 2026-12-01 (morning, audit 3, §9g): **the capped grid finished (100/100) and every after-grid check passed** (skeleton gate 352/352 identical, unit 445 passed / 37 skipped, real-data 205 / 1, FakeLLM real-data dry run clean for all four variants); **the runner patch is applied** (one `bo_ucb` seed rerun: 352/352 identical); an independent audit found no leak and no fairness break, and **4 defects were fixed** (H48 per-pick chance, H49 critic revision, H50 reworded set-aside hypothesis, H51 settings digest), 4 left open (H52, H54–H56); **experiment 6 (no-skill stand-ins under the rule, for O-12 and F-1) is running** in `runs/endpoint_cap5`. **Next: commit (team), restart exp6 with 4 workers, decide O-1, O-4, O-6–O-14, E1–E3, one paid call, then the pilot.** Earlier, 2026-12-01 (01:40, audit 2): an independent audit of Steps 5–7 found and fixed 5 defects (H39–H43; the worst: a schema retry replayed its own failure from the cache, H41; an LLM observation could overwrite a code verdict, H40) and logged 4 open minor ones (H44–H47); options for O-6 (`per_expectation`), H30 (chance rates per expectation) and O-10 (`literature_needs_pmid`) are built; the runner changes H14/H26/H36 are a tested patch waiting for the grid; **what to run when the grid ends is §9f** (`scripts/m6_after_grid.sh`). Earlier, 2026-12-01 (01:00): **Steps 6 (safety) and 7 (variants) are built and gated on a scripted provider and FakeLLM** (§9e); no real call has been made. Two bugs found and fixed on the way (H31 a refused label read became a quiet fallback; H32 `agent_single_hyp` got no feedback). Earlier on 2026-12-01: **Step 5 (the LLM round) is built and gated on FakeLLM** (`mode: llm`; §9c). The capped baseline grid `runs/m4_gp_cap5` is **running** (51/100 at 00:23, no errors, about 02:10 to finish; code pinned, H18, and the baseline modules still byte-identical to the pin). **Next: when the grid ends, §9c; decide O-6, O-7, O-8 before the prompts are frozen; then Step 6.** |
| **Committed?** | Steps 0–3 and the endpoint experiments: `e5cc2a4`. **Everything since (Step 3b, Steps 4–7, audits 2–3, the runner patch, experiment 6, decisions D-6 to D-13, the reports, the guides and explainers): committed 2026-12-01 (evening) on `m6-agent` with `scripts/commit_m6.sh` (six commits, not pushed).** Still to add: the plumbing report (§9h) |
| **Read first** | this page (**§9h: the latest state, how to commit and the order of work**; §9f: the audit of 2026-12-01 and the order of work after the grid**; §9d: every open item) → [`project-notes/m6-decisions.md`](project-notes/m6-decisions.md) (the decisions, what is deferred and what is open) → [`project-notes/m6-agent.md`](project-notes/m6-agent.md) (plan, status, corrections) → [`project-notes/known-issues.md`](project-notes/known-issues.md) (rules, section H) |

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
