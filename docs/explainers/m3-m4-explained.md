# M3 and M4 explained from zero: the predictor and the players

*Written 2026-11-23 for anyone joining the project with no background in machine learning or
biology. It follows on from [m2-explained.md](m2-explained.md) (the simulated lab). Every M3 number
comes from `artifacts/m3/m3_report.md` in the code repo. M4 has been **built and tested on a
made-up toy world, but not yet run on the real data**, so this document has **no M4 results**. It
explains what M4 will measure, and why.*

Technical notes: [m3-response-model.md](m3-response-model.md), [m4-baselines.md](m4-baselines.md).

---

## 0. The one-paragraph version

M2 built a game. A huge table of real cancer-drug experiments is hidden, and a player may uncover
only 320 of the ~219,000 squares, in rounds of 16, trying to find as many "hits" (strong results)
as it can. **M3 builds a predictor**: a program that looks at the squares uncovered so far and
guesses what is under every other square, together with **how sure it is**. **M4 builds the simple,
non-AI players** that use those guesses in different ways, plus the scoreboard that compares them
fairly. These players are the bar the AI agent must beat later. M4 also asks one make-or-break
question: **does the predictor help at all?** A player that follows it should find more hits than
one that picks at random. If it doesn't, the predictor has to be fixed before any AI work.

---

## 1. A 60-second recap of the game (from M2)

```
 The pool: 219,239 experiments a player may choose      Each experiment = a "triplet"
 ┌──────────────────────────────────────────────┐
 │ ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░ │       drug A + drug B  on  a cell line
 │ ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░ │     (cancer cells grown in a dish)
 │ ░░░░░░░░ ... every square's answer hidden ... │
 └──────────────────────────────────────────────┘       Two answers under each square:
   about 1 square in 20 is a "hit"                       • synergy: better together than
                                                           expected from each drug alone
 Rules: 32 squares revealed free at the start            • killing: how well the pair stops
        then 20 rounds × 16 = 320 paid reveals             the cells growing
        no repeats; 11 cell lines are off limits
        the whole contest is replayed with 10 different free starting sets ("seeds")
```

A **hit** is an experiment in the top 5% for that outcome: synergy (Bliss score) ≥ 9.30, or
killing (CSS score) ≥ 62.95. Since 5% of squares are hits, **a player that picks at random expects
about 16 hits in 320**. Everything in M3 and M4 is about doing better than that.

---

## 2. Where M3 and M4 sit

```
  M1 ✅            M2 ✅              M3 ✅               M4 🟨               M5–M7         M8
┌──────────┐   ┌──────────────┐   ┌───────────────┐   ┌────────────────┐   ┌──────────┐   ┌────────┐
│ answer   │──►│ the lab +    │──►│ THE PREDICTOR │──►│ THE SIMPLE     │──►│ AI agent │──►│contest │
│ key      │   │ the rules    │   │ "what's under │   │ PLAYERS +      │   │ (reads   │   │results │
│          │   │              │   │ each square,  │   │ scoreboard     │   │ papers,  │   │        │
│          │   │              │   │ how sure?"    │   │ (built, not    │   │ uses M3) │   │        │
│          │   │              │   │               │   │ yet run)       │   │          │   │        │
└──────────┘   └──────────────┘   └───────────────┘   └────────────────┘   └──────────┘   └────────┘
```

In the sports-league picture from M2: M1 built the stadium and M2 hired the referee. **M3 builds the
scouting report** that every team gets. **M4 fields the "ordinary" teams** and sets up the league
table. The AI agent (later) is the new team whose claim to fame we want to test.

**Why build ordinary teams before the AI one?** A claim like "our AI finds 30 hits" means nothing on
its own. Is 30 good? Random gets about 16, but a simple maths method might get 35. You can only
judge the AI against strong, honest opponents, so those must exist, and be trustworthy, first.

---

# Part A: M3, the predictor

## 3. Why we need a predictor at all

With 320 reveals out of 219,239 squares, a player can uncover only **0.15%** of the board. To choose
well it needs a **guess for every square it hasn't uncovered**. Nobody can write those guesses by
hand for 219,000 squares, so we build a program that **learns them from the squares already
uncovered**. That is what "machine learning" means here:

```
 learn from examples            →         guess new cases
 ┌──────────────────────────┐            ┌────────────────────────────────┐
 │ drug pair X on line Q → 5│            │ drug pair X on line R →  ?  ≈ 6│
 │ drug pair Y on line Q →40│  pattern   │ drug pair Z on line Q →  ?  ≈38│
 │ drug pair X on line R → 7│ ─────────► │ ... 219,000 more ...           │
 │ ... (32 to 352 examples) │            └────────────────────────────────┘
 └──────────────────────────┘
```

**Analogy.** An estate agent who has seen a few hundred house sales can guess the price of a house
they've never seen, from its size, location and age. They'll be confident about a normal house in a
familiar street, and much less sure about a castle. **Our predictor does the same for experiments,
and it must also say how sure it is.** Section 6 explains why that second part matters so much.

**Why one predictor shared by everybody?** Every M4 player and the later AI agent all use **the same
predictor** (design §6). So if one player beats another, the reason is **how it chose**, not that it
had a better crystal ball. That keeps the contest fair.

## 4. Step 1: turning an experiment into numbers ("features")

A computer can't learn from the word "paclitaxel". It needs numbers. So each drug and each cell line
is described by a long list of numbers called **features**.

```
 DRUG  → about 2,000 yes/no facts                 CELL LINE → about 1,000 numbers
 ┌──────────────────────────────────────┐         ┌──────────────────────────────────────────┐
 │ chemical "fingerprint": 2,048 bits,  │         │ activity of the 1,000 most variable      │
 │   one per small structural piece     │         │   genes (how "switched on" each one is)  │
 │   (does the molecule contain a ring  │         │ 24 common cancer mutations (yes/no)      │
 │   like this? yes=1 / no=0)           │         │ 31 genes with extra/missing copies       │
 │ which genes it targets (yes/no each) │         │ tissue type (lung, breast, brain …)      │
 │ how it acts (blocks, activates, …)   │         │                                          │
 └──────────────────────────────────────┘         └──────────────────────────────────────────┘
```

**Why these features?** They are what a biologist would reach for. Two drugs with similar shapes
often behave similarly. Two drugs that hit the same target often do too. Cell lines with the same
mutation often respond alike. Features let the predictor carry what it learned about one drug or one
cell line over to similar ones it hasn't seen.

**One trick: the order of the two drugs must not matter.** "Drug A + drug B" is the same experiment
as "drug B + drug A". So instead of writing the two drugs side by side, the pair is described by
their **sum** and their **product**:

```
   pair description = [ f(A) + f(B) ,  f(A) × f(B) ]    then   + cell-line description

   3 + 5 = 5 + 3        3 × 5 = 5 × 3      → swapping A and B changes nothing
```

The **sum** says what the two drugs have between them. The **product** is 1 only where *both*
drugs have a feature, which is a natural way to spot "both drugs hit the same pathway". A test
checks that swapping the drugs changes the prediction by **exactly 0**.

In total one experiment is described by **3,319 numbers** (2,253 for the pair + 1,066 for the cell
line). There is also a smaller "compact" version (412 numbers, made by squeezing the long lists
into short summaries) for quick trials. The full version predicted better in almost every test, so
it is the default.

## 5. Step 2: the learning machine (a small neural network)

A **neural network** is a function with many adjustable knobs. Numbers go in, they are mixed and
reshaped through a couple of layers, and two numbers come out: predicted synergy and predicted
killing.

```
   3,319 input numbers          layer 1          layer 2          outputs
   (the experiment)           (256 units)      (256 units)
        ●  ──────────────────►   ○  ─────────►   ○  ─────────►   predicted synergy
        ●  ─ every arrow is ─►   ○  ─────────►   ○  ─────────►   predicted killing
        ●     a "knob"           ○               ○
        ⋮      (a weight)        ⋮               ⋮
```

**Training** means: show it the uncovered experiments, compare its guesses with the true answers,
and nudge every knob slightly in the direction that makes the error smaller. Repeat many times.

**The big danger: memorising instead of learning.** With only 32 to 352 examples and hundreds of
thousands of knobs, a network can simply memorise its examples. It is then perfect on them and
useless on anything new, like a student who memorised last year's answers. This is called
**overfitting**. The defence:

```
  the uncovered experiments
  ┌─────────────────────────────── 80% ───────────────────────────────┬──── 20% ────┐
  │ train on these                                                    │ hold back,  │
  │                                                                   │ only CHECK  │
  └───────────────────────────────────────────────────────────────────┴─────────────┘

  error ▲
        │╲   error on the 80% (keeps falling: memorising)
        │ ╲___________________
        │  ╲    ___________ error on the held-back 20%
        │   ╲__╱    ↑
        │           stop here ("early stopping"): the point where it stopped LEARNING
        └──────────────────────────────────────────► training time
```

We train until the error on the held-back 20% stops improving, then stop. It's like checking a
student on practice questions they haven't seen: when their score on those stops rising, more
cramming isn't helping.

## 6. Step 3: "how sure are you?" (uncertainty), and why it is the heart of M3

### 6.1 Why a guess alone is not enough

Imagine two untested experiments:

```
   experiment P:  predicted killing 60,  and we've seen many similar ones  → "probably ~60"
   experiment Q:  predicted killing 55,  but nothing like it has been seen → "could be 10, could be 100"
```

A player that only looks at the guess picks P. But Q might be a hidden goldmine, and testing it
**teaches us something new** whatever the answer. This is the central dilemma of the whole project:

| | **Exploit** | **Explore** |
|:--|:--|:--|
| Meaning | go where you already expect hits | try places you know little about |
| Restaurant analogy | order your usual favourite | try the new place down the road |
| Risk | you never discover anything better | you waste a meal on a bad restaurant |

You can only balance the two if the predictor tells you **how unsure it is about each square**. So
the predictor must produce, for every experiment, a **mean** (best guess) and a **spread**
(uncertainty, written "std" for standard deviation).

### 6.2 How we get uncertainty: a committee of five

```
   the same history, each member trained on a different random 80%
        │            │            │            │            │
        ▼            ▼            ▼            ▼            ▼
   network 1    network 2    network 3    network 4    network 5
     says 58      says 61      says 60      says 59      says 62     → agree   → SURE   (P)
     says 20      says 90      says 45      says 70      says 35     → disagree → UNSURE (Q)
```

We train **five** networks, each from a different random start and on a different 80% of the data.
This is called an **ensemble**. Where the data pin the answer down, all five agree. Where the data
say little, each fills the gap its own way and they disagree. **Their disagreement measures "we
haven't seen enough here."**

**Analogy:** ask five doctors who trained at different hospitals. If they all give the same
diagnosis, you trust it. If they all say something different, the case is unusual.

### 6.3 The second kind of uncertainty: the measurement itself is noisy

Even a perfect predictor can't be exact, because the lab measurement wobbles. Run the *same*
experiment twice and you get different numbers. M1 found that for synergy, repeated measurements of
the same experiment agree only weakly (correlation 0.21). So the total spread has two parts:

```
   total spread  =  √( disagreement² + noise² )

   disagreement: "we haven't seen enough of this kind of experiment" (shrinks as data grows)
   noise:        "even the lab can't measure this precisely"         (doesn't shrink)
```

### 6.4 A problem we hit, and how we fixed it

**The plan's original method:** let each network also output its *own* estimate of the noise for
each experiment.

**What went wrong:** with so few examples, each network memorised them, became sure its errors were
tiny, and reported almost no noise. It was **confident and wrong**, the worst combination for a
player deciding where to explore. On a test problem with a known answer, the score that measures
"honest uncertainty" got **about 85 points worse** (from −0.1 to 84; lower is better) even while the
ordinary error kept improving.

**The fix:** measure each network's noise **on the 20% it never trained on**. Errors on unseen data
can't be memorised away, so they're honest.

**A second refinement:** synergy and killing values are "heavy-tailed": most values are modest, and
a few are enormous. The usual recipe turns errors into a spread by averaging their *squares*, so a
handful of huge misses dominate and inflate every spread. Instead we take the error that **80% of
held-back errors fall below** (the 80th percentile) and convert it to a spread. For a bell curve,
80% of values lie within 1.2816 spreads of the middle, hence the division by 1.2816 in the code. On
a perfect bell curve the two recipes agree. With the squared-error recipe, spreads were a bit too
wide (91% coverage, see below); with the 80th percentile they landed at 87%.

## 7. Step 4: checking the predictor honestly

We trained the predictor on **random** sets of 32, 96 and 320 experiments, the amounts a player
actually has during a contest. Then we tested it on experiments it hadn't seen, repeating 5 times
and averaging. (This checking code is allowed to read the hidden answers, because it's marking the
predictor, not playing the game.)

### 7.1 The four report-card scores, in plain words

| Score | Question it answers | Good value |
|:--|:--|:--|
| **r** (correlation) | Do the guesses go up and down with the truth? | 0 = no relation, 1 = perfect |
| **Coverage** | When it says "80% sure the answer is in this range", is the answer actually in the range 80% of the time? | about 0.8 (the gate allowed 0.7–0.9) |
| **Enrichment** | Of its top 1% picks, how many more are hits than random picks would be? | 1× = no better than random |
| **RMSE ratio** | Are its guesses closer to the truth than always guessing the average? | below 1 = better than the average |

**Why coverage matters most for M4.** Players that explore trust the spread. A predictor that says
"±5" when the truth is "±50" sends them to the wrong places. Coverage is the test of whether the
predictor is **honest about what it doesn't know**.

### 7.2 Results (full features)

| Experiments learned from | Synergy r | Synergy enrichment | Killing r | Killing enrichment | Coverage (syn / kill) |
|--:|--:|--:|--:|--:|--:|
| 32 | 0.04 | 1.9× | 0.20 | 4.7× | 0.89 / 0.84 |
| 96 | 0.04 | 1.8× | 0.34 | 5.4× | 0.84 / 0.89 |
| 320 | 0.13 | 2.7× | 0.51 | 7.3× | 0.88 / 0.90 |
| *175,391 (sanity check)* | *0.71* | *17.2×* | *0.90* | *19.2×* | *0.88 / 0.89* |

```
 How well the guesses track the truth (r), by amount of data
                 0        0.25       0.5       0.75       1.0
 killing   32   ████▏                                        0.20
           96   ██████▉                                      0.34
          320   ██████████▎                                  0.51
       175,391  ██████████████████                           0.90
 synergy   32   ▊                                            0.04
           96   ▊                                            0.04
          320   ██▌                                          0.13
       175,391  ██████████████▎                              0.71
```

### 7.3 What it means

- **Killing is learnable from little data.** After 320 experiments, the predictor's top-1% picks
  are killing hits **7.3 times as often** as random picks. This is mostly learning "which drugs and
  which cell lines are generally potent".
- **Synergy is hard with little data.** The correlation is only 0.04–0.13, and its exact guesses
  are slightly *worse* than just guessing the average (RMSE ratio 1.09–1.14). Yet its **ranking**
  still helps a bit: its top 1% are synergy hits 1.8–2.7× as often as random picks, and players
  mostly use the ranking.
- **It's the data, not the model.** Given 175,391 examples, the same model reaches r = 0.71 for
  synergy. The problem is that 320 noisy synergy measurements carry very little information, since
  even repeated lab measurements agree only weakly (0.21).
- **This is exactly where the AI agent could help.** If numbers alone can't predict synergy from
  320 experiments, knowledge from scientific papers ("these two drugs block the same escape route")
  is the obvious extra source. The benchmark is set up to show whether it does.
- **The spreads are honest.** Coverage is 0.84–0.90 at every data size. One value, killing at 320
  with full features, is 0.902: just over the 0.9 edge of the gate band (0.88–0.89 on the sanity
  split, where the gate was checked). Worth watching, not alarming.

### 7.4 The other gate checks

| Check | Result | Why it was required |
|:--|:--|:--|
| Swap drug A and drug B | prediction changes by exactly 0 | the same experiment must get the same answer |
| Retrain + score all ~219,000 squares | 11.5 s (full), 3.7 s (compact) | the predictor is retrained every round, in hundreds of contests; the limit was 60 s |

**How it's that fast (an exact shortcut, not an approximation).** Scoring 219,000 experiments × 3,319
numbers would need a ~5 GB table. But the first layer just adds up "pair part" + "cell-line part".
So we compute it once for each of the 4,939 drug pairs and once for each of the 57 cell lines, and
add the two pieces per experiment. A test confirms the shortcut gives the same answer as the slow
way.

## 8. The warning M3 handed to M4: "line sweeps"

We tried the most popular exploring strategy (UCB, explained in §11) on the predictor straight after
the 32 free experiments. It picked 16 experiments from **only 3 drug pairs**, testing the same few
pairs on many cell lines.

```
   what it picked (16 experiments)            why
   pair 1 ■■■■■■ (6 cell lines)             with only 32 examples, a few pairs look wildly
   pair 2 ■■■■■  (5 cell lines)             uncertain (spread ≥ 92 vs a typical 25). UCB loves
   pair 3 ■■■■■  (5 cell lines)             uncertainty, so all 16 picks pile onto them.
```

(The exact split across the 3 pairs above is illustrative. What was measured: 16 picks, 3 pairs,
spread made up 76% of the top scores. That batch found 3 hits where random would expect 0.8, but
it's a narrow bet. If those pairs turn out dull, a whole round is wasted.) **This is why M4's main
player adds a "variety rule"** (§11.2).

---

# Part B: M4, the players and the scoreboard

## 9. Why "baselines"?

A **baseline** is a simple, well-understood method you compare against. M4 has three jobs:

1. **Set the bar** the AI agent must beat. Without it, "the agent found 25 hits" is uninterpretable.
2. **Test the predictor in action.** M3 checked the predictor on random data. M4 checks whether
   *following* it finds more hits, which is what matters.
3. **Build the scoreboard** (metrics and statistics) once, so the agent is scored by exactly the
   same code later.

**The make-or-break gate:** *"`bo_ucb` beats `random` on hits at 320."* If the best predictor-guided
player can't beat coin-flipping, the predictor isn't giving useful guidance, and adding an AI on
top would be building on sand.

## 10. One contest ("campaign"), step by step

```
 ┌── round 0 ── the 32 free seed experiments are revealed
 │
 ├── round 1 ─┐
 │            │ 1. RETRAIN the predictor on everything revealed so far  (random skips this)
 │            │ 2. PREDICT all ~219,000 untested experiments: best guess + spread
 │            │ 3. the PLAYER picks 16 using its rule
 │            │ 4. the ORACLE reveals those 16 answers (budget 320 → 304)
 │            └ 5. count hits so far
 ├── round 2 … same loop, now with 48 revealed results
 ⋮
 └── round 20 … budget reaches 0

 output: a DISCOVERY CURVE — hits found so far, after every round
```

**Why retrain from scratch every round?** Every new batch of answers changes what's known.
Retraining from scratch, with a fixed seed (`seed × 1000 + round`), also makes every contest exactly
reproducible.

**The full grid:** 5 players × 2 targets (chasing synergy hits, or chasing killing hits) × 10 seed
sets = **100 contests**. Each player, on each seed, starts from the same 32 free experiments.

## 11. The five players

| Player | Rule for picking 16 | Restaurant analogy | Why include it |
|:--|:--|:--|:--|
| `random` | pick uniformly at random | throw a dart at the map | the floor: ~16 hits expected; anything useful must beat it |
| `greedy` | the 16 highest best-guesses | always order the top-rated dish | pure exploit; shows the cost of never exploring |
| `uncertainty` | the 16 highest spreads | always try what you know least about | pure explore; the classic "active learning" method |
| `bo_ucb` | highest best-guess + 2 × spread, **with a variety rule** | try what's either probably great or possibly great | the main numbers-only opponent |
| `bo_qei` | the 16 that, *as a group*, most raise the best result | plan a tasting menu, not 16 copies of one dish | the other textbook batch method |

"BO" stands for **Bayesian optimisation**, the standard family of methods for "find the best
option with few expensive tries, using a predictor with uncertainty".

### 11.1 UCB: "optimism in the face of uncertainty"

```
   UCB score = best guess + 2 × spread          (the 2 is called β, "beta")

   experiment P: guess 60, spread  5  →  60 + 10 =  70
   experiment Q: guess 55, spread 20  →  55 + 40 =  95   ← UCB prefers Q
```

UCB asks: "how good **could** this plausibly be?" That boosts things the predictor is unsure about,
which builds in exploration. As data accumulate, spreads shrink and UCB naturally shifts towards
exploiting. β controls the balance: bigger β, more exploring.

### 11.2 The variety rule (how `bo_ucb` avoids line sweeps)

After §8, plain UCB clearly needs help picking a *varied* batch. `bo_ucb`:

1. takes the **top 2,000** experiments by UCB score (a shortlist);
2. picks the best one;
3. picks each next one to maximise

```
       0.5 × (UCB score, rescaled so the shortlist runs from 0 to 1)
     − 0.5 × (how similar it is to the most similar pick already made)
```

"Similar" is measured on the predictor's own internal summary of each experiment (the last layer of
its networks, averaged across the five). Two experiments the predictor "thinks of" the same way
count as similar. This scheme is called **maximal marginal relevance**: each new pick must be good
*and* add something new.

```
   without the rule                         with the rule
   cluster A  ●●●●●●  ← all 6 picks          cluster A  ●●      ← picks spread out
   cluster B  ○○○○○○                         cluster B  ●●
   cluster C  ○○○○○○                         cluster C  ●●
```

**A design lesson we learned the hard way.** The first version measured the UCB score in "standard
deviations above the shortlist average" instead of 0–1. A test with three planted clusters showed it
**failed**: all six picks stayed in one cluster. A cluster far enough ahead in score never paid
enough penalty to lose. Squeezing scores to 0–1 caps how far ahead anything can be, so the variety
term can always compete. The same test now passes: the picks cover all three clusters.

### 11.3 qEI: "imagine possible worlds"

**Expected improvement** asks: "on average, how much would testing this raise the best result found
so far?" `bo_qei` does that for a *batch*, by imagining:

```
 Draw 128 "possible worlds" for the 2,000 shortlisted experiments:
   world 1: take network 3's guesses + realistic random noise
   world 2: take network 1's guesses + realistic random noise
   …
 Then build the batch one pick at a time:
   add the experiment that most raises "the best value in the batch", averaged over all 128 worlds
```

Each world uses one network's view for all experiments. So once the batch has a pick that is great
in network 3's world, the next pick is rewarded for being great in *other* worlds. The batch
**hedges its bets** across the five networks' opinions. (Standard libraries such as BoTorch do this
too. We wrote it as one short function instead, because disk space was short when it was written. That constraint has since been lifted.)

### 11.4 Extra variants (the "ablation", optional)

An **ablation** removes or changes one ingredient to see what it contributes:
`bo_ucb_b1` (β = 1, less exploring), `bo_ucb_b3` (β = 3, more exploring), and `bo_ucb_nodiv`
(no variety rule). If `bo_ucb_nodiv` does as well as `bo_ucb`, the variety rule isn't earning its
place.

### 11.5 No peeking

The players see only three things: the untested experiments, the answers revealed so far, and the
predictor's output. Hits are counted using the public thresholds (9.30 and 62.95) on revealed
answers, so **none of M4's code ever opens the hidden answer file**. The automatic leak test from M2
confirms this, and M4's folders are *not* on its short list of allowed exceptions.

## 12. The scoreboard: what we measure and why

### 12.1 The discovery curve

```
  hits ▲
   40 │                                   ╭── a strong player: rises fast and early
      │                            ╭─────╯
   30 │                     ╭─────╯
      │               ╭────╯
   20 │         ╭────╯                    ╭── random: a straight line, ~1 hit per 20
      │    ╭───╯                   ╭─────╯
   10 │ ╭─╯             ╭─────────╯
      │╭╯     ╭────────╯
    0 ┼───────┴──────────┴──────────┴──────────┴────►  experiments run
      0       80        160        240        320
                      (ILLUSTRATION ONLY — not results)
```

Each metric reads one aspect of this curve:

| Metric | Plain meaning | Why it matters |
|:--|:--|:--|
| **Hits @ 80 / 160 / 320** | hits after a quarter, half and all of the budget | the headline is @320; @80 shows who's useful *early*, where papers should help most |
| **AUC** (area under the curve) | the whole curve squashed into one number, ÷ the best possible | rewards finding hits *sooner*, not just in the end |
| **Experiments to 10 hits** | how long until you've found something useful | stopped at 320 for players that never get there ("censored") |
| **Enrichment vs random** | a player's hits ÷ random's hits | "2×" is easier to grasp than raw counts |
| **Distinct hit pairs** | how many *different* drug pairs the hits come from | 20 hits all from one pair on 20 cell lines is really one discovery; this catches line sweeps |
| **Cross-outcome hits** | killing hits found while chasing synergy, and vice versa | a by-product a real lab would value |
| **Hits by fame** | hits on famous / middle / obscure pairs (from M2) | later separates "AI remembered papers" from "AI reasoned" |
| **Strict synergy** | synergy hits that also kill at least somewhat | a synergy "hit" that barely kills cells is of little medical use (M1 rule 20); always reported both ways |

### 12.2 The statistics: is a difference real or luck?

Ten contests per player can disagree just by chance. Three tools keep us honest:

```
            seed:   0   1   2   3   4   5   6   7   8   9
   bo_ucb hits:    22  18  25  19  24  21  17  23  20  26
   random hits:    15  17  14  16  18  13  16  15  17  14
   difference:     +7  +1 +11  +3  +6  +8  +1  +8  +3 +12   → wins all 10 pairings
                         (MADE-UP NUMBERS, to show the idea)
```

- **Paired comparison (Wilcoxon signed-rank test).** On each seed, both players start from the
  *same* 32 free experiments, so we compare them **seed by seed**, which cancels out lucky or
  unlucky starting sets. The test asks whether one player wins the pairings consistently and by
  more than chance would give. Its output, the **p-value**, is roughly "how often would a
  difference this consistent show up if the two players were really equal?" Small = convincing.
- **Error bars (bootstrap 95% interval).** Resample the 10 seeds many times to see how much the
  average could wobble. Overlapping bars are a warning sign.
- **Correction for many comparisons (Holm).** We compare four players with random. Run enough tests
  and one looks "significant" by luck. Holm's method raises the bar for each extra test.

### 12.3 The gate, and what each outcome would mean

**Pass (per target):** `bo_ucb` finds more hits than `random` at 320 on average, **and** the
corrected p-value is below 0.05.

| Outcome | What it would mean | What we'd do |
|:--|:--|:--|
| passes for killing and synergy | the predictor gives useful guidance everywhere | go on to the agent (M6) |
| passes for killing only | *the expected case*: M3 found synergy barely predictable from 320 points | report it honestly. Synergy is where literature could help most, so the agent's test there is the interesting one |
| fails for killing | something is wrong (M3 says killing is quite predictable) | fix the predictor or the player before any agent work |
| `greedy` beats `bo_ucb` | exploring isn't paying off at this budget | revisit β and the variety rule (the ablation) |

## 13. Where things stand

### 13.1 What has been done

- **M3 is complete and passed its gate** (§7). Code is in `src/combo_agent/models/`.
- **M4 is built and tested, but not run.** Its tests run in a tiny **made-up world** (10 fake drugs,
  8 fake cell lines, with a planted pattern). They check that:
  - every player returns 16 different, untested, allowed experiments, and returns the same 16 when
    given the same seed;
  - `greedy` and `uncertainty` pick exactly the top-16 sets;
  - the variety rule spreads picks across clusters, and `bo_qei` picks a dominant option and
    hedges;
  - a toy contest spends its budget exactly, its curves never go down, and `random` never retrains
    the predictor;
  - files are written safely, and re-running skips finished contests;
  - every metric matches numbers worked out by hand.

  183 tests pass.

### 13.2 How to run M4 (when we decide to)

| Step | What | Estimated time* |
|:--|:--|:--|
| 1. Pilot | small version: compact features, 2 seeds | ~15–20 min |
| 2. Main grid | 100 contests, full features | ~6–7 h (overnight); ~2 h with compact features |
| 3. Metrics | builds the scoreboard and the gate verdict | seconds |
| 4. Figures | discovery curves, hits at 320, fame split | seconds |
| 5. Ablation | the β and variety variants | ~5–6 h (optional) |

\* Estimated from M3's timings; **not measured** until the pilot runs. The exact commands are in
[m4-baselines.md](m4-baselines.md) §5. The pilot comes first because it's cheap and catches
problems before an overnight run.

### 13.3 Problems that remain

1. **The M4 verdict is unknown.** It is the main open question, and the plan for the AI agent depends
   on it.
2. **Synergy may fail the gate**, because the predictor sees little synergy signal at 320
   experiments. That would itself be an honest, useful finding.
3. **Some starting sets contain zero synergy hits** (seeds 6 and 9), so contests vary a lot from
   seed to seed. This is why there are 10 seeds and paired tests.
4. **The game's sizes are guesses.** Budget 320, batch 16 and 32 free experiments were never tuned
   ([open-parameters.md](open-parameters.md)). Cheap sweeps with these same baseline players should
   settle them **before** the agent is built, never by looking at agent results.
5. **One spread value sits on the edge** (killing coverage 0.902 at 320). Watch it in the real
   contests.
6. **Data caveats every result must carry:**
   - one cell line (SR) has gene activity filled in by estimate;
   - three lines (SNB-19, NCI-H322M, HL-60(TB)) borrow mutation data from the line they were
     derived from;
   - synergy is always reported with and without low-kill hits.
7. **Practical:**
   - all M2–M4 work is uncommitted.

---

## 14. The ML names for what we built (for later reading)

| Our words | Standard ML name |
|:--|:--|
| the predictor | **surrogate model** / response model |
| committee of five networks | **deep ensemble** |
| "haven't seen enough" vs "lab noise" | **epistemic** vs **aleatoric** uncertainty |
| coverage of the 80% range | **calibration** |
| stopping when held-back error stops falling | **early stopping** on a **validation set** |
| a player's rule | **acquisition function** / batch selection policy |
| exploit vs explore | the **exploration–exploitation trade-off** |
| best guess + β × spread | **UCB** (upper confidence bound) |
| variety rule | **MMR** (maximal marginal relevance) diversity |
| possible-worlds batch method | **Monte-Carlo q-Expected Improvement (qEI)** |
| highest-spread player | **uncertainty sampling** (active learning) |
| removing one ingredient | **ablation** |
| one contest | **campaign** / an active-learning run |

## 15. Glossary

- **Feature**: one number describing a drug or a cell line.
- **Fingerprint**: a list of yes/no bits recording which small chemical pieces a molecule contains.
- **Neural network**: an adjustable function that learns by nudging its "knobs" (weights) to reduce
  error.
- **Training / validation data**: the examples it learns from / the held-back examples it's checked
  on.
- **Overfitting**: memorising the examples instead of learning a general pattern.
- **Ensemble**: several models trained separately, whose agreement gives a confidence signal.
- **Mean / spread (std)**: the best guess / how unsure it is.
- **Coverage**: how often the truth falls inside the stated range.
- **Correlation (r)**: how closely guesses move with the truth (0 to 1).
- **Enrichment**: how many times more hits a method finds than random picking.
- **Selector / player**: the rule that picks the next 16 experiments.
- **Campaign / contest**: one full game of 20 rounds.
- **Discovery curve**: hits found vs experiments run.
- **p-value**: roughly, how likely a difference this consistent would be by pure luck.
- **Gate**: a pass/fail check a milestone must clear before the project moves on.
