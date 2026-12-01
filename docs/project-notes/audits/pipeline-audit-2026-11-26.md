# Pipeline audit, M1–M5 (2026-11-26)

> **Team copy:** `~/projects/cancer_drug_combinations/docs/project-notes/known-issues.md`
> (scrubbed, with "fix by" stages and the agent-builder rules). **From now on its IDs are the ones to
> use.** They match this file except:
> - D12 (`run_gp_compare.sh`, which lives in the git-ignored `runs/`) is left out, so audit D13 is
>   team **D12**;
> - F1 (uncommitted code) is closed by the M2–M5 commit;
> - audit F2/F3/F4 are team **F1/F2/F3**;
> - team **F4** is new (PubMed abstracts in the test fixtures).
>
> When fixing an issue, update both files.
>
> **Update (2026-11-26 evening):** the GP is now the default surrogate. In `known-issues.md`:
> - C1–C3, C5–C7, C9 and C10 are "Legacy only" (ensemble);
> - C4 is the top GP priority;
> - new G1–G4 cover the GP: no formal M3 gate, line concentration, synergy advantage not established,
>   a 5-seed reference grid.
>
> Line numbers in that file were remapped to the post-move code. Line numbers here refer to tag
> `ensemble-v1`.

**Question asked:** does the code for M1–M5 actually do what `target_design.md` and the milestone notes
say it does? List every error or mismatch, and judge it against best practice now that disk space is no
longer a constraint.

**Scope.** All of `src/combo_agent/` (data, lab, models, selectors, eval, literature, tools), `scripts/`,
`tests/`, `configs/`, and the frozen outputs (`data_cache/`, `artifacts/`, `runs/m4_*`, `runs/m5_probe/`).
The code was read line by line. Numbers were re-checked against the real files. Nothing in the code repo
was edited. Scratch scripts are in the session scratchpad (temporary).

**Labels used below.**
- **VERIFIED** means we ran or recomputed it.
- **SUSPECTED** means it was reasoned from the code but not run.
- Severity:
  - **Critical:** wrong results or a leak of hidden labels.
  - **Major:** likely wrong, contradicts the docs, or weakens a gate.
  - **Minor:** robustness or best practice.

---

## 0. Bottom line

**The pipeline is in good shape where it counts most.**
- **M1 rebuilds byte for byte.** Every frozen file in `interim/` and `processed/` is identical after an
  offline rebuild.
- **The acceptance checks hold on the real data.**
  - No duplicate experiments; drug order is canonical.
  - Every line has a DepMap ID and a lineage.
  - The hit thresholds recompute.
  - The held-out split respects the families and decision 19.
- **The oracle's refusals are correct.**
- **Every number in `runs/m4_main/report.md` reproduces** from the raw reveals joined to the labels.
- **The M5 leakage gate (23/23 blocked, 19/19 passed) reproduces offline.**
- **Tests:** the default suite passes (203 passed, 30 skipped). The real-data tests (`COMBO_INTEGRATION=1`)
  also pass in every area.

**But there are problems that matter before M6. The five most important:**

| # | What | Why it matters | Severity |
|:--|:--|:--|:--|
| 1 | `n_reps` is a column of the public pool, and it predicts synergy | A selector or the agent can see an outcome-linked signal before running anything | **Critical** (latent) |
| 2 | The `run_python` sandbox can reach `labels.parquet` | The agent could read the answers | **Critical** for M6 (already known) |
| 3 | The ensemble's uncertainty on its top candidates is partly an artifact: binary fingerprint bits z-scored to values near 70, plus members that early-stop after 1–2 steps | UCB and uncertainty sampling chase noise, so the BO baselines are weaker than they should be, which makes the agent's bar too low | **Major** |
| 4 | The label-access test and the tool-leak scan are weaker than they look: one file name, a regex, a 3-decimal match on 2-decimal outputs | The two "can't leak" guarantees are not actually enforced | **Major** |
| 5 | The run provenance can't identify the code: M2–M5 are not committed, there's no config file, and resume doesn't check settings | "Every run is reproducible from a config file and a seed" (design §1) is not met | **Major** |

**Recommended order of fixes** (proposals; nothing has been changed):
1. Move `n_reps` out of the pool (see A1).
2. Move the labels out of the agent's reach (A2).
3. Fix feature scaling and early stopping in the ensemble, then rerun the M4 baselines (C1, C2).
4. Harden the label-access test (A3).
5. Commit M2–M5, and add run configs and a resume check (D2–D4).
6. Add `tests/test_leakage.py` and fix the leakage-rule spelling gaps (E1–E3).

The rest can follow in any order.

---

## A. Leakage and label safety (cuts across milestones)

### A1. CRITICAL (latent), VERIFIED: `n_reps` in `pool.parquet` gives away outcome information

**In plain words.** `n_reps` is "how many times this experiment was measured". The oracle should only
tell you that *after* you run the experiment. But it is a column of the pool table that every selector
sees for every untested candidate. And it isn't random:
- all `n_reps = 2` experiments come from only 171 drug pairs (pairs stored in both drug orders in the
  source);
- those experiments are far more synergistic.

**Selectable experiments, our own check:**

| `n_reps` | Experiments | Mean `y_syn` (Bliss) | Mean `y_inh` (CSS) |
|--:|--:|--:|--:|
| 1 | 211,804 | 0.004 | 23.0 |
| 2 | 7,435 | **1.42** | 23.6 |

The M1 part-B reviewer found Mann–Whitney p ≈ 5e-119, and the gap persists inside pairs that have both
values (1.15 vs 0.88).

**Where.**
- `data/freeze_pool.py:176` writes the column.
- `lab/oracle.py:143` reads it.
- `candidate_frame()` passes it to selectors.

**Used today?** Only by the GP, as a noise weight on the *history* (`models/gp.py:345`). No result so far
used it on candidates. But any M6 tool, prompt or "show the LLM the candidate row" code would leak it.

**Fix.** Move `n_reps` into `labels.parquet` and return it only in `Result`, or drop it from
`candidate_frame()`. Add a test that candidates carry only keys, split and line metadata. (Changing the
pool file means `m1-data-v2`.)

### A2. CRITICAL for M6, VERIFIED (known gap): `run_python` can reach the labels file

- **Where:** `tools/probes.py:21,50-62`.
- **What happens:** the guard refuses code containing the literal strings "data_cache" or "parquet". The
  reviewer rebuilt the path from `sys.executable` with string concatenation, and the probe reported the
  labels file exists (15.4 MB). The contents were not read.
- **Status:** already documented as "a tripwire, not a boundary" (`in-silico-tools.md`, M5 note §5).
- **Fix:** before any scored M6 run, keep the labels out of the agent process's filesystem view. Options:
  a separate oracle process or service, Linux namespaces (bubblewrap), or the labels stored outside the
  agent's readable tree.

### A3. MAJOR, VERIFIED: the label-access test only catches one spelling of one file

- **Where:** `tests/test_label_access.py:29-30,47-50`.
- **What the regex catches:** only `labels.parquet`, `LABELS_FILE` or `'labels'`.
- **What it does not flag** (tested):
  - `"label" + "s.parquet"`;
  - `oracle._Oracle__y`: Python's double-underscore "private" attribute is name mangling, not
    protection;
  - `glob("*.parquet")`.
- **Other files with the same outcomes, guarded by neither this test nor `tools/store.py:30-35`
  (`DENIED_FILES`):**
  - `interim/experiments.parquet`: all `y_syn`/`y_inh`, held-out lines included;
  - `interim/tdc_drugcomb.parquet`;
  - `raw/drugcomb_nci60.pkl`;
  - `interim/cross_study_overlap.parquet`;
  - `processed/self_pairs.parquet`;
  - `runs/*/runs/*.reveals.parquet`.
- **The "rogue selector" test** only runs the regex on a string. It never shows the scan failing on a
  real file.
- **What protects us today** is a good design choice: selectors never receive the oracle, only a
  `SelectionContext` (`selectors/base.py:19-33`).
- **Fix.**
  - Keep one constant, `OUTCOME_FILES`, and scan for every entry plus `_Oracle__`.
  - Add a runtime guard during campaigns: `sys.addaudithook` on `open`, refusing outcome files unless
    the caller is the oracle.
  - Make the rogue test write a real offending file and check that the scan flags it.

### A4. MAJOR, VERIFIED: the tool-output leak scan passes by construction

- **Where:** `tests/test_tools.py:225-251,279-286`.
- **What the design asks** (§10.1): scan every tool output *in a run log* for values matching hidden
  labels to 3 decimals.
- **What the test does:**
  - It scans a hand-built list of synthetic calls, not run logs.
  - The list leaves out `python_context` (which rounds to 3 decimals) and `search_literature`.
  - It looks only for numbers with exactly 3 decimals, but the tools round to 2. A tool leaking labels
    at 2 decimals would pass.
  - The M2 note already found that about 85k distinct labels cover almost every 3-decimal value in
    [−1, 1], so value matching has little power anyway.
- **Fix (M6):** scan real tool-call logs. Flag any output that names a triplet *and* carries a number
  for it. Keep the structural allowlist as the main defence.

### A5. MINOR, VERIFIED (design question): the agent tools can see which lines are held out

- **Where:** `tools/omics.py:93,108-120` (`get_cell` shows `split`; `find_lines(split="heldout")`), and
  `probes.py:76`.
- **What leaks:** no outcomes. But design §5 and §9 say held-out lines are "never seen", and predictions
  are frozen "before anyone looks at held-out lines". Seeing the held-out lines' features lets the agent
  write rules tailored to be testable on them.
- **Owner's call:** hide `split` and the held-out lines' features from the agent tools, or accept it and
  write it down.

---

## B. M1: data and pool

**Correct (VERIFIED):**
- **Identity mapping:** 129 labels → 122 drugs, with 7 merge groups.
- **Platinum drugs** are checked by heavy-atom formula.
- **Mechanisms** are queried by parent ID.
- **Manual drug rows and mechanism proxies** are validated.
- **Cell lines:** all 59 matched within the Cellosaurus NCI-60 panel. The families are right, and
  57 lines are kept.
- **Pickle safety:** the restricted unpickler allows only a short list of classes.
- **Pool:** 272,357 rows; `drug_a < drug_b`.
- **Replicate merge:** mean, SD with ddof = 1 (NaN for a single replicate), and `n_reps`.
- **Outcomes:** `y_syn` = Bliss and `y_inh` = CSS exactly; ZIP, Loewe and HSA are kept.
- **Thresholds** recompute: 9.2989 / 62.9453, a 5.000% hit rate each.
- **Held-out split:** 11 lines, all eligible. SR is never held out.
- **Features:** 2,048-bit Morgan fingerprints, the multi-hot target and action features, 1,000
  expression genes, 24 mutations, 31 copy-number genes and 11 lineages.
- **No outcome-derived columns** in `drugs` or `cells`.

| ID | Sev. | Finding | Where | Fix |
|:--|:--|:--|:--|:--|
| B1 | Major | **Pemetrexed carries a bacterial target.** ChEMBL lists *E. coli* thymidylate synthase (`thyA`, CHEMBL2555). It becomes the feature column `target_thyA` (set only for pemetrexed) and is visible to the tools and the probe prompts. VERIFIED (we checked `drugs.parquet` and `drug_targets.parquet`) | `harmonize_drugs.py:452-469`, `chembl.py:103-110` | Keep `organism == "Homo sapiens"` targets, plus non-protein targets such as DNA |
| B2 | Minor | **The hit threshold is rounded to 4 decimals in `splits.json`.** One selectable experiment (y_syn = 9.298902) counts as a hit for the oracle and the runner but not in `labels.is_hit_syn`, which the evaluation code uses. VERIFIED by two reviewers | `freeze_pool.py:235`, `oracle.py:157,192` | Store full precision |
| B3 | Minor | **11 of 57 lines never had their expression identity checked against CellMiner's arrays** (only lines with their own DepMap RNA are checked). One of them, CCRF-CEM, is held out. An SR-style sample mix-up there would go unnoticed | `build_features.py:152-154,313-315` | Check all lines against `expression_array` |
| B4 | Minor | **NCI-H322M takes its parent's mutation calls (TP53 only),** though its own CellMiner exome calls TP53, KEAP1, NF1 and BRCA1. Parent-first assumes CellMiner under-calls; here it calls *more*. Whether those calls are real is SUSPECTED | `build_features.py:340-346` | Use the union of parent and own calls, or add a caveat |
| B5 | Minor | **No "MoA class" feature** (design §4 step 6), only target genes, action types and target types. 30 drugs have no target gene, so they have almost no mechanism signal | `build_features.py:256-281` | Add a curated drug-class column |
| B6 | Minor | **`mut_IDH1` and `mut_MAP2K1` are 0 in all 57 lines**, so they are useless as features. As M7 rule terms they can never be tested | `build_features.py:60` | Drop them from the rule vocabulary |
| B7 | Minor | **DepMap CSVs are not checked by sha256 when read** (CellMiner and TDC are). A different download would silently change the features | `build_features.py:101,112,490` | Verify against the hashes in `depmap-data.md` |
| B8 | Minor | **Cached converted files are reused without checking where they came from** (TDC parquet, CellMiner parquet), and the TDC converter writes in place | `ingest_tdc.py:183`, `ingest_cellminer.py:134`, `_tdc_pickle_convert.py:69` | Write to a temp file and rename; record each output's sha256 |
| B9 | Minor | **`make_data_bundle.py` defaults to `m1-data-v1` and rebuilds it in place.** The archive isn't deterministic (build date, tar timestamps), so one accidental run breaks the published checksum | `make_data_bundle.py:292-333` | Refuse an existing version unless `--force`; fix the mtime and uid in the tar |
| B10 | Minor | **`structure_key` is NaN for the 3 platinum drugs** (the pandas 3 None→NaN pitfall, which line 533 itself warns about). Nothing reads the column, but the data dictionary documents it | `harmonize_drugs.py:560` | Choose with `pd.isna` |
| B11 | Minor | **The report says the target-less drugs are "dropped at freeze"**; decision 8 keeps them | `harmonize_drugs.py:596-597` | Fix the message |
| B12 | Minor | **`drug_targets.parquet` has 30 repeated rows** (same drug, target and action under different `mec_id`s). Feature counts are correct, but the tools show the repeats | interim table | Drop duplicates |
| B13 | Minor | **Numbers hard-coded in figures and docstrings are stale:** "45 lines, r = 0.95" vs the report's 56 lines and r = 0.941. `audit_drug_identity.py` uses the pre-freeze thresholds 9.26 / 63.3 | `make_m1_figures.py:95,144`, `build_features.py:191`, `audit_drug_identity.py:90` | Read them from the reports |
| B14 | Minor | **Robustness:** the TDC download retries only on a truncated body, not on timeouts or 5xx errors. The API cache stores 400 answers as permanent "no result" for ChEMBL too, and stores no fetch date | `ingest_tdc.py:141`, `api_cache.py:49-90` | Retry `URLError`; add timestamps |

**Note for M7:** SF268 (held out) is flagged by Cellosaurus as "possibly misidentified". Mention this
whenever its predictions are reported.

---

## C. M2 + M3: oracle, splits and response models

**M2 correct (VERIFIED):**
- **Refusals:** every one works, and they are all-or-nothing: empty, oversized, duplicates (including
  swapped drug order), not in pool, held-out, re-run (seed-set experiments included), over budget.
- **Seed sets:** 10 × 32, all selectable, uniform, reproducible, and none shared across seeds.
- **Fame classes:** the quartile boundary is right (famous ≥ 22, obscure = 0; 1,249 / 2,362 / 1,328
  pairs).
- **PubMed:** the API key never enters the cache; offline rebuilds are byte-identical.

| ID | Sev. | Finding | Where | Fix |
|:--|:--|:--|:--|:--|
| C1 | **Major** | **Z-scoring sparse binary inputs creates fake "novelty".** A fingerprint bit set in one pair out of 4,939 becomes about √4939 ≈ 70 after z-scoring. 44% of pairs have some input above 10. After the seed-0 fit, the top 0.1% of candidates by std *all* contain a z = 70.3 input. The std correlates with a pair's largest \|z\| (ρ 0.33 synergy, 0.39 killing). This is the cause of the "line sweep" the M3 note warned about. VERIFIED | `models/features.py:110,146-150` | Centre binary bits but don't divide by their SD, or clip, or use fingerprint PCs or a Tanimoto embedding; then rerun M4 |
| C2 | **Major** | **Early stopping on about 6 validation rows.** At n = 32, 13 of 30 members (seeds 0–5) stop at epoch ≤ 2, essentially their random starting weights. Their disagreement makes up 75–90% of the variance on the top-2,000 UCB candidates. Each member's noise estimate comes from the same 6 rows that picked the epoch (biased low), and those 6 rows are never trained on. VERIFIED | `response_model.py:203,236-252` | Fixed or cross-validated epoch count, then refit on all rows; or bagging; estimate noise from out-of-fold residuals |
| C3 | **Major** | **The calibration gate passes almost by construction.** The noise SD is set so ±1.28 SD covers 80% of held-out residuals, and noise is 70–85% of the predictive variance on random points. So coverage on random points sits near 80% whatever the model learned. The selectors need calibration on the *selected*, high-UCB points, where the untrained-member spread dominates. VERIFIED | `response_model.py:249-250`, `calibrate.py:69` | Also report coverage on selected batches and the latent share (`eval/diagnostics.py` already does part of this) |
| C4 | Major (known) | **The GP cell-lengthscale prior is built for inputs in [0, 1]**, but our PCs are standardized (median line distance 5.6). At n = 32, all 16 lengthscales sit at the prior's peak (0.82), so the synergy cell kernel is close to the identity. VERIFIED; documented in NOTES, fix not built | `gp.py:136-138,172` | Normalize PCs to [0, 1] or rescale the prior; consider an additive line-baseline term |
| C5 | Minor | **Weight decay does nothing:** lr·wd = 1e-7 per step. With 3,319 inputs and about 26 training rows, early stopping (C2) is the only regulariser | `response_model.py:229` | A real decay (e.g. 1e-2, AdamW style) or dropout |
| C6 | Minor | **`embed()` averages hidden units across separately trained members**, which aren't aligned. Concatenating is the principled choice (ρ 0.92 against the current version) | `response_model.py:296-302` | Concatenate (changes `bo_ucb` picks) |
| C7 | Minor | **The ensemble's spread across members uses ddof = 0** with 5 members, which understates that variance by 20% | `response_model.py:279` | ddof = 1 |
| C8 | Minor | **GP: predicted noise ignores `n_reps`, and prior variance depends on pair similarity** (s·(1+k_ab²)). The second is what sends GP uncertainty sampling to near-duplicate pairs | `gp.py:303-308,455` | Normalize the pair kernel |
| C9 | Minor | **The swap test can't fail.** `pair_code` maps (A,B) and (B,A) to the same integer, so it tests the encoder, not the model. Symmetry still holds by the sum/product construction | `calibrate.py:114-119`, `features.py:100-103` | Test the dense path with swapped feature rows |
| C10 | Minor | **The M3 timing claim is mislabelled.** "Refit plus scoring the whole pool takes 11.5 s" is fit time only. Measured: fit 8.2 s plus scoring 1.7 s at n = 32. Under 60 s either way. In real campaigns, 15 of 2,000 rounds exceeded 60 s (max 122 s, under machine contention) | `artifacts/m3/calibration.json`, `runs/m4_main` | Reword |
| C11 | Minor | **Expression tertiles break ties by row order** (`rank(method="first")`). 7,489 genes are 0 in ≥ 19 lines. For an all-zero gene, the 57 lines split 19/19/19 by order alone. Common oncology genes are fine. This matters for M7 scoring | `tools/rules.py:100-106` | `method="average"`, or reject rules on genes whose ties cross a tertile cut |
| C12 | Minor | **Rule grammar** follows §9 (≤ 2 terms, `and` only, fixed vocabulary), but accepts contradictory or repeated terms (`KRAS_mut == 1 and KRAS_mut == 0`) and keeps the team's lineage casing | `tools/rules.py` | Reject repeats; canonicalize names |
| C13 | Minor | **The oracle's per-call JSONL log is never switched on in campaigns.** `.reveals.parquet` holds the same values, but only once a campaign finishes, and refused calls are logged nowhere | `eval/runner.py:125`, `oracle.py:123,230` | Pass `log_path` and log refusals |

**Documented deviations from the design, acceptable as written:**
- y is standardized on the whole history, not on the seed set only.
- Noise comes from held-out residuals, not from a variance output per network.
- The 80/20 sanity split is by random experiment, so r = 0.71 / 0.90 is optimistic.

---

## D. M4: baselines, runner and metrics

**Correct (VERIFIED):**
- **Campaigns:** all 100 `m4_main` campaigns spend 320 paid + 32 free experiments, with no duplicates,
  no held-out lines, and revealed values equal to the labels.
- **Report:** every number in `report.md` recomputes, and Holm p = 0.0039 matches.
- **Selector outputs:** each selector returns distinct, untested, selectable picks, and greedy and
  uncertainty are exact top-k.
- **Hit counting:** only paid experiments count, and AUC normalization is equivalent to the design's.
- **Writing and resume:** files are written atomically, and resume skips partial files.

| ID | Sev. | Finding | Where | Fix |
|:--|:--|:--|:--|:--|
| D1 | **Major** | **`bo_qei` aims at the wrong target.** Its reference point is the single best value revealed, which already starts far above the hit threshold: seed-set maximum synergy 7.0–48.6 (threshold 9.30); killing max ends at 97–98, near the CSS ceiling. So qEI rewards beating one record, not finding many hits. The endpoint is a hit *count*. Its "joint worlds" are also only 5 distinct members plus noise. Values VERIFIED; the effect on its weaker synergy score is SUSPECTED | `selectors/baselines.py:137-169` | Add a hit-aware acquisition (probability of hit, or EI with the threshold as reference); keep current qEI as the literal-design variant |
| D2 | **Major** | **The code that produced `m4_main` isn't recorded.** Manifest: `git_commit = ac79169, dirty: true`, and `selectors/`, `eval/` (and all of M2–M5) are untracked, so no commit contains them. No diff or source hash is saved, and the code has changed since (GP refactor). Feature tables, labels and scipy's version aren't hashed or recorded | `eval/runner.py:233-244` | Commit before a grid run, or save `git diff` and a hash of `src/`; hash `drugs`/`cells`; record all versions |
| D3 | **Major** | **Resume silently mixes settings.** Any existing rounds file is skipped, with no check of mode, surrogate, budget or code version, and the manifest is overwritten on every call. For example, `--grid main --mode compact --out runs/m4_main` would skip all 100 runs and relabel the grid "compact" | `runner.py:203-204,269-270` | Store a settings hash and the commit per run; refuse to resume on a mismatch |
| D4 | **Major** | **No config file per run** (design §1, §3). Grids are presets in code plus CLI flags, and the resolved model hyperparameters aren't written down | `runner.py:66-72,292-309` | A pydantic or YAML config, copied into each run folder |
| D5 | **Major** | **Decision 20 and §11 are only partly met.** Synergy results "with and without low-kill hits" exist only for hits@320. Hits@80/160, AUC, experiments-to-10, enrichment, the fame split and the gate test are non-strict only. The fame split exists only for hits@320 (§11 asks for every metric) | `metrics.py:83-94` | Compute every metric for `syn` and `syn_strict`, and split each by fame |
| D6 | **Major** | **Hit diversity counts drug pairs only**; §11 also asks for unique target-pair classes | `metrics.py:88`, `runner.py:104` | Add it (needs B5's class column, or target sets) |
| D7 | Minor | **The gate says "FAIL" at n = 2 seeds** although `bo_ucb` is 5× `random`. With 2 seeds, one-sided Wilcoxon can't go below 0.25 | `metrics.py:161-171` | Report "too few seeds" instead |
| D8 | Minor | **Censored runs enter the experiments-to-10 mean at 320** with no count of how many were censored, and the value is resolved to whole rounds (±15 experiments). None is censored in `m4_main` | `metrics.py:70-74,141` | Report the censored count; use a median or Kaplan–Meier |
| D9 | Minor | **The selection seed is `sum(map(ord, name))`**, so any two selector names that are anagrams get the same random stream | `runner.py:127` | `zlib.crc32` |
| D10 | Minor | **UCB uses predictive std (model uncertainty + noise)**, not model uncertainty alone, the textbook choice. Documented in NOTES; worth a sensitivity run once C1/C2 are fixed | `response_model.py:86-87,279` | Ablation using `latent_std` |
| D11 | Minor | **`--workers` sets thread-count variables after numpy is imported.** Fine with macOS spawn; on Linux fork it can oversubscribe. SUSPECTED | `runner.py:277-279` | spawn context or `threadpoolctl` |
| D12 | Minor | **`run_gp_compare.sh`:** under `set -e`, a failed `wait` aborts before the error message and leaves the GP job running unwaited | `runs/run_gp_compare.sh` | Wrap the waits |
| D13 | Minor | **Seed-set hits aren't shown in `report.md`**, though seeds 6 and 9 start with 0 synergy hits | `metrics.py:174-201` | Add a column |

**Scope reminder (documented):**
- Only one benchmark: OncoPolyPharmacology is deferred, so the §12 "full grid" is half of §11's.
- `bo_qei` is our own Monte-Carlo qEI, not BoTorch's.

---

## E. M5: literature, leakage filter and memory probe

**Correct (VERIFIED):**
- **Gate:** 7/7 sources and 16/16 reanalyses blocked, 19/19 negatives passed, both with the fixture
  citations and with `from_build()`.
- **Blocklist:** rebuilds offline byte-identical, 607 PMIDs.
- **Audit log:** one record per call, written to disk before return, including on errors.
- **Retrieval settings:** the date cutoff is always applied, and the API key is never cached.
- **Probe sample:** reproduces; masked prompts contain none of the 101 drugs' terms.
- **Probe numbers:** `scores.csv` matches the doc (ρ 0.81 / 0.01 / 0.29 recomputed).

| ID | Sev. | Finding | Where | Fix |
|:--|:--|:--|:--|:--|
| E1 | **Major** | **The "pool pair + pool line" rule misses common spellings.** VERIFIED on synthetic strings: (a) a drug name followed by a hyphen ("cisplatin-resistant", "paclitaxel-loaded") is not matched; (b) NCI-H lines written without "NCI-" ("H460", "H522"; 5 lines) are missed; (c) Unicode hyphens (U+2010) in "MDA‐MB‐231" or "5‐FU"; (d) brand names and abbreviations (Gleevec, Taxotere, DOX, PTX, CBDCA; irinotecan for SN-38) aren't in the lexicon, which was built for PubMed counts, not leak detection | `literature/leakage.py:102-120`, `drug_pubmed_terms.csv` | Allow a following hyphen; make "NCI-" optional; normalize hyphens; build a broader filter lexicon |
| E2 | **Major** | **The gate test set never triggers `pair_and_line`**, the rule design §10 names explicitly. Every positive is caught by another rule. 7 of 16 reanalyses are caught only by `synergy_ml`, a rule added after looking at the test set. The negatives are all easy, so "0 lost" says little about over-blocking (the doc admits this) | `tests/fixtures/m5/`, `scripts/make_m5_testset.py` | Add pair-and-line-only positives (with the E1 spellings) and hard negatives (papers on how a combination works, NCI-60 single-drug studies) |
| E3 | **Major** | **M5 has no unit tests.** `tests/test_leakage.py` is named in `make_m5_testset.py:6` but doesn't exist. Nothing tests PubMed parsing, the leakage rules, audit records (the gate's second half), the probe sample or the scoring | — | Add `test_leakage.py` and `test_retrieval.py` |
| E4 | **Major** | **The probe's LLM calls set no temperature**, so the provider's default applies (believed non-zero, unverified). The cache key has no temperature in it. Design §3/§8: temperature 0, and a cache key of (prompt hash, model, temperature). A cache replay is identical; a fresh run is not. M6 inherits this through SHELDON's LLM client | `literature/probe.py:124`; SHELDON `core/llm.py:363-376,573-591` | Pass temperature 0 explicitly (wrapper or extension), or average k samples |
| E5 | Major (interpretation) | **"The LLM confuses synergy with potency" may be partly an artifact of the prompt.** It asks for synergy and killing for the same item, one right after the other, and a 0.81 correlation between two adjacent answers is also what anchoring produces. SUSPECTED | `prompts/memory_probe_v1.md` | Run a synergy-only probe before keeping the claim in `m5-literature.md` §4.3 |
| E6 | Minor | **The probe sample is split equally by fame** (67/67/66), while the design says "200 random"; pool shares are 25/48/27%. The "All 200" ρ is not a pool-representative number. The 200 contain only 7 synergy and 10 killing hits, so top-10% hit rates are uninformative overall, not just per group | `probe.py:58-76` | Say so, or reweight; drop the top-10% rates |
| E7 | Minor | **Masked-name runs will be unmasked by retrieval:** `search_literature` returns abstracts with real drug names | `tools/registry.py:84` | In masked M6 runs, turn retrieval off or map names to codes |
| E8 | Minor | **The date cutoff doesn't stop PubMed's relevance ranking from drifting**, so only the cache makes replays reproducible; the doc says the cutoff does. Also, an esearch answer carrying `ERROR` is cached before the code raises, then replays forever | `pubmed.py:84`, `api_cache.py:86-91` | Fix the doc; validate before caching |
| E9 | Minor | **`LiteratureSearch` isn't thread-safe** (rate-limit state). Matters only if M6 calls tools concurrently | `retrieval.py:62-69` | A lock |
| E10 | Minor | **Over-broad text rules:** "NCI-60" plus any combination word anywhere in the abstract; DREAM…challenge is matched case-insensitively. Conservative, cost unknown | `leakage.py:80-81` | Measure from M6 audit logs (already planned) |
| E11 | Minor | **The `eval/__init__.py` docstring says no eval module reads outcomes**; `memory_probe.py` and `compare.py` do (they're allowlisted) | `eval/__init__.py:6-7` | Fix the docstring |

---

## F. Packaging, configs and docs

| ID | Sev. | Finding | Fix |
|:--|:--|:--|:--|
| F1 | Major | **M2–M5 code, tests and artifacts are untracked in git** (`lab/`, `models/`, `selectors/`, `eval/`, `literature/`, 7 test files). This is also the root of D2 | Commit (user's call) |
| F2 | Minor | **Direct imports missing from `pyproject.toml`:** `torch` (`gp.py`), `pydantic` (`probe.py`) and `linear_operator` are imported directly but arrive only through botorch, gpytorch or sheldon. scikit-learn (design §3) isn't used or declared. `matplotlib` scripts run in isolated `uv --with` environments; `xlrd` likewise, which is intentional and fine | Declare direct imports; consider a `figures` dependency group |
| F3 | Minor | **The venv is Python 3.13.5; design §3 says 3.11** (`requires-python >= 3.11`) | Pin or update the doc |
| F4 | Minor | **`configs/mechanism.yaml` has `cache: false`** (design §3: cache every LLM call). `mechanism.py:59` points to a script that doesn't exist (`scripts/prepare_sandbox_data.py`). `in-silico-tools.md` still says `search_literature` has no implementation | Fix |
| F5 | Minor | **`docs/HANDOFF.md` still describes M1 only**; the code repo has no handoff for M2–M5 | Update (team's call) |

**Best practice now that disk space is no constraint.**
- The hand-written numpy MLP and Adam are *correct*: the finite-difference gradient check and the
  exactness of the factorized first layer both pass. But they are costly to maintain. Torch is already
  a dependency, so a torch ensemble (vmapped members, `AdamW`, seeded determinism) is the natural
  replacement, and makes C2, C5 and C6 easy to fix.
- `bo_qei` could use BoTorch's qEI or qLogNEI on the GP.
- Once C4 is fixed, the GP is a strong default surrogate: campaigns never exceed 352 rows, and it
  already wins on killing.
- The hand-written HTTP cache should stay: it is what makes offline rebuilds byte-identical.

---

## G. What each gate actually shows

| Gate (design §12) | Claimed | What the audit found |
|:--|:--|:--|
| M1: data card reproduces; §4 checks pass | ✅ | ✅ Confirmed byte for byte. "Every pool drug has a target" is waived by decision 8 (documented). B1 is a content error the checks don't cover |
| M2: label-access test and refusal tests pass | ✅ | Refusals ✅. The label-access test passes but **can't catch indirect reads** (A3), and `n_reps` leaks through the pool (A1) |
| M3: 80% intervals cover 70–90%; swap test; refit < 60 s | ✅ | All three pass, but the coverage test is close to circular (C3), the swap test can't fail (C9), and in-campaign refits occasionally exceed 60 s under load (C10) |
| M4: full baseline grid runs; `bo_ucb` beats `random` | ✅ | ✅ Numbers recompute. But the baselines are handicapped by C1/C2 (and qEI by D1), so the agent's bar may be too low. Fix them before M6 comparisons |
| M5: blocklist removes every source paper; audit log for every call | ✅ | ✅ On the given test set; the audit behaviour is correct by reading. Neither half has a unit test (E3), and the set never tests `pair_and_line` (E2) |
