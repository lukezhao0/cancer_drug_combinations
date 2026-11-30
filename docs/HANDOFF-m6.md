# Handoff: M6 in progress (agent Steps 1–3 built; endpoint decision pending)

| Field | Answer |
|:--|:--|
| **Date** | 2026-11-30 |
| **Milestone / task** | Fixes before M6 (A1, A3, A4, C4, D1, G1, G2); the 10-seed GP baseline grid; M6 agent Steps 0–3; endpoint experiments ([`target_design.md`](target_design.md) §8–11) |
| **Branch / PR** | `m6-agent` (from `m2-m5`) |
| **Status** | **Partial.** The agent runs end to end but still picks exactly what `bo_ucb` picks: the LLM round (Step 5) isn't built. **Blocked on one team decision: the primary endpoint (H1).** |
| **Read first** | this page → [`project-notes/m6-agent.md`](project-notes/m6-agent.md) (plan, status, corrections) → [`project-notes/endpoint-experiments.md`](project-notes/endpoint-experiments.md) §4 (the decision) → [`project-notes/known-issues.md`](project-notes/known-issues.md) (rules, section H) |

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
| Surprises on real seed 0 (\|z\| > 2) | 28 of 304 results (9%; about 5% if calibrated) | Step 2 gate, one seed |

## 5. Caveats and known problems

- **H1 blocks Step 5.** Raw synergy hits can't rank our baselines and can be gamed. The recommended
  endpoint (`capped3` primary, confirmed pairs secondary, 40 seeds, maybe a 5-lines-per-pair cap
  for every strategy) is a recommendation, not a decision.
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

- **Unit** (no data, no key): `uv run pytest -q` → **301 passed, 36 skipped** (2026-11-30).
- **Real data, agent and guards** (both bundles installed, no key):

  ```bash
  COMBO_INTEGRATION=1 COMBO_OFFLINE=1 uv run pytest -q tests/test_agent_skeleton.py \
    tests/test_agent_shortlist.py tests/test_agent_tools.py tests/test_label_access.py \
    tests/test_outcome_guard.py tests/test_endpoint_experiments.py
  ```

  Expect 95 passed, plus 1 more where worker processes are allowed (2026-11-30: 95 passed, 1 skipped
  in a sandboxed shell).

- The M2–M5 real-data set and the M1 rebuild tests are as in [`HANDOFF-m2-m5.md`](HANDOFF-m2-m5.md) §7.
- `tests/test_label_access.py` allowlists every file that names an outcome file. New this round:
  `scripts/compare_reveals.py` (reads finished campaigns' reveals for the gate; never run during a
  campaign). Review any further addition.

## 8. Open questions (need a team decision)

| Question | Options | Recommendation |
|:--|:--|:--|
| **Primary synergy endpoint (H1)** | raw hits / `capped3` / distinct / confirmed | **`capped3` primary, confirmed hit pairs secondary**; raw hits and distinct descriptive only |
| Seed count for agent comparisons | 10 / 20 / 30 / 40 | **40** (30 at least) on synergy; decide the M8 budget with it (up to $1,000 per agent variant at the $25 cap) |
| Per-pair cap as a campaign rule | none / 5 lines per pair for every strategy | **Consider 5**: +45% distinct, +35% confirmed, half the noise for `bo_ucb`. If adopted: rerun the baselines with the cap ($0, about 5 h) and enforce it in the agent's assembly |
| Synergy kernel terms | keep / pair+drug | **Keep today's kernel** |
| Ablations on both targets or synergy only | both / synergy only | decide after the pilot's measured cost |

Write the outcome into `target_design.md` §11/§13 and the CHANGELOG **before** the Step 5 prompts.

## 9. Next steps

In order (details per step in [`project-notes/m6-agent.md`](project-notes/m6-agent.md) §3):

1. **Team: decide the endpoint** (§8). If the per-pair cap is adopted, rerun the baselines under it.
2. **Small fixes (H7):** one shared hit function (`>=`), prompt files hashed into the agent's
   settings digest.
3. **Step 4, memory:** `records.py`, `memory.py` around SHELDON `State`; seed-set-median verdicts
   (H2), `stagnating=False` (H5), per-pair frozen predictions (H6), `state_rNN.json` snapshots.
4. **Step 5, the LLM round:** `round.py`, `assemble.py`, `prompts/*_v1`, minimal `llm.py`; ID
   prefixes for concurrency (H3); diversity-aware top-up (H7). Gate on `FakeLLM`.
5. **Step 6, safety:** `AgentBackend`/`AgentLLM` (temperature 0, E4), own price table, `CostMeter`,
   `llm_calls.jsonl`, leak scan over prompts; close E1–E3 (independent: a good task for a second
   person), E7, E9, C13, D2–D4.
6. **Step 7, variants:** `no_lit`, `single_hyp`, `masked` (+ mask-aware leak scan, H4).
7. **Step 8, pilot:** 6 flash-lite campaigns (cap $40) with the H8 criteria, then one hydrogen
   calibration campaign; set the `agent_report.yaml` caps from measured cost.
8. M7 (held-out scoring of frozen predictions, tertile cuts from selectable lines), then M8.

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
