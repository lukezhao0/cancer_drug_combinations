# How the agent thinks: SHELDON, step by step

> A beginner's walkthrough of the agent we are building in M6 (milestone 6). It covers what one campaign looks like, what happens inside one round, what a "hypothesis" and an "observation" are, how code (not the language model) decides whether a result supports a hypothesis, and why each design choice was made. No background is assumed: every term and abbreviation is defined where it first appears, and there is a glossary at the end. Code references point into the `cancer_drug_combinations` repository (branch `m6-agent`, 2026-11-30). HTML version: [`sheldon-flow-explained.html`](sheldon-flow-explained.html).

---

## 0. The whole idea on one page

We are playing a game against a simulated laboratory.

- **The menu.** There are about 219,000 possible experiments. Each one is a **triplet**: drug A + drug B + one cancer **cell line** (a population of cancer cells grown in a dish, descended from one patient's tumour).
- **The hidden answers.** Every experiment has already been run in a real public screen, NCI-ALMANAC (a US National Cancer Institute dataset that tested about 100 drugs in pairs on about 60 cell lines). We hide the results and reveal one only when it is "bought".
- **The budget.** We may buy 320 experiments, 16 at a time, so a campaign has 20 rounds. Before round 1 we get 32 random experiments for free (the **seed set**), so nobody starts blind.
- **The goal.** Find **synergistic** combinations: pairs that kill cancer cells more together than you would expect from each drug alone. A result counts as a **hit** when its synergy score is at or above a fixed public threshold (9.30 on the synergy scale we use).
- **The score.** `capped3`: the number of hits, where each drug pair counts for at most 3. A rule limits every strategy to at most 5 cell lines per drug pair. Together they reward finding *many different* good pairs rather than running one good pair on every cell line.

Two helpers decide what to buy:

1. **A statistical model**, a Gaussian process (GP for short; section 2). It looks at the numbers and predicts every untested experiment's result, with an error bar.
2. **A language model** (LLM, large language model; we use Google's `gemini-3.5-flash-lite`). It reads the model's predictions, the results so far and the biology literature, and reasons about *why* some pairs work.

**SHELDON** is a published method for organizing that kind of reasoning (Joshi, Shethia and Lam, arXiv:2610.18025). Its idea: keep **hypotheses** (candidate explanations) and **observations** (checkable facts) in two separate lists, link them with verdicts (supports, refutes, neutral), and run a fixed sequence of thinking stages every round. We use SHELDON as a library, inside our own experiment loop.

```diagram: big-picture
  ┌─────────────────────────── one round (×20) ───────────────────────────┐
  │                                                                        │
  │   results so far ──► GP refits ──► predicts all ~219k experiments      │
  │                                         │                              │
  │                                         ▼                              │
  │          memory ◄──► LLM reasoning (SHELDON stages) ◄── literature     │
  │   (hypotheses,                          │                              │
  │    observations,                        ▼                              │
  │    verdicts)                   batch of 16 experiments                 │
  │        ▲                                │                              │
  │        │                                ▼                              │
  │        └──── code computes verdicts ◄── simulated lab (Oracle) reveals │
  └────────────────────────────────────────────────────────────────────────┘
```

> **In plain words.** The GP is a fast, careful accountant: it knows the numbers but has no idea why anything works. The LLM is a well-read biologist: it knows mechanisms but can't do this arithmetic reliably. SHELDON is the lab notebook and the meeting agenda that make the biologist write down claims, test them, and drop the ones the data contradicts.

---

## 1. The game, precisely

### 1.1 The simulated lab (the "Oracle")

The **Oracle** (`src/combo_agent/lab/oracle.py`) is the only object that holds the hidden results. It hands out a result only when an experiment is bought, and it enforces the rules: the budget, the batch size, and at most 5 lines per drug pair.

```python
# src/combo_agent/lab/oracle.py:90
def is_hit_value(value: float, threshold: float) -> bool:
    """The one hit rule: a measured value at or above the public threshold (`>=`; known issue H7).
    NaN is never a hit."""
    return bool(value >= threshold)
```

> **Why this choice.** The agent must never be able to "peek". So the agent never holds a reference to the Oracle at all; it gets only a read-only summary each round (`SelectionContext`, section 3). While a campaign runs, a guard (`outcome_guard()`) also stops any code in the process from opening the results file.

### 1.2 One campaign is a simple loop

The **runner** (`src/combo_agent/eval/runner.py`) plays one campaign. A **selector** is any strategy that picks the next batch: random, `bo_ucb` (section 2.2) or our agent. All of them plug into the same loop, so they are compared under identical conditions.

```python
# src/combo_agent/eval/runner.py:192  (trimmed)
with outcome_guard(), _closing(selector):
    while oracle.budget_left() > 0:
        cand = oracle.candidate_frame()                      # untested experiments, no results
        if selector.needs_model:
            model = make_surrogate(...).fit(oracle.history())    # the GP learns from all results so far
            pred = model.predict(cand)                           # mean and error bar for every candidate
        ctx = SelectionContext(candidates=cand, history=oracle.history(), model=model, pred=pred,
                               thresholds=dict(oracle.thresholds),
                               max_lines_per_pair=oracle.max_lines_per_pair)
        batch = selector.select(ctx, min(spec.batch_size, oracle.budget_left()), spec.target, rng)
        oracle.run(batch)                                    # reveal the 16 results
```

```diagram: campaign
  round 0          round 1         round 2                 round 20
  [32 free seeds]  [buy 16]  ───►  [buy 16]  ───►  ···  ───►  [buy 16]     = 320 bought
                     ▲               ▲                          ▲
                   refit GP,       refit GP,                  refit GP,
                   agent picks     agent picks                agent picks
```

> **Why this choice.** SHELDON ships with its own loop, built for puzzles where one "task" is solved in a few rounds. Our loop must be identical for every strategy, or the comparison with `bo_ucb` is unfair. So **our runner is the loop** and the agent is just one more selector. From SHELDON we borrow the pieces: its memory (`State`), its LLM client, its budget tracker and its prompt format (design decision, `docs/project-notes/m6-agent.md` §1).

---

## 2. The statistical helper: the Gaussian process

### 2.1 What a GP does, intuitively

A **Gaussian process** predicts a number for a new experiment by looking at *similar* experiments that have been measured. "Similar" is defined by a **kernel**, a similarity rule we choose. Ours says two experiments are similar when their drugs look alike (chemical structure, and the proteins they bind) and their cell lines look alike (gene activity patterns).

For every untested experiment the GP returns two numbers:

- the **mean**: its best guess of the synergy score;
- the **standard deviation** (std): how unsure it is. The std is small near measured experiments and large far from them.

```python
# src/combo_agent/models/gp.py:1  (from the module docstring)
# A Gaussian process (GP) is a prior over functions. Two experiments that are similar under a
# *kernel* (a similarity rule) get correlated outcomes. After seeing data, the GP's guess at an
# untested experiment is a weighted blend of the outcomes of similar tested ones, and its uncertainty
# shrinks near the data and grows back to the prior level far from it.
```

From the mean and std, code also computes **P(hit)**, the probability that the result will clear the hit threshold, assuming the GP's bell curve is right:

```python
# src/combo_agent/tools/campaign.py:58
def hit_probability(mean, std, threshold):
    """P(measured value >= threshold) for y ~ Normal(mean, std^2): 1 - Phi((threshold - mean) / std)."""
```

### 2.2 The baseline to beat: `bo_ucb`

`bo_ucb` stands for **Bayesian optimization with an upper confidence bound**. It ranks every experiment by

```
UCB = mean + 2 × std
```

and buys the top 16, with a small penalty for picking experiments that are too similar to each other (`src/combo_agent/selectors/baselines.py:190`).

> **Analogy.** Choosing a restaurant. Restaurant A has 500 reviews averaging 4.0 stars: you know what you'll get. Restaurant B has 3 reviews averaging 3.6: it might be great or awful. UCB scores A as 4.0 + small doubt and B as 3.6 + large doubt, so B can win. That bonus for uncertainty is what makes the strategy explore instead of only re-ordering the dishes it already knows.

`bo_ucb` is a strong baseline. The agent's job is to beat it **under the same 5-lines-per-pair rule**, on `capped3` after 320 experiments.

> **In plain words.** The GP can only interpolate between experiments it has seen. It cannot know that "drug X blocks the escape route that drug Y's target uses", because no number in its inputs says so. That missing knowledge is what the LLM is supposed to add.

---

## 3. What the agent is allowed to see

Each round, the agent receives a `SelectionContext`, the same object every strategy gets:

```python
# src/combo_agent/selectors/base.py:20  (trimmed)
@dataclass(frozen=True)
class SelectionContext:
    candidates: pd.DataFrame          # untested, selectable experiments (no outcomes)
    history: Sequence[Result]         # every revealed result so far (seed set first)
    model: Surrogate | None = None    # the GP, refit this round
    pred: Prediction | None = None    # the GP's mean and std for every candidate
    thresholds: Mapping[str, float] | None = None   # the public hit thresholds
    max_lines_per_pair: int | None = None           # the 5-line rule
```

The agent itself is `AgentSelector` (`src/combo_agent/selectors/agent/selector.py`). It is built once per campaign and its `select()` is called every round, so anything it must remember between rounds (hypotheses, observations, the predictions behind last round's picks) lives on the object.

Some cell lines are **held out**: hidden from the agent entirely, so that later milestones can test whether its explanations transfer to cells it never saw. Every tool the LLM can call works through a filtered view of the data that contains only the visible lines.

---

## 4. SHELDON's core idea: two lists and the links between them

```diagram: two-spaces
      HYPOTHESES (≤ 20 live)                     OBSERVATIONS (grow every round)
  ┌──────────────────────────────┐          ┌──────────────────────────────────────┐
  │ H1  MEK × PI3K inhibitors     │──supports──│ O3  result: MEK inh. + PI3K inh., KRAS-│
  │     synergize in KRAS-mutant  │          │     mutant lung line: synergy 14.2     │
  │     lines (feedback escape)   │──refutes───│ O5  result: same pair, KRAS-normal     │
  │                               │          │     line: synergy 11.0                 │
  │ H2  DNA-damaging drug + PARP  │──neutral───│ O7  literature: abstract reporting ... │
  │                               │          │ O9  surprise: a pair far above the GP  │
  └──────────────────────────────┘          └──────────────────────────────────────┘
          each link = one verdict: supports / refutes / neutral (no link = unresolved)
```

- A **hypothesis** is a claim that could be wrong, for example "MEK inhibitors plus PI3K inhibitors are synergistic in cell lines with a mutated KRAS gene, because blocking one pathway makes the cell lean on the other". (MEK, PI3K, KRAS, PARP and BRCA are names of genes or the proteins they make, involved in cell growth and DNA repair. They appear here only as illustrations; see the glossary.)
- An **observation** is something another reader could check: a revealed result, a surprise (a result the GP got badly wrong), a sentence from a paper, or a database fact.
- A **verdict** links one observation to one hypothesis: *supports*, *refutes* or *neutral*. "Unresolved" simply means no verdict was recorded.

> **Why this choice.** Keeping the two lists separate is what stops the reasoning from drifting. A hypothesis can't quietly change to fit the evidence: SHELDON makes a refinement a new sibling hypothesis, never an edit, so the record shows every claim in the exact form it was tested. And an observation can't be quietly forgotten: it stays on the list and can count against a new hypothesis later. The project includes an ablation, `agent_single_hyp`, that removes the observation list, to measure whether this structure actually helps (`src/combo_agent/selectors/agent/config.py:36`).

SHELDON's `State` class (installed under `.venv/.../sheldon/methods/sheldon/state.py`) stores both lists. Our `AgentMemory` wraps it and adds what our domain needs (section 6).

```python
# sheldon/methods/sheldon/state.py:1  (module docstring, trimmed)
# A hypothesis is in one of three states:
#     pending   waiting for a local test: new, refined, repaired or revived
#     tested    tested locally, and live -- kept rounds carry it without retest
#     shelved   set aside; recoverable, never deleted
# A refinement is a sibling with `parent` set, never an edit: the trace must show
# every claim in the form it was actually tested.
```

---

## 5. One round, step by step

This is the heart of the document. The status of each step is marked: **built** (in the code now), or **planned** (Step 5 of the M6 plan, not written yet). Today the agent runs every "built" step, and then picks exactly what `bo_ucb` picks; that equality is the test that the plumbing is right before any LLM is added.

```diagram: round
   CODE  1. GP refits on all results; predicts every candidate               built (runner)
   CODE  2. Verdicts on last round's picks; surprises flagged               built (memory, surprises)
   CODE  3. Shortlist: ~300 candidates, each given an ID (C001...)           built (shortlist)
   LLM   4. Exploit: keep / refine / set aside each tested hypothesis        planned
   LLM   5. Explore: propose new hypotheses, revive cooled-down ones         planned (code checks: built)
   LLM   6. Select: choose ≤ 5 hypotheses to work on                         planned
   LLM   7. Candidate analysis: tools + literature, one per hypothesis       planned (tools: built)
   LLM   8. Comparative: experiments that split hypothesis A from B          planned
   LLM   9. Assemble: ≤ 12 picks {ID, hypothesis, expected outcome}           planned
   LLM  10. Critic: flag weak picks, revise once                             planned
   CODE 11. Build the batch: 4 bo_ucb slots + valid picks + top-up           planned
   CODE 12. Save the GP's prediction for each pick; the Oracle reveals 16    built
```

Steps 1–3 and 11–12 are plain code. Steps 4–10 are SHELDON's stages, each one LLM call (step 7 is a short conversation with tools). The LLM **never outputs a number**: it picks experiments by ID and states a category of expected outcome.

### Step 1. The GP refits and predicts (code, built)

The runner refits the GP on every result so far and predicts all remaining candidates (section 1.2). The agent does nothing here; it receives the predictions.

### Step 2. Judge last round's picks and flag surprises (code, built)

Sixteen new results arrived at the end of the last round. Before any thinking, code does two things with them.

**Surprises.** When the agent picks an experiment, it saves the GP's prediction for it. A round later, it compares the result with that saved prediction:

```
z = (measured − predicted mean) / predicted std
```

If |z| > 2, the result is a **surprise**: the GP was badly wrong, so something it doesn't know is going on. Each surprise becomes an observation that no hypothesis explains yet: an open question for the LLM.

```python
# src/combo_agent/selectors/agent/surprises.py:85  (trimmed)
def flag_surprises(history, saved, round_idx, target, z_threshold=2.0):
    for r in history:
        if r.round != round_idx:
            continue
        mean, std = saved.get(r.triplet.canonical())
        z = (float(y) - mean) / std
        if abs(z) > z_threshold:
            out.append(Surprise(..., measured=float(y), mean=mean, std=std, z=z))
```

> **Why this choice.** The prediction must be the one saved *when the experiment was picked*. The GP is refit every round, and next round's GP has already seen the result, so its "prediction" for it is no longer a prediction.

**Verdicts.** Each LLM pick (from step 9, once built) cites a hypothesis and an expected outcome. Code turns the result into a verdict on that hypothesis (section 7). Today no pick cites a hypothesis yet, so only surprises are filed:

```python
# src/combo_agent/selectors/agent/selector.py:70  (trimmed)
def select(self, ctx, batch_size, target, rng):
    round_idx = next_round(ctx.history)
    new = flag_surprises(ctx.history, self.saved.get(round_idx - 1), round_idx - 1, target, cfg.surprise_z)
    memory = self._memory(ctx, target)
    for s in new:
        memory.record_surprise(s)                                   # step 2
    memory.write(self.artifacts_dir / f"state_r{round_idx:02d}.json", round_idx)
    shortlist = build_shortlist(ctx, target, rng, ...)              # step 3
    batch = self._ucb.select(ctx, batch_size, target, rng)          # skeleton: bo_ucb's picks
    self.saved.record(round_idx, batch, ctx.pred.mean(target)[rows], ctx.pred.std(target)[rows])  # step 12
    return batch
```

### Step 3. The shortlist (code, built)

The LLM can't read 219,000 rows. Code picks about 300 for it to look at, from three sources:

```diagram: shortlist
   ~219,000 untested experiments, scored by the GP
        │
        ├── 200  "ucb"   best by mean + 2 × std          (what bo_ucb likes)
        ├──  50  "std"   largest error bar               (where the GP knows least)
        └──  50  "wild"  random drug pairs never tested   (one line each)
        │
        ▼
   ~300 rows, grouped by drug pair, each with an ID: C001, C002, ...
```

```python
# src/combo_agent/selectors/agent/shortlist.py:1  (module docstring, trimmed)
#  ucb   the top `n_ucb` by UCB (mean + beta * std, beta = 2, bo_ucb's score), at most
#        `max_lines_per_pair` (10) lines per drug pair
#  std   the next `n_std` by predictive std alone: where the model knows least
#  wild  `n_wild` drug pairs with no revealed experiment and no row in the shortlist yet, drawn
#        uniformly over pairs (so pairs with many lines are not favoured); each contributes its
#        highest-UCB line. They give the LLM pairs the model has no reason to rank yet.
```

Each row is shown as one line of text, for example (names replaced by placeholders):

```
Pair 3: <drug A> + <drug B>
  C017  <cell line> (Lung): predicted 12 ± 6, P(hit) 61%, ucb
```

> **Why this choice.** Each source has a job. "ucb" rows are the obvious good bets. "std" rows are where the GP is most ignorant, which is where knowledge from the literature could help most. "wild" rows are pairs the GP has no reason to rank at all; they give the LLM room to propose something new. The per-pair cap of 10 exists because right after the seed set the top 200 by UCB cover only about 7 drug pairs, which would leave the LLM nothing to choose between. Predictions are shown as whole numbers because the GP isn't precise enough for decimals to mean anything, and because a two-decimal number could match a hidden result by chance and confuse the leak scanner.

### Step 4. Exploit: decide what to keep (LLM, planned; rounds 2 onwards)

The LLM sees each tested hypothesis with its verdict tally (for example "4 supports, 1 refutes, 6 neutral", computed by code) and marks it **retained** (keep testing), **refined** (a new, sharper sibling) or **set aside** (shelved).

> **Why this choice.** In SHELDON's own loop, exploit is the *last* stage of a round (`sheldon/methods/sheldon/loop.py:67`): there, the evidence is gathered within the round. In our game the decisive evidence, the lab results, arrives *between* rounds, after the Oracle runs. So we move exploit to the start of the next round, right after code has turned the new results into verdicts. Round 1 has no tested hypotheses yet, so it starts at Explore, from the 32 seed results.

> **In plain words.** The verdict replay on `bo_ucb`'s past picks (known issue H19) showed that even a hypothesis with no real insight collects roughly one "supports" and one "refutes" per six picks by chance. So exploit must be shown that no-skill rate, and should weigh supports *minus* refutes, not supports alone.

### Step 5. Explore: propose hypotheses (LLM, planned; code checks built)

The LLM reads the live hypotheses, last round's results with verdicts, the surprises, campaign statistics and the grouped shortlist. It proposes new hypotheses, and may revive set-aside ones whose cooldown has passed. Code checks every proposal before it enters memory (`AgentMemory.register`, section 6.2).

### Step 6. Select: choose what to work on (LLM, planned)

From the live hypotheses (at most 20), the LLM picks at most 5 to work on this round.

> **Why this choice.** Depth beats breadth when each step costs money. Five focused investigations per round fit the cost cap (60 US cents per round, $6 per campaign: `src/combo_agent/selectors/agent/config.py:63`); twenty shallow ones would not.

### Step 7. Candidate analysis: gather evidence (LLM with tools, planned; tools built)

For each chosen hypothesis, a short conversation (at most 3 tool calls, then a final answer) in which the LLM can call:

| Tool | What it returns | Code |
|:--|:--|:--|
| `query_model` | the GP's predictions for a drug pair's untested lines | `src/combo_agent/tools/campaign.py:236` |
| `resolve` | a drug pair (and optionally a cell-line rule) → the untested experiments, each issued an ID it can pick | `src/combo_agent/tools/campaign.py:263` |
| `get_history` | results revealed so far | `src/combo_agent/tools/campaign.py:303` |
| literature search | paper abstracts, with a filter that removes papers reporting this very screen | milestone 5 |
| omics tools | mutations, copy number, gene expression of the cell lines | `src/combo_agent/tools/omics.py` |

It files what it learns as observations of kind `literature` or `database`, each with verdicts on the hypotheses it bears on. The five investigations run at the same time.

> **Why this choice.** `resolve` is why the LLM isn't limited to the shortlist: if a hypothesis calls for "this pair in KRAS-mutant lines", the tool lists exactly those untested experiments and issues IDs for them. Every ID the LLM can pick was issued by code this round, so the LLM can't invent an experiment, or one that has already been run.

### Step 8. Comparative analysis: design the deciding experiment (LLM, planned)

The LLM looks across hypotheses and proposes experiments whose outcome would separate them. If H1 says "works only in KRAS-mutant lines" and H2 says "works in all lung lines", the deciding experiment is the pair in a lung line with a normal KRAS gene.

> **Analogy.** A good detective doesn't collect more evidence that points to every suspect. They look for the one clue that fits only one of them.

### Step 9. Assemble: make the picks (LLM, planned)

The LLM returns at most 12 picks, each one structured like this:

```python
# src/combo_agent/selectors/agent/records.py:110
class Pick(_Frozen):
    candidate_id: str        # an ID issued this round, e.g. "C017"
    hypothesis_id: str       # the hypothesis it tests, e.g. "H3"
    expected: Expected       # "hit" | "above_median" | "below_median"
    reason: str = ""
```

> **Why this choice.** The LLM states a *category*, not a number. A category is something it can reason about ("this should be synergistic", "this should fail without the mutation"), and it is something code can check unambiguously against the result. Allowing `below_median` matters: a pick that expects failure is often the most informative test of a hypothesis.

### Step 10. Critic (LLM, planned)

A separate call reviews the picks and flags those that are redundant (too similar to another pick), can't tell hypotheses apart, or have low value. Code supplies the facts it needs: how similar each pick is to the others according to the GP, and how many picks fall on each pair, line and hypothesis. The list is revised once.

### Step 11. Build the batch of 16 (code, planned)

```diagram: batch
  slot:  1    2    3    4  │  5    6    7    8    9   10   11   12   13   14   15   16
        [bo_ucb top picks] │ [LLM picks, each citing a hypothesis ............ ][top-up]
         always 4           │  only valid ones survive                            bo_ucb fills gaps
```

1. The first 4 slots are always `bo_ucb`'s top 4 diverse picks (`min_model_slots = 4`).
2. Then the LLM's picks, kept only if valid: the ID was issued this round, the experiment is untested and not a duplicate, the cited hypothesis is live, the hypothesis has at most 6 picks this round, and the drug pair has room under the 5-line rule.
3. Any empty slots are filled by rerunning `bo_ucb`'s diversity-aware choice given the picks already made, so the top-up doesn't duplicate the LLM's pairs.
4. If any stage fails twice, raises an error or hits a cost cap, **the whole round falls back to `bo_ucb`**, and the reason is logged.

> **Why this choice.** A floor. Even if every LLM idea is wrong, a quarter of each batch is exactly what the baseline would buy, which bounds how badly the agent can lose. The fallback means a broken API call costs a round of cleverness, never a broken campaign.

### Step 12. Save predictions and run (code, built)

The GP's mean and std for each pick are saved (for step 2 next round), the batch goes to the Oracle, and 16 new results come back. Then the next round starts at step 1.

---

## 6. The memory (M6 Step 4, built)

`AgentMemory` (`src/combo_agent/selectors/agent/memory.py`) is the agent's lab notebook. It wraps SHELDON's `State` and adds three things:

| Part | What it holds |
|:--|:--|
| `specs` | for each hypothesis, its checked, concrete form (`HypothesisSpec`) |
| `obs_meta` | for each observation: its kind, whether it is provisional, which experiments it is about, and for results the saved prediction and both verdicts |
| `predictions` | frozen, machine-checkable predictions, one per drug pair in a hypothesis's scope |

### 6.1 What a hypothesis looks like in code

The LLM proposes a `HypothesisDraft`; code checks it and freezes it as a `HypothesisSpec`:

```python
# src/combo_agent/selectors/agent/records.py:82  (trimmed)
class HypothesisSpec(_Frozen):
    hid: str                         # "H3"
    statement: str                   # the claim in words
    side_a: list[str]                # drugs, or a drug class such as "target:MAP2K1"
    side_b: list[str]                #   (every drug whose known targets include that gene)
    pairs: list[tuple[str, str]]     # the concrete drug pairs in scope, frozen at registration
    context_rule: str | None         # which cell lines, e.g. "KRAS_mut == 1 and PTEN_loss == 0"
    mechanism: str                   # the "because ..."
    level: Level                     # mechanistic | cross_cancer | statistical
    outcome: Outcome                 # which score it is about
    registered_round: int
```

The **context rule** uses a small fixed vocabulary that code can evaluate on any cell line without an LLM: mutation status, copy-number loss or gain, tissue of origin (lineage), and high / middle / low expression of a gene, with at most 2 terms joined by `and` (`src/combo_agent/tools/rules.py`).

> **In plain words.** A hypothesis is *not* "experiment C017 will work". It is a rule that covers many experiments: a set of drug pairs, crossed with the cell lines where the rule is true. That's how a handful of hypotheses can guide picks among hundreds of candidates: the LLM looks for candidates that fall inside a hypothesis's scope, or just outside it, where the result would test the claim.

### 6.2 Rules enforced in code, never left to the prompt

```python
# src/combo_agent/selectors/agent/memory.py:203  (trimmed)
def register(self, draft, round_i, pool):
    held = self.state.find(d.statement)
    if held is not None:
        return Outcome("duplicate", held.id, ...)            # already held: not an error
    if len(self.live()) >= self.max_live:
        return self._refuse("full", ...)                       # at most 20 live hypotheses
    side_a = [self.resolver.resolve_item(x) for x in d.drugs_a]  # unknown drug -> refused
    rule = self.resolver.check_rule(d.context_rule)            # bad rule -> refused
    pairs = self.resolver.expand(side_a, side_b, pool)
    if len(pairs) > self.max_pairs:
        return self._refuse("invalid", ..., "narrow it")      # at most 30 drug pairs
    h = self.state.add(d.statement, d.rationale, d.region, round_i)
    preds = tuple(Prediction(pair=p, rule=rule, ...) for p in pairs)   # frozen now (H6)
```

| Rule | Why |
|:--|:--|
| At most 20 live hypotheses | A bounded notebook keeps prompts short and forces the LLM to drop weak ideas |
| A rule must split the lines (some true, some false) | A rule true for every line can't be tested: there's no comparison group |
| At most 30 drug pairs per hypothesis | "All kinase inhibitors work" is too vague to refute |
| Predictions frozen at registration | Later milestones test the hypotheses on held-out cell lines; the claim must be fixed before anyone looks at them |
| A set-aside hypothesis returns only after 3 rounds | Stops the LLM flip-flopping on the same idea every round |
| Literature can support but never refute | A paper is about a different lab and setting; only our own results may kill a hypothesis |
| Only code files results and computes their verdicts | The LLM would be tempted to see what it wants in the numbers |

### 6.3 The life of a hypothesis

```diagram: lifecycle
                 register (code checks)
                         │
                         ▼
   ┌──────────┐   tested in a round   ┌──────────┐
   │ PENDING  │ ────────────────────► │  TESTED  │ ◄─┐ retained
   └──────────┘                       └──────────┘ ──┘
        ▲                                   │
        │ revive (after ≥ 3 rounds)          │ set aside (exploit)
        │                                   ▼
        │                             ┌──────────┐
        └──────────────────────────── │ SHELVED  │   never deleted
                                      └──────────┘
   "live" = pending or tested (≤ 20)       refine = a NEW sibling hypothesis with a parent link
```

The cooldown uses SHELDON's own check, with one setting changed on purpose:

```python
# src/combo_agent/selectors/agent/memory.py:199
def eligible(self, round_i: int) -> list[Hypothesis]:
    """Set-aside hypotheses that may be revived this round (cooldown passed; H5)."""
    return self.state.eligible(round_i, self.cooldown, stagnating=False)
```

SHELDON's `stagnating=True` would revive every shelved hypothesis at once, with no cooldown; we always pass `False`.

### 6.4 Saved every round

Every round the memory is written to `<run_id>.agent/state_rNN.json`, and `AgentMemory.restore()` rebuilds it exactly. This gives a complete, replayable record of what the agent believed at each point.

---

## 7. Verdicts: how code judges a result

This is the subtlest part of the design, and the one most worth understanding.

A pick says: "experiment C017, testing H3, expected **hit**". The result comes back. Did it support H3? There are two ways to ask, and code computes both (`src/combo_agent/selectors/agent/verdicts.py`).

### 7.1 Absolute: did the result clear a fixed bar?

- expected `hit`: supports if the result is a hit; refutes if it misses by more than the measurement noise; otherwise neutral.
- expected `above_median` / `below_median`: the same, against the **median of the 32 seed results**.

> **Why this choice.** Why the seed set's median and not the median of everything revealed so far? Because that median climbs as the strategy buys good experiments. On seed 0, `bo_ucb`'s revealed-history median went from −0.41 to 15.1 by round 10, above the hit threshold, so "above median" would have come to mean "better than a hit" (known issue H2). The seed set is random and fixed, so its median stays a fair reference.

### 7.2 Residual: did the result beat what the GP already expected?

```
z = (measured − GP's saved mean) / GP's saved std
```

- expected `hit` or `above_median`: supports if z ≥ 1; refutes if z ≤ −1;
- expected `below_median`: the mirror image;
- otherwise neutral.

```python
# src/combo_agent/selectors/agent/verdicts.py:68
def residual_relation(z: float, expected: Expected, z0: float) -> Relation:
    sign = -1.0 if expected == "below_median" else 1.0
    if sign * z >= z0:
        return "supports"
    if sign * z <= -z0:
        return "refutes"
    return "neutral"
```

### 7.3 Why the residual verdict is the one that counts

A worked example, with the synergy hit threshold of 9.30 and a margin of z0 = 1:

| | GP predicted | Measured | Absolute | z | Residual |
|:--|:--|:--|:--|:--|:--|
| Pick A, expected `hit` | 14 ± 6 | 11.0 | hit → **supports** | −0.5 | **neutral** |
| Pick B, expected `hit` | 2 ± 6 | 12.0 | hit → **supports** | +1.7 | **supports** |

Both picks were hits. But pick A was a hit the GP already expected: `bo_ucb` would likely have bought it anyway, so it says nothing about whether H3 adds insight. Pick B was a hit the GP thought unlikely: that is evidence that H3 knows something the GP doesn't.

```diagram: verdicts
  ABSOLUTE  (vs a fixed bar)            RESIDUAL  (vs the GP's own forecast)
                                     
   refutes │ neutral │ supports            refutes  │  neutral  │ supports
  ─────────┼─────────┼────────►         ──────────┼───────────┼─────────►  z
        bar−noise   bar                        −1          0          +1
  "was it good?"                        "was it better than the GP expected?"
```

The replay on 3,200 past `bo_ucb` picks made this concrete (known issue H20; `scripts/verdict_replay.py`): if every pick had claimed `above_median`, the absolute verdict would "support" 80% of them, but the residual verdict only 17%. The absolute verdict mostly measures the GP's skill and would credit it to whatever hypothesis happened to be cited.

So both verdicts are stored, and the one filed into SHELDON's `State` (the one exploit reads) is set by `AgentConfig.verdict_basis`, default `residual`. The final choice (decision O-6) is still open and must be made before the Step 5 prompts are frozen.

> **In plain words.** A student who copies the answer key gets every question right. To know whether they understood anything, you have to look at the questions the answer key got wrong. The GP is the answer key.

---

## 8. Safety rails, gathered in one place

| Rail | What it prevents | Where |
|:--|:--|:--|
| The agent never holds the Oracle; a guard blocks results files | Peeking at hidden answers | `eval/runner.py`, `lab/outcomes.py` |
| Held-out cell lines removed from every tool's view | Contaminating later transfer tests | `tools/store.py` |
| The LLM picks by issued ID only; never outputs numbers | Invented or repeated experiments; the LLM doing arithmetic | `tools/campaign.py` `IssuedIds` |
| 4 slots always `bo_ucb`; fallback to `bo_ucb` on any failure | Catastrophic rounds | Step 11 (planned) |
| Verdicts on results computed by code; literature can't refute | Wishful reading of data or papers | `verdicts.py`, `memory.py` |
| Cost caps per round and per campaign | Runaway spending | `config.py` `CostCaps` |
| Settings and prompt files hashed into every run's ID | Silently mixing two prompt versions in one result | `config.py` `prompt_sources_digest` |
| Literature filter; a masked-names ablation | The LLM remembering this very dataset from its training | milestone 5; `agent_masked` |

---

## 9. What is built, and what is next

| Piece | Status |
|:--|:--|
| Runner, Oracle, GP, `bo_ucb`, the 5-line rule, `capped3` | built, committed |
| Agent skeleton (picks = `bo_ucb`), shortlist, surprises, campaign tools (M6 Steps 1–3, 3b) | built (Step 3b not yet committed) |
| Memory, records, verdicts, the verdict replay (M6 Step 4) | built and unit-tested, **not yet committed**; replay reported 65% neutral verdicts at z0 = 1 |
| The LLM stages 4–10, prompts, batch assembly (M6 Step 5) | **planned** |
| Temperature 0, own price table, call logs, leak scan over prompts (Step 6) | planned |
| Ablation variants (Step 7) and the 3-seed pilot (Step 8) | planned |

Open decisions that shape Step 5: which verdict basis exploit reads (O-6), and whether to correct the GP's overconfidence (its z-scores have a spread of 1.26 instead of 1, so surprises fire about twice as often as intended; H19).

---

## Glossary

| Term | Meaning |
|:--|:--|
| Agent | Our LLM-driven selector: the thing this document describes |
| Bliss | A standard way of scoring synergy: how much better the pair does than if the two drugs acted independently |
| `bo_ucb` | The baseline: rank by UCB, pick the top 16 with a diversity penalty |
| `capped3` | The main score: hits, with each drug pair counting at most 3 |
| Cell line | Cancer cells from one patient's tumour, grown in the lab; the "context" of an experiment |
| ChEMBL | A public database of drugs and the proteins they bind |
| Cooldown | Rounds a set-aside hypothesis must wait before it can be revived (3) |
| Exploit / Explore / Select / Candidate analysis / Comparative / Critic | SHELDON's stages (section 5) |
| GP (Gaussian process) | The statistical model that predicts every experiment's result with an error bar |
| Held-out lines | Cell lines hidden from the agent to test later whether its hypotheses transfer |
| Hit | A result at or above the public threshold (9.30 for synergy) |
| Hypothesis | A testable claim: drug pairs × a cell-line rule × a mechanism |
| KRAS, MEK, PI3K, PARP, BRCA, PTEN | Gene names (or the proteins they make). KRAS, MEK and PI3K sit on growth-signalling pathways; PARP and BRCA repair DNA; PTEN brakes growth. Used here only as examples |
| LLM | Large language model; here `gemini-3.5-flash-lite` |
| Median | The middle value: half the results are below, half above |
| NCI-ALMANAC | The public drug-pair screen whose results the Oracle hides |
| Observation | A checkable fact: a result, a surprise, a paper finding or a database fact |
| Oracle | The simulated lab: holds the hidden results, reveals bought ones, enforces the rules |
| P(hit) | The GP's probability that an experiment will be a hit |
| Provisional | An observation (literature) that can support but never refute |
| Round | One cycle of think → buy 16 → reveal; 20 per campaign |
| Seed set | The 32 random experiments revealed for free before round 1 |
| Selector | Any strategy that picks a batch; all plug into the same runner |
| SHELDON | The published hypothesis-and-observation reasoning method we use as a library |
| Shortlist | The ~300 candidates shown to the LLM each round |
| std (standard deviation) | The GP's error bar: how unsure it is |
| Surprise | A result more than 2 error bars away from the GP's prediction |
| Triplet | One experiment: drug A + drug B + cell line |
| UCB (upper confidence bound) | mean + 2 × std: a score that rewards both a good guess and uncertainty |
| Verdict | supports / refutes / neutral, linking one observation to one hypothesis |
| z (z-score) | (measured − predicted) / std: how many error bars the result landed from the prediction |
