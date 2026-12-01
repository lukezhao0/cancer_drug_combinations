# What the endpoint experiments found: a step-by-step walkthrough

> Beginner walkthrough of the results, 2026-11-30. Yesterday's walkthrough
> [`synergy-endpoint-explained.md`](synergy-endpoint-explained.md) found that the synergy score is
> very noisy and can be gamed, and that 10 seeds cannot detect a realistic improvement. Overnight we
> ran five baseline-only experiments (254 jobs, 0 failed, about 4.7 hours, no LLM and no cost) to
> measure those problems instead of guessing. This page compares what we believed from the first 10
> seeds with what 40 seeds and the new experiments show, and what that means for the decisions due
> before any agent run. Every number comes from `runs/endpoint_exp/analysis/report.md` and
> `per_run_metrics.parquet` (300 campaigns). Code paths are relative to the code repo
> `~/projects/cancer_drug_combinations/`. How to run it: [`endpoint-experiments-howto.md`](endpoint-experiments-howto.md).
> HTML version: [`endpoint-experiments-results-explained.html`](endpoint-experiments-results-explained.html).

## 0. The one-page version

- **The first 10 seeds were lucky.** On 30 new seeds, `bo_ucb` averages 97 synergy hits, not 118.
  Pair-based scores barely moved (31.3 distinct hit pairs against 31.8). Raw hits are the score
  that luck moves most.
- **With 40 seeds, raw hits still cannot tell our best baseline from simpler ones.** `bo_ucb` beats
  `greedy` on hits in 23 of 40 seeds (p = 0.54, a coin flip). On every pair-based score it wins
  clearly, in 30–38 of 40 seeds (p from 0.0001 to 0.0000002). Pair-based scores see a difference that
  raw hits miss.
- **Cheating works on raw hits.** A strategy with **no model**, which just re-tests pairs that hit
  once, reaches 67% of `bo_ucb`'s hits and 93% of its log-hits. It reaches only 27–29% on "hits
  capped at 3 per pair" and on "confirmed hit pairs".
- **Seeds needed.** To detect a true +20% improvement 80% of the time, plan on **30–40 seeds** with a
  pair-based score. Ten seeds give 30–60%, whatever the score.
- **A per-pair cap of 5 lines helps a lot.** `bo_ucb` with the cap finds 46 distinct hit pairs
  instead of 32 and 24 confirmed instead of 17.5. It wins in 9 of 10 seeds, and its hit count
  varies half as much from seed to seed.
- **The new kernel terms are not worth adopting yet.** Prediction improves by a hair (r 0.185 against
  0.171, inside the noise). In campaigns they raise raw hits (+30) by sweeping jackpot pairs harder,
  but find *fewer* distinct pairs (−4.8). That is more of the gameable score and less discovery.
- **Recommended decisions** (section 10): primary score = **hits capped at 3 per pair**, with
  confirmed hit pairs as the main secondary; **40 seeds** (30 at the least); adopt the
  **5-per-pair cap** as a rule for every strategy, which means rerunning the baselines under it;
  **keep today's synergy kernel**.

## 1. A recap from scratch

### 1.1 The game

Each **campaign** is one game. A **strategy** (also called a *selector*) chooses experiments. Each
experiment tests one **drug pair** on one **cell line** (a population of cancer cells grown in a
dish). The game runs like this:

1. The strategy starts with 32 free results, the **seed set**. The **seed** number decides which 32.
2. It then picks 16 experiments, the hidden results are revealed, it refits its model, and it repeats.
   After 20 rounds it has spent its **budget** of 320 experiments.
3. A result is a **hit** if it lands in the top 5% for the outcome being scored. Here the outcome is
   **synergy**: the two drugs together work better than you would expect from each drug alone.

```diagram: campaign
 seed set (32 free) --> pick 16 --> reveal 16 --> refit model --+--> score the 320 picks
                          ^                                     |
                          +---------- 20 rounds ----------------+
```

### 1.2 The strategies we compare

| Name | What it does, in one line |
|:--|:--|
| `random` | Picks at random. The floor: any real method should beat it. |
| `greedy` | Picks the experiments the model predicts best. |
| `bo_ucb` | "Optimistic" picking: predicted value plus 2 × the model's uncertainty, with a penalty for picking near-duplicates. **Our main baseline**, the one the agent must beat. |
| `bo_qei` | Picks by expected improvement over the hit bar. |

The **model** is a **Gaussian process (GP)**: a model that predicts each untested experiment and also
says how *unsure* it is about that prediction.

### 1.3 Yesterday's problems in three sentences

1. **Jackpots.** About 92 drug pairs synergize in 20 or more of the 46 cell lines. Find one early
   and you can test it across many lines (**sweeping**), collecting 20–40 hits from a single
   discovery. Whether you find one early is mostly luck.
2. **Noise.** So the score swings from 34 to 238 depending on the seed alone, and two good methods
   differ by about ±65 hits from seed to seed.
3. **Power.** With 10 seeds, a truly 20% better agent would be detected only about 4 times in 10.

> **Analogy.** Comparing two poker players over 10 hands. One big pot swamps any skill difference.
> You need either many more hands or a score that is not dominated by big pots. The experiments
> test both fixes.

## 2. The five experiments, and why each one

Each experiment answers one question that the pre-registration needs. **Pre-registering** means
writing down the score, the seed count and the test *before* seeing any agent result, so that we
cannot, even by accident, pick whichever score makes the agent look good.

```diagram: overview
 Exp 1  more seeds (10 -> 40)          -> how noisy is each score really?  -> seed count
 Exp 2  two cheating strategies        -> which scores can be gamed?       -> primary score
 Exp 3  new synergy kernel terms       -> does a better model help?        -> kernel decision
 Exp 4  a "no-skill agent" stand-in    -> how noisy is agent vs bo_ucb?    -> seed count
 Exp 5  a cap of 5 lines per pair      -> does stopping sweeping help?     -> game rule
```

| Exp | What ran | Campaigns |
|:--|:--|--:|
| 1 | `bo_ucb`, `greedy`, `bo_qei`, `random` on 30 new seeds (10–39); seeds 0–9 reused from `runs/m4_gp_main` | 120 new |
| 2 | `spreader`, `sweeper` (the cheaters) on seeds 0–39 | 80 |
| 3 | 4 kernel variants checked on prediction; the best one run as `bo_ucb` on seeds 0–9 | 4 checks + 10 |
| 4 | `standin_k4`, `standin_k8` on seeds 0–9 | 20 |
| 5 | `bo_ucb_cap5`, `greedy_cap5` on seeds 0–9 | 20 |

All of them used the same campaign settings as the baseline grid: synergy, seed set 32, batch 16,
budget 320. The orchestration lives in `src/combo_agent/experiments/endpoint.py`, and the new
strategies in `src/combo_agent/selectors/experimental.py`.

## 3. The candidate scores

A **metric** (or score) turns one campaign's 320 picks into one number. Yesterday's doc proposed
alternatives to raw hits. All of them are computed in one function:

```
# src/combo_agent/experiments/endpoint_metrics.py:77-99 (in the repo)
paid = rv[rv["round"] > 0].sort_values("round", kind="stable").head(budget)   # the 320 paid picks
hit = paid[paid[f"hit_{target}"].astype(bool)]
per_pair = hit.groupby(["drug_a", "drug_b"]).size()                           # hits per drug pair
...
"hits":      float(n),
"log_hits":  float(np.log1p(n)),
"capped3":   float(np.minimum(per_pair.to_numpy(), 3).sum()),
"distinct":  float(len(pairs)),
"confirmed": float((per_pair >= 2).sum()),
"real_pairs": float(len(pairs & truth.real)),
```

| Score | In plain words | Example: 10 hits, all from one pair |
|:--|:--|--:|
| `hits` | Count every hit. | 10 |
| `log_hits` | The logarithm of hits + 1, which squashes big numbers. | 2.4 |
| `capped3` | Count hits, but at most 3 from any one pair. | 3 |
| `distinct` | Number of different pairs with at least one hit. | 1 |
| `confirmed` | Number of pairs with at least 2 hits (in 2 different lines). | 1 |
| `real_pairs` | Hit pairs that truly synergize often (≥ 20% of their lines in the hidden data). | 0 or 1 |

> **In plain words.** `hits` rewards finding the same thing again and again. The pair-based scores
> (`capped3`, `distinct`, `confirmed`, `real_pairs`) reward finding *different* things. `capped3`
> sits in between: it still gives credit for confirming a pair in a few lines, but no more after 3.

`real_pairs` and the "broad pair" tag in section 8 use the hidden truth. Only the scoring code reads
it, through the already-allowlisted `calibrate.load_selectable`. No strategy ever sees it.

## 4. Experiment 1: what 30 more seeds showed

### 4.1 The first 10 seeds were luckier than average

| `bo_ucb` score | Seeds 0–9 (published) | Seeds 10–39 (new) | New as % of old |
|:--|--:|--:|--:|
| hits | 118.1 ± 67.0 | 97.2 ± 52.4 | 82% |
| capped3 | 61.2 ± 18.1 | 57.8 ± 22.8 | 94% |
| distinct | 31.8 ± 7.5 | 31.3 ± 11.4 | 98% |
| confirmed | 17.5 ± 7.0 | 15.9 ± 6.9 | 91% |

(± is the standard deviation, the typical spread across seeds.)

```diagram: seedluck
 new seeds as % of the first 10
 hits       ████████████████░░░░  82%
 capped3    ███████████████████░  94%
 distinct   ████████████████████  98%
 confirmed  ██████████████████░░  91%
```

The same pattern holds for `greedy` (124 → 101 hits) and `bo_qei` (119 → 90 hits). The first 10
seeds happened to contain more early jackpot finds. Raw hits dropped about 20%, and the pair-based
scores dropped by 2–9%. That is a first piece of evidence that pair-based scores are steadier.

### 4.2 Who really wins? Paired over 40 seeds

**Paired** means each seed is run by both strategies, from the same 32 starting results, and we
compare them seed by seed. The test is a **one-sided Wilcoxon signed-rank test**. It asks whether
the per-seed differences lean positive more than luck would explain. Its answer is a **p-value**: the
chance of seeing a lean this strong if the two strategies were really equal. Small means "real
difference"; the usual bar is 0.05.

| Score | `bo_ucb` vs `greedy`: wins of 40 | p (40 seeds) | p (first 10 only) | `bo_ucb` vs `bo_qei`: wins of 40 | p (40 seeds) |
|:--|--:|--:|--:|--:|--:|
| hits | 23 | 0.54 | 0.51 | 24 | 0.17 |
| capped3 | 33 | 0.000008 | 0.049 | 38 | 0.0000004 |
| distinct | 36 | 0.0000002 | 0.014 | 38 | 0.0000002 |
| confirmed | 30 | 0.0001 | 0.076 | 32 | 0.000005 |
| real_pairs | 32 | 0.000006 | 0.029 | 34 | 0.000001 |

```diagram: wins
 bo_ucb vs greedy, seeds won out of 40   (20 = coin flip)
 hits        ███████████▌         23
 capped3     ████████████████▌    33
 distinct    ██████████████████   36
 confirmed   ███████████████      30
 real_pairs  ████████████████     32
```

This is the most important result of the night. **On raw hits, `bo_ucb` and `greedy` are
indistinguishable even with 40 seeds.** On every pair-based score, `bo_ucb` wins in most seeds. With
10 seeds those wins were borderline (p 0.01–0.08); with 40 they are clear.

Why the two disagree: `greedy` piles onto its best-predicted pair and sweeps it. When that pair is a
jackpot it scores a huge hit count; otherwise it scores little. `bo_ucb` spreads out and finds about
twice as many different pairs (31.4 against 13.7 distinct). Raw hits rank them equal because one
sweep of a jackpot is worth as many points as a dozen separate discoveries.

> **In plain words.** If raw hits were our primary score, we could not even show that our *best
> baseline* is better than the simplest model-based one. A score that cannot rank known methods
> correctly will not rank the agent correctly either.

### 4.3 How big the seed-to-seed swings are

The noise that matters for a paired test is the **standard deviation of the per-seed difference**
(sd of difference). Yesterday we estimated about ±65 hits from 10 seeds. With 40 seeds it is
**±52 hits** against `greedy` and ±50 against `bo_qei`. That is still about half of `bo_ucb`'s
average score. For distinct pairs it is ±14 and ±12 (about 40% of the average), and for capped3
±29 and ±24.

## 5. Experiment 2: can a cheater score well?

### 5.1 The two cheaters

Both cheaters use **no model at all**. If either one scores close to `bo_ucb` on some metric, that
metric rewards a trick rather than real discovery.

```diagram: cheaters
 sweeper : find any pair with a hit -> test it in every untested line, most-hit pairs first
 spreader: test one line each of 16 never-tested pairs per round (maximum spread, no repeats)
```

```
# src/combo_agent/selectors/experimental.py:90-122 (in the repo), the sweeper
for r in ctx.history:                               # everything revealed so far
    value = r.y_syn if target == "syn" else r.y_inh
    if value >= thr:                                # a hit: remember its pair
        hits.setdefault((r.triplet.drug_a, r.triplet.drug_b), []).append(r.round)
ranked = sorted(hits, key=lambda p: (-len(hits[p]), min(hits[p]), p))   # most hits first
...
chosen += rng.permutation(rows)[:batch_size - len(chosen)].tolist()    # that pair's untested lines
```

### 5.2 Results (40 seeds)

| Score | `bo_ucb` | `sweeper` | `spreader` | `random` | Best cheater as % of `bo_ucb` |
|:--|--:|--:|--:|--:|--:|
| hits | 102.5 | 68.4 | 15.9 | 15.6 | **67%** |
| log_hits | 4.47 | 4.15 | 2.80 | 2.79 | **93%** |
| capped3 | 58.6 | 15.0 | 15.9 | 15.6 | 27% |
| distinct | 31.4 | 6.0 | 15.9 | 15.5 | 51% |
| confirmed | 16.3 | 4.8 | 0.0 | 0.1 | 29% |
| real_pairs | 17.4 | 3.0 | 7.2 | 7.0 | 41% |

```diagram: gaming
 best cheater as % of bo_ucb   (lower = harder to game)
 log_hits   ██████████████████▌  93%
 hits       █████████████▍       67%
 distinct   ██████████▏          51%
 real_pairs ████████▏            41%
 confirmed  █████▊               29%
 capped3    █████▍               27%
```

How to read it:

- **`log_hits` is out.** It was proposed to soften jackpots, but a model-free sweeper gets 93% of
  `bo_ucb`'s score. Squashing large numbers also squashes the difference between good and bad.
- **Raw hits reward sweeping**, as predicted: two-thirds of the score is free.
- **`distinct` rewards spreading**: the spreader gets half the score by testing one line per pair.
  It is the same problem as `random` matching `greedy` (15.5 against 13.7).
- **`capped3` and `confirmed` resist both tricks.** Sweeping gets at most 3 points per pair under
  `capped3`, and spreading never confirms anything (spreader: 0.0 confirmed pairs).

Every metric still ranks `bo_ucb` above both cheaters with p < 0.01 over 40 seeds, so none is
completely broken. What differs is the margin, and the margin matters once a smart agent could
drift toward a trick without anyone intending it.

## 6. Experiment 4: a "no-skill agent" to measure the agent's own noise

### 6.1 Why a stand-in

Yesterday's power numbers came from `bo_ucb` against `greedy` and `bo_qei`, which behave very
differently from `bo_ucb`. The planned agent is not like that. It sees `bo_ucb`'s shortlist and keeps
some of `bo_ucb`'s own picks as a safety net, so its seed-to-seed swings *against `bo_ucb`* could be
smaller. We may not tune the design on real agent results (team rule), so we built a stand-in with
**no skill**: it keeps `bo_ucb`'s first k picks and fills the rest of the batch at random from the
same shortlist the agent will see.

```diagram: standin
 one batch of 16:
 standin_k4 : [ 4 bo_ucb picks ][ 12 random from the agent's shortlist ]
 standin_k8 : [ 8 bo_ucb picks ][  8 random from the agent's shortlist ]
```

```
# src/combo_agent/selectors/experimental.py:134-153 (in the repo)
model_picks = UCBSelector().select(ctx, n_model, target, rng) if n_model else []   # bo_ucb's first k
...
sl = build_shortlist(ctx, target, rng)                                             # the M6 shortlist
free = np.array([r for r in sl.rows.tolist() if r not in taken], dtype=int)
extra = rng.choice(free, size=need, replace=False).tolist()                         # no skill: random
```

### 6.2 What it showed (10 seeds)

| Score | `bo_ucb` | `standin_k4` | `standin_k8` | sd of difference, k4 / k8 | (vs `greedy`, for scale) |
|:--|--:|--:|--:|--:|--:|
| hits | 118.1 | 83.0 | 100.1 | 51 / 34 | 52 |
| capped3 | 61.2 | 46.7 | 46.4 | 23 / 23 | 29 |
| distinct | 31.8 | 27.1 | 24.9 | 13 / 13 | 14 |
| confirmed | 17.5 | 11.9 | 12.1 | 7.9 / 6.1 | 9.1 |

Two lessons:

1. **The agent-vs-`bo_ucb` noise is only a little smaller.** For capped3 and confirmed it is 15–35%
   smaller than against `greedy`, and about the same as against `bo_qei` (23.5 and 7.4). Keeping 8 of `bo_ucb`'s picks makes the two campaigns more
   alike, but they still drift apart after a few rounds, because different picks lead to different
   jackpots.
2. **Random filling costs about 30% of confirmed pairs.** The k8 stand-in beats `bo_ucb` on
   confirmed pairs in only 1 of 10 seeds (p = 0.016). An agent whose choices are no better than random
   will score clearly *below* `bo_ucb`. The bar to beat is real.

**Caveat.** A standard deviation estimated from 10 seeds is itself uncertain by roughly ±25%. That is
why k4 and k8 disagree in places. Plan on the more cautious rows.

## 7. Power: how many seeds do we need?

### 7.1 How power is estimated

**Power** is the chance that the test detects an improvement that truly exists. Researchers usually
want 80%. We estimate it by simulation:

1. Take the real per-seed differences between two strategies (for example `bo_ucb` − `greedy`).
2. Remove their average, so they describe pure noise, and add each one's mirror image, so the noise
   is symmetric.
3. Add a true gain of +20% of `bo_ucb`'s mean score, draw n seeds at random, and run the same
   one-sided Wilcoxon test.
4. Repeat 2,000 times. Power is the fraction of draws with p < 0.05.

```
# src/combo_agent/experiments/endpoint_metrics.py:159-171 (in the repo)
centred = d - d.mean()
null = np.concatenate([centred, -centred])            # pure, symmetric noise
idx = rng.integers(0, len(null), size=(draws, n))     # draw n seeds, 2,000 times
x = sample + shift_for(metric, g, base_mean)          # add a true gain of g (e.g. +20%)
p = wilcoxon(x, alternative="greater", ..., axis=1, method="approx").pvalue
```

As a check, with a gain of 0 the test should fire about 5% of the time. It reads 4–6% in every row.

### 7.2 Old estimate against new

Chance of detecting a true +20% gain. The new ranges span the four comparisons: `greedy`, `bo_qei`,
`standin_k4` and `standin_k8`.

| Score | 10 seeds: old → new | 20 seeds: old → new | 30 seeds (new) | 40 seeds: old → new |
|:--|:--|:--|:--|:--|
| hits | 38% → 29–68% | 58% → 47–90% | 65–98% | 84% → 76–100% |
| capped3 | (not computed) → 32–57% | → 55–80% | 69–92% | → 81–98% |
| distinct | 42% → 38–53% | 72% → 58–82% | 75–92% | 93% → 84–97% |
| confirmed | 25% → 28–61% | 46% → 46–85% | 60–95% | 73% → 72–99% |

```diagram: power
 chance of detecting a true +20% gain (range over 4 comparisons)    | = 80%
 capped3   20 seeds  [====55-80====]|
           40 seeds              [=|==81-98==]
 confirmed 20 seeds  [=====46-85======|=]
           40 seeds            [=====|=72-99==]
```

How to read it:

- **Ten seeds are not enough for any score.** At best about 60%, often about 30%.
- **At 40 seeds, capped3 reaches 80% in every comparison** (81–98%). Distinct (84–97%) does too,
  but it is gameable by spreading (section 5). Confirmed reaches 72–99%: it falls short only against
  `greedy`, the least agent-like comparison.
- **Raw hits look powerful against `standin_k8`** (68% at 10 seeds). That is because hits differ
  less when two campaigns share 8 picks a round, but a high-powered score is no use if it cannot
  rank `bo_ucb` above `greedy` (section 4.2).

> **In plain words.** The old plan (10 seeds) would most likely report "no significant difference"
> even for a genuinely better agent. 40 seeds with capped3 makes a real 20% improvement very likely
> to show up.

## 8. Experiment 3: does a better synergy model help?

### 8.1 The idea

Today's synergy model says, roughly, "experiments are similar if the drug pairs are similar *and*
the cell lines are similar". That makes it slow to learn that synergy belongs to the pair *across all*
lines. We added two optional extra terms (off by default) that have no cell-line part:

- `pair`: "this pair tends to synergize everywhere";
- `drug`: "this drug tends to synergize with many partners" (hub drugs).

```
# src/combo_agent/models/gp.py:256-258 (in the repo), inside ComboKernel.forward
if "pair" in self.extra:
    out = out + self.s_pair_main * pair                                     # no cell factor
if "drug" in self.extra:
    out = out + self.s_drug_main * (kd[a1, a2] + kd[a1, b2] + kd[b1, a2] + kd[b1, b2])
```

Each `s_*` is a **scale** the model learns from data: how much that term matters. If a term is
useless, its scale shrinks toward zero.

### 8.2 Step A: the prediction check

Each variant is trained on 320 random experiments and tested on 20,000 others, 5 times. **Pearson
r** measures how well predictions line up with the truth: 0 means no relation, 1 means perfect.
**Coverage80** checks the model's honesty: about 80% of true values should fall inside its 80%
range.

| Variant | synergy r at n = 320 | coverage80 | learned scales | gate |
|:--|--:|--:|:--|:--|
| base (today) | 0.171 ± 0.054 | 0.87 | s_int 0.67 | PASS |
| pair | 0.178 ± 0.055 | 0.86 | s_int 0.48, s_pair 0.27 | PASS |
| drug | 0.181 ± 0.038 | 0.86 | s_int 0.54, s_drug 0.045 | PASS |
| pair+drug | **0.185 ± 0.041** | 0.86 | s_int 0.41, s_pair 0.20, s_drug 0.044 | PASS |

The model does use the new pair term: it moves about a third of the scale from the cell-specific part
to "the pair in general". But the gain in r, +0.014, is much smaller than the spread between
repeats (±0.05). By a rule fixed in the code before any result (`kernel_variants.py:87-98`: the
gate-passing variant with the highest r), **pair+drug** went on to step B.

### 8.3 Step B: in real campaigns (10 seeds)

| Score | `bo_ucb` today | `bo_ucb` + pair+drug | Difference | Variant wins |
|:--|--:|--:|--:|--:|
| hits | 118.1 | **148.1** | +30.0 (p = 0.010) | 7 of 10 |
| capped3 | 61.2 | 56.5 | −4.7 | – |
| distinct | 31.8 | 27.0 | **−4.8** (p = 0.025 for today's kernel) | 2 of 10 |
| confirmed | 17.5 | 16.3 | −1.2 | 5 of 10 |
| first round with a jackpot hit (median) | 7 | **4** | 3 rounds earlier | – |
| seeds with no jackpot hit | 1 of 10 | 0 of 10 | – | – |

```diagram: kernel
               today   pair+drug
 hits          118  ->  148   up   (sweeps jackpots harder)
 distinct      31.8 ->  27.0  down (fewer separate discoveries)
 confirmed     17.5 ->  16.3  flat
 jackpot found round 7 -> round 4
```

The new kernel does what it was designed to do: it learns "this pair is a jackpot" faster and finds
one three rounds earlier. Then, because it believes the pair is good everywhere, it **sweeps that
pair harder**. Raw hits go up, and different-pair discovery goes down.

> **In plain words.** The new kernel improves the score that a model-free cheater can already
> two-thirds fake, and slightly worsens the score that measures discovery. Not a reason to switch,
> especially from 10 seeds. If a cap (section 9) becomes a rule, the "finds jackpots earlier" part
> might become useful, and the question is worth rerunning then.

## 9. Experiment 5: what if a pair may be tested in at most 5 lines?

### 9.1 The rule

A **per-pair cap** limits how many cell lines any one drug pair may be tested in over a campaign,
seed set included. Once a pair reaches 5, its remaining lines are removed from the menu. Otherwise
`bo_ucb_cap5` is exactly `bo_ucb`: a test checks that with no cap the two pick identical batches.

```
# src/combo_agent/selectors/experimental.py:221-228 (in the repo)
code, allowance = _allowance(ctx, self.cap)          # picks left per pair under the cap
ucb = ctx.pred.ucb(target, self.beta)
open_row = allowance[code] > 0
masked = np.where(open_row, ucb, -np.inf)            # capped pairs can no longer be picked
short = top_k(masked, max(self.shortlist, batch_size))
```

### 9.2 Results (10 seeds)

| Score | `bo_ucb` | `bo_ucb_cap5` | Capped wins | `greedy` | `greedy_cap5` |
|:--|--:|--:|--:|--:|--:|
| hits | 118.1 ± **67.0** | 99.1 ± **37.2** | 5 of 10 | 123.8 | 87.0 |
| distinct | 31.8 | **46.1** | 9 of 10 | 15.0 | **38.9** |
| confirmed | 17.5 | **23.7** | 9 of 10 | 10.4 | **22.2** |
| real_pairs | 19.6 | **27.3** | – | 8.3 | **24.7** |
| share of hits from the top pair | 0.17 | 0.05 | – | 0.25 | 0.07 |

```diagram: cap
 distinct hit pairs per seed, bo_ucb -> bo_ucb_cap5
 s0 31->53  s1 23->37  s2 17->42  s3 30->51  s4 41->39
 s5 35->59  s6 31->32  s7 41->51  s8 33->47  s9 36->50
```

What the cap does:

- **More discovery.** Instead of spending 30 picks sweeping one jackpot, the strategy spends 5 there
  and 25 looking for the next pair. `bo_ucb` finds 45% more distinct pairs and 35% more confirmed
  pairs. `greedy` more than doubles both.
- **Much less noise.** The spread of hits across seeds falls from ±67 to ±37, because no single
  jackpot can dominate a campaign any more.
- **A small loss of raw hits** (−19, not significant: p = 0.22). That is expected: the cap forbids
  the cheapest source of hits.
- **It also guards against gaming.** With a cap in the rules, sweeping is simply not allowed, for
  the agent or for anyone else.

> **Analogy.** A fishing contest that counts each species only once a few times. You stop camping
> at the one lucky spot and go explore. The winner is then the better *explorer*, not the luckier
> camper.

Important: a cap changes the **rules of the game**, not just one strategy. If we adopt it, every
strategy (baselines and agent) must play under it, and the baseline grid must be rerun with it.
Comparing a capped agent with an uncapped `bo_ucb` would be unfair.

## 10. What we believed, what we know now, and what to decide

### 10.1 Before and after

| Question | Belief from 10 seeds (2026-11-29) | Evidence now (2026-11-30) |
|:--|:--|:--|
| How good is `bo_ucb` on hits? | 118 | 102 over 40 seeds; seeds 0–9 were lucky |
| Is `bo_ucb` better than `greedy`? | Unclear on hits, borderline on pairs | Not on hits (p = 0.54, 40 seeds); clearly on every pair score |
| Seed-to-seed noise (hits) | ±65 | ±50–52 (good methods); ±34–51 (agent-like stand-in) |
| Can hits be gamed? | Suspected | Yes: a model-free sweeper gets 67% (log-hits: 93%) |
| Can distinct be gamed? | Suspected (random ≈ greedy) | Yes: spreading gets 51% |
| Best resistant scores | confirmed | capped3 (27%) and confirmed (29%) |
| Seeds for 80% power, +20% | Not reached at 10–40 for most scores | 30–40 with capped3 or confirmed |
| Would the agent's noise be smaller? | Unknown | Only a little (0–35% for pair scores, by comparison) |
| Better synergy kernel? | Proposed | Tiny prediction gain; more hits, less discovery |
| Per-pair cap? | Proposed | Strong: +45% distinct, +35% confirmed, half the noise |

### 10.2 Recommended pre-registration

These use only baseline data, so they respect the rule that the design is never tuned on agent
results. The team makes the final call.

1. **Primary score: hits capped at 3 per pair (`capped3`).** It resists both cheaters (27%), ranks
   `bo_ucb` clearly above `greedy` and `bo_qei`, and reaches 80% power in every comparison at
   40 seeds (81–98%). Distinct pairs has similar power but rewards spreading. It is easy to explain: "hits, but a pair stops counting after 3".
2. **Main secondary: confirmed hit pairs.** The purest "found a combination that works" score;
   `random` scores 0.1. Report raw hits and distinct pairs as descriptive numbers only.
3. **Seeds: 40 synergy seeds** (30 at the least, about 70–90% power). Baseline seeds cost nothing.
   Agent seeds cost money: at the report config's cap of $25 per campaign, 40 seeds is at most
   $1,000 per agent variant, against $250 for 10. Decide the budget before the pilot.
4. **Rule change to consider: a cap of 5 lines per pair for every strategy.** If adopted, rerun the
   baseline grid with the cap (about 5 hours, $0) before any agent run, and repeat this power
   analysis on it: with the cap, the noise should be lower, and fewer seeds might suffice.
5. **Kernel: keep today's.** Revisit pair+drug only if the cap is adopted, on capped campaigns.

### 10.3 What these experiments cannot tell us

- **Experiments 3B, 4 and 5 used only 10 seeds.** Their directions are clear (9 of 10 seeds for the
  cap), but their exact sizes are rough.
- **The stand-in is not the agent.** It bounds the noise of an agent that keeps k of `bo_ucb`'s picks.
  A real agent that departs more from `bo_ucb` would be noisier, closer to the `greedy` rows.
- **Only synergy was studied.** Killing is not noisy (±12) and keeps its current score.
- **"+20%" is an assumption** about how much better an agent might be. A smaller true gain needs
  more seeds.

## 11. Reproduce and look for yourself

```
cd ~/projects/cancer_drug_combinations
.venv/bin/python -m combo_agent.experiments.endpoint status  --out runs/endpoint_exp   # 254 of 254 done
.venv/bin/python -m combo_agent.experiments.endpoint analyze --out runs/endpoint_exp   # rebuilds the report
```

| Path | What |
|:--|:--|
| `runs/endpoint_exp/analysis/report.md` | every table on this page, generated |
| `runs/endpoint_exp/analysis/per_run_metrics.parquet` | one row per campaign, every score |
| `runs/endpoint_exp/analysis/power.parquet` | the power simulation, every gain and seed count |
| `runs/endpoint_exp/exp3_calibration/*.json`, `chosen.json` | kernel checks and the chosen variant |
| `src/combo_agent/experiments/endpoint_metrics.py` | scores, paired tests, power, report |
| `src/combo_agent/selectors/experimental.py` | sweeper, spreader, stand-ins, capped strategies |
| `src/combo_agent/experiments/kernel_variants.py` | kernel variants, check and selection rule |
| `src/combo_agent/models/gp.py` | the optional `extra_terms` (off by default) |

The per-seed tables in sections 4.2, 6.2 and 9.2 (wins out of n, p-values by seed block) were
computed from `per_run_metrics.parquet` with `scipy.stats.wilcoxon(..., alternative="greater")`.

## 12. Glossary

| Term | Meaning |
|:--|:--|
| Campaign | One game: one strategy, one seed, 320 paid experiments |
| Seed / seed set | The number that fixes the 32 free starting results; the same seed gives every strategy the same start |
| Hit | A result in the top 5% for the outcome scored (here synergy) |
| Synergy | Two drugs together working better than expected from each alone |
| Jackpot (broad) pair | A drug pair that synergizes in 20 or more of the 46 cell lines |
| Sweeping | Testing one pair in many lines to collect many hits from one discovery |
| Gaussian process (GP) | The model: predicts each experiment and how unsure it is |
| Kernel | The GP's rule for how similar two experiments are |
| Paired comparison | Comparing two strategies seed by seed, from identical starts |
| Wilcoxon signed-rank test | A test of whether paired differences lean positive; it does not assume a bell curve |
| p-value | The chance of a result this strong if there were truly no difference |
| Standard deviation (sd, ±) | The typical size of a spread |
| Power | The chance a test detects an improvement that really exists |
| Pre-registration | Fixing the score, seed count and test before seeing results |
| Pearson r | How well predictions line up with the truth (0 none, 1 perfect) |
| Coverage80 | How often the truth falls inside the model's 80% range (should be about 0.80) |
| Per-pair cap | A limit on how many lines one pair may be tested in |
