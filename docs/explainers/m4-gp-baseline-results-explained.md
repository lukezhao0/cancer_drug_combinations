# What we fixed, and how the baselines changed: before vs after

> Beginner walkthrough, 2026-11-29. Since the first baseline run (2026-11-24) we replaced the
> prediction model and fixed several notable problems, then re-ran every baseline. This page explains
> each problem from the beginning, what we changed in the code, and how performance compares before
> and after. No background is assumed: terms and abbreviations are defined where they first appear,
> and the glossary at the end collects them. Code paths are relative to the code repo
> `~/projects/cancer_drug_combinations/`. Figures are made by
> `scripts/make_m4_fix_comparison.py` in this docs repo. HTML version:
> [`m4-gp-baseline-results-explained.html`](m4-gp-baseline-results-explained.html).

## 0. The one-page version

**What a baseline is.** Our project asks whether an AI agent can find strong cancer drug combinations
in fewer experiments than standard methods. Those standard methods are the **baselines**. If the
baselines are broken, any comparison with the agent is meaningless, so they have to be right first.

**What changed.** We compare three versions of the same 5 strategies × 2 goals × seeds grid:

| Version | Folder | Date | Prediction model | Seeds |
|:--|:--|:--|:--|--:|
| **Before** | `runs/m4_main` | 2026-11-24 | neural-network ensemble | 0–9 |
| Middle | `runs/gp_compare/gp` | 2026-11-25 | Gaussian process, before today's fixes | 0–4 |
| **After** | `runs/m4_gp_main` | 2026-11-29 | Gaussian process + fixes C4 and D1 | 0–9 |

**The problems fixed** (IDs are from `docs/project-notes/known-issues.md` in the code repo):

| ID | Problem in one line | Did it change the numbers? |
|:--|:--|:--|
| GP switch | The old prediction model was unreliable on little data and its error bars were the wrong size | Yes, the biggest change |
| C4 | The new model treated every cell line as unrelated to every other | Yes |
| D1 | `bo_qei` aimed at beating the best result so far, not at finding hits | Yes, for `bo_qei` |
| G1 | The new model had never passed a formal quality check | No (a check, now passed) |
| G2 | The report counted hits but hid that they came from a few places | No (new columns in the report) |
| A1 | A column that hints at the answer was visible before an experiment was run | No (nothing used it yet) |
| A3 | The rule "strategies may not read the answers" was checked too weakly | No (a stronger guard) |

**Headline: mean hits in 320 experiments, before → after:**

| Goal | `bo_ucb` | `bo_qei` | `greedy` | `random` |
|:--|--:|--:|--:|--:|
| Killing | 61.6 → **232.5** (3.8×) | 60.1 → **226.9** (3.8×) | 94.8 → **204.5** (2.2×) | 17.0 → 17.0 |
| Synergy | 53.0 → **118.1** (2.2×) | 38.3 → **118.6** (3.1×) | 73.0 → **123.8** (1.7×) | 16.2 → 16.2 |

**Three takeaways:**

1. **Every model-guided strategy improved a lot**: on killing, on all 10 of 10 seeds; on synergy, on 8 of 10.
2. **`random` didn't change at all**, as it shouldn't: it uses no model. That is evidence the oracle
   and scoring were untouched by the fixes.
3. **Not everything got better.** After the cell-line fix, synergy hits come from *fewer different drug
   pairs* than with the middle version: one strong pair is now repeated across many cell lines
   (section 5.1). How to score that is an open team decision.

## 1. Background in two minutes

**The search.** An *experiment* is "drug A + drug B on cell line X". A **cell line** is a population
of cancer cells grown in the lab. Our data come from **NCI-ALMANAC**, a public dataset from the US
National Cancer Institute (NCI) that measured about 100 cancer drugs in pairs on 60 cell lines. After
cleaning, a strategy may choose among **219,239** experiments on 46 cell lines, but it can run only
**320** of them.

**The oracle.** All these experiments were really measured. We hide the answers in a program called
the **oracle** (`src/combo_agent/lab/oracle.py`), which reveals an answer only when a strategy "runs"
that experiment. That lets us replay the discovery game many times.

**Two goals, and what a "hit" is.** *Synergy* (Bliss score, `syn` in code) measures how much better a
pair works than each drug alone would predict. *Killing* (CSS, combination sensitivity score, `inh` in
code) measures how strongly the pair stops cancer cells growing. A **hit** is an experiment in the top
5% for that goal: synergy ≥ 9.30, killing ≥ 62.95. Random picking therefore finds about 5% × 320 = 16
hits.

**One campaign.** A *campaign* is one full play of the game by one strategy:

```diagram: loop
  [ Seed set: 32 free results ] --> [ Refit the model on all results so far ]
                                          |
                                          v
                           [ Strategy picks 16 experiments ]
                                          |
                                          v
                           [ Oracle checks the batch, reveals 16 results ]
                                          |
                    +-- budget left? yes -+-> back to "Refit"   (20 rounds in total)
                    +-- no --> [ Score: hits among the 320 paid experiments ]
```

The *seed* is the number that fixes which 32 experiments are revealed for free at the start. Seed 3
gives every strategy the same starting information, so we can compare strategies **seed by seed**
(a *paired* comparison). The loop is `run_campaign` in `src/combo_agent/eval/runner.py:181-203`.

**The five strategies** (`src/combo_agent/selectors/baselines.py`):

| Name | Rule in plain words |
|:--|:--|
| `random` | Pick at random. The floor. |
| `greedy` | Pick what the model predicts is best. |
| `uncertainty` | Pick what the model knows least about. |
| `bo_ucb` | Pick by "prediction + 2 × uncertainty" (optimism), and spread the batch out. |
| `bo_qei` | Pick by the expected amount a result clears the hit bar (section 3.3). |

"BO" means **Bayesian optimisation**: choosing the next experiment with a model that reports how
unsure it is. Every strategy except `random` depends on the **prediction model** (also called the
*surrogate*), so most of the fixes below are about that model.

## 2. The timeline of changes

```diagram: timeline
  11-24  BEFORE  runs/m4_main        ensemble model, old bo_qei
           |  2026-11-26: switch the prediction model to a Gaussian process
  11-25  MIDDLE  runs/gp_compare/gp  Gaussian process (seeds 0-4 only)
           |  2026-11-29: fix C4 (cell lines) and D1 (bo_qei); add G1, G2, A1, A3
  11-29  AFTER   runs/m4_gp_main     Gaussian process + fixes
```

**Why the middle version matters.** "Before → after" mixes several changes. The middle version sits
between them, so it lets us separate **"what the new model did"** (before → middle) from **"what
today's fixes did"** (middle → after). It has only seeds 0–4, so section 4.3 compares all three on those
five seeds.

**Why we re-ran everything instead of patching numbers.** C4 and D1 change which experiments the
strategies pick, so every earlier number was out of date. The new grid went into a new folder, and
the exact code that produced it was saved next to it (`code.diff`, `code.status`, `code.untracked`
in `runs/m4_gp_main`), so the numbers can always be traced to the code.

## 3. The problems we fixed, one by one

### 3.1 The prediction model: from a neural-network ensemble to a Gaussian process

**What was wrong.** The first model was an *ensemble*: five small neural networks trained on the
same data, whose average is the prediction and whose disagreement is the uncertainty. With only 32 to
352 results, it was unreliable:

- Each network decided when to stop training from a hold-out set of about 6 results (known issue C2).
  In one check at 32 results, 13 of 30 networks stopped after 2 or fewer passes over the data, still close to their
  random starting point. Their disagreement then dominated the "uncertainty".
- Its error bars were the wrong size. Read "±1 std" (standard deviation) as "the model's stated
  typical error"; for an honest model, about **68%** of real results land within it.

**Why it matters.** Every model-guided strategy trusts these two numbers, the prediction and its
uncertainty. If the uncertainty is wrong, `bo_ucb` is optimistic in the wrong places, and `bo_qei`
mis-judges the chance of a hit.

**What we changed (2026-11-26).** The default model is now a **Gaussian process (GP)**
(`src/combo_agent/models/gp.py`). It rests on one idea: *similar experiments have similar outcomes*.
Near tested experiments its prediction follows their results and its uncertainty is small; far from
them, it falls back to the average and becomes unsure.

```diagram: gp
   outcome
     ^           . . . wide band = unsure (far from data)
     |   ______           ___________
     |  /  *   \__*______/   . . .    <- prediction bends to pass near tested points (*)
     |  \______/  narrow band = sure (close to data)
     +----------------------------------------> experiments, arranged by similarity
```

Similarity is set by a rule called the **kernel**. It combines drug structure (chemical fingerprints),
drug targets (which genes the drug acts on) and cell-line similarity (from gene activity). The old
ensemble is kept in `src/combo_agent/models/legacy/`, and `--surrogate ensemble` still reproduces the
old grid exactly.

```python
# src/combo_agent/eval/runner.py:80 (the default model is now the GP)
DEFAULT_SURROGATE = SURROGATES[0]  # "gp"; the ensemble is the legacy build
```

**Evidence: are the error bars honest?** The share of each strategy's picked experiments whose real
result landed within ±1 std of the prediction (target 68%):

![Calibration: share of results within ±1 std of the prediction, for the ensemble, the GP before the fixes, and the GP after the fixes](figures/m4fix_calibration.png)

- **Ensemble:** 76–95% for most strategies (error bars too *wide*: the model says it's unsure when it
  isn't), but only 39–54% for `greedy` (too *narrow*: on the experiments it liked best, it was
  overconfident).
- **GP, both versions:** 70–72% for killing, right at target for every strategy. For synergy after the
  fixes, 62–66% for the three main strategies: slightly overconfident, but much closer than the
  ensemble. (`uncertainty` sits at 79% because it picks unusual experiments.)

### 3.2 C4: the GP thought every cell line was unrelated to every other

**What was wrong.** To compare cell lines, the GP summarises each line's gene activity into 16 numbers
using *principal component analysis* (PCA, a standard way to compress many correlated measurements
into a few summary axes). The kernel's built-in assumptions (its *prior*) expect these numbers to lie
between 0 and 1. They were instead *standardised* (centred on 0, spread about −3 to +4). On that
scale, every pair of different lines looked enormously far apart, so the similarity between two
different lines came out at about **0.001** (where 1 = same line).

**Why it matters.** The whole point of a GP is to share information between similar experiments. With
the cell-line similarity at about zero, a result on one line taught the model nothing about any other
line. It had to learn each line from scratch, which pushed it to keep testing in the few lines it had
already seen respond.

**What we changed.** Each summary number is now rescaled to the range 0–1 before the kernel sees it:

```python
# src/combo_agent/models/gp.py:100-110 (unit_scale)
def unit_scale(x: np.ndarray) -> np.ndarray:
    """Each column min-max scaled to [0, 1] (a constant column becomes 0.5)."""
    x = np.asarray(x, dtype=np.float64)
    lo, hi = x.min(0), x.max(0)
    span = hi - lo
    return np.where(span > 1e-12, (x - lo) / np.where(span > 1e-12, span, 1.0), 0.5)
```

and the kernel reads `GPFeatures.cell_unit = unit_scale(cell_pcs)` (`gp.py:130`, used at `gp.py:387`).

**Evidence.** The similarity the GP actually used between the 46 selectable cell lines, fitted on the
seed-0 starting data, before and after the fix (both computed by the comparison script, which
re-creates the old input on purpose):

![Cell-line similarity used by the GP before and after the C4 fix, 46 lines grouped by tissue](figures/m4fix_c4_similarity.png)

Before, only the diagonal is coloured: each line resembles only itself. After, the mean similarity
between different lines is 0.30 for synergy and 0.41 for killing, and lines of the same tissue (the
white grid marks tissue groups) tend to be more alike.

### 3.3 D1: `bo_qei` aimed at the wrong target

**What was wrong.** *Expected improvement* (EI) scores a candidate by how much its result is expected
to exceed a *reference* value. The old `bo_qei` used **the best result seen so far** as the reference.
But after the free seed set, the best synergy result is already 7 to 49 (the hit bar is 9.30). So
`bo_qei` chased record-breakers. A candidate likely to be a solid hit but unlikely to break the record
scored almost zero.

```diagram: d1
  predicted outcome of one candidate (bell curve)
           ____
         _/    \_
       _/        \_
  ___/      |      \___________|____
            9.30 hit bar       30 best so far
  old score: area beyond 30 (tiny)      new score: area beyond 9.30 (large)
```

**Why it matters.** Campaigns are scored by **hits**, not by records. A strategy aimed at records is a
weak baseline, and beating a weak baseline proves little.

**What we changed.** The reference is now the public hit threshold:

```python
# src/combo_agent/selectors/baselines.py:161-169 (expected_improvement, abridged)
def expected_improvement(mean, std, reference):
    """Closed-form E[max(y - reference, 0)] for y ~ Normal(mean, std^2)."""
    z = (mean - reference) / sd
    return (mean - reference) * norm.cdf(z) + sd * norm.pdf(z)

# src/combo_agent/selectors/baselines.py:184-190 (HitEISelector.select, abridged)
ei = expected_improvement(ctx.pred.mean(target), ctx.pred.std(target), ctx.thresholds[f"y_{target}"])
return ctx.triplets(top_k(ei, batch_size))
```

Read `E[max(y − threshold, 0)]` as: "imagine many possible results for this experiment from the
model's bell curve; in each, count how far above the hit bar it lands (0 if below); average". The
strategies now receive the public thresholds in `SelectionContext.thresholds`. The old version is
kept as `bo_qei_best` but isn't run in the grid.

**Evidence.** `bo_qei` gained the most of any strategy from today's fixes (section 4.3): on synergy,
seeds 0–4, it went from 63.6 to 154.2 hits (2.4×). Over the same change, which for the other strategies
is only the C4 fix, `bo_ucb` went 94.0 → 130.0 and `greedy` 91.8 → 158.6.

### 3.4 G2: the report hid *where* the hits came from

**What was wrong.** The report counted hits only. A strategy could score many hits by staying in one
very easy-to-kill cell line (two lines clear the killing bar in 33% of their experiments, against 3%
for a typical line), or by repeating one good drug pair on many lines. Raw hits can't tell "found many
things" from "found one thing many times".

**What we changed.** The metrics now report three extra numbers next to hits
(`_diversity`, `src/combo_agent/eval/metrics.py:80`):

- **Distinct hit pairs**: how many *different drug pairs* the hits come from;
- **Lines with hits**: how many different cell lines they come from;
- **Picks in the top line**: the share of the 320 experiments spent in the single most-picked line.

They are computed from the stored results, so we re-scored the old grids with them too. That is what
makes the comparison in section 5.1 possible.

### 3.5 G1: a formal quality check for the GP

**What was wrong.** The GP had replaced the ensemble without passing the formal model check that the
ensemble had passed.

**What we changed.** `src/combo_agent/models/calibrate.py` runs the check; the report is
`artifacts/m3/gp_calibration.md`. **Result: PASS.**

| Check | Result |
|:--|--:|
| Results within the 80% error band, synergy (target 70–90%) | 85.8% |
| Results within the 80% error band, killing | 81.9% |
| Swap test: predictions for (A, B) and (B, A) identical | max difference 6 × 10⁻¹⁵ |
| Refit time with the largest campaign history (352 results) | 19.4 s at most |

### 3.6 A1 and A3: closing two ways to peek at the answers

These two fixes protect the fairness of the game. They didn't change any number, which the
unchanged `random` results confirm.

**A1: a hint column was visible before running an experiment.** `n_reps` is the number of times NCI
measured an experiment. NCI re-tested promising ones, so `n_reps = 2` predicts high synergy (mean
Bliss 1.42 vs 0.004). It was visible on every untested candidate. No strategy used it, but an AI agent
could have. Now the oracle keeps it private and returns it only after a run:

```python
# src/combo_agent/lab/oracle.py:42-46
#: Pool columns that carry outcome information. The oracle keeps them private and returns them only
#: in a reveal (`Result.n_reps`); `candidate_frame()` never shows them.
REVEAL_ONLY = ("n_reps",)
CANDIDATE_COLUMNS = (*KEY, "split", "lineage", "depmap_id", "depmap_is_proxy", "family_id", "study_id")
```

**A3: "no strategy may read the answers" was checked too weakly.** The old test searched one file
for one file name. Now there is one list of every file that contains answers
(`src/combo_agent/lab/outcomes.py:OUTCOME_FILES`), and a runtime guard, `outcome_guard()`, turns any
attempt to open one into an error for the whole duration of every campaign
(`src/combo_agent/eval/runner.py`, around the campaign loop).

## 4. Results: before vs after

### 4.1 Hits in 320 experiments, every seed

![Hits at 320 for each strategy: before (grey), GP before the fixes (light blue), after (blue); dots are seeds, ticks are means](figures/m4fix_hits320.png)

**How to read it.** Each dot is one campaign (one seed); the tick is the mean. Grey = before, light
blue = middle (5 seeds), blue = after.

- **Killing (left):** the gap between grey and blue is large and doesn't overlap for `bo_ucb` and
  `bo_qei`. The worst "after" seed beats the best "before" seed.
- **Synergy (right):** means rise 1.7–3.1×, but "after" dots spread out a lot more: from about 25 to
  about 250. Section 5.2 explains why.
- **`random` and `uncertainty`** barely move. `random` uses no model; `uncertainty` aims at learning,
  not at hits, so a better model doesn't help it find hits.

### 4.2 Seed by seed

![Hits at 320 before and after for each seed, joined by a line; blue = improved, red = got worse](figures/m4fix_paired.png)

Because both grids use the same seed sets, each line joins the *same* starting conditions before and
after. **Killing: 30 of 30 lines go up.** Synergy: 24 of 30 go up. For `bo_ucb`, the two that drop (seeds 1
and 2) are seeds where the new campaign never found a strong "hub" drug (section 5.2).

### 4.3 Separating the model switch from today's fixes (seeds 0–4)

All three versions share seeds 0–4. Mean hits at 320:

| Goal | Strategy | Before (ensemble) | Middle (GP) | After (GP + fixes) | Model switch | Fixes |
|:--|:--|--:|--:|--:|--:|--:|
| Killing | `bo_ucb` | 60.8 | 202.2 | 236.4 | 3.3× | 1.2× |
| Killing | `bo_qei` | 61.2 | 193.6 | 230.8 | 3.2× | 1.2× |
| Killing | `greedy` | 104.2 | 186.0 | 208.2 | 1.8× | 1.1× |
| Synergy | `bo_ucb` | 58.4 | 94.0 | 130.0 | 1.6× | 1.4× |
| Synergy | `bo_qei` | 41.2 | 63.6 | 154.2 | 1.5× | **2.4×** |
| Synergy | `greedy` | 82.0 | 91.8 | 158.6 | 1.1× | 1.7× |

- **For killing, most of the gain came from switching to the GP.** The fixes added a further 10–20%.
- **For synergy, the fixes mattered as much as the switch or more.** With the C4 fix, a synergy result
  on one cell line informs the others, which is exactly what synergy search needed. `bo_qei` got the
  D1 fix on top.

### 4.4 Discovery curves: how fast hits pile up

![Mean cumulative hits against experiments paid for, before (grey), middle (dashed light blue) and after (blue), for bo_ucb, bo_qei and greedy](figures/m4fix_curves.png)

The x-axis is experiments paid for (0–320) and the y-axis is total hits so far; the shaded area is the
range over seeds. A steeper line means more hits per experiment. "After" separates from "before" within
the first 50 experiments, so the improvement is there from the start, not only at the end. The number
of experiments needed to reach 10 hits roughly halves: for example, `bo_ucb` on killing needs 38
instead of 77, and on synergy 74 instead of 118.

## 5. What did not get better: honest caveats

### 5.1 Synergy hits now come from fewer different pairs

![Distinct synergy hit pairs, and the share of killing picks spent in the single most-picked line, for the three versions](figures/m4fix_diversity.png)

The diversity columns from G2 show that the three versions concentrate their hits in different ways:

| Version | How it concentrates | Example |
|:--|:--|:--|
| Before (ensemble) | Little concentration, but few hits | `bo_ucb` synergy: 53 hits on 23 pairs |
| Middle (GP, C4 bug) | **On one cell line**: each line was "unrelated", so the model stayed in the few lines it knew | `greedy` spent **98%** of its killing budget in one line |
| After (GP + fixes) | **On one drug pair, swept across many lines**: the model now transfers a good pair to similar lines | `greedy` synergy: 124 hits on only 15 pairs |

So the C4 fix traded one kind of concentration for another:

- **Killing improved on both counts.** `greedy`'s share in the top line fell from 98% to 46%, and
  `bo_ucb` finds 138 distinct hit pairs (39 before).
- **Synergy lost diversity against the middle version.** Distinct hit pairs fell from 45 to 32
  (`bo_ucb`), 46 to 15 (`bo_qei`) and 92 to 15 (`greedy`). `greedy` and `bo_qei` now find their ~120
  hits on *fewer different pairs than random's 16*. `bo_ucb`, which has a rule to spread out its
  batches, keeps twice as many as the others.

```diagram: sweep
                 cell lines ->  L1  L2  L3  L4  L5  L6  L7  L8 ...
  "sweep"  pair (hub + X)       H   H   H   H   H   H   H   H     many hits, one discovery
  "spread" pairs P1..P8         H   .   H   .   .   H   .   H     fewer hits, many discoveries
                                (H = hit, . = tested, not a hit)
```

### 5.2 Synergy results swing more from seed to seed

After the fixes, `bo_ucb`'s synergy hits range from 34 (seed 1) to 238 (seed 0). The cause is
**hub drugs**: a few drugs give high synergy with many partners across many lines. Once a campaign
finds one, the model (now correctly linking similar lines) keeps pairing it with more lines:

| Seed | `bo_ucb` synergy hits | Drug in the most hits | Hits involving it |
|--:|--:|:--|--:|
| 0 | 238 | dactinomycin | 230 |
| 3 | 201 | docetaxel | 123 |
| 5 | 174 | docetaxel | 102 |
| 8 | 106 | vinorelbine | 72 |
| 1 | 34 | clofarabine | 9 |

A mean over 10 such seeds is shaky: the 95% interval for `bo_ucb`'s synergy mean is 81 to 160.

### 5.3 Synergy error bars are now slightly too narrow

On the experiments they pick, the main strategies' synergy results land within ±1 std 62–66% of the
time, against 68% for an honest model (section 3.1). The model is a little overconfident exactly where
it is most optimistic. It's a small gap, far better than the ensemble's, but worth watching.

## 6. How to reproduce

From the code repo root:

```bash
# 1. The new grid (100 campaigns; hours). A rerun skips finished campaigns.
uv run python -m combo_agent.eval.runner --grid main --out runs/m4_gp_main

# 2. Its report: per_run.parquet, summary.parquet, results.parquet, report.md
uv run python -m combo_agent.eval.metrics runs/m4_gp_main

# 3. The standard figures (in a throwaway environment; matplotlib isn't a project dependency)
uv run --isolated --no-project --python 3.12 --with matplotlib==3.9.2 --with pandas==2.3.3 \
    --with pyarrow==25.0.1 --with numpy==1.26.4 \
    python -I scripts/make_m4_figures.py runs/m4_gp_main

# 4. The before/after comparison on this page (figures + docs/figures/m4fix_numbers.json)
MPLCONFIGDIR=$TMPDIR uv run python ../cancer_drug_combinations_docs/scripts/make_m4_fix_comparison.py

# 5. Rebuild this page's HTML
python3 ../cancer_drug_combinations_docs/scripts/make_m4_gp_explainer.py
```

`uv` is the project's Python environment manager. The old grid can be reproduced exactly with
`--grid main --surrogate ensemble --out <new folder>`.

## 7. What this means next

1. **The baselines are now a fair, strong yardstick.** The M4 check ("`bo_ucb` beats `random`")
   passes on all 10 seeds for both goals (p = 0.0039, the strongest result 10 seeds can give).
2. **Decide the scoring before any agent run.** Section 5.1 shows raw synergy hits reward sweeping one
   hub pair. The team should decide, from these baseline results and before seeing any agent result,
   whether *distinct hit pairs* counts alongside raw hits.
3. **Plan for enough seeds.** With synergy's spread (section 5.2), a 3-seed pilot can check that the
   agent works but can't show that it's better. The reported comparison needs the same 10 seeds,
   paired with this grid.
4. **The agent's wiring already matches the new baseline.** Its first build step copies `bo_ucb` on
   purpose, and on seed 0 it reproduces all 352 results of `bo_ucb__syn__s0` in this grid exactly.

## 8. Glossary

| Term | Meaning |
|:--|:--|
| Baseline | A standard method we compare the agent against |
| Bayesian optimisation (BO) | Choosing the next experiment with a model that reports its uncertainty |
| Bliss score | The synergy measure: the pair's effect beyond what the two drugs give independently |
| Calibration | Whether a model's stated uncertainty matches its real errors |
| Campaign | One full play: one strategy, one goal, one seed, 320 paid experiments |
| Cell line | Cancer cells from one tumour, grown in the lab |
| CSS | Combination sensitivity score: the killing measure |
| Distinct hit pairs | The number of different drug pairs among a campaign's hits |
| Ensemble | The old model: five neural networks whose disagreement served as uncertainty |
| Expected improvement (EI) | Average amount by which a result would beat a reference value |
| Gaussian process (GP) | A model built on "similar inputs, similar outputs" that also reports uncertainty |
| Hit | An experiment in the top 5% for its goal (synergy ≥ 9.30, killing ≥ 62.95) |
| Hub drug | A drug that gives hits with many partners across many cell lines |
| Kernel | The rule a GP uses to measure similarity between experiments |
| NCI-ALMANAC | The public US National Cancer Institute dataset of drug-pair experiments |
| Oracle | The simulated lab: it holds the hidden answers and reveals one per experiment run |
| Paired comparison | Comparing on the same seed, so starting luck cancels |
| PCA | Principal component analysis: compresses many measurements into a few summary numbers |
| Prior | A model's built-in assumptions before it sees data |
| Seed / seed set | The number fixing a campaign's random choices / its 32 free starting results |
| Standard deviation (std) | A model's stated typical error; about 68% of results should fall within ±1 std |
| Surrogate | The prediction model that stands in for the real lab |
