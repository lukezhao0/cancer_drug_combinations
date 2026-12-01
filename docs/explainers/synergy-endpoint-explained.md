# Why the synergy scoreboard is so noisy: a step-by-step walkthrough

> Beginner walkthrough, 2026-11-29. It explains, from zero, what the project measures, how the
> baselines choose experiments, and the problems we found in the finished baseline grid
> (`runs/m4_gp_main`, 100 campaigns): synergy results swing wildly from seed to seed, synergy hits
> come from few different drug pairs, and the primary endpoint can barely tell two methods apart.
> Every number was recomputed from the saved reveals for this doc. Code paths are relative to the
> code repo `~/projects/cancer_drug_combinations/`. "In the repo" means code that exists (with
> `file:line`); "PROPOSED" means a sketch that does not exist yet. Related: the audit
> [`m6-audit-2026-11-29.md`](m6-audit-2026-11-29.md) (finding F1) and
> [`m4-gp-baseline-results-explained.md`](m4-gp-baseline-results-explained.md) (§5).
> HTML version: [`synergy-endpoint-explained.html`](synergy-endpoint-explained.html).

## 0. The one-page version

- **What we measure.** A strategy gets 320 experiments. Each experiment tests one *drug pair* on one
  *cell line*. We count how many results are **hits** (top 5%). That count is the score.
- **The surprise.** For synergy, the score of our main baseline (`bo_ucb`) ranges from **34 to 238**
  depending only on the random starting point (the "seed"). Two good methods differ by about **±65
  hits** from seed to seed.
- **Why.** Synergy belongs to the **drug pair**, not to the cell line. About 92 pairs synergize in 20
  or more of the 46 lines. Find one early and you can "sweep" it across many lines, collecting 20–40
  hits from **one** discovery. Whether you find one early is mostly luck.
- **What breaks.** With 10 seeds, a test can only tell the agent is better if it wins by roughly 40%.
  An agent that is truly 20% better would be detected only about 4 times in 10.
- **"Fewer different pairs".** Since fix C4, the model correctly learned that synergy follows the
  pair, so methods sweep a few pairs. That is rational, but it makes "hits" count repeated
  confirmations of the same discovery, not new discoveries.
- **What is *not* a problem.** The jackpot pairs are real in the data: 82 of the 92 are also broad
  under a second synergy score (ZIP), so they are not a quirk of how Bliss is computed.
- **What we must decide, before any agent run:** which number is the primary endpoint
  (raw hits, distinct hit pairs, or "confirmed" hit pairs), and how many seeds to run. No choice of
  metric fixes the power problem alone; more seeds do.

## 1. The setup, from scratch

### 1.1 Drugs, cells, experiments

Cancer is often treated with **two drugs at once** (a *drug combination*). We want to find pairs that
work well. A **cell line** is a population of cancer cells grown in a dish (for example MCF-7, a
breast cancer line). An **experiment** is one *triplet*: drug A + drug B on cell line X.

Our data come from **NCI-ALMANAC**, a public screen where a lab already measured almost every pair of
about 100 drugs on about 60 cell lines. After cleaning (milestone M1), the pool the strategies can
choose from has **219,239 experiments: 4,938 drug pairs × 46 cell lines**. (11 more lines are
**held out**: hidden for a later test of the agent's explanations.)

### 1.2 Two outcomes: synergy and killing

Each experiment has two measured numbers:

| Name in code | Plain meaning | Score used | Hit if |
|:--|:--|:--|--:|
| `y_syn` | **Synergy:** the pair does better than you'd expect from each drug alone ("1 + 1 = 3") | Bliss | ≥ 9.30 |
| `y_inh` | **Killing:** how strongly the pair stops the cells growing, for whatever reason | CSS (combination sensitivity score) | ≥ 62.95 |

**Bliss** compares the pair's effect with what you'd get if the two drugs acted independently: if
drug A alone kills 50% and drug B alone kills 50%, independence predicts 75% killed together. If the
pair kills 90%, the 15-point excess is synergy. A **hit** is a result in the top 5% of the pool for
that outcome; the two thresholds were fixed once from the whole pool (M1).

> **In plain words.** Killing asks "does it work?". Synergy asks "does it work *better than it should*,
> given each drug alone?". A very strong drug can kill well with no synergy at all.

### 1.3 The simulated lab (the "oracle")

We have no wet lab. Instead, every result is already known but **hidden**. A strategy "runs" an
experiment by asking the **oracle**, which reveals that one result and charges one unit of budget.
Think of the game Battleship: the whole board is filled in, and you uncover one square at a time.

```
# src/combo_agent/lab/oracle.py:200-203 (in the repo)
def is_hit(self, result: Result, target: str) -> bool:
    """Whether a revealed result clears the public hit threshold for `syn` or `inh`."""
    value = result.y_syn if target == "syn" else result.y_inh
    return bool(value >= self.thresholds[f"y_{target}"])
```

### 1.4 One campaign

A **campaign** is one full game for one strategy and one outcome:

1. The strategy gets **32 free random results**, the **seed set** (round 0). "Seed" here means the
   random starting point, not a plant seed. Seed 0, seed 1, … are 10 different random starting
   sets, fixed in advance (`artifacts/m2/seed_sets.json`).
2. Then **20 rounds**. In each round the strategy picks a **batch of 16** untested experiments, the
   oracle reveals them, and the strategy updates.
3. After 20 × 16 = **320 paid experiments**, count the hits among them (the free 32 don't count).

```diagram: campaign
 seed set (32 free) --> round 1: pick 16 --> reveal --> refit model --> round 2 ... --> round 20
                        \_____________________ 320 paid experiments ____________________/
                                       score = hits among the 320
```

The same seed number gives **every** strategy the same seed set. That makes a fair, *paired*
comparison possible (section 4.2).

## 2. The prediction model: a Gaussian process

### 2.1 What it does

A strategy can't try everything, so it needs a guess for each untested experiment. The
**surrogate** (a stand-in for the real lab) is a **Gaussian process (GP)**: a statistical model that,
for every untested experiment, gives a **mean** (best guess) and a **standard deviation** (std, how
unsure it is: its error bar). It is refit on all results revealed so far, every round.

> **Analogy.** A GP is like guessing house prices from similar houses. If two houses are alike
> (same street, same size), their prices should be alike. Where you have seen many similar houses,
> your guess is confident; where you have seen none, your error bar is wide.

### 2.2 "Similar" is the whole trick: the kernel

The GP's notion of "alike" is its **kernel**: a similarity score between two experiments. Ours
multiplies a **drug-pair similarity** by a **cell-line similarity**:

```diagram: kernel
 similarity(experiment 1, experiment 2)
     = pair similarity (drugs alike by structure and by protein targets)
     x cell similarity  (lines alike by their gene expression)
```

```
# src/combo_agent/models/gp.py:20-26 (in the repo, docstring)
k_drug(i, j)  = pi * Tanimoto_fp(i, j) + (1 - pi) * Tanimoto_targets(i, j)     pi learned in (0, 1)
k_cell(c, c') = Matern-5/2 with one lengthscale per principal component (ARD)
syn (Bliss, already a synergy score):   K = s_int * k_pair * k_cell
```

Plain words for the jargon:

- **Tanimoto** similarity: the share of features two drugs have in common, from 0 (nothing) to 1
  (identical). Computed on the chemical structure ("fingerprint") and on the list of proteins the
  drug hits ("targets").
- **Principal components (PCs):** 16 numbers that summarize each cell line's activity across 1,000
  genes.
- **Matérn kernel with lengthscales:** turns the distance between two lines' PCs into a similarity.
  A **lengthscale** says how far apart two lines can be and still count as similar.

### 2.3 The fix that changed everything: C4

Before 2026-11-29 the PCs were on a scale of roughly −3 to +4, but the lengthscale's default
assumption (its *prior*) expects inputs between 0 and 1. The result: two different cell lines had an
average similarity of **0.0008**. The model treated every line as unrelated to every other, so
learning "pair P synergizes in line A" told it nothing about line B.

```
# src/combo_agent/models/gp.py:100-111 (in the repo)
def unit_scale(x: np.ndarray) -> np.ndarray:
    """Each column min-max scaled to [0, 1] (a constant column becomes 0.5).
    ... On standardized principal components (range about -3 to +4) the fitted lengthscales
    stayed at the prior mode, 0.82, where two different lines have mean similarity 0.0008: the cell
    kernel was close to the identity (known issue C4)."""
    x = np.asarray(x, dtype=np.float64)
    lo, hi = x.min(0), x.max(0)
    span = hi - lo
    return np.where(span > 1e-12, (x - lo) / np.where(span > 1e-12, span, 1.0), 0.5)
```

After the fix, two different lines have similarity **0.22–0.42**. Now one synergy result in line A
raises the model's guess for the same pair in lines B, C, D… **This is correct** (section 5.1 shows
synergy really does follow the pair), and it is the root of the "sweeping" behaviour in section 7.

## 3. How the strategies (selectors) choose

A **selector** is any rule that picks the next 16 experiments. The project compares the future LLM
agent against these numeric baselines (`src/combo_agent/selectors/baselines.py`):

| Selector | Rule, in words | Intuition |
|:--|:--|:--|
| `random` | 16 at random | the floor: what luck alone gives |
| `greedy` | highest predicted mean | "go where the model thinks the gold is" |
| `uncertainty` | highest std | "go where the model knows least" (learns, but doesn't aim at hits) |
| `bo_ucb` | highest mean + 2 × std, with a diversity penalty | "optimism under uncertainty", spread out |
| `bo_qei` | highest expected amount above the hit threshold | "how much could this beat the bar, on average?" |

**UCB** (upper confidence bound) scores each experiment by how good it *could plausibly* be:

```
# src/combo_agent/models/prediction.py:46-47 (in the repo)
def ucb(self, target: str, beta: float = 2.0) -> np.ndarray:
    return self.mean(target) + beta * self.std(target)
```

```diagram: ucb
  experiment X: mean 6, std 1  -> UCB = 6 + 2*1 = 8     (safe, probably below the bar 9.30)
  experiment Y: mean 4, std 4  -> UCB = 4 + 2*4 = 12    (unsure, could be a big hit)  <- UCB picks Y
```

The key difference between `greedy` and `bo_ucb` is the **diversity penalty**. `bo_ucb` takes its
top 2,000 candidates by UCB, then picks 16 one at a time, each time penalizing candidates that are
similar (by the GP's own kernel) to the ones already picked:

```
# src/combo_agent/selectors/baselines.py:97-122 (in the repo, abridged)
def diverse_greedy(scores, sim, k, alpha):
    """Maximal marginal relevance: greedy picks maximizing
    (1 - alpha) * score rescaled to [0, 1] - alpha * max similarity to earlier picks."""
    ...
    for _ in range(k):
        s = np.where(taken, -np.inf, (1 - alpha) * z - alpha * penalty)
        j = int(np.argmax(s)); picks.append(j); taken[j] = True
        maxsim = np.maximum(maxsim, sim_to(j))        # remember how close everything is to pick j
```

```
# src/combo_agent/selectors/baselines.py:78-85 (in the repo)
class GreedySelector:
    name: str = "greedy"
    def select(self, ctx, batch_size, target, rng) -> list[Triplet]:
        return ctx.triplets(top_k(ctx.pred.mean(target), batch_size))   # no penalty at all
```

> **In plain words.** `greedy` puts all 16 eggs in the basket it likes best. `bo_ucb` with
> `alpha = 0.5` says "no more than a few eggs per basket". Remember this: it is why `bo_ucb` finds
> twice as many different pairs (section 7).

## 4. How we score a campaign, and how we compare strategies

### 4.1 The scoreboard columns

Every round, the runner records three counts over the paid experiments:

```
# src/combo_agent/eval/runner.py:123-128 (in the repo)
for kind in ("syn", "syn_strict", "inh"):
    hits = [r for r in charged if _is_hit(r, kind, oracle.thresholds)]
    row[f"hits_{kind}"] = len(hits)                                                  # hits
    row[f"hit_pairs_{kind}"] = len({(r.triplet.drug_a, r.triplet.drug_b) for r in hits})  # distinct hit pairs
    row[f"hit_lines_{kind}"] = len({r.triplet.cellosaurus_ac for r in hits})              # lines with hits
```

- **Hits:** every hit experiment counts once. Finding pair P in 30 lines = 30.
- **Distinct hit pairs:** how many *different* drug pairs gave at least one hit. Pair P in 30 lines = 1.
- **Lines with hits:** how many different cell lines had at least one hit.

### 4.2 The primary endpoint and the paired test

The design fixes the headline question in advance:

```
docs/target_design.md:319
The primary endpoint, fixed before any agent run, is the number of synergy hits found within
320 experiments, agent vs `bo_ucb`, paired over 10 seeds.
```

**"Fixed before any agent run"** (pre-registration) matters: if you choose the metric *after* seeing
results, you can always find one where your method wins. That's why the decision in section 10 has
to happen now, from baseline data only.

**Paired over 10 seeds** means: run the agent and `bo_ucb` from the *same* 10 seed sets, take the
difference on each seed, and ask whether those 10 differences are convincingly above zero. The test
is a **Wilcoxon signed-rank test**: it ranks the 10 differences by size and checks whether the
positive ones outweigh the negative ones by more than chance would give. Its output, the **p-value**,
is the chance of seeing a gap this large if the two methods were really equal; below 0.05 counts as
"significant".

```
# src/combo_agent/eval/metrics.py:124-129 (in the repo)
def paired_p(a: np.ndarray, b: np.ndarray) -> float:
    """One-sided Wilcoxon signed-rank p that a > b (paired). 1.0 when every difference is zero."""
    d = np.asarray(a, float) - np.asarray(b, float)
    if np.all(d == 0) or len(d) < 2:
        return 1.0
    return float(wilcoxon(a, b, alternative="greater", zero_method="zsplit").pvalue)
```

> **Analogy.** Pairing is like testing two running shoes by having the *same* 10 runners wear each
> pair on the same course. Differences between runners cancel out; only the shoe effect is left.
> It works well when each runner's two times are close. It works badly if some runners
> occasionally trip and fall, whichever shoe they wear.

## 5. Problem 1: synergy is a property of the pair, so hits come in jackpots

### 5.1 What the data say

How much of the variation in a score can you explain if you only know *which pair* it was, or only
*which line*? (This share is called R², from 0 = nothing to 1 = everything.)

| Score | Known: the pair | Known: the line |
|:--|--:|--:|
| synergy (`y_syn`) | 0.38 | 0.01 |
| killing (`y_inh`) | 0.53 | 0.12 |

Synergy is almost entirely about the pair. Killing depends on both, and some lines are simply easy to
kill: the two most sensitive lines clear the killing threshold in **33%** of their experiments,
against **3%** for the median line.

```diagram: grid
 rows = drug pairs, columns = cell lines, # = hit

 SYNERGY: hits run along ROWS            KILLING: hits also pile into COLUMNS
   pair 1  . . . . . . . . . .              pair 1  . . # . . . . . # .
   pair 2  # # # # . # # # # #  <- jackpot  pair 2  . . # . . . . . # .
   pair 3  . . # . . . . . . .              pair 3  # . # . . # . . # .
   pair 4  . . . . . . . . . .              pair 4  . . # . . . . . # .
                                                        ^ easy-to-kill lines
```

How concentrated are the synergy hits? In the 219,239 selectable experiments (10,962 hits per outcome):

| Measure | Synergy | Killing |
|:--|--:|--:|
| Pairs with 20 or more hit lines ("broad" pairs) | 92 | 32 |
| Share of all hits inside those broad pairs | 24.5% | 7.0% |
| Pairs with at least one hit somewhere | 2,835 of 4,938 (57%) | 2,885 (58%) |

Two drugs appear in most broad synergy pairs: **dactinomycin** (in 19 of the 92) and **docetaxel**
(in 15). We call these **hub drugs**: they synergize with many partners in many lines.

### 5.2 Are the jackpots real, or an artifact of the Bliss formula?

Very potent drugs can sometimes inflate a synergy score just through how the formula is computed.
We checked the 92 broad pairs against three other synergy scores DrugComb publishes for the same
experiments (ZIP, HSA, Loewe):

| Check | Broad-pair Bliss hits | Other Bliss hits |
|:--|--:|--:|
| also in the top 5% by ZIP | 85% | 63% |
| also in the top 5% by HSA | 81% | 61% |
| also in the top 5% by Loewe | 51% | 38% |

**82 of the 92 broad pairs are also broad under ZIP.** The jackpots agree across scores *more* than
ordinary hits do, so they are not a Bliss quirk. (All four scores come from the same dose-response
measurements, so a shared measurement problem can't be ruled out, but there is no sign of one.)

> **In plain words.** The jackpots are real features of this dataset. The problem is not the data;
> it is what our *scoreboard* does with them.

## 6. Problem 2: campaigns become a lottery

If a campaign finds a broad pair early, it can test that pair in line after line and collect a hit
nearly every time. Whether it finds one early depends a lot on whether the 32 random seed-set
experiments happen to include one. Here is `bo_ucb`, every seed:

| Seed | Broad pair in seed set? | Hits at 320 | from broad pairs | from all other pairs |
|:--|:--|--:|--:|--:|
| 0 | yes | 238 | 206 | 32 |
| 1 | no | 34 | 0 | 34 |
| 2 | yes | 51 | 20 | 31 |
| 3 | yes | 201 | 170 | 31 |
| 4 | no (found in round 10) | 126 | 69 | 57 |
| 5 | yes | 174 | 139 | 35 |
| 6 | no (found in round 18) | 66 | 12 | 54 |
| 7 | no (found in round 14) | 82 | 33 | 49 |
| 8 | yes | 106 | 43 | 63 |
| 9 | no (found in round 7) | 103 | 21 | 82 |

```diagram: lottery
 hits per seed (bo_ucb, synergy), # = from broad pairs, o = from other pairs
 s0 ##########################################oooooo   238
 s1 ooooooo                                              34
 s3 ##################################oooooo            201
 s6 ##oooooooooooo                                       66
```

Look at the last column: **outside the jackpots, every seed finds a fairly steady 31–82 hits.**
The huge swing from 34 to 238 is almost all "jackpot or no jackpot".

> **Analogy.** Prospecting for gold. A few rich veins exist. Once you strike one, the smart move is to
> dig along it, and every shovel brings up gold. Your final haul depends mostly on whether your first
> random test holes landed near a vein, not on how skilled a prospector you are.

## 7. Problem 3: "synergy hits now come from fewer different pairs"

### 7.1 What changed, and why

| Selector (synergy) | Hits at 320 | Distinct hit pairs | Lines with hits |
|:--|--:|--:|--:|
| `greedy` | 123.8 | 15.0 | 34.3 |
| `bo_qei` | 118.6 | 15.4 | 32.2 |
| `bo_ucb` | 118.1 | 31.8 | 26.2 |
| `random` | 16.2 | 16.0 | 13.3 |

Killing is different: `bo_ucb` hits 138 distinct pairs for killing, against 32 for synergy.

Before fix C4, the GP saw every line as unrelated, so it piled picks into *one sensitive line*
(killing `greedy` once put 98% of its picks in a single line). After C4 it links lines, so it does
the opposite: it finds a synergistic pair and **sweeps** it across many lines. In some `greedy` and
`bo_qei` seeds, just **3 pairs make up 70–85% of all hits**.

### 7.2 Is that wrong?

**For the model, no.** Section 5.1 showed synergy really does follow the pair. Predicting "pair P
works in line B because it worked in line A" is correct, and sweeping is the best way to maximize
*hit count*.

**For the scoreboard, yes.** The project asks whether the agent *finds effective combinations*.

> **Analogy.** A restaurant critic is asked "how many great restaurants did you find?". They find one
> and eat there 40 times. Forty great meals, one discovery. Counting meals rewards the critic who
> stops exploring.

Two consequences:

1. **The metric rewards the wrong behaviour.** An agent that does what the project wants (explores
   different mechanisms and pairs) can *lose* on raw hits to one that just sweeps a hub pair. The
   ranking even flips between metrics: on raw hits `greedy` ≥ `bo_ucb` (124 vs 118); on distinct
   pairs `bo_ucb` finds twice as many (32 vs 15).
2. **It is the direct cause of the wide error bars.** Hits arrive in big chunks of 20–40, so a single
   chunk found or missed moves the score by that much.

## 8. Problem 4: the error bars are too wide to see a real improvement

### 8.1 Why the paired difference still swings

Pairing removes the *seed-set* luck (both methods start from the same 32). It does not remove luck
*during* the campaign: one method may stumble on a second broad pair in round 7 and the other in
round 15, or never. Each of those events is worth 20–40 hits.

Per-seed difference, `bo_ucb` minus `greedy` (synergy):

| Seed | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| hits | −8 | −86 | −149 | +27 | +73 | −4 | +4 | +3 | +80 | +3 |
| distinct hit pairs | +16 | −3 | −21 | +20 | +31 | +19 | +22 | +32 | +26 | +26 |

The hits row jumps from −149 to +80: its standard deviation is **68**. Against `bo_qei` it is 62.
Notice that the distinct-pairs row tells a clear story (`bo_ucb` wins 8 of 10) while the hits row
tells none.

### 8.2 What "power" means

**Power** is the chance a test detects an improvement that really exists. Researchers usually want
at least 80%. Low power means a real win would often be reported as "no significant difference",
and that result tells you nothing.

We estimated power by simulation: take the real seed-to-seed swings from the baseline grid, add a
true improvement of a given size, draw that many seeds, run the same one-sided Wilcoxon test, and
repeat 1,000 times. (With no improvement, the test fires about 5% of the time, as it should.)

| Metric (bo_ucb mean) | Seeds | +20% true gain | +35% | +50% |
|:--|--:|--:|--:|--:|
| synergy hits (118) | 10 | 38% | 64% | 82% |
| | 20 | 58% | 90% | 98% |
| | 40 | 84% | 100% | 100% |
| distinct hit pairs (32) | 10 | 42% | 75% | 90% |
| | 20 | 72% | 94% | 99% |
| | 40 | 93% | 100% | 100% |
| confirmed hit pairs (17.5, section 9) | 10 | 25% | 49% | 78% |
| | 20 | 46% | 80% | 97% |
| | 40 | 73% | 98% | 100% |

```diagram: power
 chance of detecting a true +20% gain
            10 seeds   20 seeds   40 seeds
 hits         38%        58%        84%
 distinct     42%        72%        93%
 confirmed    25%        46%        73%
                                  (80% = usual target)
```

How to read it:

- **At 10 seeds, nothing is well powered** for a realistic 20% gain. The headline test would most
  likely say "no difference" even if the agent is genuinely better.
- **Switching metric helps a little; adding seeds helps a lot.** Doubling to 20 seeds roughly does
  what switching metric does, and both together reach about 72%.
- **Caveat.** The swings were measured between `bo_ucb` and `greedy` / `bo_qei`, which behave very
  differently. The agent is built on `bo_ucb`'s shortlist and keeps some of its picks, so its swings
  against `bo_ucb` may be smaller. We can't measure that without agent runs, and the team rule is
  not to tune the design from agent results, so plan on these numbers.

> **Analogy.** Judging two poker players over 10 hands. One big pot swamps any difference in skill.
> To see who's better you either need many more hands, or a score that isn't dominated by big pots.

### 8.3 Killing has the opposite problem

Killing is easy: `bo_ucb` scores 232 of 320 (72% hits) with a spread of only ±12 across seeds. Every
decent method finds the easy-to-kill lines, so they all bunch near the ceiling. Small spread, but
also little room to separate methods.

## 9. Problem 5: the obvious replacement metric has its own trap

The audit's first suggestion was **distinct hit pairs**. It measures discovery, and its power is the
best of the three. But look at `random`:

| Selector (synergy) | Distinct hit pairs | Confirmed hit pairs (≥ 2 hit lines) | Real synergy pairs found (≥ 20% of lines hit in the pool) |
|:--|--:|--:|--:|
| `bo_ucb` | 31.8 ± 7.5 | 17.5 ± 7.0 | 19.6 ± 8.6 |
| `greedy` | 15.0 ± 9.8 | 10.4 ± 6.9 | 8.3 ± 6.4 |
| `bo_qei` | 15.4 ± 9.4 | 10.9 ± 6.0 | 8.8 ± 6.8 |
| `random` | **16.0 ± 4.4** | **0.2 ± 0.4** | 7.1 ± 2.7 |
| `uncertainty` | 11.2 ± 2.1 | 4.9 ± 1.4 | 1.4 ± 0.7 |

(± is the spread across the 10 seeds.)

**Random scores as many distinct hit pairs as greedy.** Why: 57% of pairs have at least one synergy
hit *somewhere* among their 46 lines, mostly by chance (a 5% event, tried 46 times). Random picks
spread over many pairs, and each lucky one-off counts as a "discovery". A strategy could game the
metric by testing one line per pair across hundreds of pairs.

**Confirmed hit pairs** (a pair counts only once it has hit in at least 2 of the lines picked) fixes
that: random scores 0.2, because a single lucky line no longer counts. It is the closest to "found a
combination that works". Its cost is lower power (section 8.2), because its mean is small.

There is no free lunch:

| Metric | Measures discovery? | Resists gaming? | Power at 10 seeds, +20% |
|:--|:--|:--|--:|
| hits | no (counts repeats) | rewards sweeping | 38% |
| distinct hit pairs | yes | no (rewards thin spreading) | 42% |
| confirmed hit pairs | yes | yes | 25% |

A sketch of how confirmed pairs could be recorded, next to the existing counts:

```
# PROPOSED, would extend src/combo_agent/eval/metrics.py:_diversity (does not exist yet)
per_pair = hits.groupby(["drug_a", "drug_b"]).size()          # hits: this campaign's paid hits
out["hit_pairs_confirmed_at_320"] = float((per_pair >= 2).sum())
```

`_diversity` (`metrics.py:80-86`) already works from each campaign's saved reveals, so the finished
grid could be re-reported with this column without rerunning any campaign.

## 10. Problem 6: the model barely predicts synergy

The GP's formal check (`artifacts/m3/gp_calibration.md`) trains on 320 random experiments and tests
on others:

| Outcome | Correlation of prediction with truth (r) | Error vs "always guess the average" |
|:--|--:|--:|
| synergy | 0.17 | 0.986 (1.0 = no better than the average) |
| killing | 0.55 | 0.838 |

A correlation of 0.17 means the model's synergy guesses are only slightly better than nothing. Its
error bars are honest (the 80% interval covers 87% of results), so it *knows* it doesn't know. Most of
what it learns during a campaign is "this pair hit before, so it will hit again", which is exactly the
sweeping behaviour. Open issue G3 (the GP's synergy advantage over the old ensemble is not
established) is still open.

> **In plain words.** For synergy, the statistician the agent relies on is close to guessing. That
> is an opportunity for the LLM (mechanism knowledge could genuinely add something) and a risk (the
> shortlist the LLM chooses from is ranked by a weak signal).

## 11. Other open problems to keep in view

These are tracked in `docs/project-notes/known-issues.md` and the M6 audit; listed here so the
picture is complete.

- **A2 (critical):** the `run_python` tool's subprocess can find and open the hidden-results file.
  Don't offer it in scored runs.
- **E1–E4, E7, E9:** gaps in the literature leakage filter, no unit tests for it, LLM calls send no
  temperature (results not reproducible), masked drug names leak through literature search.
- **Audit F2–F8:** a verdict rule whose "median" drifts upward, candidate IDs that change between
  replays, a leak scan that sees nothing in masked runs, a pass criterion the agent can meet
  without the LLM.
- **C8, D10:** GP uncertainty details that steer `uncertainty` and `bo_ucb` toward near-duplicate
  pairs.

## 12. Decisions the team needs to make now (before the Step 5 prompts)

1. **Primary endpoint.** Options, from the baseline data only:
   - keep raw synergy hits (what the design says; lowest validity for "finding combinations");
   - distinct hit pairs (best power, but random matches greedy);
   - confirmed hit pairs (best validity, lowest power);
   - two co-primary endpoints (then the significance bar must be split between them, a Holm
     correction, which costs some power).
   The LLM's prompts will say what it is optimizing, so this has to be settled first.
2. **Number of seeds.** At 10 seeds no option reaches 80% power for a 20% gain. Baseline seeds are
   cheap (no LLM). Agent seeds cost money: with the report config's cap of $25 per campaign, 10 more
   synergy seeds cost at most about $250 per agent variant. Decide the count before the pilot.
3. **Record raw hits regardless.** Keep hits, distinct pairs, confirmed pairs and lines with hits in
   every report, so readers see both "how much" and "how many different".

## 13. How to reproduce the numbers in this doc

```
# from the code repo root
uv run python -m combo_agent.eval.metrics runs/m4_gp_main   # report.md, per_run.parquet
cat runs/m4_gp_main/report.md                               # sections 6-9: hits, distinct pairs, lines
```

The concentration (section 5), ZIP check (5.2), per-seed jackpot split (6) and power simulation
(8.2) were one-off analyses over `data_cache/processed/{pool,labels}.parquet` and
`runs/m4_gp_main/runs/*__syn__s*.reveals.parquet`, run offline outside any campaign. Power method:
paired differences `bo_ucb − greedy` and `bo_ucb − bo_qei` (20 values), centred and mirrored to be
symmetric, resampled with replacement, plus `gain × bo_ucb mean`; one-sided Wilcoxon at 0.05;
1,000 draws per cell.

## Glossary

| Term | Meaning |
|:--|:--|
| Batch | The 16 experiments picked in one round |
| Bliss | A synergy score: observed effect minus the effect expected if the drugs acted independently |
| Broad pair | A drug pair that is a synergy hit in 20 or more of the 46 lines |
| Campaign | One full game: seed set + 20 rounds, 320 paid experiments |
| Cell line | A population of cancer cells grown in a dish |
| Confirmed hit pair | A pair with hits in at least 2 of the lines a strategy picked (PROPOSED metric) |
| CSS | Combination sensitivity score, the killing score |
| Distinct hit pairs | How many different drug pairs gave at least one hit |
| GP | Gaussian process: a model giving a mean and an error bar for every untested experiment |
| Hit | A result in the top 5% of the pool (synergy ≥ 9.30, killing ≥ 62.95) |
| Hub drug | A drug that synergizes with many partners (dactinomycin, docetaxel) |
| Kernel | The GP's similarity rule between two experiments |
| Oracle | The simulated lab that hides results and reveals them on request |
| Paired test | Comparing two methods seed by seed on the same starting sets |
| Power | The chance a test detects an improvement that really exists |
| Pre-registration | Fixing the metric and test before seeing results |
| p-value | The chance of a gap this large if the two methods were really equal |
| R² | The share of variation explained, from 0 to 1 |
| Seed / seed set | One of 10 fixed random starting points, and its 32 free results |
| Selector | A strategy that picks each batch |
| Standard deviation (std, sd) | The typical size of a spread or an error bar |
| UCB | Upper confidence bound: mean + 2 × std, "how good could this plausibly be" |
| Wilcoxon signed-rank test | A paired test that ranks the per-seed differences and checks whether positives outweigh negatives |
| ZIP, HSA, Loewe | Three other synergy scores computed from the same measurements |
