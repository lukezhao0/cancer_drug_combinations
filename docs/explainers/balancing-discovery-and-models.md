# Balancing real discoveries and good models: which fixes, and what they cost

> Beginner walkthrough, 2026-11-30. It explains which fixes we propose for the synergy scoreboard,
> why each one, what earlier research says about similar problems, and what different numbers of
> seeds would cost. It builds on [`synergy-endpoint-explained.md`](synergy-endpoint-explained.md)
> (the problems) and [`endpoint-experiments-results-explained.md`](endpoint-experiments-results-explained.md)
> (the overnight measurements). Every number here is from `runs/endpoint_exp/` (300 baseline campaigns)
> or from the cost section of [`m6-implementation-plan.md`](m6-implementation-plan.md). Code paths
> are relative to the code repo `~/projects/cancer_drug_combinations/`. "In the repo" means code that
> exists (with `file:line`). "PROPOSED" means a sketch that does not exist yet.
> HTML version: [`balancing-discovery-and-models.html`](balancing-discovery-and-models.html).

## 0. The one-page version

- **The tension.** We want strategies that make *scientifically useful* discoveries: many different
  drug pairs that reliably work together. Today's score rewards something easier: finding one pair
  that works and re-testing it in many cell lines. A clever model learns to do the easy thing.
- **Four fixes**, in order of importance:
  1. **Score: hits capped at 3 per drug pair** (a *scoring* rule). Repeats stop earning points.
  2. **Secondary score: confirmed hit pairs** (pairs that hit in at least 2 different lines).
  3. **Game rule: at most 5 cell lines per drug pair** (a *playing* rule). Strategies must spend
     their budget exploring instead of repeating.
  4. **Keep the model as it is.** It correctly learned that synergy belongs to the pair. We change
     what we *reward*, not what the model *believes*.
- **Earlier research agrees.**
  - Synergy is rare and depends on the cell line (Jaaks 2022).
  - Single synergy measurements replicate poorly between labs (Zhang 2023): a reason to ask for
    confirmation in more than one line.
  - The formal "search for rare positives" research rewards *diverse* discoveries with diminishing
    returns (Nguyen and Garnett 2023): the same idea as our cap of 3.
  - ML benchmarking work warns that a handful of random repeats gives unreliable conclusions
    (Agarwal 2021, Bouthillier 2021).
- **Seeds and cost.** With 10 seeds the test can only reliably detect an agent that is about
  **35–45% better**. More seeds don't have to cost more: running the three ablation variants on
  synergy only (an option the M6 plan already lists) pays for **20–40** synergy seeds of the main
  agent at today's planned cost (section 8).

## 1. The problem in one picture

### 1.1 Words we need

- A **drug pair** is two drugs given together. A **cell line** is a population of cancer cells grown
  in a dish; we have 46. One **experiment** = one drug pair tested on one cell line.
- **Synergy** (column `y_syn`, the *Bliss* score) measures how much better the pair works than
  expected from each drug alone. **Killing** (column `y_inh`, the *combination sensitivity score*,
  CSS) measures how much the pair kills the cells.
- A **hit** is an experiment in the top 5% of all 219,239 experiments we may choose from, for the
  outcome being scored. For synergy: Bliss ≥ 9.30.
- A **campaign** is one game. A **strategy** (also *selector*) starts from 32 free results (the
  **seed set**, chosen by the **seed** number), then picks 16 experiments per round for 20 rounds:
  320 in total. A **model** (here a *Gaussian process*, GP) predicts the untested experiments and
  says how sure it is.
- `bo_ucb` is our main baseline: it picks what the model predicts well *or* is unsure about. The
  future **agent** (a language model making the picks) must beat it.

### 1.2 Two goals that pull apart

```diagram: tension
 What science wants                         What the score "hits" rewards
 ------------------                         -----------------------------
 many DIFFERENT pairs that work      vs     as many top-5% experiments as possible
 each one CONFIRMED (not a fluke)           -> find one great pair, re-test it in 30 lines
 found by smart choices, not luck           -> one lucky early find decides the game
```

About 92 drug pairs synergize in 20 or more of the 46 cell lines ("jackpot" pairs). Once a
strategy finds one, re-testing it line after line (**sweeping**) yields 20–40 hits from one
discovery. Overnight we measured what this does:
- a strategy with **no model**, which only sweeps, scores 67% of `bo_ucb` on raw hits;
- raw hits cannot tell `bo_ucb` from the simpler `greedy`, even over 40 seeds (23 wins of 40).

> **Analogy.** A treasure hunt scored by "coins collected". A player who finds one chest and carries
> its coins out one by one ties with a player who finds ten different chests. If what you want are
> *chests*, count chests, or at least stop counting after a few coins per chest.

### 1.3 What "balance" means here

There are two ways to get this wrong:

- **Too loose** (raw hits): the score rewards sweeping, and good and bad strategies look alike.
- **Too strict** (for example, count only pairs, one point each): the score rewards testing one line
  each of hundreds of pairs. A single lucky line then counts as a "discovery", and `random` scores
  as well as `greedy`.

The fixes below sit between these: credit for **finding and confirming** a pair, no credit for
**repeating** it.

## 2. What earlier research says

We searched for work on similar data (large drug-combination screens) and similar approaches
(choosing experiments with a model, step by step). What each one tells us:

| Work | What it found | What we take from it |
|:--|:--|:--|
| NCI-ALMANAC (Holbeck et al. 2017, *Cancer Research*) | Our data: about 5,000 pairs of 104 drugs on the NCI-60 cell lines, scored for synergy against the Bliss expectation | Our source data; synergy measured as "better than independent action" |
| Jaaks et al. 2022, *Nature* | 2,025 pairs × 125 cell lines: only 5.2% of pair–line combinations synergize, and synergy depends strongly on the cell line and the dose | Synergy is rare, so a top-5% "hit" is a sensible target; confirming in more than one line matters |
| Zhang et al. 2023, *Communications Biology* | Between ALMANAC and another large screen, Bliss synergy for the same pair and line agrees poorly (r ≈ 0.12); the killing score (CSS) is more reproducible | A single synergy hit can be a fluke. Requiring 2 lines ("confirmed") is a cheap robustness check |
| Meyer et al. 2019, *Cell Systems* | Synergy has separate "potency" and "efficacy" sides; one number can hide which is which | Synergy alone is not the whole clinical story; report how many synergy hits also kill (section 5) |
| RECOVER (Bertin et al. 2023, *Cell Reports Methods*) | Step-by-step model-guided picking found 5–10× more highly synergistic pairs than random, testing about 5% of the space | Our setup is a recognized approach; success is counted in synergistic *pairs* |
| BATCHIE (Tosh et al. 2025, *Nature Communications*) | Bayesian, batch-by-batch screen design; prospectively found effective combinations after testing about 4% of 1.4 million experiments | Batch design with an uncertainty-aware model is the state of the art; again the unit is combinations |
| Wang et al. 2025, *Scientific Reports* ("A guide for active learning in synergistic drug discovery") | Found about 60% of synergistic pairs after exploring 10% of the space; cell features mattered more than drug encodings; batch size and exploration settings mattered a lot | Reported as "share of synergistic pairs found": close to our pair-based scores |
| Nguyen and Garnett 2023, AISTATS ("Nonmyopic multiclass active search with diminishing returns") | In "active search" (find as many rare positives as possible on a budget), they reward *diverse* finds with a utility of diminishing returns; this helps drug discovery | Our cap of 3 is a simple diminishing-returns utility: the 1st–3rd hit of a pair count, later ones count 0 |
| Agarwal et al. 2021, NeurIPS ("Statistical precipice") | Few random repeats per method give misleading conclusions; report intervals and robust summaries | Don't trust a 10-seed point estimate; report per-seed wins and intervals |
| Bouthillier et al. 2021, MLSys ("Accounting for variance in ML benchmarks") | Randomness from data and initialization changes benchmark rankings; suggests "probability that A beats B in one run" | Our "wins out of N seeds" is this criterion; seeds are the main noise source |

Two caveats:
- **We read abstracts and summaries, not full papers.** The numbers above come from those.
- **None of these papers uses our exact scoring.** RECOVER, BATCHIE and Wang et al. count
  synergistic pairs or enrichment over random; Nguyen and Garnett give the theory. No prior work we
  found pre-registers "hits capped per pair". The cap of 3 is our own choice, justified by the data
  in section 3.

## 3. Fix 1: score hits, but at most 3 per pair

### 3.1 The rule

Count hits as usual, but any one drug pair contributes at most 3.

```diagram: capscore
 pair P: hits in 30 lines   ->  counts 3
 pair Q: hits in 2 lines    ->  counts 2
 pair R: hit in 1 line      ->  counts 1          capped3 score = 3 + 2 + 1 = 6   (raw hits = 33)
```

```
# src/combo_agent/experiments/endpoint_metrics.py:79-88 (in the repo)
paid = rv[rv["round"] > 0].sort_values("round", kind="stable").head(budget)   # the 320 paid picks
hit = paid[paid[f"hit_{target}"].astype(bool)]
per_pair = hit.groupby(["drug_a", "drug_b"]).size()                           # hits per drug pair
"capped3": float(np.minimum(per_pair.to_numpy(), 3).sum()),                   # at most 3 each
```

### 3.2 Why 3 and not another number

We recomputed the score with several caps on all 300 saved campaigns (40 seeds for the main
baselines). A good score keeps `random` and the two "cheater" strategies low, tracks real discovery,
and can detect improvements:

| Cap per pair | `random` as % of `bo_ucb` ↓ | Best cheater as % ↓ | Agreement with truth ↑ | Chance to detect +20% at 40 seeds ↑ |
|:--|--:|--:|--:|--:|
| none (raw hits) | 15% | **67%** | **0.68** | 75–99% |
| 10 | 18% | 41% | 0.86 | 76–98% |
| 5 | 21% | 31% | 0.94 | 80–98% |
| **3** | 27% | **27%** | 0.93 | 79–97% |
| 2 | 33% | 33% | 0.90 | 84–96% |
| 1 (= distinct pairs) | 49% | 51% | 0.85 | 84–97% |

Reading the columns:
- **Best cheater as %.** The two cheaters use no model: a *sweeper* that re-tests pairs that already
  hit, and a *spreader* that tests one line each of many new pairs. Lower is better.
- **Agreement with truth.** How well the score ranks campaigns by the number of truly
  often-synergistic pairs they found (Spearman rank correlation with `real_pairs`, from the hidden
  data).
- **Chance to detect +20%.** The range covers four comparisons: against `greedy`, against `bo_qei`,
  and against two "no-skill agent" stand-ins.

What the table shows:
- **Caps of 2–5 form a plateau.** Three is in the middle of it, with the lowest cheater score. Since
  2 and 5 give nearly the same answers, the choice isn't fragile.
- **The two ends fail in opposite ways.** Cap 1 rewards thin spreading. Cap 10 and raw hits reward
  sweeping.

> **In plain words.** Three hits per pair says: "finding a pair and confirming it in a couple more
> lines is valuable; the 4th to 30th repeat is not". That matches the diminishing-returns idea of
> Nguyen and Garnett (section 2).

## 4. Fix 2: confirmed hit pairs as the secondary score

A pair counts as **confirmed** once it has hits in at least 2 different cell lines.

```
# src/combo_agent/experiments/endpoint_metrics.py:90 (in the repo)
"confirmed": float((per_pair >= 2).sum()),
```

| Property | Value (40 seeds) |
|:--|:--|
| `random` scores | 0.1 (a single lucky line never counts) |
| Best cheater as % of `bo_ucb` | 29% |
| Agreement with truth | 0.89 |
| Separation from `random` | the largest of any score |
| Typical value for `bo_ucb` | 16 (small numbers, so it is noisier) |

It is the easiest score to explain to a biologist: "combinations that worked in two different cell
lines". Zhang et al. 2023 give the scientific reason: a single Bliss measurement is shaky, and a
second line is a cheap replication. It is the secondary rather than the primary only because its
small values make it noisier.

## 5. An optional descriptive number: synergy that also kills

Synergy and killing are nearly unrelated in our data (rank correlation 0.06). 7% of synergy hits
come from pairs that barely kill (CSS below 0). This is already flagged at the data freeze, in
`src/combo_agent/data/freeze_pool.py`, as `syn_hit_low_kill`. Meyer et al. 2019 explain why: synergy
can mean "each drug works at a lower dose" without the combination killing more.

We **do not** propose changing the hit definition; that is a team decision. Reporting "confirmed
synergy pairs that also kill" next to the scores would show whether a strategy's synergy finds are
also therapeutically interesting.

```
# PROPOSED, would sit beside campaign_metrics in endpoint_metrics.py (does not exist yet)
useful = hit[hit["y_inh"] > 0].groupby(["drug_a", "drug_b"]).size()   # synergy hits whose CSS > 0
"confirmed_and_kills": float((useful >= 2).sum()),                     # confirmed pairs that also kill
```

## 6. Fix 3: a game rule of at most 5 lines per pair

### 6.1 A scoring rule versus a playing rule

The cap of 3 changes how a finished campaign is *counted*. It does not change what strategies
*do*: today's baselines don't know about the score, so they still sweep and waste those picks. A
**game rule** changes the menu: once a pair has been tested in 5 lines, its remaining lines can no
longer be picked.

```diagram: rules
 one jackpot pair found in round 3:
 no rule, raw hits    : tested in 30 lines -> 30 points, 30 picks spent
 no rule, capped3     : tested in 30 lines ->  3 points, 30 picks spent (27 wasted)
 rule 5 + capped3     : tested in  5 lines ->  3 points,  5 picks spent, 25 picks free to explore
```

### 6.2 Evidence (10 seeds, the same `bo_ucb` with and without the rule)

| Score | `bo_ucb` | `bo_ucb` with the 5-line rule | Seeds where the rule wins |
|:--|--:|--:|--:|
| capped3 | 61.2 | **85.7** | – |
| distinct hit pairs | 31.8 | **46.1** | 9 of 10 |
| confirmed hit pairs | 17.5 | **23.7** | 9 of 10 |
| raw hits (spread across seeds) | 118 ± 67 | 99 ± **37** | – |

The rule makes the *same* strategy discover about 45% more different pairs. It also makes campaigns
less dependent on luck, because no single jackpot can take over a campaign.

### 6.3 Why 5 lines when the score counts 3

- **Room to confirm.** Five lines give a pair room to show its 3 scoring hits, even if a line or two
  misses, but stop the 30-line sweep.
- **A realistic lab policy.** A real lab would confirm a promising combination in a few cell lines
  and then move on, not test it in every line first.
- **Not tuned.** Five was set before the run. We have not tried other values of the rule.

### 6.4 How it would be built

In experiment 5 the rule lived inside two special strategies:

```
# src/combo_agent/selectors/experimental.py:221-228 (in the repo)
code, allowance = _allowance(ctx, self.cap)          # picks left per pair under the cap
ucb = ctx.pred.ucb(target, self.beta)
open_row = allowance[code] > 0
masked = np.where(open_row, ucb, -np.inf)            # capped pairs can no longer be picked
```

As a game rule it must apply to **every** strategy, the agent included. So it belongs where the
runner builds the menu each round, plus a check where picks are revealed:

```
# PROPOSED, src/combo_agent/eval/runner.py near line 183 (does not exist yet)
cand = oracle.candidate_frame()
cand = drop_capped_pairs(cand, oracle.history(), cap=spec.pair_cap)     # menu: pairs under 5 lines
...
# PROPOSED, in the oracle's reveal: refuse a batch that would take any pair past the cap
```

Every strategy then plays the same game. Three things to settle with it:
- **Within one batch** a strategy could still pick several lines of one pair at once. The reveal
  check closes that gap.
- **The agent's shortlist** already limits itself to 10 lines per pair
  (`selectors/agent/config.py:68`, `shortlist_max_lines_per_pair`). Under the rule, that limit would
  simply follow the rule.
- **The rule was only tested on synergy.** Killing depends much more on the cell line, so we would
  apply the rule to synergy campaigns only, unless a killing test shows it is harmless.

### 6.5 The cost of the rule

It changes the game for everyone, so the baseline grid has to be rerun under it: 5 strategies ×
10 seeds of synergy, about 2 hours with 4 workers. That costs **$0**, because baselines use no
language model. A capped campaign still makes 320 picks, so the agent's cost per campaign doesn't
change.

## 7. Fix 4: keep the model, change the incentives

The tempting alternative is to change the model so it sweeps less. We tested the opposite
direction: extra kernel terms that model "this pair synergizes everywhere" (experiment 3, the
**kernel** being the model's rule for how alike two experiments are).
- Prediction barely improved: correlation r 0.185 against 0.171.
- In campaigns the variant **swept harder**: +30 raw hits, but −4.8 distinct pairs.

```diagram: modelvsrules
 the model's belief   : "synergy belongs to the pair"      (correct: it matches the data)
 raw hits as reward   : belief -> sweep the pair            -> more hits, fewer discoveries
 capped score + rule  : belief -> confirm in a few lines,   -> fewer repeats, more discoveries
                                  then look for the next pair
```

The model's belief is right. Synergy really does follow the pair: 82 of the 92 jackpot pairs are
also broad under a second synergy score, ZIP (from the earlier walkthrough). Sweeping is a
*sensible* response to a *bad reward*. So we fix the reward and the rules, and leave the model
alone. Recommendation: **keep today's kernel.** If the 5-line rule is adopted, the variant's
"finds jackpots 3 rounds sooner" could become useful, and is worth retesting then.

## 8. Seeds and cost

### 8.1 What 10 seeds can and cannot detect

A **seed** fixes the 32 starting results. Running both strategies on the same seeds and comparing
seed by seed is a **paired** comparison, tested with a **Wilcoxon signed-rank test** (does the
difference lean positive more than luck explains?). **Power** is the chance the test detects an
improvement that is really there; 80% is the usual target. The **minimum detectable effect** is the
smallest true improvement detected with 80% power.

We simulated it from the real seed-to-seed differences:

| Score | Comparison | Detectable at 10 seeds | at 15 | at 20 | at 30 | at 40 |
|:--|:--|--:|--:|--:|--:|--:|
| capped3 | `bo_ucb` vs `bo_qei` (40 seeds of noise) | 35% | 30% | 25% | 20% | 15% |
| capped3 | `bo_ucb` vs no-skill agent stand-ins | 35–40% | 30% | 20–25% | 20% | 15–20% |
| capped3 | `bo_ucb` vs `greedy` (40 seeds of noise) | 45% | 35% | 30% | 25% | 20% |
| capped3 | under the 5-line rule, `bo_ucb` vs `greedy` (10 seeds of noise) | 35% | 30% | 25% | 25% | 20% |
| confirmed | `bo_ucb` vs the stand-ins | 30–40% | 25–30% | 20–30% | 15–25% | 15–25% |

```diagram: mde
 smallest improvement reliably (80%) detected, capped3, typical comparison
 10 seeds  ████████████████████  ~35-45%
 15 seeds  ███████████████       ~30-35%
 20 seeds  ████████████          ~25-30%
 30 seeds  ██████████            ~20-25%
 40 seeds  ████████              ~15-20%
```

How to read it:
- **At 10 seeds**, a strong test needs the agent to be about **35–45% better** than `bo_ucb` on
  capped3. A truly 20% better agent would be detected only about 30–55% of the time.
- **The 5-line rule lowers the noise somewhat.** On the same 10 seeds, the spread relative to the
  average fell from 0.59 to 0.43 for capped3. That is worth about one step in the table: 10 seeds
  under the rule behave roughly like 15 without it. This rests on 10 seeds and one pair of
  strategies, so treat it as a hint.

### 8.2 What seeds cost

Baseline seeds cost nothing but computer time (about 8 minutes per campaign, 4 at a time). Agent
seeds cost money for the language model. The M6 plan's estimates (not yet measured; the 3-seed pilot
will replace them) are:
- **reported model (hydrogen):** about $10.50–13.50 per campaign, hard cap $25;
- **development model (flash-lite):** about $2.50–3.50, hard cap $6.

The planned reported grid has **4 agent variants**:
- `agent`, the main one;
- three **ablations**, versions with one part removed to see what it contributes: `agent_no_lit`,
  `agent_single_hyp` and `agent_masked`.

Each runs on **2 outcomes** (synergy and killing).

| Synergy seeds (N) | **Layout A**: everything × N (today's layout) | | **Layout B**: main synergy × N; main killing × 10; ablations synergy-only × 10 | |
|:--|:--|:--|:--|:--|
| | campaigns | expected cost (cap) | campaigns | expected cost (cap) |
| **10 (today)** | 80 | **$840–1,080** ($2,000) | 50 | $525–675 ($1,250) |
| 15 | 120 | $1,260–1,620 ($3,000) | 55 | $580–745 ($1,375) |
| 20 | 160 | $1,680–2,160 ($4,000) | 60 | $630–810 ($1,500) |
| 25 | 200 | $2,100–2,700 ($5,000) | 65 | $685–880 ($1,625) |
| 30 | 240 | $2,520–3,240 ($6,000) | 70 | $735–945 ($1,750) |
| 40 | 320 | $3,360–4,320 ($8,000) | 80 | **$840–1,080** ($2,000) |

The expected cost is campaigns × $10.50–13.50. The cap in brackets is campaigns × $25, the most it
could cost if every campaign hit its limit.

```diagram: cost
 expected cost (hydrogen), $ thousands
            Layout A (all x N)          Layout B (main synergy x N)
 N = 10     ██ 0.84-1.08                █▍ 0.53-0.68
 N = 20     ████ 1.68-2.16              █▋ 0.63-0.81
 N = 30     ██████ 2.52-3.24            █▉ 0.74-0.95
 N = 40     ████████ 3.36-4.32          ██ 0.84-1.08
```

Three facts:
1. **Seeds are not what makes it expensive; the layout is.** Layout A multiplies every new seed by 8
   campaigns (4 variants × 2 outcomes). Layout B adds 1 campaign per seed.
2. **Layout B at 40 seeds costs the same as today's plan at 10** ($840–1,080). Today's money already
   buys a 4× stronger main comparison if it is spent there.
3. **Each extra main-synergy seed costs $10.50–13.50.** Going from 10 to 20 adds about $105–135.

Layout B gives up two things:
- **Ablations stay at 10 seeds.** Each one can only reliably show large effects (about 35–45%), so
  they are reported as descriptive ("which part seems to matter"), not as confirmed findings.
- **Killing for the main agent stays at 10 seeds.** Killing is far less noisy (spread ±12 against
  ±50 for synergy), so 10 seeds are enough there. This is the M6 plan's own suggestion ("run the
  three ablations on synergy only"; `m6-implementation-plan.md`, cost section).

### 8.3 If you want to stay at 10 seeds: a two-stage plan

If the budget must start at 10, a **two-stage design**, written down in advance, keeps the cost down
when the agent is not better:

```diagram: twostage
 stage 1: 10 synergy seeds (main agent)
     |-- agent's capped3 is not above bo_ucb on average  -> STOP: report "no improvement" (cost: 10 seeds)
     '-- otherwise                                       -> stage 2: +10 to +20 seeds, then ONE final test on all
```

Why it is statistically safe: stopping early *only for failure* never makes a false "agent is
better" more likely. The final test, on all seeds, keeps the usual 5% false-positive rate. The rules
(when to stop, how many seeds to add) must be fixed before stage 1. You cannot add seeds just
because the result is "almost significant": that is the kind of tuning pre-registration exists to
prevent.

| Outcome of stage 1 | Seeds used | Main-synergy cost |
|:--|--:|--:|
| Agent not ahead → stop | 10 | $105–135 |
| Agent ahead → continue to 20 | 20 | $210–270 |
| Agent ahead → continue to 30 | 30 | $315–405 |

### 8.4 Cheaper levers that don't touch the seed count

- **Run the cost pilot first.** The per-campaign costs above are estimates. The 3-seed flash-lite
  pilot and one hydrogen calibration campaign will measure them. If hydrogen comes in at $8 instead of
  $12, every row above drops by a third.
- **Use the 5-line rule.** It lowers the noise somewhat (section 8.1), so each seed is worth more.
- **Choose the model.** The pre-agreed plan reports with hydrogen and develops with flash-lite.
  Reporting with flash-lite would cost about a quarter as much, but it is a different (weaker) agent,
  so this is a scientific choice for the team, not a cost trick.

## 9. The recommended package, and the order of work

```diagram: package
 1. scoring : primary = hits capped at 3 per pair; secondary = confirmed hit pairs
              descriptive = raw hits, distinct pairs, confirmed pairs that also kill
 2. rule    : synergy campaigns may test a pair in at most 5 lines (all strategies)
 3. model   : unchanged (today's synergy kernel)
 4. seeds   : main agent synergy 20-40 (layout B) or two-stage 10 -> 20/30; killing 10; ablations 10
```

Order of work. None of steps 1–3 costs money.

1. **Build the rule into the runner and oracle** (section 6.4), with tests: every strategy, menu and
   reveal both enforced.
2. **Rerun the baseline grid under the rule** (synergy, about 2 hours, $0). Repeat the power
   simulation on it; it will say how many seeds the capped game needs.
3. **Write the pre-registration**:
   - the primary and secondary scores;
   - the rule;
   - the seed count, or the two-stage plan;
   - the test (one-sided paired Wilcoxon);
   - what gets reported (per-seed wins, intervals).
4. **Run the M6 pilot** (3 seeds, flash-lite, about $40 cap) to measure real cost per campaign.
5. **Fix the seed count from the measured cost**, then run the reported grid.

All of this is decided from baseline data and cost alone. Nothing is tuned on agent results.

## 10. What we are not sure about

- **Several numbers rest on 10 seeds:** the rule's effect, the stand-in agents and the kernel
  variant. Their directions are clear (9 of 10 seeds for the rule), but their sizes are rough. The
  rerun in step 2 gives 10 more seeds under the rule for free, and more can be added.
- **We never tested a cheater built for the capped score.** That cheater would test each hit pair in
  exactly 3 lines and then move on. That may be legitimate behaviour ("confirm, then explore"), but it
  hasn't been measured. Under the 5-line rule it is partly built in anyway.
- **"Agreement with truth" uses a pair-based truth measure.** It naturally favours pair-based scores
  somewhat. The cheater and `random` tests do not have this bias.
- **The literature check was light.** We read abstracts and summaries, and found no prior work that
  pre-registers a per-pair cap.
- **All costs are pre-pilot estimates.**

## 11. Sources

- Holbeck et al. 2017, NCI-ALMANAC, *Cancer Research*: [PMC5499996](https://pmc.ncbi.nlm.nih.gov/articles/PMC5499996)
- Jaaks et al. 2022, "Effective drug combinations in breast, colon and pancreatic cancer cells", *Nature*: [PMC8891012](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8891012/)
- Zhang et al. 2023, synergy reproducibility across studies, *Communications Biology*: [s42003-023-04783-5](https://www.nature.com/articles/s42003-023-04783-5.pdf)
- Meyer et al. 2019, "Quantifying drug combination synergy along potency and efficacy axes", *Cell Systems*: [PubMed 30797775](https://pubmed.ncbi.nlm.nih.gov/30797775/)
- Bertin et al. 2023, RECOVER, *Cell Reports Methods*: [PMC10626197](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10626197/)
- Tosh et al. 2025, BATCHIE, *Nature Communications*: [bioRxiv preprint](https://www.biorxiv.org/content/10.1101/2023.12.18.572245.full.pdf), [NCI summary](https://www.cancer.gov/about-nci/organization/cbiit/news-events/news/2025/machine-learning-model-batchie-helps-discover-effective-drug-combinations)
- Wang et al. 2025, "A guide for active learning in synergistic drug discovery", *Scientific Reports*: [bioRxiv preprint](https://www.biorxiv.org/content/10.1101/2024.09.13.612819.full.pdf)
- Nguyen and Garnett 2023, "Nonmyopic multiclass active search with diminishing returns for diverse discovery", AISTATS: [arXiv 2202.03593](https://arxiv.org/abs/2202.03593)
- Agarwal et al. 2021, "Deep reinforcement learning at the edge of the statistical precipice", NeurIPS: [arXiv 2108.13264](https://arxiv.org/abs/2108.13264)
- Bouthillier et al. 2021, "Accounting for variance in machine learning benchmarks", MLSys: [arXiv 2103.03098](https://arxiv.org/abs/2103.03098)

## 12. Glossary

| Term | Meaning |
|:--|:--|
| Ablation | A version of the agent with one part removed, to see what that part contributes |
| Active search | Choosing experiments step by step to find as many rare positives as possible on a budget |
| Bliss score | Synergy measure: how much better a pair works than expected if the drugs acted independently |
| Campaign | One game: one strategy, one seed, 320 paid experiments |
| Capped3 | Hits, with at most 3 counted per drug pair |
| Confirmed hit pair | A pair with hits in at least 2 different cell lines |
| CSS | Combination sensitivity score: how much the pair kills the cells |
| Diminishing returns | Each extra find of the same kind is worth less than the one before |
| Game rule (per-pair cap) | A limit on how many cell lines one pair may be tested in |
| Gaussian process (GP) | The model: predicts each experiment and how unsure it is |
| Hit | A result in the top 5% of all choosable experiments for the outcome scored |
| Kernel | The model's rule for how alike two experiments are |
| Minimum detectable effect | The smallest true improvement the test catches 80% of the time |
| Paired comparison | Comparing two strategies seed by seed from identical starts |
| Power | The chance a test detects an improvement that really exists |
| Pre-registration | Fixing scores, seed count and test before seeing results |
| Seed | The number that fixes a campaign's 32 starting results |
| Sweeping | Re-testing one pair in many lines to collect many hits from one discovery |
| Wilcoxon signed-rank test | A test of whether paired differences lean positive, without assuming a bell curve |
