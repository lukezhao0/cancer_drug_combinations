# cancer_drug_combinations

CS 224V project: an agent that combines literature evidence and in-silico experiments to choose
cancer drug-combination experiments. Built on [SHELDON](https://github.com/stanford-oval/sheldon).

> **Project status (2026-12-09): finished; results are reported as they stand.** The data, the simulated
> lab, the baselines, the agent and its full 80-campaign grid (M8) and the held-out test of its mechanisms (M7)
> are done. No further runs are planned. The k0-hydrogen experiment (the LLM choosing all 16 picks on a
> stronger model, decision D-26) stopped after its plumbing round and is reported as not run. Headline results
> are in [Results](#results-reported-as-is) below.

**Read first:** [`artifacts/m8/m8_report.md`](artifacts/m8/m8_report.md) (agent vs baselines) and
[`artifacts/m7/m7_report.md`](artifacts/m7/m7_report.md) (held-out tests of the agent's mechanisms). How the
work got there: [`docs/HANDOFF-m6.md`](docs/HANDOFF-m6.md) (§9q–9s are the last entries),
[`docs/project-notes/m6-decisions.md`](docs/project-notes/m6-decisions.md) (every pre-registered decision,
D-1 to D-26) and [`docs/project-notes/known-issues.md`](docs/project-notes/known-issues.md) (issues to H91,
with the ones left open). Where the agent plugs into M2–M5: [`docs/HANDOFF-m2-m5.md`](docs/HANDOFF-m2-m5.md).

Key goal: testing every pair of cancer drugs on every cell line is impossible, so labs choose experiments in
small batches. We build a simulated lab: a frozen table of real drug-combination measurements
(the NCI-ALMANAC screen) whose results stay hidden until "run". Then we ask two questions:

1. Can an agent that reasons about drug mechanisms find strong combinations **in fewer
   experiments** than random selection, uncertainty sampling and Bayesian optimization?
2. Do the mechanisms it proposes make **correct predictions** about which held-out cell lines
   respond?

The full specification is in [`docs/target_design.md`](docs/target_design.md).

## Status

| Milestone                                  | Status                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| :----------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| M0 Scaffolding (package, CLI, SHELDON pin) | ✅                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| **M1 Data and pool**                       | ✅ **Done**: 272,357 experiments (4,939 drug pairs × 57 cell lines, 101 drugs), features, held-out split, hit thresholds, frozen                                                                                                                                                                                                                                                                                                                                                                                             |
| **M2 Oracle and splits**                   | ✅ **Done**: `Oracle` (budget, batch, held-out and re-run refusals), 10 seed sets of 32, famous/middle/obscure pair labels from PubMed, label-access test                                                                                                                                                                                                                                                                                                                                                                    |
| **M3 Response model**                      | ✅ **Done. The main surrogate is a Gaussian process** (`models/gp.py`; default since 2026-11-26): Tanimoto drug-pair kernel × cell kernel. Over 5 seeds it finds about 3× the ensemble's killing hits with every BO rule, synergy is a tie. See [`gp-surrogate.md`](docs/project-notes/gp-surrogate.md). The first attempt at building the surrogate model, a 5-network ensemble, is the **legacy build** (`models/legacy/`, git tag `ensemble-v1`)                                                                          |
| **M4 Baselines and runner**                | ✅ **Done**: 5 selectors (random, greedy, uncertainty, diverse `bo_ucb`, hit-aware `bo_qei`), resumable runner, metrics. **GP grid, 10 seeds (2026-11-29, after the C4/D1 fixes):** synergy hits @320 `greedy` 123.8, `bo_qei` 118.6, `bo_ucb` 118.1 (31.8 distinct hit pairs, twice the others), `random` 16.2; killing `bo_ucb` 232.5 vs 17.0. Report: [`artifacts/m4/gp_main_report.md`](artifacts/m4/gp_main_report.md). **Raw synergy hits are a weak endpoint** (34–238 by seed; gameable): see [`endpoint-experiments.md`](docs/project-notes/endpoint-experiments.md) |
| **M5 Retrieval and leakage filter**        | ✅ **Built**: `search_literature` with a 6-rule leakage filter, a 607-PMID blocklist and a per-call audit log; gate test set 23/23 leaky papers blocked. Memory probe: the LLM shows no memory of synergy results (ρ −0.05)                                                                                                                                                                                                                                                                                                  |
| **M6 Agent**                               | ✅ **Done** (`selectors/agent/`, `tools/campaign.py`, `eval/agent_scan.py`): a shortlist from the GP, a seven-stage LLM round on SHELDON's hypothesis/observation memory (explore, select, analysis, comparative, assemble, critic, exploit), code verdicts on every result, leakage controls, and three ablations (masked drug names, no literature, one hypothesis space). `bo_ucb` fills 8 of 16 slots per round, the LLM up to 8 (D-15). Endpoint: `capped3` → confirmed pairs → all hits, at most 5 lines per drug pair for every strategy (D-3, D-4). Plumbing rounds v1–v4 and the decisions D-6 to D-22 are in [`m6-decisions.md`](docs/project-notes/m6-decisions.md) |
| **M7 Held-out mechanism tests**            | ✅ **Done** (`eval/m7.py`): 9,494 frozen predictions and 2,385 hypotheses from the grid, scored on the 11 held-out lines. **0 confirmed** (BH 10%); median pooled AUROC 0.48, no better than random rules. 98% of the predictions are lineage rules, and no lineage has more than 2 held-out lines, so few were testable (D-23). Report: [`artifacts/m7/m7_report.md`](artifacts/m7/m7_report.md) |
| **M8 Full grid and report**                | ✅ **Done** (`runs/m8_agent_v3`, 80 campaigns, $62.52, `gemini-3.5-flash-lite`): the pre-registered test (D-25) is **not shown**. The agent scores 62.0 synergy `capped3` vs `bo_ucb` 85.7 (ahead on 1 of 10 seeds, p = 0.99), and below a no-skill stand-in (80.3). Report: [`artifacts/m8/m8_report.md`](artifacts/m8/m8_report.md) |
| k0-hydrogen experiment (D-26)              | ⏹ **Not run.** The plumbing round failed the 83% LLM-share bar (69%; critic drops refilled by `bo_ucb`, H87). The fixes H87–H91 are written up but not built. [`artifacts/m8/k0_hydrogen_plumbing_report.md`](artifacts/m8/k0_hydrogen_plumbing_report.md) |

Summaries: M1 [`docs/project-notes/m1-freeze-and-splits.md`](docs/project-notes/m1-freeze-and-splits.md) ·
M2 [`docs/project-notes/m2-oracle.md`](docs/project-notes/m2-oracle.md) ·
M3 [`docs/project-notes/m3-response-model.md`](docs/project-notes/m3-response-model.md) ·
M4 [`docs/project-notes/m4-baselines.md`](docs/project-notes/m4-baselines.md) ·
M5 [`docs/project-notes/m5-literature.md`](docs/project-notes/m5-literature.md) ·
M6 [`docs/project-notes/m6-agent.md`](docs/project-notes/m6-agent.md), [`docs/project-notes/m6-decisions.md`](docs/project-notes/m6-decisions.md), [`docs/project-notes/endpoint-experiments.md`](docs/project-notes/endpoint-experiments.md) ·
M7/M8 [`artifacts/m7/m7_report.md`](artifacts/m7/m7_report.md), [`artifacts/m8/m8_report.md`](artifacts/m8/m8_report.md).

## Results (reported as is)

All campaigns: 32 seed experiments, then 20 rounds of 16 picks (320 paid), at most 5 cell lines per drug pair
for every strategy, 10 seeds, the 11 held-out lines never selectable. Synergy = Bliss, killing = CSS; a hit is
the top 5% of selectable experiments. Means over seeds with bootstrap 95% CIs.

**1. Simulated lab: the LLM-guided agent finds fewer hits than Bayesian optimization**
([`artifacts/m8/m8_report.md`](artifacts/m8/m8_report.md)).

| Arm (synergy) | `capped3` | confirmed pairs | all hits | LLM share of its slots | USD / campaign |
|:--|--:|--:|--:|--:|--:|
| `bo_ucb` (the bar) | **85.7** (70.5–101.2) | 23.7 | 99.1 | — | — |
| `bo_qei` | 83.1 | 24.8 | 96.8 | — | — |
| `standin_k8` (8 `bo_ucb` + 8 random shortlist picks) | 80.3 | 22.4 | 94.0 | — | — |
| `greedy` | 76.3 | 22.2 | 87.0 | — | — |
| `agent_masked` (drug names hidden) | 74.1 | 20.4 | 85.5 | 39% | 0.40 |
| `agent_single_hyp` | 69.6 | 20.3 | 79.5 | 88% | 0.83 |
| **`agent`** (full) | **62.0** (43.2–80.8) | 17.1 | 70.7 | 93% | 0.84 |
| `agent_no_lit` | 57.5 | 15.6 | 64.6 | 93% | 0.86 |
| `uncertainty` | 19.2 | 3.0 | 19.2 | — | — |
| `random` | 14.4 | 0.1 | 14.4 | — | — |

- Pre-registered test (D-25, `agent` > `bo_ucb`, synergy `capped3`, one-sided Wilcoxon): **not shown**,
  −23.7 (−40.8 to −7.9), agent ahead on 1 of 10 seeds, p = 0.99. Killing gives the same picture
  (`agent` 188.4 vs `bo_ucb` 212.1).
- The agent also scores below the no-skill stand-in (80.3). With `bo_ucb` filling the other half of the
  batch, its own picks did worse than random picks from the same shortlist. In the agent campaigns, the
  LLM's mechanistic picks were hits 34% of the time, against 51% for the `bo_ucb` picks in the same campaigns
  ([`artifacts/m7/m7_report.md`](artifacts/m7/m7_report.md) §3, both targets pooled).
- Ablations, as the change in synergy `capped3` from the full agent (descriptive; Holm p = 1 for all three):
  no literature −4.5, a single hypothesis space +7.6, drug names masked +12.1. The arm that used the LLM least
  (masked: 19% of all synergy picks, against 44–47% for the others) scored highest.
  Across single campaigns, the LLM share and the score are not correlated (Spearman −0.13).
- Cost: $62.52 for 80 campaigns on `gemini-3.5-flash-lite`; about $0.85 per full-agent campaign.

**2. Held-out mechanism tests: none confirmed** ([`artifacts/m7/m7_report.md`](artifacts/m7/m7_report.md)).
0 of 361 testable hypotheses confirmed at BH 10%. Median AUROC 0.48 against 0.52 for random rules of the same
size. The hypotheses beat a rule mined from the campaign's own data in 123 of 236 cases, about a coin flip.

**3. Supporting results.**
- GP surrogate calibrated (80% interval coverage 0.86 / 0.82, synergy / killing). It predicts killing much
  better than synergy (r 0.55 vs 0.17 at n = 320) ([`artifacts/m3/gp_calibration.md`](artifacts/m3/gp_calibration.md)).
- Zero-shot memory probe: the LLM's guesses track killing (ρ 0.40, 0.33 with names masked) but not synergy
  (ρ −0.05) ([`artifacts/m5/memory_probe.md`](artifacts/m5/memory_probe.md)).
- Endpoint experiments: raw synergy hits can be gamed by sweeping one good pair across lines. The 5-line rule
  and `capped3` were chosen from baseline-only runs, before any agent result
  ([`artifacts/endpoint_exp/report_cap5.md`](artifacts/endpoint_exp/report_cap5.md)).
- Literature use in the `agent` arm: about 31 searches per campaign; 35% returned no usable abstract after
  leakage filtering. Literature made up 7% of the agent's stored observations. The stricter re-audit flagged 5
  of 1,997 abstracts shown to the agent ([`artifacts/m8/literature_leak_audit.md`](artifacts/m8/literature_leak_audit.md)).

**Caveats.** 10 seeds give 55–74% power for a +20% effect, so a null here is weak evidence of no effect
(F-1). One small model (flash-lite) ran the grid. The stronger-model experiment did not run. The masked arm
fell below the 83% LLM-share bar in 16 of its 20 campaigns (H83). E1 (the stricter leakage rules) was not
moved into the live filter (H89). SR's expression is imputed.

**Left open** (written up, not built): H87–H91 and the k0-hydrogen experiment
([`docs/HANDOFF-m6.md`](docs/HANDOFF-m6.md) §9r); 20–40 seeds; a stronger model with its own memory probe.

### Regenerating the reports

```bash
uv run python -m combo_agent.eval.metrics runs/m8_agent_v3 --with runs/m4_gp_cap5
uv run python -m combo_agent.eval.m8_report runs/m8_agent_v3 --with runs/m4_gp_cap5 \
  --standins runs/endpoint_cap5/exp6_capped --figures
scripts/m8_after_grid.sh      # all after-grid steps: checks, replay, M7, M8, literature audit, copies to artifacts/
```

## Setup

Requirements: Python ≥ 3.11 and [uv](https://docs.astral.sh/uv/).

```bash
git clone <this repo> && cd cancer_drug_combinations
uv sync                 # Creates .venv, installs SHELDON (pinned) and combo_agent (editable)
cp .env.example .env    # Then fill in your API key
uv run pytest -q        # Unit tests (fast, no data needed)
```

### API key (bring your own)

`.env` is read from the directory you run commands from.

```
OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
OPENAI_API_KEY=<your key>
SHELDON_DATA=./data
```

- **Gemini** (default): use the base URL above with a Gemini API key.
- **Any OpenAI-compatible endpoint**: change `OPENAI_BASE_URL` and the key.

### Model Choices

Verified on 11.16 that these models are available for our API key:

- `gemini-3.5-flash-lite` for testing/development ($0.30 / $2.50 per mtok)
- `gemini-4-hydrogen` for reported results ($1.50 / $7.50 per mtok)

### Check the install

```bash
uv run combo-agent ls  # Lists benchmarks, methods and engines
```

## Getting the data (fastest: the shared bundle)

The frozen M1 data (about 24 MB compressed) is shared as a documented bundle, **`m1-data-v1.tgz`**.
It's not kept in git.

|                                                              |                                                                                                                                          |
| :----------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------- |
| **Download**                                                 | [Google Drive folder](https://drive.google.com/drive/folders/1GsulBMNAGEjXhBt8p-UvNpYufTfvvRW7?usp=drive_link) (ask the team for access) |
| **`m1-data-v1.tgz` sha256**                                  | `bd33234e3cf63af3221de6a828b246b0f3a599a69a8088d8af8e65878f4da65b`                                                                       |
| **`m1_api_cache.tgz` sha256** (optional, for exact rebuilds) | `b7577a54a36e1a9330f380fab2c7defa198636a877c1f97cbfcc1c76080272af`                                                                       |

```bash
shasum -a 256 ~/Downloads/m1-data-v1.tgz                       # must match the sha256 above
tar -xzf ~/Downloads/m1-data-v1.tgz -C ~/Downloads
(cd ~/Downloads/m1-data-v1 && shasum -a 256 -c SHA256SUMS)     # every line: OK
mkdir -p data_cache && cp -R ~/Downloads/m1-data-v1/data_cache/. data_cache/
```

**M2/M5 add-on (needed for the oracle's seed sets and the leakage filter):** `m2m5-addon-v1.tgz`
(sha256 `610d3862af31fa1bb7b7d5c3870ad6fe6b1cabe038dc4cdda88d11c858614e15`), same Drive folder. Install
it after `m1-data-v1`; the steps are in [`docs/HANDOFF-m2-m5.md`](docs/HANDOFF-m2-m5.md) §6. The
optional `m2m5-addon-v1_api_cache.tgz` (`507909a9b5f826cad7dcb0dafad981d2a1835c31b3782cc70890747ab64e0a66`)
holds the PubMed responses for offline rebuilds.

Inside the M1 bundle: `README.md` (quick start), `DATA_DICTIONARY.md` (every column),
`SPLITS_AND_HITS.md`, `CAVEATS.md` and `PROVENANCE.md`. The same docs are in
[`docs/data-bundle/`](docs/data-bundle/). To rebuild the bundle from a built pool, run
`uv run python scripts/make_data_bundle.py --with-api-cache`.

## Rebuilding the M1 data pool

All data lives in `data_cache/`, which git ignores. Every download is pinned by sha256.

1. **Manual download** (DepMap's site blocks scripts): **DepMap Public 26Q3**, from
   https://depmap.org/portal/data_page/?tab=allData, into `data_cache/raw/depmap/`:
   - `Model.csv`
   - `OmicsProfiles.csv`
   - `OmicsSomaticMutations.csv`
   - `OmicsSomaticMutationsMatrixHotspot.csv`
   - `OmicsExpressionTPMLogp1HumanProteinCodingGenes.csv`
   - `PortalOmicsCNGeneLog2.csv`

   Their checksums are in [`docs/project-notes/depmap-data.md`](docs/project-notes/depmap-data.md).

2. **Optional, for an identical offline rebuild:** unpack the shared API-response archive
   (`m1_api_cache.tgz`, about 12 MB, ask the team) into `data_cache/raw/`. Without it, steps 1c/1d
   query ChEMBL, PubChem and Cellosaurus live.
3. **Run, in order:**

   ```bash
   uv run python -m combo_agent.data.ingest_tdc               # 1a  TDC NCI-60 table (36 MB)
   uv run python -m combo_agent.data.harmonize_drugs build    # 1c  drug identities (ChEMBL)
   uv run python -m combo_agent.data.harmonize_lines build    # 1d  cell-line identities (Cellosaurus)
   uv run python -m combo_agent.data.build_experiments        # 1e  one row per experiment
   uv run python -m combo_agent.data.ingest_cellminer         # 1f  NCI CellMiner downloads
   uv run python -m combo_agent.data.build_features           # 1f  drug and cell features
   uv run python -m combo_agent.data.freeze_pool              # 1g  split, thresholds, freeze
   ```

4. **Verify:** the sha256 values of the files in `data_cache/processed/` should match
   [`artifacts/m1_freeze/manifest.json`](artifacts/m1_freeze/manifest.json). The real-data tests
   should pass:

   ```bash
   COMBO_INTEGRATION=1 COMBO_OFFLINE=1 uv run pytest -q -k real
   ```

5. **M2 (seed sets and pair fame):** `uv run python -m combo_agent.lab.splits` writes
   `data_cache/processed/m2/`. It queries PubMed (about 5,000 counts). Put `NCBI_API_KEY=...` in
   `.env` for 10 requests/s instead of 3; the key never enters the cache. Add `--offline` to rebuild
   from `data_cache/raw/api_cache/pubmed/`. Check against
   [`artifacts/m2/manifest.json`](artifacts/m2/manifest.json).

**`data_cache/processed/labels.parquet` holds the hidden outcomes. Only the oracle
(`combo_agent.lab.oracle`) and the build/evaluation code allowlisted in
`tests/test_label_access.py` may read it.** Read the caveats in the M1 summary before using the data. In particular, SR's expression is
imputed, and synergy results are reported with and without the `syn_hit_low_kill` hits.

## CLI

`combo-agent` wraps the `sheldon` CLI, loads `.env`, and registers our benchmark first, so every
`sheldon` subcommand works:

```bash
uv run combo-agent ls
uv run combo-agent --help
```

## Files

```
src/combo_agent/
  run.py                 # Entry point to run the SHELDON CLI
  benchmark.py           # combo-mechanism benchmark (smoke harness for the tools)
  mechanism.py           # combo-mechanism-data benchmark (features in the prompt, no tools)
  data/                  # M1 data pipeline, steps 1a-1g (see docs/HANDOFF.md)
    curated/             # hand-reviewed tables (drug synonyms, cell lines, PubMed terms)
  lab/                   # M2: oracle.py (the simulated lab), splits.py (seed sets, pair fame)
  models/                # M3: gp.py (the default surrogate), surrogate.py (interface), prediction.py;
                         #     legacy/ (the first surrogate, a 5-network ensemble, kept to reproduce old runs)
  selectors/             # M4: baseline selectors (random, greedy, uncertainty, bo_ucb, bo_qei)
    agent/               # M6: the agent selector (config, shortlist, surprises, memory, LLM round, prompts)
    experimental.py      # strategies for the endpoint experiments only (not baselines)
  eval/                  # M4: campaign runner (resumable grids) and metrics/statistics; M5 probe scoring;
                         #     leak_scan.py (tool-log leak check); m7.py (held-out mechanism scorer); m8_report.py
  experiments/           # baseline-only endpoint experiments (endpoint choice, seeds, per-pair cap)
  literature/            # M5: PubMed client, leakage filter, search_literature, memory probe
  tools/                 # in-silico lookup tools for the agent (label-free); campaign.py: model and history tools
configs/                 # agent settings: agent_dev.yaml (development), agent_report.yaml (reported runs)
tests/                   # unit tests, plus real-data tests (COMBO_INTEGRATION=1)
scripts/                 # drug-identity audit, M1 and M4 figures, data-bundle builder, M6 gate (m6_gate.sh)
artifacts/m1_freeze/     # frozen split, data card and manifest (small, tracked)
artifacts/m2/            # seed sets, M2 card and manifest (small, tracked)
artifacts/m3/            # response-model calibration reports (small, tracked)
artifacts/m4/            # GP baseline grid report and figures (copied from runs/m4_gp_main)
artifacts/m5/            # memory-probe report (small, tracked)
artifacts/endpoint_exp/  # endpoint-experiments report (copied from runs/endpoint_exp/analysis)
artifacts/m6/            # agent plumbing rounds and verdict replays
artifacts/m7/            # held-out mechanism tests of the agent grid
artifacts/m8/            # the agent grid: M8 report, figures, grid and replay checks, literature leak audit
docs/
  HANDOFF-m6.md          # M6-M8: how the agent was built, run and checked; what is left open
  HANDOFF-m2-m5.md       # M2-M5 and where the agent plugs in
  HANDOFF.md             # M1
  CHANGELOG.md           # what changed, when
  handoff-template.md    # form for future handoffs
  target_design.md       # the project specification (milestones M1-M8)
  project-notes/         # per-milestone notes (M1-M6), known issues, data notes, figures
  data-bundle/           # docs shipped inside the m1-data-v1 bundle (dictionary, splits, caveats, provenance)
  assignment.md, project-proposal.md
data_cache/              # all data (git-ignored); bundles are built into data_cache/bundles/
notes/                   # meeting notes
```

## Updating SHELDON

SHELDON is pinned to a commit in `pyproject.toml` (`[tool.uv.sources]`). To upgrade, change `rev`
and run `uv sync`.
