# Changelog

Newest first. Decision numbers refer to the table in
[`project-notes/m1-freeze-and-splits.md`](project-notes/m1-freeze-and-splits.md) §2.

## 2026-12-02: work since 2026-12-01 committed; notes imported; commit script updated

- **Committed on `m6-agent`** with `scripts/commit_m6.sh` (six commits after `3393ee6`, not pushed): the M6 agent
  fixes and decisions D-14 to D-26, the runner and scans, M7/M8 and E1-E3, the scripts, the reports of the
  plumbing rounds and of the v3 grid, and the docs. What each commit holds: HANDOFF-m6 §9s.
- **Imported into `docs/`:** explainers `m6-plumbing-v2-explained-2026-12-01`, `m6-prompt-iterations-explained-2026-12-02`,
  `m8-pre-grid-audit-explained-2026-12-01`, `m8-results-explained` (with figures); guide `k0-hydrogen-run-steps`;
  audit records `m8-plan-audit-2026-12-01`, `plan-audit-2026-12-01-while-m8-v3-runs`,
  `plan-audit-2026-12-01c-next-experiments`. Their figure scripts are in `scripts/explainer_figures/`. Indexes
  updated (`explainers/`, `guides/`, `project-notes/`, `project-notes/audits/` READMEs).
- **`scripts/commit_m6.sh`:** groups for this batch (covering `tests/test_agent_capacity_fixes.py`,
  `tests/test_agent_stale.py`, `scripts/m8_status.py` and the other files the pre-grid audit found missing), the
  new notes and figure scripts in `import`, and the header documents how to add the next batch.
- Run reports copied for git: `artifacts/m8/k0_hydrogen_plumbing_report.md` (FAIL on H8, 69%)
  and `artifacts/m8/replay_report_1thread.md` (the v3 replay check with one thread, H86: identical).
- Unit suite on the committed tree: 591 passed, 37 skipped, 6 xfailed (the strict E1 tests, H89).
- No code changed; H87-H91 remain the next work (§9r).

## 2026-12-01 (late night): k0-hydrogen plan audit; steps before the check (H87-H91)

- The hydrogen plumbing round (`runs/m8_k0_hydrogen_plumbing`) **failed H8** (33 of 48 LLM slots, 69%); cost,
  schemas, temperature, replay and scan passed. Cause found (H87): critic drops are filled by `bo_ucb`.
- Planned before the k0 check (no code changed yet): refill critic-freed slots under `fill_slots` (H87), the
  memory probe on hydrogen (H88), the E1 rules in the live leakage filter (H89), the billing check for reasoning
  tokens (H90), and relaunch `standin_k0` (H91). Order of work: HANDOFF-m6 §9r.

## 2026-12-01 (night): v3 checked; the k0-hydrogen experiment built (D-26, H86)

- **v3 finished** (80 of 80, $62.52) and `scripts/m8_after_grid.sh` ran: M8 trace check PASS; confirmatory test
  (D-25) **not shown**: `agent` 62.0 vs `bo_ucb` 85.7 synergy `capped3` (−23.7, 95% CI −40.8 to −7.9; 1 of 10
  seeds ahead; p 0.99); `standin_k8` 80.3. Literature audit: 5 of 1,997 shown abstracts flagged.
- **H86:** the replay check failed on 3 of 4 campaigns because the replay ran with multi-threaded BLAS; with one
  thread all 4 are identical. The check scripts now default to one thread.
- **D-26, the k0-hydrogen experiment:** `agent` × synergy × seeds 0–19 on `gemini-4-hydrogen`, the LLM choosing
  all 16 slots. New: `AgentConfig.fill_slots` (wider scope IDs, explore told the slot need, one explore retry on a
  thin pool, repair without refusals), `system_v1` text for 0 model slots, runner `--seed-file` and grid
  `agent_k0`, `standin_k0`, `m8_report.py --standin`, `m6_pilot_check.py --ref` with several grids,
  `configs/agent_k0_hydrogen.yaml`, `tests/test_agent_fill_slots.py`. With the flag off every prompt renders as
  before (v3's M8 report regenerates byte for byte).

## 2026-12-01 (evening): plan audit while the grid runs; M7 and M8 scoring pre-registered (D-23 to D-25)

- **Audit** of the remaining plan while `runs/m8_agent_v3` runs (no `src/` module the grid uses was edited).
- **H82 / D-23:** every frozen prediction so far is a lineage rule and no lineage has more than 2 held-out lines,
  so design §9's per-prediction test is almost never testable. Kept as primary; a pooled per-hypothesis score with
  an exact permutation test added. Pre-registered before any held-out outcome was looked at.
- **H83 / D-24:** `agent_masked__syn__s0` filled 34% of its LLM slots; the grid keeps running; the share is
  reported next to every agent-arm score.
- **D-25 (O-2, O-3):** one confirmatory test, `agent` > `bo_ucb` on synergy `capped3`, one-sided Wilcoxon, 10 seeds.
- **New:** `eval/m7.py` (held-out scorer), `eval/m8_report.py` (agent-aware report on top of `metrics.py`, H84),
  E1–E3 tests and a post-hoc literature leak audit, `scripts/m8_after_grid.sh`.

## 2026-12-01 (14:31-14:50): full grid running on `runs/m8_agent_v3`; masked H8 failure accepted (D-23, H82)

- **Full grid started 14:31** (80 campaigns, `stale_rounds: 3`, `capacity_fixes`). Seed 0, synergy: `agent` 98%,
  `agent_no_lit` 98%, `agent_single_hyp` 86% of LLM slots; `full` refusals 0-5 per campaign (H81 fixed).
- **H82:** `agent_masked__syn__s0` 34% (H8 FAIL): with no live hypothesis, flash-lite answers explore with nothing
  (9 of 20 rounds), so the LLM slots go to `bo_ucb`; masked one-pair hypotheses empty the pool each round.
- **D-23:** the grid keeps running; masked is reported with per-campaign H8 shares and an H8-passing sensitivity
  analysis. Fix (one explore retry when nothing is live) for a later run.

## 2026-12-01 (afternoon, later): 20-round check PASS; stale hypotheses set aside by code (D-22, H81)

- **Check `runs/m8_agent_v2`** (4 variants, synergy, seed 0): PASS. LLM share 88-95%, 0 fallbacks, scans clean,
  $0.82-1.03 per campaign.
- **H81:** the live set filled to 20 by rounds 10-13 and refused 12-27 new hypotheses per campaign. Now
  `stale_rounds: 3`: code sets aside a hypothesis no pick cited for 3 rounds (revivable; fallback rounds
  don't count). Tests: `tests/test_agent_stale.py`. Monitors show stale set-asides, revivals and `full` refusals.
- **Next:** the full grid on `runs/m8_agent_v3` (new digest).

## 2026-12-01 (afternoon): paid grid stopped at seed 0; capacity fixes (D-21, H77-H80)

- **`runs/m8_agent` stopped and abandoned.** Seed 0: the LLM filled 24-45% of its slots (H8: 83%); live
  hypotheses had no candidate IDs (H77) and the live set filled with untestable ones (H78); one 0-paper PubMed
  query ran 16 times (H79); a stale free-tier process wrote one campaign into the folder (H80).
- **`capacity_fixes: true`** in both configs: IDs for open scope pairs before assemble, code set-aside of
  hypotheses with no open pair, refusal of exhausted or duplicate-scope registrations, no rerun of 0-paper
  queries. New prompt-source digest. Tests: `tests/test_agent_capacity_fixes.py`.
- **`scripts/m6_pilot_check.py`:** no crash on unfinished campaigns; `--seeds` / `--selectors`; replay settings
  from the manifest (H75). `LiveCalls` counts refused requests (H74).
- **Next:** a 20-round check of 4 campaigns, then the grid on `runs/m8_agent_v2` (`HANDOFF-m6.md` §9o).

## 2026-12-01 (13:17 PST): the full grid started; review findings H72-H76 logged

- **Literature round v2 PASS** (`runs/m6_plumbing_lit2`): 6 searches, 5 with papers (H71 confirmed); $0.043 a round,
  22 of 24 LLM slots, identical replay.
- **Full grid started:** `--grid agent_main`, `runs/m8_agent`, 4 workers, paid key; the free-tier run moved to
  `runs/m8_agent_freetier`. Checks while it runs and after: `HANDOFF-m6.md` §9n.
- **Logged for after the grid** (none blocks it): H72 salvaged observations lost on replay; H73 leak-scan
  exemption one round off (over-flags only); H74 the pilot check's live-request count is always 0; H75 no
  campaign filter in the pilot check; H76 minor items.

## 2026-12-01 (night): AI Studio paid plan; Vertex AI removed; no request pacing by default (D-20, H70)

- **Provider:** Google AI Studio on a paid plan with a new key in `.env` (`OPENAI_API_KEY`; the old one kept as
  `OPENAI_API_KEY_OLD`). Checked: `gemini-3.5-flash-lite` listed, 30 parallel requests all answered in 1.1 s.
- **Vertex AI removed** (`COMBO_LLM_PROVIDER`, `VertexToken`, the `google/` model prefix, its pre-flight branch,
  `tests/test_agent_vertex.py`, the `google-auth` dependency, the `provider` / `base_url` keys in `llm.json`).
- **The shared rate limit (H69) is opt-in:** set `COMBO_LLM_RPM` (or `COMBO_LLM_LIMIT=1`) to turn it on. Off (the
  default) nothing is paced and the SDK keeps SHELDON's 4 quick retries for a stray 429 / 5xx. One 429's shared
  pause is capped at 300 s. The stale `rate_limit.json` (paused until 11.6 h ahead) is deleted; `rate_limit.log` kept.
- Kept: the pre-flight's 401/403 = unreachable, SHELDON's 8-attempt retry ladder. Campaign settings unchanged.
- **`runs/m8_agent` is not resumed:** all 6 started campaigns fell back on rate limits; restart on a fresh `--out`.
- **H71:** `search_literature`'s description asks for 2-4 key terms and a retry with fewer when nothing comes back
  (the literature round's one search, 8 words, returned 0 papers). Changes the prompt-source digest.

## 2026-12-01 (afternoon): shared provider rate limit across workers (H69)

- The full grid (`--grid agent_main`) hit Gemini 429s with 4 and 6 workers. All workers now share one request and token budget, pause together on a 429 (using the provider's retry hint) and self-tune the shared rate; SDK retries off; SHELDON's retry ladder 8 attempts. Campaign settings unchanged: `runs/m8_agent` resumes. No separate pilot: seed 0 of the full grid is the check (D-19).

## 2026-12-01 (midday): pre-pilot decisions D-14 to D-18; H52, H55, H67 b, H68; pilot check; `agent_main` grid

- **Decided** (`project-notes/m6-decisions.md`): D-14 verdicts `per_expectation`, z0 1.0, inflation 1.07
  (O-6); D-15 `min_model_slots: 8` and H8 as a share of the LLM's slots (O-12); D-16 provider-default
  reasoning (O-9); D-17 no set-aside before 8 results while the scope has lines left (H67 b); D-18
  E1–E3 deferred to before any literature result is reported. Seeds stay at 10. Set in both configs.
- **H68 (fixed, found in this audit):** the held-out and masked-name scans matched JSON-escaped text,
  so a name at the start of a line was missed. Rescanned every earlier run: still clean.
- **H52, H55 fixed**; the exploit event log now records a refused set-aside as `exploit_keep`.
- **New:** `--grid agent_main` (four variants × 2 targets × seeds 0–9; LLM only);
  `python -m combo_agent.eval.metrics <out> --with runs/m4_gp_cap5` pools the capped baselines;
  `scripts/m6_pilot_check.py` judges the pilot (criteria 1–6, `--replay` for criterion 5).
- **Docs:** entries dated 2026-12-02 were written on 2026-12-01 and are re-dated; their time-of-day
  labels are not reliable.

## 2026-12-01 (evening): O-9 measured (`low` reasoning collapses the agent); H8 in the plumbing verdict

- **`--reasoning-effort low` round** (`artifacts/m6/plumbing_report_low.md`): explore proposed 1
  hypothesis, then none; assemble returned no picks in rounds 2–3; 1 of 36 LLM slots (default: 32).
  $0.013 per round, cheaper only because it said almost nothing. **Recommendation for O-9: keep the
  provider default** (`reasoning_effort: null`, already in both configs).
- **`scripts/m6_plumbing.py`:** the verdict now has a sixth criterion, "the LLM filled its slots
  (H8: at least 83%)"; the `low` run printed PASS with 1 of 36 slots. Rechecked on past runs: v4
  PASS (89%), v3 FAIL (47%), `low` FAIL (3%).

## 2026-12-01 (later): plumbing round v4 passed; H8 met; plumbing phase done

- **Plumbing round v4 PASS** (`artifacts/m6/plumbing_report_v4.md`): no fallback, replay identical,
  leak scan clean; $0.028 per round (~$0.57 per campaign).
- **H67 met:** capacity 10 / 12 / 12, LLM picks 10 / 10 / 12 = 32 of 36 (89%; H8 about 83%).
  6 observations filed; 6 of 6 registrations valid; the one repair added its pick (H66 works).
- Watch in the pilot: hypotheses narrowing (later rounds: single-pair, lymphoid-only) and quick
  set-asides; `llm_capacity` is in `rounds.jsonl`.
- Logged spend on the four paid rounds: $0.127 + $0.109 + $0.071 + $0.085 = $0.392 (compare with the
  billing console).

## 2026-12-01: plumbing round v3 passed; H64/H65 confirmed; H66 fixed; H67 open (hypothesis capacity)

- **Plumbing round v3 PASS** (`artifacts/m6/plumbing_report_v3.md`): no fallback, replay identical
  with 0 live requests, leak scan clean; $0.024 per round (fewer hypotheses, so fewer analyses).
- **Confirmed fixed:** H64, with 7 LLM observations filed (v2: 0), none salvaged or blank; H65,
  with 5 of 5 registrations valid; H63, where the repair index recounted lines after the accepted
  picks.
- **H66 (Minor, fixed):** the repair index ignored the 6-picks-per-hypothesis cap (3 repair picks
  refused); each hypothesis now shows its picks left. Prompts say no `or` and no `!=` (one comparative
  `resolve` failed on `!=`); H65's explore sentence reworded (with "the hypothesis is lost", round 1
  proposed 1 hypothesis vs 5 in v2).
- **H67 (Major, open):** the LLM filled all the capacity its live hypotheses offered (5, 9, 3 of 12),
  but explore proposed few, single-pair hypotheses and exploit set three aside after one round:
  17 of 36 LLM slots; H8 would fail. The explore prompt now states the capacity rule; check in v4.
- Tests: `tests/test_agent_plumbing_fixes.py` 12 (the H66 test fails on the old code).

## 2026-12-01 (late night): plumbing round v2 passed; audit found H63-H65; fixed

- **Plumbing round v2 PASS** (`artifacts/m6/plumbing_report_v2.md`, `runs/m6_plumbing_v2`): no
  fallback; replay identical with 0 live requests; leak scan clean. $0.036 per round (20.7 calls,
  ~100k input / 3.0k output tokens), about $0.73 per 20-round campaign. H59, H62 confirmed fixed (0
  scope refusals, 0 failed `resolve`, 0 reserved-slot picks); refused picks 14 -> 7, all now "no lines
  left".
- **H63 (Major, fixed):** the repair call reused the first call's scope index, so pairs its accepted
  picks had used up were still offered; 3 of 4 repair picks were refused. The index is rebuilt after
  the accepted picks, and each count says "so at most N of these".
- **H64 (Major, fixed; corrects H61):** none of the 13 "blank" observations had a `content` key
  (flash-lite wrote `title`/`why`, or only verdict reasons), so **v2 filed no LLM observation**
  (v1 filed 8 of 24; most of the other 16 had the same fault). With `plumbing_fixes` the `submit_analysis` tool marks the needed fields
  required, the prompt names `content`, and a blank `content` is salvaged from the other key or the
  verdict reasons (`observation_salvaged`).
- **H65 (Minor, fixed):** 2 of 9 registrations lost to `or` in a context rule; the explore prompt
  now says there is no `or`. Every reserved slot carries "(taken: do not pick)".
- Tests: `tests/test_agent_plumbing_fixes.py` 5 -> 11 (the H63 test fails on the old code). Unit
  suite 470 passed / 37 skipped. FakeLLM real-data dry run with `configs/agent_pilot.yaml`
  (`runs/m6_fake_pilot_v3`): no fallback, leak scan clean.
- The prompts changed, so the v2 cache no longer replays the new code: **plumbing round v3** is
  needed before the pilot (cents).

## 2026-12-01 (night): the plumbing round passed; fixes H59-H62; O-12 revised

- **Plumbing round PASS** (run from a normal terminal; `artifacts/m6/plumbing_report.md`):
  `agent_no_lit`, synergy seed 0, 3 rounds. No fallback; replay identical with 0 live requests; leak
  scan clean; temperature 0 and `json_schema` accepted. $0.042 per round (24 calls, ~116k input /
  3.5k output tokens), so about $0.85 per 20-round campaign.
- **Four defects it exposed, fixed behind `plumbing_fixes`** (off in code, on in both agent
  configs; with it off every prompt renders exactly as before):
  - **H59:** the assemble prompt lists the in-scope IDs per hypothesis (round 2 had lost all 12 LLM
    picks to scope refusals);
  - **H60:** one `assemble_repair` call after refusals;
  - **H61:** blank observations are skipped, not refused;
  - **H62:** reserved slots shown by ID, and the rule grammar stated in the comparative prompt.

  Tests: `tests/test_agent_plumbing_fixes.py` (5).
- `scripts/m6_fake_real.py --config` runs the FakeLLM dry run under a settings file.
- **O-12 recommendation revised to `min_model_slots: 8`** (from 12): the per-pick bar is the same at
  every k, but the detectable effect scales with the LLM's share.

## 2026-12-01 (evening): experiment 6 results; H56 replay; plumbing round

- **Experiment 6 finished** (150/150, 0 failed; `artifacts/endpoint_exp/report_cap5.md`). Under the
  5-line rule, 40 paired seeds: `bo_ucb` `capped3` 84.9; no-skill stand-ins `standin_k4` 61.7 (−27%),
  `standin_k8` 73.2 (−14%), `standin_k12` 78.5 (−8%). O-12 recommendation: `min_model_slots: 12`.
  F-1: 20 seeds give 80% power for a +20% `capped3` gain at every k. Seeds 0–9 are no longer lucky
  under the rule.
- **H56 replay** on `standin_k4` picks (`artifacts/m6/verdict_replay_standin_k4.md`): shortlist picks
  are no worse calibrated than `bo_ucb` picks (fitted inflation 0.99 vs 1.07); O-6 recommendation
  unchanged (`per_expectation`, `verdict_z: 1.0`, `chance_inflation: 1.07`).
- **Plumbing round: not yet made.** Two attempts ran inside a macOS sandbox and never reached the
  provider (first the host was blocked; then the SDK's TLS check through the macOS keychain was:
  `OSStatus -26276`): 15 connection errors each, every round fell back to `bo_ucb`, $0. The report
  wrongly read as a replay pass (H58). `scripts/m6_plumbing.py` now checks the provider with the
  run's own SDK client before paying (exit 3 if unreachable) and opens its report with a PASS/FAIL
  verdict. Both attempts are kept in `runs/m6_plumbing_failed_*`. The round must be run from a
  normal terminal (HANDOFF-m6 §9h).
- `scripts/commit_m6.sh` also commits the experiment 6 report; how to run it is in
  `HANDOFF-m6.md` §9h.

## 2026-12-01 (morning): after the capped grid; M6 audit 3; experiment 6

- **After-grid checks passed:** `runs/m4_gp_cap5` 100/100 (capped `bo_ucb` synergy `capped3` 85.7,
  confirmed 23.7, hits 99.1); skeleton gate 352/352 identical; unit and real-data suites; FakeLLM
  real-data dry run for every variant, scans clean.
- **Runner patch applied** (H14 pilot refuses `mode: ucb`, grid `agent_gate`; H26 `budget_left`; H36
  `LeakScanner.add_terms`); `bo_ucb__syn__s3` rerun reproduces 352/352 reveals.
- **Audit 3** (independent review, no leak or fairness break found). Fixed:
  - **H48:** chance per pick from its saved prediction (`verdicts.chance_of`, `chance_inflation`),
    with the spread in the prompt;
  - **H49:** a critic revision may only keep, drop or re-cite the assembled picks; an unreadable
    critic keeps them (O-14);
  - **H50:** a reworded set-aside hypothesis is refused;
  - **H51:** the settings digest covers the modules that write LLM-facing text;
  - **H53:** prompt text (`exploit_v1`, `system_v1` absolute branch).
  - Open: H52, H54, H55, H56.
- **Experiment 6** (`experiments/endpoint.py --only exp6`; `standin_k12`): the no-skill stand-ins under the 5-line rule,
  for O-12 and F-1; preflight against the capped grid; code snapshot with untracked files (H16).
  Running in `runs/endpoint_cap5`.
- **Literature backend** builds on real data under the outcome guard; a cached query works offline.

## 2026-12-01 (night): M6 audit 2: five defects fixed, O-6 options and evidence, after-grid patch

Done while `runs/m4_gp_cap5` ran; only agent modules, scripts, tests and docs changed (the baseline
modules still match the grid's `code.diff`). No LLM call was made.

- **Fixed:**
  - **H41:** a stage's schema retry is now a different request (a fixed note is appended), so the cache
    can't replay the failed answer.
  - **H40:** an LLM observation can't fold into a code-filed result and overwrite its verdict.
  - **H39:** tallies keep the code's verdicts on results apart from the LLM's own evidence, and each
    hypothesis shows what chance alone would give for its own picks.
  - **H42:** the memory snapshot is a deep copy (fallback restores dropped stale events).
  - **H43:**
    - pick refusals are shown next round;
    - `single_hyp` is no longer asked for observations;
    - a critic revision with no valid pick is rejected;
    - the analysis prompt is logged before the conversation.
  - **H38:** `empty_answers` per round in `rounds.jsonl`.
- **Options built (decisions pending):**
  - `verdict_basis: per_expectation` (O-6, H24);
  - `no_skill_rates` per expectation (H30);
  - `literature_needs_pmid` (O-10, H34);
  - "round r of R" in the prompts (H26; shown once the runner gives `budget_left`).
- **Prompts:** `system_v1.txt` (per-expectation verdict text, chance text), `exploit_v1.prompt`
  (judge by results), `analysis_v1.prompt` (PMID rule; no observations in `single_hyp`). Still
  provisional until the decisions; they count as frozen at the pilot.
- **Scripts:**
  - `scripts/verdict_replay.py` covers `below_median` and every basis, and prints `no_skill_rates`
    blocks;
  - `scripts/m6_after_grid.sh` (new) runs the after-grid checks in order;
  - `scripts/m6_fake_real.py` (new) is a real-data FakeLLM dry run (prompt sizes per stage, wall time,
    scans).
- **The capped grid finished** (100/100, no errors): `artifacts/m4/gp_cap5_report.md` (capped `bo_ucb`
  synergy: `capped3` 85.7, confirmed 23.7, hits 99.1, the bar to beat) and the capped verdict replay
  `artifacts/m6/verdict_replay_m4_gp_cap5.md` (`per_expectation` at z0 = 1 meets the bar on every
  expectation).
- **Staged, for after the grid** (frozen modules; tested in a copy of the tree): `SelectionContext.budget_left`
  filled by the runner (H26), grid `agent_gate` and the pilot's refusal of `mode: ucb` (H14),
  `LeakScanner.add_terms` (H36). See `HANDOFF-m6.md` §9f.
- **Tests:** `tests/test_agent_audit_fixes.py` (18, new); `tests/test_agent_round.py` updated. Agent,
  guard and tool suites: 194 passed, 6 skipped.
- **Docs:**
  - known issues H39–H47 (new) and rule 12;
  - status updates to H14, H24, H26, H30, H34, H36 and H38;
  - decisions O-6, O-10, and O-13 (new);
  - `HANDOFF-m6.md` §9f;
  - `m6-agent.md` status.

## 2026-12-01 (later): M6 Steps 6–7, safety rules and the ablation variants; second audit

Built while `runs/m4_gp_cap5` runs. No module a baseline worker imports was edited: `tools/`,
`selectors/agent/`, one new `eval/agent_scan.py` (imported by nothing on the campaign path), configs,
tests, docs. No real LLM call was made.

- **Provider (`selectors/agent/llm.py`):** `AgentLLM` puts `temperature` (0) and an optional
  `reasoning_effort` into every request, so into every cache key (E4), and adds a hash of the output
  schema's JSON to the key (H13); `AgentBackend` sends both settings; `RecordingCache` records each
  lookup's key; `build_llm` refuses a model outside our price table and missing credentials; the cache
  file is explicit (`$COMBO_AGENT_LLM_CACHE` / `$SHELDON_CACHE` / `<data cache>/llm_cache/agent.db`),
  refused inside any `*.agent/` folder, and recorded in the run's `llm.json`. The Step 5 refusal of a
  real provider is lifted; tests must inject the LLM (agent-builder rule 10).
- **H31 (found and fixed):** a refused read of an outcome file inside an LLM round was shown to the
  model as tool text and would have become a quiet bo_ucb round. It now ends the analysis and stops
  the campaign (`fallbacks.jsonl`: `outcome_access`).
- **H29:** variants with literature build the leakage-filtered PubMed search (audit
  `literature_audit.jsonl`) or stop; E1–E3 still open.
- **`eval/agent_scan.py` (new):** leak scan of an agent run folder, tool log **and prompts**,
  reveal-aware, held-out check; in masked runs it also knows the codes (H4) and flags any real drug
  name, synonym or ChEMBL ID in tool outputs, `tools.json` or prompts. Added to the label-access
  allowlist (H37, to review).
- **Masking (`selectors/agent/masking.py`, new; H33, rule 11):** codes `D001`… in a fixed hash order
  (`mask.json`); `MaskedView` prints codes at the source and resolves codes only, without echoing a
  refused name; tools print `store.public_drug_id` / `view.public_pair` (identity outside masked runs);
  neutral schema examples (H15) and `tools.json`; masked wording in `system_v1.txt` and
  `explore_v1.prompt`. A text-rewriting mask was tried and dropped: it would confirm a guessed name.
- **H32 (found and fixed):** `agent_single_hyp` saw no feedback; its result notes are now read back,
  tallied, shown (latest 8) and reviewed by exploit (`memory.result_notes`).
- **Call log:** cache key, template, template hash, model and temperature per call.
- **Config:** `reasoning_effort` (default provider's; O-9), `max_tokens`; `configs/agent_pilot.yaml`
  (`mode: llm`, not to be run before HANDOFF §9e is done).
- **Tests:** `tests/test_agent_safety.py` (7) and `tests/test_agent_variants.py` (8), new;
  `tests/test_agent_round.py` updated (19: fake literature backend, provider refusals, masked text).
- **Docs:** known issues H4, H13, H15, H29, E4, E7 updated, H31–H38 new, rules 10–11; decisions
  O-9 to O-12; `m6-agent.md` Steps 6–7; handoff §9e (the order of work after the grid).

## 2026-12-01: M6 Step 5, the LLM round on FakeLLM; plan audit

Agent-only changes, built while `runs/m4_gp_cap5` runs: no module a baseline worker imports was
edited (`eval/`, `lab/`, `models/`, `selectors/{__init__,base,baselines,experimental}.py` are
byte-identical to the grid's pinned `code.diff`). No real provider can run yet: `mode: llm` needs an
injected LLM until Step 6.

- **`selectors/agent/round.py`** (new): the seven-stage round (exploit, explore, select, candidate
  analysis one hypothesis after another (H3), comparative, assemble, critic) on SHELDON's `LLM`
  (`complete`, `converse`) with our own Jinja prompts. A single-call stage gets one retry; a second
  unparsable answer, a cap or any exception → the selector's bo_ucb round. An analysis without its
  submit call gets one recovery call with its tool results (H12); if that fails it contributes
  nothing (H28). Comparative requests are resolved to IDs by code. Writes `rounds.jsonl`,
  `llm_calls.jsonl`, `prompts.jsonl` (every prompt in full) and `tool_calls.jsonl`.
- **`selectors/agent/assemble.py`:** `validate_picks` (issued ID, untested, not in the batch, cited
  hypothesis live **and covering the pick's pair** (H25), ≤ 6 per hypothesis, valid expectation,
  per-pair allowance; a reason for every refusal) and `ucb_topup`, bo_ucb's diverse greedy pick
  continued from the picks made (H7; equals bo_ucb's batch when continued from its own first picks).
- **`selectors/agent/schemas.py`** (new): lenient stage-output schemas named `...V1` (H13); hashed
  into the agent settings. **`prompts/`** (new): `system_v1.txt` (the three scores, the 5-line rule,
  paid-only scoring (H27), the verdict rule per basis with the no-skill rate (H19)) and seven
  `*_v1.prompt` templates.
- **`selectors/agent/llm.py`** (new): our price table (cost recomputed from tokens) and `CostMeter`
  (round: calls, USD, tokens; campaign: USD). The Step 6 provider subclass is still to do.
- **`selectors/agent/selector.py`:** `mode: llm`; each LLM pick's result filed next round with both
  code verdicts; memory restored on a fallback; one persistent `asyncio.Runner`; `state_final.json`
  at close; the LLM and store resolved outside the fallback, so a missing provider stops the run
  instead of silently becoming bo_ucb. **`surprises.py`:** the noise std is saved with each pick (P4).
- **`selectors/agent/config.py`:** `mode: llm`, `select_k`, `analysis_tool_calls`,
  `max_new_hypotheses`, `max_picks_per_hypothesis`, `max_requests`, `no_skill_rate`; `calls_round`
  30 → 40 (also in both YAML files; H12). The YAML files stay `mode: ucb` (the skeleton gate needs it).
- **`verdicts.py`:** the model's prediction in the verdict text is printed with `np.rint` (no "-0").
- **Tests:** `tests/test_agent_round.py` (18, synthetic world + FakeLLM + a toy feature store):
  top-up = bo_ucb (6 cases), validation refusals, prompt text, a toy campaign end to end with every
  LLM pick in a live hypothesis' scope, results filed with both verdicts and the noise std, exactly
  one fallback round for one broken answer (memory restored), all-capped campaign = the bo_ucb
  campaign, identical replay, the per-pair rule, the recovery call, a real provider refused.
  Agent, memory, tools, pair-rule, label-access and guard suites: 178 passed, 6 skipped.
- **Docs:** known issues H3, H7, H12 fixed, H14 partly; new H24–H30 (audit); `m6-agent.md` Step 5;
  `m6-decisions.md` O-6 input, O-7, O-8; handoff §9c (what to do after the grid).

## 2026-11-30 (late): M6 Step 4, the agent's memory; verdict replay; plan audit

Agent-only changes: no module a baseline campaign imports was edited, so the capped grid
`runs/m4_gp_cap5` (started 23:00 from the uncommitted Step 3b tree) is unaffected. Its exact code
was pinned first: `runs/m4_gp_cap5/code.{commit,diff,status,untracked.tgz}` (H18).

- **`selectors/agent/records.py`** (new): `HypothesisDraft`, `HypothesisSpec`, design §9
  `Prediction`, `Pick`, `SavedPrediction`, `Verdict`, `ObsMeta`.
- **`selectors/agent/verdicts.py`** (new): code verdicts on our own results, absolute (hit threshold
  or **seed-set median**, margin = GP noise std; H2) and residual (z against the prediction saved at
  pick time; H11); `verdict_basis` picks the one filed (`residual` default, `absolute`, `agree`).
- **`selectors/agent/memory.py`** (new): `AgentMemory` on SHELDON's `State`. Scope `target:GENE` /
  `target:DNA` classes expanded to pool pairs and frozen; one `Prediction` per pair at registration
  (H6); rules checked on the store view; cap 20 live, 3-round cooldown with `stagnating=False` (H5);
  provisional can't refute; LLM files only literature/database observations; dropped verdicts
  reported (H21); `single_hyp` keeps results as notes; `snapshot()`/`restore()` round-trip exactly.
- **`selectors/agent/selector.py`:** the skeleton builds the memory, files surprises and writes
  `state_rNN.json` every round. Picks unchanged.
- **`selectors/agent/config.py`:** `max_live_hypotheses`, `cooldown_rounds`,
  `max_pairs_per_hypothesis`, `verdict_z`, `verdict_basis`; `verdicts.py` hashed with `records.py`.
- **`scripts/verdict_replay.py`** (new, allowlisted in `tests/test_label_access.py`: reads finished
  campaigns' reveals): verdict shares on baseline picks, from the campaigns' saved pick-time
  predictions (or a GP refit). Report: `artifacts/m6/verdict_replay_m4_gp_main.md`.
- **Result (`bo_ucb` synergy, seeds 0–9, 3,200 picks):** the history median drifts (seed 0: −0.4 →
  15.1 at round 10; H2 confirmed); absolute `above_median` "supports" 80% of plain `bo_ucb` picks
  (H11 confirmed); residual at z0 = 1: 17% supports / 18% refutes / 65% neutral; mean z −0.006 but
  sd(z) 1.26, 10.2% with |z| > 2 (H19).
- **Tests:** `tests/test_agent_memory.py` (44; 1 needs `COMBO_INTEGRATION=1`). Full unit suite: 375 passed, 37 skipped (was 332 / 36).
- **Docs:** known issues H18–H23 (plan audit); `m6-decisions.md` O-6 (verdict basis and margin);
  `m6-agent.md` Step 4; handoff §9.

## 2026-11-30: the per-pair game rule, the pre-registered scores, one hit rule (M6 Step 3b code)

Builds the decisions in `project-notes/m6-decisions.md`. Baseline behavior without the rule is
unchanged. Grids run through the runner now play by the rule by default.

- **`lab/oracle.py`:**
  - `Oracle(max_lines_per_pair=...)` refuses a batch that takes a drug pair past the limit (seed set
    included);
  - `candidate_frame()`/`candidates()` leave out pairs at the limit; `lines_left(a, b)`;
  - `CAMPAIGN_MAX_LINES_PER_PAIR = 5`;
  - `is_hit_value` (`>=`) is the one hit rule (H7).
- **Selectors:**
  - `SelectionContext.max_lines_per_pair`; `base.pair_allowance`, `capped_order`, `pair_codes`,
    `tested_per_pair`; `baselines.capped_diverse_greedy` (moved from `experimental.py`).
  - Every baseline keeps each pair within its allowance in a batch.
  - The experimental selectors use the smaller of their own cap and the campaign's.
- **`eval/runner.py`:**
  - `CampaignSpec.max_lines_per_pair` (default `None`);
  - grids and the CLI default to 5 (`--max-lines-per-pair`, 0 = off);
  - the rule goes into the manifest, and a folder made under another rule is refused;
  - a campaign stops cleanly when nothing is left to run.
- **`eval/metrics.py`:**
  - `capped3_at_320`, `confirmed_at_320` (+ `strict_*` for synergy), paired p vs `bo_ucb` for each
    score;
  - a "Pre-registered scores" section first in `report.md`, with the grid's rule;
  - the summary no longer fails without a `random` arm (partial grids).
- **Agent:**
  - the shortlist's per-pair limit is the smaller of its own and the pair's remaining allowance;
  - the shortlist header and `query_model`/`resolve` state the rule;
  - tool text says "at or above" the threshold (a value exactly at the threshold is a hit, as for the
    oracle);
  - the agent's settings hash `prompts/` and `records.py` (H7, part of H13).
- **`configs/agent_report.yaml`:** flash-lite, $6 / $0.60. **`scripts/m6_gate.sh`:** reference
  `runs/m4_gp_cap5`.
- **Tests:**
  - new `tests/test_pair_rule.py` (31 tests): oracle refusals; every selector, the agent and the
    experimental selectors within the rule; `bo_ucb`/`greedy` under the rule == `bo_ucb_cap5`/
    `greedy_cap5`; runner guard and CLI; scores by hand; shortlist and tools; prompt hash;
  - updated: the shipped report config is flash-lite, and `get_history` counts a value at the
    threshold as a hit.
  - Unit: **332 passed, 36 skipped**. Real data (agent, guard, label access, endpoint, oracle, M4):
    153 passed, 1 skipped.
- **Real-data gate:** on synergy seed 0, `bo_ucb` and `greedy` under the rule reproduce
  `runs/endpoint_exp/exp5_cap`'s `bo_ucb_cap5`/`greedy_cap5`: all 352 reveals and every rounds-file
  count identical. Their `capped3` from `eval/metrics.py` (110, 119) and confirmed pairs (32, 37)
  equal the endpoint experiments' own numbers.
- **To run:** the capped baseline grid `runs/m4_gp_cap5`, then the skeleton gate (`HANDOFF-m6.md`
  §6.0).

## 2026-11-30: M6 endpoint and campaign decisions recorded

Docs only; no change to any selector, model, config or data file yet.

- **Decided (team):**
  - scores in order: hits capped at 3 per drug pair (`capped3`, primary), confirmed hit pairs
    (secondary), all hits (tertiary);
  - a game rule of at most 5 cell lines per drug pair for every strategy;
  - 10 seeds and `gemini-3.5-flash-lite` for the full runs, for now;
  - the GP kernel unchanged.
- **New `project-notes/m6-decisions.md`:** the decisions with their evidence, what was kept
  unchanged, the flagged-for-later register (F-1 more seeds, F-2 a stronger model, F-3 kernel terms
  under the rule, F-4 the cap size, F-5 budget/batch/seed-set sweeps), and the open questions with
  their defaults (O-1 to O-5).
- **`target_design.md`:** §11 endpoint and game rule; §12 pilot on the NCI-ALMANAC pool, M2–M5
  boxes ticked; §13 LLM decision.
- **`known-issues.md`:** H1 decided; new H9–H17 from a second review of the M6 plan (seed power,
  hit definition, residual verdicts, call cap vs SHELDON recovery calls, cache key and schemas,
  configs pinned to `mode: ucb`, a real drug name in the tool schemas, endpoint-code provenance,
  thin held-out testing). H3's recommended fix is now to run the analyses sequentially.
- **`m6-agent.md`:** new Step 3b (the rule, the scores, the capped baseline grid); hydrogen
  calibration dropped from Step 8 for now; cost table for flash-lite full runs.
- **`endpoint-experiments.md`:** decision banner, an independent recheck (exact match), and a fix:
  `sweeper` reaches 26% of `bo_ucb`'s `capped3` (27% is `spreader`'s).
- `open-parameters.md`, `HANDOFF-m6.md`, the README status and the notes index updated.

## 2026-11-30: M6 handoff, gate scripts and result reports in git

Docs and tooling only; no change to any selector, model or data file.

- **`docs/HANDOFF-m6.md`:** current state of M6, decisions, key numbers, the pending endpoint
  decision and the next steps in order.
- **New notes:** `project-notes/m6-agent.md` (the 8-step plan with per-step status, the changes from
  the plan in Steps 1–3, and the corrections to apply in Steps 4–8), `project-notes/endpoint-experiments.md`
  (results and the recommended pre-registration), `project-notes/open-parameters.md` (batch, budget
  and seed-set sweeps; status "accepted for now").
- **`known-issues.md`:** G4 fixed (`runs/m4_gp_main`); new section **H** (H1–H8) from the review of
  the M6 plan: the blocking endpoint decision (H1), a drifting verdict median (H2), non-reproducible
  IDs under concurrency (H3), a leak scan blind to masked runs (H4), SHELDON `State` details (H5),
  per-pair frozen predictions (H6), small mismatches (H7: `>=` vs `>` for hits, prompt text not in
  the settings digest, top-up diversity), and a pilot criterion the agent could pass without the LLM
  (H8).
- **`scripts/m6_gate.sh`, `scripts/compare_reveals.py`:** rerun the skeleton gate (agent seed 0 ==
  `bo_ucb` seed 0, reveals and rounds files). Rerun 2026-11-30: identical. `compare_reveals.py` is
  added to the label-access allowlist (it reads finished campaigns' reveals; never run during one).
- **Reports copied from `runs/` (not in git) into `artifacts/`:** `artifacts/m4/gp_main_report.md`
  and figures (the 10-seed GP grid), `artifacts/endpoint_exp/report.md` and `kernel_chosen.json`.
- README status (M4 done with the GP grid; M6 Steps 1–3), project-notes index, M4 note banner.
- `scripts/make_m4_figures.py` is executable.

## 2026-11-30: endpoint experiments (baseline-only evidence for the endpoint decision)

Synergy hits at 320 over 10 seeds can barely separate two methods (jackpot pairs; `bo_ucb` 34–238
by seed). Five baseline-only experiments behind one command give the evidence to pre-register the
endpoint, the seed count and the per-pair cap, and to decide on the synergy kernel. No LLM, no cost.

- **`experiments/endpoint.py`** (`run` / `status` / `analyze` / `preflight`):
  - exp1: bo_ucb, greedy, bo_qei, random × new seeds 10–39 (0–9 reused from `runs/m4_gp_main`);
  - exp2: two gaming strategies × seeds 0–39;
  - exp3: 3A calibrates four synergy kernel variants, then 3B runs bo_ucb with the variant chosen
    by a fixed rule × seeds 0–9;
  - exp4: a no-skill agent stand-in (bo_ucb's first 4 or 8 picks, the rest random from the M6
    shortlist) × seeds 0–9;
  - exp5: bo_ucb and greedy with at most 5 lines per pair × seeds 0–9.
  - One process pool, highest priority first, resumable, a failed job is logged and the rest go on;
    `run.log`, `status.json`, `errors/`; a code snapshot and a manifest per folder.
- **Seeds 10–39** live in the run folder's own `seed_sets.json`: seeds 0–9 copied from the
  published file (unchanged) plus 10–39 from the same generator (`lab/splits.py:seed_sets`); the
  build refuses to extend if the generator does not reproduce 0–9.
- **`experiments/endpoint_metrics.py`:** hits, log hits, hits capped at 3 per pair, distinct hit
  pairs, confirmed hit pairs (≥ 2 hit lines), real synergy pairs found, top-100 recall; validity
  (vs random and the gaming strategies), paired noise, simulated power and seeds needed for 80%.
  Reads only through allowlisted readers (`eval/metrics.py:load`, `models/calibrate.py:load_selectable`).
- **`experiments/kernel_variants.py`** and **`models/gp.py`:** optional synergy main-effect terms,
  `GPModel(extra_terms={"syn": ("pair", "drug")})`: a pair term and a per-drug term, neither with a
  cell factor. Off by default; the default path is unchanged (the preflight reproduces
  `runs/m4_gp_main`'s bo_ucb seed 0 exactly).
- **`selectors/experimental.py`:** `spreader`, `sweeper`, `standin_k4`, `standin_k8`,
  `bo_ucb_cap5`, `greedy_cap5`, built by `make()` but kept out of `SELECTORS` (grids unchanged).
- **Tests:** `tests/test_endpoint_experiments.py` (selectors, cap equivalence, kernel terms against
  GPyTorch's posterior, metrics by hand, power size, the pipeline end to end with resume and a
  planted failure). 301 passed, 36 skipped. The real-data preflight passes.

## 2026-11-29: M6 Step 3, the campaign tools and hidden held-out lines (no LLM yet)

- **New `tools/campaign.py`:** `RoundView` (built each round from the `SelectionContext` and the
  agent's store view; never the oracle) and the three tools declared since M2–M5, now registered:
  - `query_model`: the GP's integer mean ± std and P(hit) for both outcomes, over a pair's untested
    lines (optionally a rule), best first. A lookup of this round's predictions, no refit.
  - `resolve`: a pair and optional rule -> its untested experiments, each issued an ID to pick by.
  - `get_history`: revealed results only, to one decimal, with their round and a hit mark. No
    replicate counts, no SDs (a one-replicate result has no SD, so SDs would reveal `n_reps`). Above
    60 results it lists one line per pair.
  - `IssuedIds` and the number formatters moved here from `selectors/agent/` (re-exported there).
- **Held-out lines hidden from the agent (A5).** `FeatureStore.view()` keeps the 46 selectable lines
  and drops the `split` column. Every tool reads lines through it, so a held-out name is "unknown"
  exactly like a line outside the screen. `registry.offered(..., hide_args=AGENT_HIDDEN_ARGS)` drops
  `find_lines.split`. The tool schema's example line was `A-549`, which is held out; it is now
  `MCF-7`. `get_cell` and `find_lines` show the split only when the store has one. **Consequence
  for M7:** in the agent's tools, expression tertiles are cut over the selectable lines; M7 must
  apply those cut-points to the held-out lines.
- **Leak scan (A4):**
  - reveal-aware: `ToolCallLog(round=)` stamps each call, and `scan(records, revealed)` /
    `--reveals FILE` / `--reveals-auto` exempt experiments revealed before the call's round;
  - `heldout_mentions` / `--heldout`: flags held-out line names in tool outputs (echoes of the
    agent's own arguments and `search_literature` abstracts are exempt);
  - fixed a blind spot: `SR` and `M14` matched only before "cells", so a value printed as
    "SR (Lymphoid): …" was never tied to its experiment. They now match as whole words.
- **Test-found format bug:** `get_history` first wrote "synergy 12.3 [hit]; killing 70.0". The scan
  ends windows at brackets and at "; ", so the killing value sat in a window with no experiment and
  would have escaped. Each line now keeps its values together ("synergy 12.3 (hit), killing 70.0").
- **`tests/test_tools.py`:** the outcome-name tripwire exempts `tools/campaign.py` (it prints
  revealed `Result`s) but checks it never names the `Oracle` or opens a file; the registry test now
  expects the three tools offered.
- **Gate passed.**
  - Unit (`tests/test_agent_tools.py`): each tool, the view, the hidden argument, the round stamp, the
    exemption only after a reveal, held-out mentions.
  - Real data, after two `bo_ucb` rounds of seed 0: 100 random calls over all nine agent tools, run
    inside the outcome guard, scan clean with the exemption and name no held-out line. Without the
    exemption the scan flags `get_history`, so it does see the values. A planted hidden value of an
    unrevealed experiment is caught. `leak_scan --reveals-auto --heldout` exits 0 on the log.
- **Tests:** 271 passed, 34 skipped (unit), plus the real-data tests of Steps 2 and 3.

## 2026-11-29: M6 Step 2, the shortlist and surprise flags (no LLM yet)

What the LLM will be shown each round, built and logged; picks are still exactly `bo_ucb`'s.

- **`selectors/agent/shortlist.py`:** `build_shortlist` picks 300 untested experiments: the top 200
  by UCB, the next 50 by predictive std, and 50 wildcard drug pairs with no revealed experiment
  (drawn uniformly over pairs with the selection rng; each pair's highest-UCB line).
  - **Change from the plan:** the ucb and std sections take at most 10 lines per drug pair
    (`shortlist_max_lines_per_pair`, 0 = off). Right after the real seed set, the uncapped top 200
    covered only 7 pairs with near-identical predictions; capped, 22 pairs, at a small cost in mean
    P(hit) (24.7% to 23.8%).
  - `render_shortlist` writes it as prompt text grouped by drug pair: integer mean ± std and an
    integer-percent P(hit) (`1 - Phi((threshold - mean) / std)`). About 5k tokens for 300 rows.
- **`selectors/agent/assemble.py`:** `IssuedIds`, the per-round ID registry (`C001`, …). The LLM
  will cite IDs only; an ID not issued this round is invalid.
- **`selectors/agent/surprises.py`:** the GP's mean and std for each pick are saved when it is
  picked; next round, a result with |measured − mean| > 2 std is a surprise. The replicate count is
  not used.
- **`AgentSelector`** logs `shortlist.jsonl` and `surprises.jsonl` to its `.agent/` folder each
  round. New config keys: `shortlist_ucb`, `shortlist_std`, `shortlist_wild`,
  `shortlist_max_lines_per_pair`, `surprise_z`.
- **Gate passed.**
  - Unit (`tests/test_agent_shortlist.py`): 300 distinct untested rows; wildcard pairs untested and
    new; a planted 3σ miss is flagged and a 1σ miss is not; identical output under a fixed rng; and
    the agent campaign still equals `bo_ucb` row for row.
  - Real data: `runs/m6_step2_gate/agent__syn__s0` reproduces `runs/m4_gp_main`'s
    `bo_ucb__syn__s0` on all 352 reveals and every rounds-file count. Every round's shortlist is 300
    distinct untested rows, a median of 122 pairs; 28 of 304 results were flagged as surprises (14
    above, 14 below).
- **Tests:** 257 passed, 33 skipped (unit); the real-data shortlist test passes.

## 2026-11-29: M6 Step 1, the skeleton agent (picks exactly what `bo_ucb` picks)

The agent is one more selector. In this step it does no reasoning at all: every pick is `bo_ucb`'s,
which proves the wiring before the LLM is added. Team decisions recorded at the same time: batch 16
/ budget 320 / seed set 32 kept for now; `gemini-3.5-flash-lite` for development and
`gemini-4-hydrogen` for reported results; held-out lines hidden from the agent (A5).

- **New `selectors/agent/`:** `AgentConfig` (`config.py`: variants, LLM settings, cost caps, YAML
  overrides) and `AgentSelector` (`selector.py`). Four variant names: `agent`, `agent_no_lit`,
  `agent_single_hyp`, `agent_masked`. The name alone sets the ablation flags; config files may not
  override them.
- **`selectors/baselines.py`:** `make(name, **settings)`; agent names live in `AGENT_SELECTORS`, not
  in `SELECTORS` (which stays the numeric baselines), and agent code is imported only on first use.
  Baselines refuse settings.
- **`eval/runner.py`** (additive; baseline campaigns are unchanged):
  - `--agent-config <yaml>` (applied to agent selectors only, copied into `--out`);
  - per agent campaign, `<run_id>.settings.json` with a digest, and a refusal to skip a finished run
    whose settings differ (D3, agent runs only);
  - a `<run_id>.agent/` artifacts folder (config, picks, the oracle's reveal log: C13, agent runs
    only);
  - the selector's `close()` is called when the campaign ends;
  - grid preset `agent_pilot` (agent × 2 targets × seeds 0–2).
- **`lab/outcomes.py`:** files inside any `*.agent/` folder count as outcome files during
  selection (they hold revealed values), so no campaign can read another's.
- **Configs:** `configs/agent_dev.yaml` (flash-lite; caps $6 per campaign, $0.60 per round) and
  `configs/agent_report.yaml` (hydrogen; $25 / $2.50). The caps are proposals until the pilot
  measures cost.
- **Gate passed.**
  - Synthetic world: the agent's campaigns equal `bo_ucb`'s row for row (GP and ensemble, both
    targets), in `tests/test_agent_skeleton.py`.
  - Real data: `agent__syn__s0` (`runs/m6_step1_gate`) reproduces `runs/m4_gp_main`'s
    `bo_ucb__syn__s0` exactly: all 352 reveals and every rounds-file count (238 synergy hits, 31
    distinct hit pairs, 42 lines with hits).
- **Tests:** 240 passed, 32 skipped (unit); 35 passed on real data (label access, outcome guard,
  oracle).

## 2026-11-29: fixes for A1, A3, A4, C4, D1, G1, G2 (A2 left open)

Details and IDs: [`project-notes/known-issues.md`](project-notes/known-issues.md). All other issues,
including A2 (`run_python` can reach the labels), are still open.

- **A1, `n_reps` no longer on candidates.** `lab/oracle.py` keeps `n_reps` private (`REVEAL_ONLY`)
  and returns it only in a reveal; `candidate_frame()` returns only `CANDIDATE_COLUMNS`. Data files
  unchanged (no new bundle).
- **A3, every outcome file is guarded.** New `lab/outcomes.py`: `OUTCOME_FILES` (labels, experiments,
  TDC table and download, O'Neil rows, self-pairs, cross-study overlap, the M1 archive) plus
  `*.reveals.parquet`. `tests/test_label_access.py` scans for all of them and `_Oracle__`; rogue tests
  scan real files. `outcome_guard()` (audit hook on `open` + pyarrow parquet readers) is armed around
  every campaign loop and also refuses `pool.parquet`. `tools/store.py:DENIED_FILES` uses the same list.
- **A4, leak scan on logs.** `tools/probes.py:ToolCallLog` records every tool call (`as_probes(...,
  log=)`, `GuardedPythonProbe(log=)`). New `eval/leak_scan.py` flags an output window that names an
  experiment together with its measured value at 1–3 decimals. The old 3-decimal scan is gone.
- **C4, GP cell inputs in [0, 1].** The cell kernel reads `GPFeatures.cell_unit` (min-max scaled PCs);
  `cell_pcs` stay standardized for the diagnostics. Mean similarity between different lines on the
  real seed sets: 0.22–0.42 (was 0.0008).
- **D1, hit-aware `bo_qei`.** Closed-form expected improvement over the public hit threshold, top-k
  over all candidates. `SelectionContext` gains `thresholds`. The old version is `bo_qei_best`.
- **G1, GP calibration gate.** New `models/calibrate.py`; report `artifacts/m3/gp_calibration.md`. Result (2026-11-29): **gate PASS**: 80% coverage syn 0.858 / inh 0.819 on the sanity split; swap test max difference 5.9e-15; refit at n = 352 at most 19.4 s. Low data n = 320: r = 0.17 (syn) / 0.55 (inh), coverage80 0.87 / 0.80.
- **G2, diversity next to hits.** Rounds files add `hit_lines_<kind>` and `top_line_share`; the metrics
  report shows distinct hit pairs, lines with hits and picks in the top line (from reveals, so old
  grids can be re-reported; on `runs/gp_compare` they reproduce `gp-surrogate.md` §9.4 exactly).
- **Tests:** 224 passed, 32 skipped (unit); 131 passed on real data (M2–M5 set plus the new
  `test_outcome_guard.py`).
- **Baseline numbers made before this date are out of date** (C4 and D1 change the picks). Rerun the
  GP grid on seeds 0–9 into a new folder.

## 2026-11-26: the Gaussian process becomes the main surrogate; the ensemble is the legacy build

Details: [`project-notes/gp-surrogate.md`](project-notes/gp-surrogate.md).

- **Default surrogate is now the GP** (`models/gp.py`) for every campaign:
  - `--surrogate` defaults to `gp` in `eval/runner.py` (CLI, `run_campaign`, `run_one`, `run_grid`,
    `write_manifest`);
  - `SURROGATES = ("gp", "ensemble")`;
  - a new test pins the default.
- **Why** (100 campaigns, seeds 0–4):
  - killing: the GP finds 1.8–3.3× the ensemble's hits with every BO rule, on 5/5 seeds (`bo_ucb`
    202.2 vs 60.8);
  - calibration: the GP's error bars are honest (±1σ covers 68–70% vs 84–87%);
  - synergy: a tie.
- **The ensemble is the legacy build:**
  - **New location:** `models/legacy/` (`ensemble.py`, `ensemble_features.py`, `calibrate.py`); it runs
    only with `--surrogate ensemble`.
  - **Git tag** `ensemble-v1` marks its last state as the default. `runs/m4_main` was made with it.
  - **Shared code:** `Prediction` and `cosine_similarity` moved verbatim to `models/prediction.py`;
    `models/features.py` keeps only the shared helpers.
  - **Tests:** `tests/test_response_model.py` is now `tests/test_legacy_ensemble.py`.
- **No numbers changed** (verified): `bo_ucb` × synergy × seed 0 rerun with the new default is
  row-for-row identical to `runs/gp_compare/gp`, and with `--surrogate ensemble` identical to
  `runs/m4_main`. Tests: 204 passed, 30 skipped; M2–M5 real-data tests 109 passed.
- **Known issues re-tiered:**
  - ensemble-only items are marked "Legacy only";
  - GP issues are C4 (prior scaling, now top priority), C8, and new G1–G4: no formal GP M3 gate, line
    concentration, synergy advantage not established, a 5-seed reference grid only.
- **Run new grids into new folders** (for example `--out runs/m4_gp_main`): resume skips existing files
  without checking the surrogate (D3).

## 2026-11-26: M2–M5 handoff; code review; M2/M5 add-on data bundle

- **Code review of M1–M5** against the design. Results in
  [`project-notes/known-issues.md`](project-notes/known-issues.md): about 60 issues, each with an ID,
  severity, location and "fix by" stage, plus **agent-builder rules** to follow until they're fixed.
  No code was changed: M2–M5 are pushed as built.
  - **Confirmed:**
    - M1 rebuilds byte for byte;
    - every number in `runs/m4_main/report.md` recomputes from the reveals;
    - the M5 gate reproduces offline;
    - `uv run pytest -q` gives 203 passed and 30 skipped.
  - **Most important open issues:**
    - **A1:** `n_reps` is visible in the candidate table and predicts synergy.
    - **A2:** `run_python` can reach `labels.parquet`.
    - **C1, C2:** ensemble uncertainty is inflated by feature scaling and early stopping, so the M4
      numbers are provisional.
    - **D1:** `bo_qei`'s reference point is the best value revealed so far, not the hit threshold.
    - **E1–E4:** leakage-rule spelling gaps; no M5 tests; no temperature on probe calls.
- **New data bundle `m2m5-addon-v1`** (Google Drive, beside `m1-data-v1`, which is unchanged):
  - **Contents:** M2 seed sets, pair fame and drug PubMed counts; the M5 blocklist. All
    outcome-free, checked at build time.
  - **Checksums:** `m2m5-addon-v1.tgz` sha256
    `610d3862af31fa1bb7b7d5c3870ad6fe6b1cabe038dc4cdda88d11c858614e15`; the optional
    `m2m5-addon-v1_api_cache.tgz` (PubMed responses) sha256
    `507909a9b5f826cad7dcb0dafad981d2a1835c31b3782cc70890747ab64e0a66`.
  - **Build:** deterministic, so the same inputs give the same checksum.
- **New docs:** [`HANDOFF-m2-m5.md`](HANDOFF-m2-m5.md) covers status, where the agent plugs in, data
  install and next steps. Status banners were added to `README.md`, `HANDOFF.md` and the M3/M4/M5
  notes.

## 2026-11-25: M5 (literature search, leakage filter, memory probe) built

Details: [`project-notes/m5-literature.md`](project-notes/m5-literature.md). Probe report:
`artifacts/m5/memory_probe.md`.

- **`src/combo_agent/literature/`:**
  - `pubmed.py`: cached E-utilities client with the M2 date cutoff (2026/11/01); offline replay
    with `COMBO_OFFLINE=1`; the API key is never cached.
  - `leakage.py`: `LeakageFilter` with six rules (`source_paper`, `cites_source`, `screen_name`,
    `pair_and_line`, `synergy_ml`, optional `strict_date`), and the blocklist build, which checks
    each curated PMID's title against PubMed.
  - `retrieval.py`: `search_literature(query, k)`. It writes one audit record per call (every PMID
    retrieved, shown or blocked, and why) before returning. Registered in `tools/registry.py`.
  - `probe.py` and `prompts/memory_probe_v1.md`: the zero-shot memory probe (no tools; masked
    variant replaces drug names with codes).
- `eval/memory_probe.py`: probe scoring (Spearman ρ with bootstrap CI, by fame group); added to the
  label-access allowlist.
- New curated table `data/curated/leakage_sources.csv` (7 sources). Blocklist: **607 PMIDs**
  (604 via citation), in `data_cache/processed/m5/`.
- `scripts/make_m5_testset.py` → `tests/fixtures/m5/`: 42 real PubMed records, labelled by hand.
- **Leakage gate: passes.** 23/23 leaky papers blocked (7 sources, 16 reanalyses); 0/19 clean
  papers lost. Checked by script over the fixtures; `tests/test_leakage.py` is still to be written.
- **Memory probe (`gemini-3.5-flash-lite`, 200 experiments, $0.02 per run):**
  - synergy ρ −0.05 (95% CI −0.19 to 0.08), famous −0.01, obscure −0.04, masked −0.10: **no
    detectable memory of synergy results**;
  - killing ρ 0.40 (0.29 to 0.51), famous 0.36, obscure 0.32, masked 0.33: general potency
    knowledge, not recalled results;
  - the LLM's synergy and killing guesses agree at ρ 0.81, while the true outcomes don't
    (ρ 0.01): **it confuses synergy with potency.**
  - Decision: not repeated on `gemini-4-hydrogen`. The fame split and masked ablation in M6 remain
    the controls for whichever model is reported.
- **Open:** `tests/test_leakage.py`; on macOS the `run_python` sandbox can still reach
  `labels.parquet`, which must be fixed before scored agent runs.

## 2026-11-24: M4 grids run; gate passed

Report: `runs/m4_main/report.md`, figures in `runs/m4_main/figures/` (both untracked under `runs/`).

- `pilot` and `main` grids run (`main`: 5 selectors × 2 targets × 10 seeds = 100 campaigns).
- **Gate: PASS.** `bo_ucb` beats `random` on hits at 320: killing 61.6 vs 17.0, synergy 53.0 vs
  16.2 (Holm-corrected one-sided Wilcoxon p = 0.0039 for both).
- Hits at 320 (killing / synergy): greedy 94.8 / 73.0, `bo_ucb` 61.6 / 53.0, `bo_qei` 60.1 / 38.3,
  uncertainty 25.9 / 20.3, random 17.0 / 16.2.
- **`greedy` is the strongest baseline on both targets**, though more variable across seeds. The
  agent comparison should report `greedy` as well as `bo_ucb`; decide this before any agent run.
- For killing, model-based selectors drift toward famous pairs (greedy: 54.4 famous vs 10.3 obscure
  hits); random does not (4.3 vs 5.6).
- Not run: the `ablation` grid and the budget/batch-size sweeps.

## 2026-11-23: M4 (baselines, runner, metrics) built; not yet run

Details and run commands: [`project-notes/m4-baselines.md`](project-notes/m4-baselines.md).

- **`src/combo_agent/selectors/`:** `random`, `greedy`, `uncertainty`, `bo_ucb` and `bo_qei`,
  plus ablation variants (`bo_ucb_b1`, `bo_ucb_b3`, `bo_ucb_nodiv`).
  - `bo_ucb` is UCB (β = 2) over a 2,000-candidate shortlist, chosen by maximal marginal relevance
    on model embeddings (α = 0.5). A z-score version failed its synthetic diversity test.
  - `bo_qei` is Monte-Carlo batch expected improvement over the ensemble members, chosen
    greedily, without BoTorch.
- **`src/combo_agent/eval/runner.py`:** campaigns with a model refit per round, writing round and
  reveal files atomically. Grids resume, with `pilot`/`main`/`ablation` presets, a run manifest
  and an optional `--workers`. No label access.
- **`src/combo_agent/eval/metrics.py`:** hits @80/160/320, AUC, experiments-to-10, hit pairs,
  cross-outcome yield, fame split, strict synergy, bootstrap CIs, paired Wilcoxon and Holm. It
  writes `results.parquet`, `per_run.parquet`, `summary.parquet` and `report.md` with the gate
  verdict.
- `scripts/make_m4_figures.py`: discovery curves, hits at 320 and the fame split, drawn in an
  isolated environment.
- `EnsembleModel.member_means()` gives per-member predictions for qEI.
- Tests: `tests/test_m4.py` (17 synthetic) and a `member_means` test. 183 unit tests pass. The real
  grids haven't been run.

## 2026-11-23: M3 (response model) complete

Details: [`project-notes/m3-response-model.md`](project-notes/m3-response-model.md). Report:
`artifacts/m3/m3_report.md`.

- **`src/combo_agent/models/`:**
  - `features.py`: symmetric pair block [f(A)+f(B), f(A)×f(B)] plus a cell block; `full`
    (design) and `compact` (PCA) modes; label-free.
  - `response_model.py`: `EnsembleModel` with `fit(history)`, `predict` and `embed`. Five
    2×256 MLPs in numpy, with hand-written backprop (gradient-checked). The first layer is
    factorized per pair and per line.
  - `calibrate.py`: the M3 report (allowlisted label reader).
- **Deviation from design §6:** no learned per-row variance heads. At 32–352 rows the variance
  collapsed (planted test: held-out likelihood −0.1 → 84). The noise scale now comes from each
  member's held-out residuals, at the 80th-percentile |residual|, because the outcomes are
  heavy-tailed.
- **Gate:** sanity coverage 0.85–0.89; swap difference 0; refit + pool scoring 3.7 s (compact) /
  11.5 s (full). Low-data coverage is 0.83–0.90 at n = 32/96/320. Default mode is `full`.
- **Results at n = 320 (full):**
  - killing r = 0.51, top-1% enrichment 7.3×;
  - synergy r = 0.13, enrichment 2.7×, with an RMSE ratio > 1;
  - with 175k rows: synergy r = 0.71, killing r = 0.90.
- **M4 warning:** early UCB picks extreme extrapolations, concentrated on a few pairs (demo: 3
  pairs in 16 picks), so the diversity penalty is required.
- Tests: 165 unit tests pass; 194 with `COMBO_INTEGRATION=1`.

## 2026-11-23: M2 (oracle and splits) complete

Details: [`project-notes/m2-oracle.md`](project-notes/m2-oracle.md).

- **`src/combo_agent/lab/oracle.py`:** `Oracle` with `candidates`, `run`, `history`, `budget_left`
  and `is_hit`. A batch is refused as a whole if it's oversized, has a duplicate, re-runs an
  experiment, isn't in the pool, uses a held-out line or exceeds the budget. Pair order is
  canonicalized; the seed set is free at round 0; there's a JSONL reveal log.
- **`src/combo_agent/lab/splits.py`:** 10 seed sets of 32 selectable triplets, and
  famous/middle/obscure labels for all 4,939 pairs from PubMed co-mention counts (date cutoff
  2026/11/01). The responses are cached, so offline rebuilds are byte-identical.
  - New reviewed table: `data/curated/drug_pubmed_terms.csv`.
  - Outputs go to `data_cache/processed/m2/`, with tracked copies in `artifacts/m2/`.
- **Results:**
  - famous 1,249 pairs (≥ 22 records), middle 2,362, obscure 1,328;
  - synergy hit rates are 4.8–5.3% in every class, so fame doesn't make a pair an easier target;
  - seeds 6 and 9 start with no synergy hit.
- **`tests/test_label_access.py`:** only allowlisted files may name `labels.parquet`.
- **Tools:**
  - `FeatureStore` now reads each gene table once instead of once per gene lookup. `get_cell`
    went from 6.8 s to milliseconds, and the real-data leak test from >10 min to 4 s;
  - the leak scan masks Mann–Whitney p-values, which produced false 3-decimal "matches".
- Tests: 158 unit tests pass; 185 with `COMBO_INTEGRATION=1`.

## 2026-11-08: M1 (data and pool) complete

**Pipeline** (`src/combo_agent/data/`, tests in `tests/`):

| Step | Change |
|:--|:--|
| 1a | TDC NCI-60 table downloaded directly (no `tdc` package: its pins conflict with pandas 3). sha256-pinned, with a truncation check and retries; the pickle is converted with a restricted unpickler in an isolated environment |
| 1c | 129 drug labels → 122 ChEMBL parent molecules (7 cross-study synonym pairs). Name and structure must agree; Pt drugs checked by formula; reviewed `curated/drug_synonyms.csv`; targets by `parent_molecule_chembl_id`; 2 mechanism proxies |
| 1d | 59 line labels → 59 Cellosaurus lines, matched within the NCI-60 panel. 3 families (SNB-19 + U-251 MG, NCI/ADR-RES + OVCAR-8, MDA-MB-435 + M14). DepMap IDs: SR → ACH-000338, UO-31 → ACH-000428; HL-60(TB) proxied by HL-60. MDA-MB-435 and NCI/ADR-RES dropped (decisions 9–11) |
| 1e | Every source row gets one fate. **O'Neil and third-study rows removed** (decision 13); `study_id = NCI-ALMANAC` (12); replicates averaged within ALMANAC; self-pairs in their own table (5). Result: 272,357 experiments |
| 1f | Cell features: DepMap 26Q3 (lineage, 24 driver mutations) and NCI CellMiner v2.16 (expression, copy number) for all lines (decision 15). Parent mutation calls for SNB-19, NCI-H322M and HL-60(TB) (16). **SR's expression imputed** from CellMiner microarrays (17). Drug features: Morgan fingerprints, targets, action and target types |
| 1g | Held-out split: 11 lines, stratified by lineage, families kept together, eligibility rule (19). Thresholds y_syn ≥ 9.30 and y_inh ≥ 62.95 (selectable pool). `syn_hit_low_kill` flag, reported both ways (20). Byte-reproducible data card and manifest |

**Findings:**
- The TDC "DrugComb" NCI-60 file mixes NCI-ALMANAC with O'Neil/Merck and a small third study.
- O'Neil and ALMANAC disagree on the 546 experiments both measured (CSS r = 0.22).
- CellMiner's SR RNA-seq sample is a mix-up (it matches RPMI-8226). Its microarrays show the true
  ALK+ lymphoma profile.
- CellMiner misses many tumour-suppressor mutations (TP53, STK11, PTEN), so mutations come from
  DepMap.
- Bliss is noisy within ALMANAC (replicate r = 0.21, against 0.58 for CSS).
- Synergy and killing are nearly unrelated (Spearman 0.06).

**Repository:**
- `pyproject.toml` and `uv.lock`: numpy, pyarrow, rdkit; pytest (dev).
- `.gitignore`: `data_cache/`, `runs/`, `.cache/`. Also fixes a pattern that ignored
  `src/combo_agent/data/`.
- New: `scripts/`, `artifacts/m1_freeze/`, `docs/target_design.md`, `docs/project-notes/`,
  `docs/HANDOFF.md`, this changelog, `docs/handoff-template.md`.
- README: status, layout, rebuild instructions, and how to get the shared data bundle.
- **Data bundle `m1-data-v1`** (shared outside git, about 24 MB compressed): the frozen pool, plus
  full cell profiles, mappings and audit tables, with annotated docs (`docs/data-bundle/`: README,
  generated data dictionary, splits and hits, caveats, provenance) and checksums. Built by
  `scripts/make_data_bundle.py`.
  - **Published** to the team's
    [Google Drive folder](https://drive.google.com/drive/folders/1GsulBMNAGEjXhBt8p-UvNpYufTfvvRW7?usp=drive_link).
  - Archive sha256s: `m1-data-v1.tgz` `bd33234e…`, and `m1_api_cache.tgz` `b7577a54…` (full values
    in the README).
  - It was built from the M1 working tree just before these commits, so its `BUNDLE_INFO.json`
    reads `78f71b5 (with uncommitted pipeline changes)`. Its data files are byte-identical to what
    the committed code produces (`artifacts/m1_freeze/manifest.json`).
  - How it was made, and why data stays out of git:
    [`project-notes/data-bundle-and-sharing.md`](project-notes/data-bundle-and-sharing.md).

## Before 2026-11-08

- `78f71b5`: SHELDON harness set up; `combo_agent` package, CLI, stub benchmark (PR #2).
- `15fdebc`: project docs (`docs/assignment.md`, `docs/project-proposal.md`, notes).
