# M2 explained from zero: the simulated lab and the rules of the game

*Written 2026-11-23 for anyone joining the project with no background in machine learning or
biology. Every number here comes from the frozen M1 data (`data_cache/processed/`,
`artifacts/m1_freeze/splits.json`) or from the plan (`target_design.md` §5 and §12).*

---

## 0. The one-paragraph version

We want to know whether an AI "scientist" can find good cancer drug combinations **using fewer
experiments** than ordinary computer methods. Doing that with real lab work would take years and
millions of dollars, so we use a trick: a huge table of experiments **that were already done**, with
every answer hidden. A method has to "pay" to uncover each answer, just as a lab pays for each
experiment. **M2 builds that hidden-answer machine (the "oracle") and the fixed rules every method
must play by.** It has no AI in it. It is the referee and the playing field.

---

## 1. Background you need (nothing assumed)

### 1.1 What is a "drug combination" experiment?

Cancer cells grown in a dish are called a **cell line**. Each one comes from a real patient's tumour
(breast, lung, brain, blood and so on) and keeps growing in the lab for decades.

An **experiment** in this project is one triplet:

```
   drug A   +   drug B   on   cell line
 (e.g. paclitaxel) (carboplatin)   (a lung cancer line)
```

You put both drugs on the cells and measure two things:

| Measurement | Plain meaning | Code name | Score used |
|:--|:--|:--|:--|
| **Inhibition** | Did the cells stop growing? (Does the pair kill well?) | `y_inh` | CSS |
| **Synergy** | Did the pair do *better than you'd expect* from each drug alone? | `y_syn` | Bliss |

**Why two numbers?** Two strong drugs can kill cells well without helping each other (high inhibition,
no synergy). Two weak drugs can help each other a lot and still not kill much (synergy, low
inhibition). Doctors care about both, so we report both.

Analogy for synergy: if one person can lift 50 kg and another can lift 50 kg, you'd expect them to
lift 100 kg together. If together they lift 150 kg, that extra 50 kg is "synergy".

### 1.2 Why can't we just test everything?

```
 101 drugs  →  4,939 drug pairs  ×  57 cell lines  =  ~272,000 experiments
```

That's just for 101 drugs. With thousands of real drugs and hundreds of cell lines you get billions.
Real labs can afford a few hundred experiments at a time. So the real question is: **which few
experiments should we run next?** Choosing well is the whole game.

### 1.3 What did M1 give us?

M1 cleaned up a real public dataset called **NCI-ALMANAC**, in which the US National Cancer
Institute really did run (almost) every pair of about 100 approved cancer drugs on the NCI-60 panel of
cancer cell lines.

```
 M1 result: a table with 272,357 rows
 ┌──────────────┬──────────────┬───────────┬─────────┬─────────┐
 │ drug A       │ drug B       │ cell line │ y_syn   │ y_inh   │
 ├──────────────┼──────────────┼───────────┼─────────┼─────────┤
 │ CARBOPLATIN  │ PACLITAXEL   │ NCI-H460  │  ???    │  ???    │ ← answers live in
 │ CISPLATIN    │ VEMURAFENIB  │ MCF7      │  ???    │  ???    │   a separate locked file,
 │ ...          │ ...          │ ...       │         │         │   labels.parquet
 └──────────────┴──────────────┴───────────┴─────────┴─────────┘
```

Because every answer is already known, we can **pretend** to run experiments: hide the answers and
reveal one only when a method asks for it. That pretending is called a **simulated lab**, and it's
what M2 builds.

**Why simulate instead of using a real lab?** (1) It's free and instant. (2) We can repeat the whole
contest many times. (3) We know the *true* best combinations, so we can score exactly how well each
method did. A real lab can't tell you what you missed.

---

## 2. Where M2 sits in the project

```
  M1  ✅            M2  ← we are here         M3–M4                M5–M7             M8
┌───────────┐   ┌────────────────────┐   ┌────────────────┐   ┌──────────────┐   ┌─────────┐
│ The answer│──►│ The lab + the rules│──►│ "Numbers-only" │──►│ The AI agent │──►│ Contest │
│ key       │   │ • oracle           │   │ players:       │   │ (reads papers│   │ results │
│ (272k     │   │ • seed sets        │   │ random, BO,    │   │ + uses the   │   │ + report│
│ results)  │   │ • famous/obscure   │   │ uncertainty    │   │ model)       │   │         │
└───────────┘   └────────────────────┘   └────────────────┘   └──────────────┘   └─────────┘
```

Think of a sports league. M1 built the stadium. **M2 writes the rulebook and hires the referee.**
M3–M7 train the teams. M8 plays the season and publishes the table.

**Why do this before building any AI?** If the referee is broken (for example, a team can peek at the
answers), every later result is meaningless, and we wouldn't find out until it was too late. The plan
says plainly: M1 to M4 need no LLM and must work before any agent code.

M2 has three parts:

1. **The oracle**: the locked box of answers, with a strict front desk.
2. **Seed sets**: the identical "free hints" every player starts with.
3. **Famous / middle / obscure labels**: tags that let us catch an AI that is remembering instead of
   reasoning.

(A fourth part, the held-out cell lines, was already finished in M1. It's explained in §4.1 because
the oracle enforces it.)

---

## 3. Part 1: the oracle (the simulated lab)

### 3.1 What it is

"Oracle" is the ML word for *something that knows the true answer and tells you when asked*. Ours is
a small piece of Python code (a class called `Oracle`) that holds the hidden answers and hands them
out one experiment at a time.

Analogy: a **scratch-off lottery card** with 219,239 squares. Each square is one experiment. Scratching
a square shows its two numbers. You may only scratch 320 squares. Most squares are dull; about 1 in 20
is a "hit". The skill is guessing where the hits are before you scratch.

### 3.2 How one round works

```
          ┌─────────────────────────────────────────┐
          │  A player (random, BO, or the AI agent) │
          └─────────────────────────────────────────┘
                 │ 1. "Please run these 16 experiments"
                 ▼
   ┌───────────────────────────────────────────────────────┐
   │                        ORACLE                         │
   │                                                       │
   │  2. Front-desk checks (refuse if any fails):          │
   │     ✗ more than 16 in this batch?                     │
   │     ✗ any experiment already run?                     │
   │     ✗ not enough budget left?                         │
   │     ✗ any experiment on a held-out cell line?         │
   │     ✗ any experiment not in the pool at all?          │
   │                                                       │
   │  3. Open the locked file, copy out those 16 answers   │
   │     🔒 labels.parquet                                 │
   │                                                       │
   │  4. Write it all in the logbook                       │
   │     (round, player, which experiments, what answers)  │
   └───────────────────────────────────────────────────────┘
                 │ 5. 16 results come back; budget goes 320 → 304
                 ▼
          Player updates its beliefs, picks the next 16 … ×20 rounds
```

### 3.3 The rules and why each one exists

| Rule | What it means | Why we need it |
|:--|:--|:--|
| **Batch size 16** | At most 16 experiments per round | Real labs run plates of experiments in batches, then wait for results. It also forces the method to plan a *set*, not just one best guess. |
| **Budget 320** (20 rounds × 16) | 320 reveals in total | This is the scarce resource being tested. "Who finds the most hits with 320?" is the main question. 320 is about 0.15% of the 219,239 choices. |
| **No repeats** | You can't re-run an experiment | Re-running would waste budget for no new information. Measurement noise is handled with the stored replicate count `n_reps`, not by re-sampling. |
| **No held-out lines** | 11 cell lines are off limits | They're saved for the final exam (§4.1). |
| **Only the oracle reads the answers** | No other code may open `labels.parquet` | Otherwise a method could cheat, even by accident (see below). |
| **Everything is logged** | Every reveal is recorded | We can audit any run afterward and replay it exactly. |

### 3.4 Why the lock matters so much

In machine learning, accidentally letting a model see the answers it's tested on is called
**leakage**. It's the most common way benchmarks silently lie. It rarely looks like cheating. It
looks like a helper function that "just loads the whole table" or a plot that peeks at the answers.

```
   WITHOUT a lock                      WITH a lock (M2)
 ┌─────────────┐                    ┌─────────────┐
 │ agent code  │──reads──┐          │ agent code  │
 └─────────────┘         ▼          └──────┬──────┘
               ┌──────────────┐            │ only via oracle.run()
               │labels.parquet│            ▼   (pays budget)
               └──────────────┘     ┌─────────────┐   ┌──────────────┐
 Agent "discovers" hits it          │   ORACLE    │──►│labels.parquet│
 already saw. Results = fake.       └─────────────┘   └──────────────┘
```

So M2 adds an automatic **test**: it scans the whole codebase and fails if any file other than the
oracle mentions the answer file. If someone breaks the rule six weeks from now, the test catches it
the same day.

### 3.5 What "done" means for this part

The plan's gate for M2: **the label-access test passes, and the refusal tests pass.** Refusal tests
deliberately try to break the rules (ask for 17 experiments, ask for the same experiment twice, go
over budget, ask for a held-out line) and check that the oracle says no every time.

---

## 4. Part 2: the splits (making the contest fair)

A **split** is a decision about which data goes where. M2 fixes these decisions once, saves them in
`splits.json`, and never changes them, so every method plays on exactly the same field.

### 4.1 Held-out cell lines: the final exam (already done in M1)

```
 57 cell lines
 ├── 11 HELD OUT  ─────────────────►  never selectable by anyone, ever.
 │   786-O, A-498, A-549, BT-549,     Used only at the very end (M7)
 │   CCRF-CEM, HCT 15, HOP-92,
 │   IGROV-1, LOX-IMVI, SF268, UACC-257
 │
 └── 46 selectable ────────────────►  the playing field
                                      (219,239 experiments)
```

**Why?** Later, the AI agent will explain its hits, for example: *"This pair works because both drugs
attack the same growth signal, so it should also work in other cell lines with mutation X."* That's a
prediction. To check it honestly we need cell lines the agent **has never seen**. If we tested on lines
it had already explored, a good score could just mean it memorized them.

Analogy: a teacher keeps some exam questions out of the homework. Doing well on questions you've
already seen proves little; doing well on new ones proves understanding.

The 11 lines were picked as 20% of lines **within each tissue type** ("stratified by lineage"), so the
exam covers breast, lung, kidney, brain and so on, not just one tissue.

### 4.2 Seed sets: everyone gets the same free hints

```
 Round 0: 32 random experiments revealed FOR FREE (from the 46 selectable lines)

            the 219,239 squares
 seed 0 → ░░■░░░░■░░■░░░░░■░░░░■░░░…   (32 squares)  ─┐
 seed 1 → ░■░░░■░░░░░■░■░░░░■░░░░░…   (32 squares)   │  10 different
   …                                                 │  starting points
 seed 9 → ░░░░■░░■░░░░■░░░░░░■░■░░…   (32 squares)  ─┘

 For seed 3, random, BO and the agent ALL start from the same 32.
```

**Why give anything for free?** Most methods need *some* data before they can make a sensible guess.
A statistical model can't learn a pattern from zero examples. Real labs also never start from nothing:
they have pilot data.

**Why the same 32 for everyone?** Fairness. If one method happened to start with three lucky hits and
another with none, we'd be measuring luck, not skill.

**Why 10 different seed sets?** Because one contest could be luck too. We run the whole contest 10
times, each with a different starting set (seeds 0 to 9). If a method wins 9 of 10 contests, that's
real. Ten paired runs is also enough for the planned statistical test (a Wilcoxon signed-rank test,
which asks "does A beat B consistently across the paired runs?").

**Why "seed"?** Computers make "random" numbers from a starting number called a seed. The same seed
always gives the same "random" choice, so anyone can rebuild seed set 3 exactly. That's what the
acceptance check "the same seed gives the same seed set" tests.

So each method sees 32 free + 320 paid = **352 answers** in total per run.

### 4.3 Famous / middle / obscure: catching an AI that remembers

This is the subtlest and most interesting part.

**The worry.** Large language models (LLMs) were trained on a huge amount of text, including millions of
medical papers. If a drug pair has been studied in 7,000 papers, the LLM has probably "read" that it
works. So if our agent picks that pair, did it **reason** its way there, or did it just **remember**?
Remembering isn't useless, but it isn't the skill we're testing. A real lab looking for *new*
combinations can't rely on memory, because nothing has been written about new combinations yet.

**The fix.** Tag every drug pair by how much has been written about it, then report results
separately for each tag.

```
 How to tag a pair: ask PubMed (the US index of ~38 million biomedical papers)
 "how many papers mention BOTH drugs AND cancer?"

   PAIR                        PAPERS (title/abstract, sample query 2026-11-23)
   paclitaxel + carboplatin    7,236   ← standard ovarian/lung cancer treatment
   amifostine + vemurafenib        0   ← nobody has written about this

 Sort all 4,939 pairs by their count:

  papers
   ▲
   │█
   │██
   │███▄
   │█████▄▄▃▃▂▂▂▁▁▁▁▁▁▁_________________________
   └──────────────────────────────────────────────► pairs, most-studied first
   │◄── FAMOUS ──►│◄────── MIDDLE ──────►│◄─ OBSCURE ─►│
     top 25%                                count = 0
     (LLM probably                          (LLM can't have
      knows these)                           read about these)
```

**How we use the tags later (M8):**

| What the results show | What it means |
|:--|:--|
| Agent beats Bayesian optimization on **famous** pairs only | The advantage is probably memory. Interesting, but not the claim we want. |
| Agent beats it on **obscure** pairs too | The agent is genuinely reasoning about mechanisms. This is the result that matters. |
| Agent is no better anywhere | The literature reasoning isn't helping (also a real, publishable answer). |

The plan has two more checks that use the same idea: a **masked-name run** (replace drug names with
codes like "Drug_17" but keep their targets; if performance holds, it's reasoning) and a **zero-shot
probe** (ask the LLM cold whether a pair is synergistic, before it sees any data).

**Why count papers rather than ask the LLM what it knows?** The LLM can't reliably report its own
memory. A paper count is objective, cheap, reproducible, and the same for every method.

---

## 5. What M2 produces (the deliverables)

```
 src/combo_agent/oracle.py   Oracle class: run(), candidates(), history(), budget_left()
 src/combo_agent/splits.py   builds seed sets and famous/middle/obscure labels
 splits.json                 + 10 seed sets (32 experiments each)
                             + one label per drug pair, the raw paper count, the exact
                               query text, and the query date
 tests/                      • label-access test (no one else reads labels.parquet)
                             • refusal tests (17-in-a-batch, repeats, over budget, held-out)
                             • same seed → same seed set
```

**Why store the raw counts and the query date, not just the labels?** PubMed grows every day. A pair
with 0 papers today might have 2 next year. Storing the date and the exact query means anyone can
check our numbers, and the labels never shift under us mid-project.

---

## 6. How the pieces fit in one picture

```
                         ┌───────────────────────── splits.json (frozen) ────────────────────────┐
                         │ held-out lines │ seed sets 0–9 │ famous/middle/obscure per drug pair │
                         └───────┬────────┴───────┬───────┴────────────────┬────────────────────┘
                                 │                │                        │
                   refuses these │   round 0 gives│                        │ used only when
                                 ▼                ▼ these for free         ▼ REPORTING results
 ┌────────┐  batch of 16  ┌─────────────┐  ┌──────────────┐          ┌─────────────────────┐
 │ player │ ────────────► │   ORACLE    │◄─┤labels.parquet│          │ results split into  │
 │        │ ◄──────────── │ checks+logs │  │  (locked)    │          │ famous / middle /   │
 └────────┘  16 answers   └─────────────┘  └──────────────┘          │ obscure groups      │
      ▲                                                               └─────────────────────┘
      └────── repeat 20 rounds, budget 320; whole contest × 10 seeds × every method
```

---

## 7. Why this is good science (the ML view, for later)

| Contest idea | Standard ML name |
|:--|:--|
| The oracle | the expensive **black-box function** being optimized |
| The 219,239 squares | the **candidate pool** (pool-based active learning) |
| 320 reveals | the **evaluation budget** |
| 32 free reveals | the **initial design** / warm start |
| 10 seed sets | **repeated trials** for error bars and paired tests |
| Held-out lines | an **out-of-distribution test set** for the agent's explanations |
| Famous/obscure | a **contamination control** (did the model see the test material in pretraining?) |
| The label lock | **leakage control** |

---

## 8. Glossary

- **Cell line**: cancer cells from one patient, grown in the lab for years.
- **Experiment / triplet**: one (drug A, drug B, cell line).
- **Synergy (Bliss)**: how much better the pair does than expected from each drug alone.
- **Inhibition (CSS)**: how well the pair stops cells growing, whatever the reason.
- **Hit**: an experiment in the top 5% for that outcome (synergy ≥ 9.30 or inhibition ≥ 62.95).
- **Oracle**: the code that holds the hidden answers and reveals them one at a time.
- **Budget**: the number of experiments a method may run (320).
- **Batch**: experiments chosen together in one round (16).
- **Seed**: a number that makes "random" choices repeatable.
- **Split**: a fixed decision about which data goes where.
- **Leakage**: a method seeing answers it shouldn't, which inflates its score.
- **PubMed**: the free US index of biomedical papers, run by NCBI.
- **Co-mention count**: the number of papers that name both drugs (plus a cancer term).
- **LLM**: large language model, the AI that reads and writes text.
