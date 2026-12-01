# Cancer-Combo-Agent: collaborator guide (M1 → M8)

*Status as of 2026-11-26. Code repo `main` = `ac79169`. **Everything from M2 onward, including the
GP surrogate work, is built and tested locally but not yet committed** (see §9 for the commit plan).
Paths below are relative to the code repo root unless stated otherwise.*

This guide is for a teammate picking up **M6 (the agent)** and the milestones after it. It explains,
in plain words, what each finished piece does, why it exists, what the numbers mean, and which
interfaces you build on. It ends with the rules that keep the results honest, and how to get the
local work onto `main`.

---

## 0. TL;DR

- **The question.** Can an LLM "scientist" that reads the literature and reasons about mechanisms
  find strong cancer drug combinations in **fewer experiments** than standard active learning? And
  do its mechanistic explanations **predict** which unseen cell lines respond?
- **The setup.** A *simulated lab*: 272,357 real, already-measured experiments (drug A + drug B on
  cell line C). Their results are hidden, and a method sees a result only after it "pays" to run
  that experiment. Each campaign gets 32 free starting results and then 320 paid experiments, in
  20 rounds of 16.
- **Done (M1–M5 + GP).** Clean data, the oracle/referee, two surrogate models (a neural-network
  ensemble and a Gaussian process), six baseline selectors with a resumable campaign runner, a
  leakage-filtered PubMed search, and an LLM memory probe. 203 tests pass, 30 are skipped (they
  need real data or the network).
- **The bar the agent must beat.** On synergy, the best baselines find about **4–6× as many hits
  as random** (random ≈ 16 hits in 320 experiments). Plain `greedy` is surprisingly the strongest
  ensemble baseline. With the GP surrogate, `bo_ucb` is strongest on killing (≈ 200 hits vs 15
  for random).
- **Your job in M6.** Write a new selector, `AgentSelector`, that implements the *same*
  `Selector.select()` interface the baselines use. The runner, oracle, seeds, budget and metrics
  then apply to it unchanged, so the comparison is fair by construction.

---

## 1. The project in one picture

> **Analogy: a giant scratch-off card.** It has 272,357 squares; about 1 in 20 is a winner (a
> "hit"). You may scratch only 320 squares, 16 at a time. After each batch you see what you
> uncovered and choose the next 16. **Baselines** choose using only the uncovered numbers plus a
> statistical model. **Our agent** also reads papers and reasons: *"MEK inhibitors combine well
> with X in KRAS-mutant cells, so try that pattern on these lines."*

```
                 ┌──────────────────────────────────────────────┐
                 │ SIMULATED LAB (Oracle, lab/oracle.py)         │
                 │ 272k measured results, hidden until "run"     │
                 └──────────────▲──────────────────┬────────────┘
                   "run these   │                  │  16 results
                    16"         │                  ▼
                 ┌──────────────┴──────────────────────────────┐
                 │ SELECTOR  (selectors/; your agent goes here) │
                 │  surrogate model scores ~219k candidates     │
                 │  baselines: pick by score/uncertainty        │
                 │  agent: + hypotheses, literature, tools      │
                 └──────────────────────────────────────────────┘
          20 rounds × 16 = 320 paid experiments, × 10 seeds, × 2 targets

   Scoreboard (M8): hits found by 80 / 160 / 320 experiments, agent vs baselines.
   Second test (M7): the agent's mechanisms become checkable rules
                     ("KRAS_mut == 1 → responds"), scored on 11 cell lines nobody
                     was ever allowed to query.
```

**Two outcomes are measured for every experiment:**

| Outcome | Column | Plain meaning | Hit threshold (top 5%) |
|:--|:--|:--|:--|
| Synergy (Bliss) | `y_syn` | Do the drugs work *better together* than expected from each alone? **Primary endpoint.** | ≥ 9.30 |
| Killing (CSS) | `y_inh` | Does the combination kill or stop the cells, whatever the reason? | ≥ 62.95 |

These are different questions, and the true values are essentially uncorrelated (ρ ≈ 0.01). A pair
can be synergistic and still barely kill anything: 7.1% of synergy hits have negative killing
(`syn_hit_low_kill`). **Decision 20:** every synergy result is reported both with and without them.

---

## 2. Concepts you need (one line each)

| Term | Meaning |
|:--|:--|
| **Triplet / experiment** | (drug A, drug B, cell line), always stored canonically with `drug_a < drug_b` |
| **Oracle** | The referee that holds the hidden answers and reveals one only when you pay for it |
| **Seed set** | 32 free, pre-revealed experiments that every method starts from (10 fixed sets, one per seed) |
| **Held-out lines** | 11 of the 57 cell lines that are never selectable. They exist only to test M7 mechanism rules |
| **Surrogate** | A cheap model that predicts the outcome of any untested experiment, with an uncertainty. Refit every round |
| **Calibration** | Whether "±1 std" really contains ~68% of true answers. An overconfident model misleads exploration |
| **Acquisition / selector** | The rule that turns predictions into 16 picks (greedy = best guess; UCB = guess + bonus for uncertainty; …) |
| **Leakage** | Any route by which the hidden answers reach the method: data access, a paper that reports our screen, or the LLM's memory |
| **Fame tertile** | Each drug pair labelled famous / middle / obscure by PubMed co-mention count; used to detect memorization |
| **Spearman ρ** | How well two rankings agree: 0 = no relation, 1 = perfect |
| **Wilcoxon / Holm / bootstrap CI** | Paired test across seeds / correction for testing several comparisons / resampling-based error bar |

A longer beginner primer is in `docs/project-notes/concepts-primer.md`.

---

## 3. Code map

```
src/combo_agent/
  data/         M1  pipeline steps 1a–1g (ingest, harmonize drugs/lines, features, freeze)
  lab/          M2  oracle.py (the referee), splits.py (seed sets, pair fame)
  models/       M3  features.py, response_model.py (ensemble), gp.py (GP), surrogate.py (interface),
                    calibrate.py (offline calibration report)
  selectors/    M4  base.py (Selector protocol + SelectionContext), baselines.py (6 selectors + ablations)
  eval/         M4  runner.py (campaign loop, grids, CLI), metrics.py (hits, AUC, stats, report),
                    diagnostics.py + compare.py (surrogate comparison), memory_probe.py (M5 scoring)
  literature/   M5  pubmed.py (cached client), leakage.py (filter + blocklist), retrieval.py
                    (search_literature tool), probe.py + prompts/ (zero-shot memory probe)
  tools/        M6- LLM-callable lookup tools (registry.py, store.py, omics.py, probes.py),
                    rules.py (the M7 rule grammar and parser)
  benchmark.py, mechanism.py   SHELDON smoke benchmarks (format checks only, not the campaign)
  run.py        `combo-agent` CLI wrapper around SHELDON

data_cache/     git-ignored. processed/pool.parquet, labels.parquet (HIDDEN), features, m2/, m5/
runs/           git-ignored. Campaign outputs (m4_main, gp_compare, m5_probe, …)
artifacts/      small, tracked. Frozen split, seed sets, calibration and probe reports
```

**One campaign, step by step** (`eval/runner.py:run_campaign`):

```
oracle = Oracle.from_cache(seed)              # 32 free seed results revealed (round 0)
while oracle.budget_left() > 0:               # 20 rounds × 16
    cand  = oracle.candidate_frame()          # untested ∧ selectable (~219k rows), no outcomes
    model = make_surrogate(...).fit(oracle.history())
    pred  = model.predict(cand)               # mean + std for y_syn and y_inh
    batch = selector.select(SelectionContext(cand, history, model, pred), 16, target, rng)
    oracle.run(batch)                         # reveals 16 results into history
→ runs/<grid>/<run>.parquet (per round) + .reveals.parquet → eval/metrics.py → report.md
```

---

## 4. What has been done, milestone by milestone

### M1 — Data and candidate pool ✅ (committed, PR #4)

**What.** We turned the TDC DrugComb NCI-60 file into one clean row per *(pair, line)* experiment,
with drug, cell and outcome identities checked against independent sources.

**Why it matters.** If two names for the same drug aren't merged, or two disagreeing studies get
averaged, every later result is built on sand.

**Key facts.**
- The source file mixes studies. NCI-ALMANAC and O'Neil disagree badly on shared experiments
  (CSS r = 0.22), so the **pool keeps ALMANAC only**.
- 129 drug labels = 122 molecules, merged on the ChEMBL parent ID → 101 pool drugs. 30 of them have
  no target gene (27 target DNA itself, 3 have no ChEMBL target).
- **Pool: 4,939 pairs × 57 lines = 272,357 experiments.** 46 lines are selectable and 11 are
  held out. Lines from the same cell "family" stay on one side of the split.
- Cell features: DepMap mutations; CellMiner expression and copy number.
- **Noise is high.** Two stored copies of the same experiment agree only at r = 0.21 for Bliss
  (0.58 for CSS). Synergy is intrinsically hard to predict.
- **Mandatory caveats.** **SR's expression is imputed** (its CellMiner RNA-seq sample is a mix-up),
  so never quote SR-only gene levels as measured. SNB-19, NCI-H322M and HL-60(TB) use their parent
  lines' mutation calls.
- The data bundle `m1-data-v1` is on the team Drive. **Never rebuild it**; any change becomes `-v2`.

Read: `docs/project-notes/m1-freeze-and-splits.md`.

### M2 — The simulated lab ✅

**What.** `lab/oracle.py` is the referee. It hands out results only for experiments you pay for,
and refuses held-out lines, repeats and oversized batches. `lab/splits.py` builds 10 seed sets of
32 (identical for every method) and the famous/middle/obscure pair labels from PubMed counts.

**Why.** Cheating becomes impossible by construction. The fame labels later let us ask, *"did the
LLM just remember famous pairs?"*

**Numbers.** 1,249 famous / 2,362 middle / 1,328 obscure pairs. The synergy hit rate is almost
flat across fame groups (4.8–5.3%), so famous pairs aren't secretly easier. Seeds 6 and 9 start with
zero synergy hits.

**The guard rail.** `tests/test_label_access.py` fails if any file outside a short allowlist even
*names* `labels.parquet`. The oracle is the only reader on the selection path.

### M3 — The response model (ensemble) ✅

**What.** 5 small neural networks trained on the same history. Each predicts both outcomes, and
where they disagree the model is unsure. The input is symmetric in drug order
(`[f(A)+f(B), f(A)·f(B), g(line)]`).

> **Analogy.** Ask 5 doctors. If they agree, trust them; if they argue, you've found something worth
> testing.

| Check | Result | Meaning |
|:--|:--|:--|
| 80% intervals cover | 0.85–0.89 (target 0.70–0.90) | Its uncertainty is honest, if slightly modest |
| A+B vs B+A | identical | Drug order doesn't matter, as it shouldn't |
| Refit + score the full pool | 3.7–11.5 s | Cheap enough for thousands of rounds |
| Killing, trained on 320 rows | r = 0.51 | Fairly predictable |
| Synergy, trained on 320 rows | r = 0.13 | **Hard**, but the ranking still helps |

One deviation from the design: noise comes from held-out residual quantiles, not learned "variance
heads", because those collapsed at small n.

### M4 — Baselines and campaign runner ✅ (run, gate passed)

**What.** Number-only selectors in `selectors/baselines.py`, all behind one interface:

| Selector | Strategy in one line |
|:--|:--|
| `random` | The floor |
| `greedy` | Top 16 by predicted mean |
| `uncertainty` | Top 16 by predicted std (pure exploration) |
| `bo_ucb` | Mean + 2·std, then a diversity penalty so the 16 picks aren't near-copies |
| `bo_qei` | Batch expected improvement, from Monte-Carlo draws |
| `bo_ts` | Thompson sampling (added with the GP work) |
| `bo_ucb_b1/_b3/_nodiv` | Ablations: β = 1, β = 3, no diversity penalty |

**Hits found in 320 experiments** (ensemble surrogate, mean of 10 seeds; random ≈ 16):

```
 SYNERGY (syn)                         KILLING (inh)
 greedy      ████████████  73.0        greedy      ████████████████  94.8
 bo_ucb      █████████     53.0        bo_ucb      ██████████        61.6
 bo_qei      ██████        38.3        bo_qei      ██████████        60.1
 uncertainty ███           20.3        uncertainty ████              25.9
 random      ███           16.2        random      ███               17.0
```

**What it means.**
- **Gate passed:** `bo_ucb` beats random ~3× on both targets (Holm-corrected p = 0.004). The
  model is useful, and the benchmark can tell methods apart.
- **Plain `greedy` is the strongest ensemble baseline.** The pool has rich "veins" of hits, so
  digging where the model points pays off more than exploring. **The agent must be compared against
  `greedy` as well as `bo_ucb`,** or a reviewer will ask why not.
- For killing, model-based selectors drift toward *famous* pairs; random doesn't. This matters when
  interpreting any LLM advantage.

Report: `runs/m4_main/report.md`, figures in `runs/m4_main/figures/`.

### M5 — Literature search and leakage control ✅ (two small gaps)

**What.**
- `search_literature(query, k)` searches PubMed through a **6-rule leakage filter**, with a
  **607-PMID blocklist**: the papers that produced our screens, papers that reanalyse them, and
  papers naming a pool pair together with a pool line. Every call writes an audit record of what was
  shown, what was blocked and why. Results are capped at a 2026/11/01 date cutoff and cached;
  `COMBO_OFFLINE=1` replays the cache.
- A **zero-shot memory probe:** before any campaign, the LLM is asked (no tools) to score 200
  experiments, with real drug names and with names masked as codes.

**Why.** If the agent reads a paper that reports our exact numbers, it's copying, not reasoning. If
the LLM already *remembers* the answers, a win would be memory.

**Results** (`gemini-3.5-flash-lite`, 200 experiments, about $0.02 per run):

| | Real names | Masked | Meaning |
|:--|:--|:--|:--|
| Synergy ρ | **−0.05** (CI −0.19 to 0.08) | −0.10 | **No memorized synergy knowledge.** An agent win on synergy can't be explained by recall |
| Killing ρ | **0.40** (0.29 to 0.51) | 0.33 | General potency knowledge that survives masking, so pharmacology rather than recall |

**Important for M6: the LLM confuses synergy with potency.** Its synergy and killing guesses agree
at ρ = 0.81, while the truths are unrelated (ρ = 0.01). Asked "how synergistic?", it answers "how
strong?". The agent's prompt must define Bliss synergy explicitly, and **the agent should not score
synergy from LLM intuition**. Leave scoring to the surrogate and use the LLM for hypotheses.

**Gate.** 23/23 leaky test papers blocked, 0/19 clean ones lost (checked by script).
**Gaps:** `tests/test_leakage.py` is not yet written (the fixtures in `tests/fixtures/m5/` exist).
On macOS, the `run_python` sandbox can still reach `labels.parquet`; this must be fixed before
scored agent runs.

### Extra: GP surrogate vs ensemble ✅ (run 2026-11-25, uncommitted)

**What.** A second surrogate, a **Gaussian process** (`models/gp.py`), with a Tanimoto
drug-similarity kernel × a Matérn kernel on 16 expression PCs of each cell line. Both surrogates
sit behind one interface, `models/surrogate.py`: `fit / predict / sample / similarity`. You choose
one with `--surrogate {ensemble,gp}`. We raced them in 100 campaigns (5 selectors × 2 targets × 5
seeds). The old ensemble campaigns reproduced **row for row**, so nothing was broken.

**Hits at 320, mean of 5 seeds:**

| Selector | Killing: ensemble → GP | Synergy: ensemble → GP |
|:--|:--|:--|
| greedy | 104 → **186** (5/5 seeds) | 82 → 92 (tie) |
| bo_ucb | 61 → **202** (5/5) | 58 → 94 (tie; huge seed variance, 29–176) |
| bo_qei | 61 → **194** (5/5) | 41 → 64 (small GP win) |
| bo_ts | 51 → **164** (5/5) | **52** → 33 (ensemble better) |
| random | 15 | 16 |

**What it means.**
- **Killing: the GP wins clearly**, and its error bars are honest (±1 std covers 68–70%, against
  84–87% for the ensemble).
- **Synergy: a tie.** The likely cause is a **scaling bug in the prior**: BoTorch's default
  lengthscale prior assumes unit-cube inputs, but our PCs are standardized. For synergy the GP
  therefore treats all 57 lines as unrelated. The fix is a one-liner (`gp.py:136–138` or the prior
  at `gp.py:172`) but **is not built or re-raced yet**.
- **Caveat:** the GP partly wins by **camping in a few very responsive cell lines**; GP greedy
  spent 96–98% of its budget in one line. Report *distinct hit pairs* and *lines covered* next to
  raw hits.

**Open decision before M6:** which surrogate the agent uses. The recommendation is to fix the GP
prior, re-race `bo_ucb` on synergy, and then use the winner for *both* the agent and its baseline
comparison.

### Built ahead of schedule: the tool layer (`tools/`, PR #6 + local changes)

- **Label-free lookup tools the LLM can call:** `get_drug`, `get_cell`, `find_lines`,
  `gene_expression`, `drug_targets_in_line`, `shared_targets`, `run_python` (sandboxed), and now
  `search_literature` (wired in locally).
- **Declared but not implemented (M6 work):** `query_model`, `resolve`, `get_history`. Their
  backends (the surrogate and the oracle history) already exist; the registry offers a tool only
  once it has a backend and an implementation (`registry.offered()`).
- **`tools/rules.py`:** the M7 rule grammar and parser (e.g. `KRAS_mut == 1 and PTEN_loss == 0`,
  at most 2 terms, fixed vocabulary).
- **Known tool issues:** the SR-imputed caveat is missing from `gene_expression`,
  `drug_targets_in_line` and the sandbox preload; drug lookups have no "in pool" flag;
  `mechanism.py` refers to a missing `scripts/prepare_sandbox_data.py`.

---

## 5. Status board

```
 M1 Data ─► M2 Lab ─► M3 Model ─► M4 Baselines ─► M5 Literature ─► M6 AGENT ─► M7 Explain ─► M8 Report
 ████████   ████████   ████████    ████████        ███████▒         ▒░░░░░░░    ▒░░░░░░░     ░░░░░░░░
  done       done      done +GP    done, run,      built, probe     tools only  rule parser  not started
 (committed)                       gate passed     run, 2 gaps      (no loop)   only
```

M1–M4 need no LLM, and that half is finished. The research half is M6–M8.

---

## 6. Starting M6: the agent

### 6.1 The contract (what you plug into)

```python
# selectors/base.py
@dataclass(frozen=True)
class SelectionContext:
    candidates: pd.DataFrame      # untested, selectable rows: keys + metadata, NO outcomes
    history: Sequence[Result]     # every revealed result so far (seed set first)
    model: Surrogate | None       # refit on history this round
    pred: Prediction | None       # model prediction for every candidate row (same order)

class Selector(Protocol):
    name: str
    needs_model: bool
    def select(self, ctx, batch_size, target, rng) -> list[Triplet]: ...
```

Register the agent in `selectors/baselines.py:SELECTORS` (or a new `selectors/agent.py` imported
there). From then on `python -m combo_agent.eval.runner --selectors agent ...` runs it with the
**same seeds, budget, batch size, surrogate and metrics** as every baseline. Don't write a second
runner.

### 6.2 One agent round (design §8)

```
 ┌──────────── no LLM (cheap, deterministic) ─────────────┐
 │ 1 REFIT      the runner already does this (ctx.model)    │
 │ 2 SURPRISES  z = (observed − predicted)/std, |z| > 2      │
 │ 3 SHORTLIST  top 200 UCB + top 50 std + 50 random-region │
 └──────────────────────────┬──────────────────────────────┘
                            ▼
 ┌──────────────────── LLM (SHELDON-style) ─────────────────────────────────┐
 │ 4 EXPLORE    propose / revise hypotheses (≤ 20 live)                      │
 │ 5 SELECT     ≤ 5 to test this round                                       │
 │ 6 ANALYZE    tools + literature → support / refute / neutral / unresolved │
 │ 7 COMPARE    experiments that separate rival hypotheses                   │
 │ 8 ASSEMBLE   16 picks: ≥ 4 straight from top UCB; ≤ 12 LLM picks, each    │
 │              citing a hypothesis ID + expected result; critic, revise once│
 └──────────────────────────┬───────────────────────────────────────────────┘
                            ▼
 9 return the 16 triplets → runner calls oracle.run() → next round sees them in ctx.history
   Hypotheses → RETAINED / SETASIDE (3-round cooldown before revival)
   LLM output fails schema twice → fall back to bo_ucb for this round, and log it
```

Note the division of labour: **the surrogate scores, the LLM reasons.** The M5 probe showed the LLM
can't judge synergy from intuition, so it should choose among model-scored options and steer *where
to look*, not invent synergy numbers.

### 6.3 What to build (suggested order)

1. **Records** (`agent/records.py`, pydantic): `Hypothesis`, `Observation`, `Pick` (triplet +
   hypothesis ID + expected result), and the M7 `Explanation` / `Prediction`. Freeze these with
   whoever builds M7/M8; they are the interface between the two halves.
2. **The missing tools:** `query_model` (wraps `ctx.model.predict`), `get_history` (revealed
   results only, from `ctx.history`) and `resolve` ("trametinib + alpelisib in KRAS-mutant lines"
   → candidate triplets, using `find_lines` + `ctx.candidates`).
3. **A minimal v0 loop**: 1 hypothesis, no critic. It must run one full 320-experiment campaign on
   1 seed with a cheap model (`gemini-3.5-flash-lite`) under a $ cap, with every pick citing a
   hypothesis. This is Checkpoint 1.
4. **The full round:** surprises, shortlist, critic, comparative analysis, fallback, versioned
   prompts in `prompts/` with their hash logged per call, temperature 0, and per-run token/$ caps.
5. **Ablation variants:** `agent_no_lit` (no `search_literature`), `agent_single_hyp` and
   `agent_masked` (drug names → codes; targets and MoA kept).
6. **Run log:** per round, every LLM call, tool call, pick → hypothesis ID, and cost. The leakage
   audit and M7 read it.

**M6 gate:** a 3-seed pilot runs within the cost cap, and every batch pick cites a hypothesis.

### 6.4 Decisions to settle *before* the first scored agent run

| # | Decision | Recommendation |
|:--|:--|:--|
| 1 | Primary comparator | Pre-register **agent vs `bo_ucb`** (per design) **and agent vs `greedy`** (the strongest baseline) |
| 2 | Surrogate | Fix the GP lengthscale prior, re-race synergy, then pick one surrogate for the agent *and* its baselines |
| 3 | Campaign parameters | Budget 320 / batch 16 / seed size 32 are guesses. Settle them with baseline-only sweeps (`--budget`, `--batch-size` exist on the runner), then **freeze them** |
| 4 | LLM and $ cap | Choose the reported model (e.g. `gemini-4-hydrogen`) and a per-campaign cap from the v0 pilot's cost |
| 5 | Second benchmark | OncoPolyPharmacology has a single label and no Bliss. Drop it for v1 and run the pilot on NCI-ALMANAC |

### 6.5 Rules that keep the results honest

1. **Never touch labels.** Agent code must never name `labels.parquet`; `test_label_access.py`
   will fail if it does. Outcomes reach the agent only through `ctx.history`.
2. **Fix the `run_python` sandbox gap** (macOS can still read `labels.parquet`) before any
   scored run, or disable `run_python` for those runs.
3. **No tuning on reported seeds.** Develop prompts on seeds outside 0–9 (e.g. 100–102). Budget,
   batch, seed size and thresholds are frozen before any agent result is seen.
4. **Held-out lines are invisible.** The oracle refuses them; the agent must not reason about their
   outcomes. They exist for M7.
5. **SR caveat** in any expression-based reasoning or explanation; parent-line caveat for SNB-19,
   NCI-H322M and HL-60(TB) mutations.
6. **Cache every LLM call** and log $ per campaign. The M8 grid can't be budgeted without it.

---

## 7. After M6

### M7 — Explanations and held-out mechanism checks

Every flagged hit gets an explanation labelled `mechanistic`, `cross_cancer` or `statistical`. A
mechanistic one **must** carry a code-checkable rule over cell features (parsed by
`tools/rules.py`), frozen at the round it is made:

```
hit ─► "responds when KRAS_mut == 1" (frozen) ─► held-out lines where this pair was measured
                                                  rule-true lines vs rule-false lines
                                                  AUROC + one-sided Mann-Whitney, BH-FDR 10%
       interesting only if it beats (a) random rules and (b) the best single-feature rule a
       dumb data-miner finds in the revealed training data
```

To build: the prediction freezer, the held-out scorer (add it to the label allowlist; it is
evaluation code), the two null rules, and a synthetic **planted-rule** test (the gate). Untestable
cases: fewer than 8 held-out lines, or fewer than 3 on either side of the rule. The Myeloid,
Pleura and Prostate lineages have no held-out lines, so report the fraction that can be tested.

### M8 — Full grid and report

- The grid: baselines + `agent`, `agent_no_lit`, `agent_single_hyp` × 2 targets × 10 seeds, plus
  `agent_masked`. That is about 60 agent campaigns × 20 LLM rounds, API-bound and best run on an
  always-on machine.
- Statistics: paired Wilcoxon, bootstrap CIs, Holm correction (all in `eval/metrics.py` already).
  Every metric is also split by fame tertile and reported with/without `syn_hit_low_kill`.
- Gate: every number in the report traces to the result parquet files.
- **Build a fake agent early:** `bo_ucb` wrapped to emit dummy hypotheses and predictions in the
  agreed schema. Then M7/M8 can be built and tested without waiting for the real agent.

---

## 8. How to run things

```bash
uv sync                                         # env (SHELDON pinned in pyproject)
uv run pytest -q                                # 203 passed, 30 skipped
COMBO_INTEGRATION=1 COMBO_OFFLINE=1 uv run pytest -q -k real    # real-data tests (needs data_cache)

# baseline grid (resumable; skips finished campaigns)
uv run python -m combo_agent.eval.runner --grid main --out runs/m4_main [--workers 2]
# a slice, with the GP and non-default campaign parameters
uv run python -m combo_agent.eval.runner --grid gpcompare --surrogate gp --seeds 0 \
    --selectors bo_ucb --targets syn --budget 320 --batch-size 16 --out runs/my_test
# surrogate comparison report
uv run python -m combo_agent.eval.compare --ensemble runs/gp_compare/ensemble \
    --gp runs/gp_compare/gp --random runs/m4_main --seeds 0-4 --out runs/gp_compare/comparison
# live LLM endpoint check
uv run python scripts/gemini_smoke.py --model gemini-3.5-flash-lite
```

**Data:** fetch `m1-data-v1.tgz` from the team Drive (link and checksums in the README) and unpack
it into `data_cache/`. M2 and M5 outputs (`data_cache/processed/m2/`, `m5/`) rebuild offline from
the API cache (`m1_api_cache.tgz`).

**Gotchas.**
- Use `combo-agent`, not `sheldon`, for anything beyond `sheldon smoke`. Plain `sheldon` doesn't
  load `./.env` or register our benchmarks.
- On the Gemini (OpenAI-compatible) endpoint, SHELDON **silently drops** `web_search` /
  `web_fetch`. Literature must come from our `search_literature` tool.
- Set `SHELDON_RUNS` and `SHELDON_CACHE`, or SHELDON's artifacts and LLM cache land inside `.venv`.
- On a laptop, campaigns pause during sleep (`caffeinate -s` only holds on AC power). The runner's
  timings are compute time.

---

## 9. Getting the local work onto `main`

### 9.1 What exists locally

| Category | Files | Commit? |
|:--|:--|:--|
| M2–M5 + GP source | `src/combo_agent/{lab,models,selectors,eval,literature}/`, `tools/registry.py`, `tools/store.py`, 2 curated CSVs | **Yes** |
| Tests and fixtures | `tests/test_{oracle,splits,response_model,gp,m4,label_access}.py`, `tests/test_tools.py`, `tests/fixtures/m5/` (~270 KB of public PubMed records) | **Yes** |
| Small artifacts | `artifacts/m2/` (seed sets, card, manifest), `artifacts/m3/` (calibration), `artifacts/m5/` (probe report) | **Yes** (same convention as `artifacts/m1_freeze/`) |
| Scripts | `make_m4_figures.py`, `make_gp_comparison_figures.py`, `make_m5_testset.py`, `gemini_smoke.py` | **Yes** |
| Dependencies | `pyproject.toml` (+ botorch, gpytorch, gauche), `uv.lock` (+~2.7k lines; gauche pulls in ~100 packages) | **Yes** |
| Docs | `README.md`, `docs/CHANGELOG.md`, `docs/project-notes/{README,m2..m5}.md` | **Yes** |
| Campaign outputs | `runs/` | **No**: git-ignored and large; share results via `artifacts/` or Drive |
| Data | `data_cache/` | **No**: git-ignored; shared as versioned bundles on Drive |
| Secrets | `.env` | **No**: ignored by `*.env` |

**Missing before committing:** the GP work isn't documented in the code repo yet. `CHANGELOG.md`,
the README status table and `docs/project-notes/` have no GP entry, and `--surrogate` isn't
mentioned in the README. Add a short `docs/project-notes/gp-surrogate.md` and a CHANGELOG entry,
and consider adding this guide as `docs/collaborator-guide.md`.

### 9.2 Recommended: one branch, five commits, one PR

The five commits below were checked in a scratch copy of `main`, applied in order. **Each commit
imports cleanly and passes the whole test suite on its own** (154 → 169 → 199 → 203 → 203 passed),
and together they cover every uncommitted file. The order follows the import graph: the runner
imports the GP and the surrogate interface, so the models go in before the runner. The
label-access test goes in with M5, because its allowlist names files from every milestone.

```bash
cd ~/projects/cancer_drug_combinations
git switch -c m2-m5-gp-surrogate            # from an up-to-date main
uv run pytest -q                            # expect 203 passed, 30 skipped

# 1. M2: oracle, seed sets, pair fame
git add src/combo_agent/lab artifacts/m2 src/combo_agent/data/curated/drug_pubmed_terms.csv \
        tests/test_oracle.py tests/test_splits.py docs/project-notes/m2-oracle.md
git commit -m "M2: oracle (simulated lab), seed sets and pair-fame labels"

# 2. M3 + GP: surrogates behind one interface (adds torch/gpytorch/botorch/gauche)
git add src/combo_agent/models pyproject.toml uv.lock \
        tests/test_response_model.py tests/test_gp.py artifacts/m3 docs/project-notes/m3-response-model.md
git commit -m "M3: ensemble response model, GP surrogate and the surrogate interface"

# 3. M4: selectors, campaign runner, metrics, surrogate comparison
git add src/combo_agent/selectors src/combo_agent/eval/__init__.py src/combo_agent/eval/runner.py \
        src/combo_agent/eval/metrics.py src/combo_agent/eval/diagnostics.py src/combo_agent/eval/compare.py \
        scripts/make_m4_figures.py scripts/make_gp_comparison_figures.py tests/test_m4.py \
        docs/project-notes/m4-baselines.md
git commit -m "M4: baseline selectors, resumable campaign runner, metrics and GP-vs-ensemble comparison"

# 4. M5: literature search, leakage filter, memory probe; label-access test
git add src/combo_agent/literature src/combo_agent/eval/memory_probe.py \
        src/combo_agent/tools/registry.py src/combo_agent/tools/store.py tests/test_tools.py tests/fixtures \
        src/combo_agent/data/curated/leakage_sources.csv scripts/make_m5_testset.py artifacts/m5 \
        docs/project-notes/m5-literature.md tests/test_label_access.py
git commit -m "M5: leakage-filtered literature search, memory probe, label-access test"

# 5. Docs and smoke script (after adding the GP notes from §9.1)
git add README.md docs/CHANGELOG.md docs/project-notes/README.md scripts/gemini_smoke.py
#   + docs/project-notes/gp-surrogate.md docs/collaborator-guide.md   (if added)
git commit -m "Docs: M2-M5 and GP status, changelog, collaborator guide; Gemini smoke script"

git status --short                          # should list nothing except ignored paths
git push -u origin m2-m5-gp-surrogate
gh pr create --base main --title "M2-M5 and GP surrogate" --body "..."
```

**Before each commit,** run `git diff --cached --stat` to check that no `runs/`, `data_cache/` or
`.env` file slipped in, and `uv run pytest -q` if you want to re-check that commit's tests.

**Simpler alternative:** one commit with everything (`git add -A` after checking
`git status --short`). That is fine if the PR will be squash-merged anyway. The five-commit version
is easier to review, and every step is a working state.

**After merging:** both people branch from the new `main` for M6/M7 work, in small per-piece PRs
reviewed by the other person. The old local branches `m1-data-pipeline` and `m1-data-pool` are
already merged or empty, and can be deleted at your discretion.

---

## 10. Where to read more

| Doc (code repo) | For |
|:--|:--|
| `docs/target_design.md` | The full specification: §8 agent, §9 explanations, §10 leakage, §11 statistics, §12 milestones |
| `docs/HANDOFF.md`, `docs/CHANGELOG.md` | Data handoff and dated change history |
| `docs/project-notes/m1-freeze-and-splits.md` | The 20 M1 decisions, held-out split, caveats |
| `docs/project-notes/m2-oracle.md` … `m5-literature.md` | Per-milestone detail and run commands |
| `docs/project-notes/concepts-primer.md` | Beginner background with diagrams |
| `runs/m4_main/report.md`, `runs/gp_compare/comparison/report.md` | Full baseline and surrogate-comparison tables (local, not in git) |
