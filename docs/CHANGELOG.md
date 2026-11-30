# Changelog

Newest first. Decision numbers refer to the table in
[`project-notes/m1-freeze-and-splits.md`](project-notes/m1-freeze-and-splits.md) §2.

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
