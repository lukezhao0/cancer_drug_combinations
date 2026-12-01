# Building the agent (M6), explained from the beginning: the next steps

> Beginner walkthrough, 2026-11-29. It assumes the issues fixed today (A1, A3, A4, C4, D1, G1, G2)
> are in place, and A2 stays open by decision. Code paths are relative to the code repo
> `~/projects/cancer_drug_combinations/`. **Labels used below:** "in the repo" means code that exists
> and was read for this doc (with `file:line`). "PROPOSED" means a design sketch that does not exist
> yet. Sources: `docs/target_design.md` §8–12, `docs/HANDOFF-m2-m5.md`,
> `docs/project-notes/known-issues.md`. HTML version: [`m6-agent-next-steps-explained.html`](m6-agent-next-steps-explained.html).

## 0. The big picture in one page

**The project question.** Cancer is often treated with two drugs at once, a *drug combination*. There
are far too many possible pairs to test them all. Can an **agent** pick which experiments to run and
find strong combinations in fewer tries than standard statistical methods? And when it explains *why*
a pair works, do those explanations correctly predict which other cancer cells will respond?

**Words we need right away:**

- **LLM (Large Language Model):** a text AI such as Gemini or GPT. It reads text and writes text.
- **Agent:** a program in which an LLM decides what to do next and can call **tools** (small
  functions such as "look up this drug's targets").
- **Experiment:** one triplet "drug A + drug B on cell line X". A **cell line** is a population of
  cancer cells grown in a dish, for example A-549 (a lung cancer line).
- **Simulated lab (the oracle):** a public dataset where every experiment was already measured. The
  results are hidden, and one is revealed only when a strategy "runs" that experiment. Think of the
  game Battleship: every answer is already on the board, and you uncover one square at a time.
- **Two outcomes per experiment.** *Synergy* (`y_syn`, Bliss score): the pair works better than you'd
  expect from each drug alone (1 + 1 = 3). *Killing* (`y_inh`, combination sensitivity score): how
  strongly the pair stops the cells growing, whatever the reason.
- **Hit:** an experiment in the top 5% of the pool for one outcome. The fixed thresholds are synergy ≥
  9.30 and killing ≥ 62.95.
- **Campaign:** one full game. Start with 32 free results (the **seed set**), then 20 **rounds**. In
  each round the strategy picks a **batch** of 16 experiments. Total **budget**: 320 experiments.
- **Selector:** any strategy that picks the batch. The baselines are numeric selectors. The agent will
  be one more selector.

**Where we are.** Milestones M1–M5 are built and tested. M6 is the agent itself.

```diagram: milestones
 M1 data ──► M2 lab ──► M3 model ──► M4 baselines ──► M5 literature ──► [M6 AGENT] ──► M7 explanations ──► M8 report
  done        done        done (GP)     done             done              NEXT            later               later
```

| Milestone | What it gave us | Where it lives |
|:--|:--|:--|
| M1 | 272,357 experiments: 4,939 drug pairs × 57 cell lines, 101 drugs (NCI-ALMANAC) | `data_cache/processed/` |
| M2 | The oracle (hides results), 10 seed sets, held-out lines, famous/obscure pair labels | `src/combo_agent/lab/` |
| M3 | The **surrogate**: a Gaussian process that guesses every result with an error bar | `src/combo_agent/models/gp.py` |
| M4 | The numeric baselines and the campaign runner with metrics | `src/combo_agent/selectors/`, `src/combo_agent/eval/` |
| M5 | Leakage-filtered PubMed search and the memory probe | `src/combo_agent/literature/` |
| **M6** | **The agent: the LLM reasons over mechanisms and picks batches from model-scored options** | **to build** |

> **In plain words.** Everything the agent needs is already on the table: a lab to query, a model to
> predict results, baselines to beat, a safe literature search, and lookup tools for drugs and cells.
> M6 is mostly *wiring these together around an LLM*, plus the new pieces only an agent needs: memory
> of hypotheses, a shortlist, and a rule-checked batch.

## 1. The one idea behind the agent's design

The single most important design choice, written into the plan as a hard rule
(`docs/target_design.md` §1):

> **The LLM never outputs predicted response values. All numeric estimates come from the statistical
> model.**

Why? LLMs are good at *reasoning about mechanisms*: "drug A blocks a growth signal, the cell reroutes
through a second signal, drug B blocks that one, so together they should work in cells that have
mutation K". LLMs are bad at *calibrated numbers*: they will happily say "synergy ≈ 14" with no idea
how sure they are. The Gaussian process (GP) is the opposite. It knows nothing about biology, but it
gives honest numbers with honest error bars.

So we split the work:

| Job | Who does it | Why that one |
|:--|:--|:--|
| Predict each result, with an error bar | the GP (statistics) | calibrated: its ±1 standard deviation covers about 68% of real results |
| Propose *why* a pair might work, and where | the LLM | reads literature, knows pathways |
| Choose which experiments separate competing ideas | the LLM, from model-scored options | needs reasoning about "what would change my mind" |
| Guarantee the agent is never worse than plain statistics | a fixed number of slots filled by the model's own top picks | a safety net |

> **Analogy.** The GP is the lab's statistician: careful, unimaginative, always gives a number with a
> margin of error. The LLM is the senior scientist who has read the literature and has hunches. A good
> lab lets the scientist *choose* experiments, but only from a list the statistician has scored, and
> always reserves some bench space for the statistician's own best bets.

## 2. How the agent plugs into what already exists

The campaign runner already plays the game for every baseline. The agent does not need its own game
loop: it is **one more selector**. Here is the runner's loop, in the repo:

```python
# src/combo_agent/eval/runner.py:141-165 (in the repo)
with outcome_guard():                              # no code may open a hidden-results file from here on
    while oracle.budget_left() > 0:
        rnd = oracle.round + 1
        cand = oracle.candidate_frame()            # untested experiments: keys + line metadata only
        if selector.needs_model:
            model = make_surrogate(surrogate, features, seed=spec.seed * 1000 + rnd).fit(oracle.history())
        if model is not None:
            pred = model.predict(cand)              # mean and std for ~219k candidates
        ctx = SelectionContext(candidates=cand, history=oracle.history(), model=model, pred=pred,
                               thresholds=dict(oracle.thresholds))
        batch = selector.select(ctx, min(spec.batch_size, oracle.budget_left()), spec.target, rng)
        oracle.run(batch)                           # reveal the 16 results
```

The **`SelectionContext`** is everything a selector may see in one round:

```python
# src/combo_agent/selectors/base.py:19-35 (in the repo)
@dataclass(frozen=True)
class SelectionContext:
    candidates: pd.DataFrame          # untested experiments (no outcomes)
    history: Sequence[Result]         # every revealed result so far (seed set first)
    model: Surrogate | None = None    # the GP, refit on `history` this round
    pred: Prediction | None = None    # the GP's mean and std for every candidate row
    thresholds: Mapping[str, float] | None = None   # public hit thresholds
```

```diagram: plug-in
 Runner (eval/runner.py) ─────────────────────────────────────────────────────────────┐
   Oracle (hidden results)  ──candidate_frame(), history()──►  GP refit + predict      │
         ▲                                                           │                 │
         │ run(batch of 16)                                          ▼                 │
         │                                              SelectionContext               │
         │                                                           │                 │
         └──────────── batch ◄──── AgentSelector.select(ctx) ◄───────┘                 │
                                    (never holds the Oracle)                           │
 └──────────────── all inside outcome_guard() ─────────────────────────────────────────┘
```

> **Why this matters.** Because the agent sees exactly the same `SelectionContext` as `bo_ucb`, any
> difference in hits must come from *how it chooses*, not from extra data. The design requires that
> fairness: same pool, same budget, same batch size, same seed set, same model (§1, §7). And the
> agent can never reach the hidden results, because it never holds the `Oracle` object (agent-builder
> rule 3).

One useful detail: the runner builds the selector **once per campaign** (`runner.py:132`,
`selector = make(spec.selector)`) and then calls `select` every round (`runner.py:156`). So an agent
selector can keep its memory (hypotheses, last round's predictions) as ordinary fields on itself.

## 3. The road map: nine steps, in order

Each step has a small "gate" (a test that must pass) before the next one starts. That's the same
rule the project used for M1–M5: never build on a piece you haven't checked.

```diagram: roadmap
 Step 0  Re-measure the bar to beat           (no LLM)   rerun GP baseline grid, seeds 0-9
 Step 1  Skeleton agent = bo_ucb in disguise  (no LLM)   proves the plumbing
 Step 2  Shortlist + surprise flags           (no LLM)   what the LLM will look at
 Step 3  The three missing tools              (no LLM)   query_model, resolve, get_history
 Step 4  Hypothesis + observation memory      (no LLM)   records the LLM will fill
 Step 5  The LLM round                        (LLM)      explore → select → analyse → compare → assemble → critic
 Step 6  Safety for scored runs               (LLM)      logs, leak scan, caps, temperature 0, caching
 Step 7  Ablation variants                    (LLM)      no literature, single hypothesis space, masked names
 Step 8  M6 gate: 3-seed pilot                (LLM)      every pick cites a hypothesis; within cost cap
```

Steps 0–4 need **no LLM at all**. That's on purpose: they're cheap, deterministic and fully testable,
so when the LLM arrives in Step 5 any bug is in the LLM part.

## 4. Step 0: re-measure the bar the agent must beat

**What.** Rerun the numeric baselines with the current GP on all 10 seeds:

```bash
# from the code repo root (command from docs/project-notes/known-issues.md, rule 7)
uv run python -m combo_agent.eval.runner --grid main --out runs/m4_gp_main
uv run python -m combo_agent.eval.metrics runs/m4_gp_main
```

**Why.** Today's fixes changed what the baselines pick:
- C4 rescaled the cell-line inputs of the GP, so the GP now treats similar cell lines as related (the
  average similarity between different lines went from 0.0008 to about 0.3);
- D1 made `bo_qei` aim at "clear the hit threshold" instead of "beat the best value so far".

So **every baseline number from before 2026-11-29 is out of date** (agent-builder rule 7). The old
reference (`bo_ucb`, seeds 0–4: 94.0 synergy hits and 202.2 killing hits at 320) can't be the target
any more. The design fixes the primary endpoint *before* any agent run: synergy hits at 320, agent vs
`bo_ucb`, paired over 10 seeds (§11). We need the new `bo_ucb` number first.

**Also settle the open campaign settings.** The batch size 16, the budget 320 and the seed set of 32
are reasonable guesses, not measured choices (design §13). Today's smoke run showed something new:
with lines now linked, the GP sweeps *a few strong pairs across many lines* (seed 0, budget 48:
`bo_qei` found 44 hits from only 2 drug pairs). If the baselines saturate on a handful of pairs, the
budget and the metric need a look before the agent is compared. That's why the metrics now report
**distinct hit pairs** and **lines with hits** next to raw hits (G2). Read all three.

> **In plain words.** Before a race, measure the current record holder on the current track. The
> track changed this morning.

**Gate.** `runs/m4_gp_main/report.md` exists for 5 selectors × 2 outcomes × 10 seeds, `bo_ucb` beats
`random`, and the team agrees on budget/batch/seed-set sizes.

## 5. Step 1: a skeleton agent that is secretly `bo_ucb`

**What.** Create an `AgentSelector` class that satisfies the `Selector` interface and, for now, just
calls `bo_ucb`. Register it so the runner can build it.

```python
# PROPOSED: src/combo_agent/agent/selector.py (does not exist yet)
from dataclasses import dataclass, field
from combo_agent.selectors.baselines import UCBSelector

@dataclass
class AgentSelector:
    name: str = "agent"
    needs_model: bool = True                 # the runner refits the GP for us
    min_model_slots: int = 4                 # design §8: at least 4 of 16 picks come from UCB
    use_literature: bool = True              # False -> the agent_no_lit ablation
    state: "AgentState" = field(default_factory=lambda: AgentState())

    def select(self, ctx, batch_size, target, rng):
        # Step 1: no LLM yet. Same answer as bo_ucb, so campaigns must match it exactly.
        return UCBSelector().select(ctx, batch_size, target, rng)
```

```python
# PROPOSED edit: src/combo_agent/selectors/baselines.py, SELECTORS (line 240 in the repo)
SELECTORS = {
    ...,
    "agent": lambda: AgentSelector(),
    "agent_no_lit": lambda: AgentSelector(name="agent_no_lit", use_literature=False),
}
```

**Why.** This is a "plumbing test". If the skeleton's campaign is **byte-identical** to a `bo_ucb`
campaign with the same seed, we know the agent sees the same candidates, the same model and the same
random numbers. Any later difference is then caused by the agent's reasoning, not by a wiring bug.

**One wrinkle to solve here.** `make(name)` in `selectors/baselines.py:254` calls the factory with no
arguments, but a real agent needs settings (which LLM, cost cap, log folder). Options: read them from a
config file named by an environment variable, or add a `selector_kw` argument to `run_campaign`.
**Recommendation:** add `selector_kw` (explicit, and it lands in the run's settings for
reproducibility).

**Gate.** `agent__syn__s0` equals `bo_ucb__syn__s0` row for row.

## 6. Step 2: the shortlist and the surprise flags (still no LLM)

### 6.1 The shortlist: what the LLM is allowed to look at

There are about 219,000 untested experiments. No LLM can read that. The design gives it a
**shortlist of 300** (§8 step 3):

| Part | How many | Chosen by | Why |
|:--|--:|:--|:--|
| Promising | 200 | top **UCB** (mean + 2 × std) | the statistician's best bets |
| Uncertain | 50 | top **std** (error bar) | places the model knows least about |
| Wildcards | 50 | random, from drug pairs never tested | so the agent can go where the model has never looked |

**UCB (Upper Confidence Bound)** in one sentence: score each experiment by "how good it might
plausibly be", the guess plus two error bars. It rewards both a high guess and high uncertainty. It's
already in the repo:

```python
# src/combo_agent/models/prediction.py:46-47 (in the repo)
def ucb(self, target: str, beta: float = 2.0) -> np.ndarray:
    return self.mean(target) + beta * self.std(target)
```

```python
# PROPOSED: src/combo_agent/agent/shortlist.py
import numpy as np
from combo_agent.selectors.base import top_k

def build_shortlist(ctx, target, rng, n_ucb=200, n_std=50, n_wild=50) -> np.ndarray:
    """Positions into ctx.candidates: 200 by UCB, 50 by std, 50 wildcards from untested pairs."""
    chosen = list(top_k(ctx.pred.ucb(target, 2.0), n_ucb))
    taken = set(chosen)
    for i in top_k(ctx.pred.std(target), len(ctx.candidates)):
        if len(chosen) == n_ucb + n_std:
            break
        if i not in taken:
            chosen.append(i); taken.add(i)
    tested = {(r.triplet.drug_a, r.triplet.drug_b) for r in ctx.history}
    pair = list(zip(ctx.candidates["drug_a"], ctx.candidates["drug_b"]))
    fresh = np.array([i for i, p in enumerate(pair) if p not in tested and i not in taken])
    chosen += list(rng.choice(fresh, size=min(n_wild, len(fresh)), replace=False))
    return np.array(chosen, dtype=int)
```

```diagram: shortlist
 ~219,000 untested experiments
   ├── 200 highest UCB ─────────┐
   ├──  50 highest std ─────────┼──► shortlist of 300 ──► the LLM reads this (plus what it asks tools for)
   └──  50 random, untested pairs┘
```

> **Why the wildcards matter.** The plan lists a real risk (§13): "a shortlist built by the model
> limits the agent: it cannot go beyond BO's view". If the LLM can only pick from the GP's favourites,
> it can at best re-order them. The wildcards and the `resolve` tool (Step 3) let a literature idea
> reach experiments the GP ranks low.

### 6.2 Surprise flags: "the model was badly wrong here"

After each round, compare every new result with what the GP predicted *before* it was revealed:

    z = (observed − predicted mean) / predicted std

A z-score is "how many error bars away" the truth landed. If |z| > 2 (the truth was more than two
error bars off), flag it as a **surprise** (§8 step 2). Surprises are where the GP's numbers alone are
misleading, and exactly where a mechanism might explain something the statistics can't.

```python
# PROPOSED: src/combo_agent/agent/surprises.py
def flag_surprises(last_pred: dict, history, target, round_idx, z_cut=2.0) -> list[dict]:
    """last_pred: triplet -> (mean, std) saved when the batch was chosen last round."""
    out = []
    for r in history:
        if r.round != round_idx or r.triplet not in last_pred:
            continue
        mean, std = last_pred[r.triplet]
        y = r.y_syn if target == "syn" else r.y_inh
        z = (y - mean) / std
        if abs(z) > z_cut:
            out.append({"triplet": r.triplet, "observed": y, "predicted": mean, "z": round(z, 2)})
    return out
```

The agent must **save the batch's predictions when it picks them**, because next round the GP has
been refit with those very results and its new predictions are no longer "before". That's why the
selector keeps state between rounds (Section 2). `Result.round` already tells us which round revealed
each result (`lab/oracle.py:65-73`).

> **Analogy.** A weather forecaster who said "20% chance of rain" and then it poured: that's a
> surprise worth explaining. One who said "50%" and it rained isn't.

**Gate.** Unit tests on a fake context: shortlist is 300 distinct untested rows; a planted 3-σ miss is
flagged, a 1-σ miss is not.

## 7. Step 3: the three missing tools

The tool layer (`src/combo_agent/tools/`) already declares every tool the design asks for. Six are
implemented; three are declared with no code yet:

```python
# src/combo_agent/tools/registry.py:72-83 (in the repo)
# -- declared for later milestones (design section 8); no implementation yet --------------------
ToolSpec("query_model", "Predicted mean and standard deviation of synergy and killing ... "
         "Never returns measured results.", {...}, ("drug_a", "drug_b"), "model"),
ToolSpec("resolve", "Turn a drug pair and a cell-line rule into the candidate experiments still untested.",
         {...}, ("drug_a", "drug_b"), "model"),
ToolSpec("get_history", "Results of experiments already run in this campaign (revealed results only).",
         {...}, (), "oracle"),
```

| Tool | Question it answers for the LLM | Status |
|:--|:--|:--|
| `get_drug`, `get_cell`, `find_lines`, `gene_expression`, `drug_targets_in_line`, `shared_targets` | "What does this drug hit? What mutations does this line carry?" | in the repo (`tools/omics.py`) |
| `search_literature` | "What do papers say about MEK + PI3K in KRAS-mutant cells?" (leakage-filtered) | in the repo (`literature/retrieval.py`) |
| `query_model` | "What does the GP predict for trametinib + alpelisib in these lines, and how sure is it?" | **to build** |
| `resolve` | "Which *untested* experiments match 'this pair in KRAS-mutant lines'?" | **to build** |
| `get_history` | "What have we already measured for this drug?" | **to build** |

How a tool works: the LLM writes a JSON request such as `{"drug_a": "trametinib", "drug_b": "alpelisib",
"rule": "KRAS_mut == 1"}`; our code runs a Python function and returns a text summary plus structured
evidence. Every tool function has the same shape, `fn(backend, **arguments) -> {"summary", "evidence"}`
(`tools/registry.py:31`).

**The key safety decision: what the "backend" is.** The registry says `get_history` needs an `"oracle"`
backend. **Don't pass the real `Oracle`.** Pass a read-only view built from `ctx.history`, which holds
only revealed results. And leave out `n_reps` (number of replicate measurements): it predicts synergy,
which is why A1 removed it from the candidate table (agent-builder rule 1).

```python
# PROPOSED: src/combo_agent/agent/backends.py
@dataclass(frozen=True)
class RoundView:
    """What the model-backed tools see this round. Built from the SelectionContext, never the Oracle."""
    ctx: SelectionContext
    store: FeatureStore            # names <-> IDs, rules over cell features

def get_history(view: RoundView, drug: str | None = None, rule: str | None = None) -> dict:
    rows = [r for r in view.ctx.history if _matches(view, r.triplet, drug, rule)]
    shown = [{"drug_a": view.store.drug_name(r.triplet.drug_a), "drug_b": view.store.drug_name(r.triplet.drug_b),
              "line": view.store.line_name(r.triplet.cellosaurus_ac), "round": r.round,
              "synergy": round(r.y_syn, 2), "killing": round(r.y_inh, 2)}      # no n_reps
             for r in rows]
    return {"summary": _table(shown), "evidence": shown}

def query_model(view: RoundView, drug_a: str, drug_b: str, rule: str | None = None) -> dict:
    rows = _candidate_rows(view, drug_a, drug_b, rule)      # positions into ctx.candidates
    p = view.ctx.pred
    shown = [{"line": ..., "syn_mean": p.mean_syn[i], "syn_std": p.std_syn[i],
              "inh_mean": p.mean_inh[i], "inh_std": p.std_inh[i]} for i in rows]
    return {"summary": _table(shown), "evidence": shown}
```

Then set `fn=` on the three declared `ToolSpec`s and pass the backends when building probes:

```python
# src/combo_agent/tools/probes.py:57-59 (in the repo): one probe per tool whose backend is supplied
def as_probes(backends: Mapping[str, Any], log: ToolCallLog | None = None) -> list[Probe]:
    return [_probe(spec, backends[spec.needs], log) for spec in registry.offered(backends)]

# PROPOSED call inside the agent, once per round
probes = as_probes({"features": store, "model": view, "oracle": view,
                    "literature": lit if self.use_literature else None},
                   log=ToolCallLog(run_dir / "tool_calls.jsonl"))
```

Notice `"literature": None` switches `search_literature` off, which is exactly the `agent_no_lit`
ablation, for free (`registry.offered` drops tools whose backend is missing, `registry.py:98-100`).

> **Why `query_model` returns predictions but never measured values.** The design's leak test scans
> every tool output for numbers that match a hidden result (§10). A prediction is allowed to be near
> the truth (that's the model doing its job). A *measured* value of an unrevealed experiment would be
> cheating. `get_history` only returns revealed values, which are fine: the selector already saw them.

**Gate.** Each tool has unit tests; a run of `eval/leak_scan.py` on a tool log of 100 random calls
finds nothing.

## 8. Step 4: the agent's memory, hypotheses and observations

### 8.1 What SHELDON is and what we borrow

**SHELDON** is a research framework from Stanford's OVAL lab for LLM agents that reason like a
scientist. Its core idea is **dual search**: keep two separate collections,
- **hypotheses** ("pair P works in context C because of mechanism M"), and
- **observations** (evidence: a revealed result, a paper, a database fact),

and label every hypothesis–observation pair as **Support**, **Refute**, **Neutral** or
**Unresolved**. Both collections are organized by **axes** (ways of slicing the space, such as
"pathway pair" or "lineage") and **regions** (one value on an axis, such as "MAPK × PI3K").

SHELDON is installed at a pinned commit, and its records look like this:

```python
# .venv/.../sheldon/methods/sheldon/state.py:43-79 (installed SHELDON, pinned 7fbf027)
class Hypothesis:  id, statement, rationale, region, born, parent, status, ..., scores, metrics, notes
class Observation: id, content, region, sources, round, origin, verdicts
```

**Recommendation (from the M1 gap analysis, still right): use SHELDON as a library, not as the main
loop.** SHELDON's built-in `sheldon` method is shaped "one question → one final answer". Our task is
"20 rounds, each ending in a batch of experiments, scored by the runner". So we keep our own campaign
runner and borrow SHELDON's LLM client (with its disk cache), its tool-calling loop (`LLM.converse`),
its probe wrapper, its prompt patterns, and its `FakeLLM` for tests.

### 8.2 Our records

The design gives the hypothesis record (§8). In our own code:

```python
# PROPOSED: src/combo_agent/agent/records.py  (pydantic, from design §8)
class Hypothesis(BaseModel):
    id: str                       # "H7"
    pair_scope: str               # "MEK inhibitor + PI3K inhibitor" or two drug IDs
    context: str                  # a rule, e.g. "KRAS_mut == 1 and PTEN_loss == 0"
    mechanism: str                # "MEK blockade relieves feedback that activates PI3K ..."
    level: Literal["mechanistic", "cross_cancer", "statistical"]
    status: Literal["retained", "setaside"]
    evidence: dict[str, Literal["support", "refute", "neutral", "unresolved"]]   # observation id -> label
    created_round: int
    setaside_round: int | None = None        # for the 3-round cooldown

class Observation(BaseModel):
    id: str                       # "O12"
    kind: Literal["result", "surprise", "literature", "database"]
    content: str
    provisional: bool             # literature not yet checked against our own results
    sources: list[str]            # PMIDs or triplet keys
    round: int
```

Three rules from the design, and why each exists:

| Rule | What it means | Why |
|:--|:--|:--|
| At most **20 live hypotheses** | the working set stays small | the LLM must read the whole set each round; a long list dilutes attention and costs tokens |
| **Set aside**, with a 3-round cooldown | a refuted idea is parked, not deleted, and may come back | early evidence is noisy (synergy replicates agree only at r ≈ 0.21); don't kill an idea on one bad result |
| Literature is **provisional** | a paper can *guide* but cannot *refute* | papers are about other cells and other assays; only our own measured results can rule an idea out here |

```diagram: lifecycle
 proposed ──► retained ──(selected, tested)──► support ──► stays retained
                 ▲                         └──► refute  ──► set aside ──(3 rounds)──► may be revived
                 └─────────────────────────────────────────────────────────────────┘
```

**Gate.** Round-trip tests: the state saves to JSON and loads back identical; the 20-hypothesis cap
and the cooldown are enforced in code, not by the prompt.

## 9. Step 5: the LLM round

Now the LLM arrives. One round, in order (design §8):

```diagram: round
 NUMERIC (no LLM):  1 Refit GP ──► 2 Flag surprises ──► 3 Shortlist (300)
                                                              │
 LLM:               4 Explore ──► 5 Select ≤5 hyps ──► 6 Candidate analysis (tools, ≤3 each)
                                                              │
                    7 Comparative analysis ──► 8 Assemble batch (≥4 UCB slots) + critic ──► 9 Run, update
```

| Stage | What the LLM does | Output (structured JSON) |
|:--|:--|:--|
| 4 Explore | reads the hypotheses, surprises, recent results; proposes new hypotheses or revives parked ones; may add axes | new `Hypothesis` drafts |
| 5 Select | picks at most 5 hypotheses worth testing this round | list of IDs |
| 6 Candidate analysis | for each chosen hypothesis, calls tools (up to 3 iterations): literature, `find_lines`, `query_model`, `get_history`; labels each piece of evidence | evidence labels |
| 7 Comparative analysis | proposes experiments whose outcome would *separate* two competing hypotheses | experiment requests |
| 8 Assemble | fills the batch; every LLM pick cites a hypothesis ID and the result it expects | batch draft |
| 8b Critic | a second LLM call checks for redundant picks, untestable picks, and leaks; one revision allowed | revised batch |
| 9 Exploit (after the reveal, next round) | marks each tested hypothesis retained or set aside | status updates |

### 9.1 Why "comparative analysis" is the clever part

Suppose two hypotheses both explain why trametinib + a PI3K inhibitor worked in one lung line:
- H1: "it works because of the KRAS mutation";
- H2: "it works because the line has low PTEN".

Testing the pair in another line that has *both* features teaches us nothing about which is right. A
line that is KRAS-mutant but PTEN-normal does: if it responds, H1 gains; if not, H2 gains. The
`find_lines` tool already answers "which lines satisfy this rule, and is it testable (at least 3 lines
per side)". This "choose the experiment that best separates explanations" is what a numeric selector
can't do, because it has no explanations to separate.

### 9.2 Assembling the batch: the safety-net slots

```diagram: batch
 16 slots:  [UCB][UCB][UCB][UCB] [H3][H3][H7][H7][H7][H2][H9][H9][H1][H1][H4][H7]
             └─ ≥4 model slots ─┘ └──────────── LLM picks, each citing a hypothesis ───────────┘
```

At least `min_model_slots = 4` of 16 come straight from the top UCB list. **Why:** if the LLM's ideas
are all wrong, the agent still runs a quarter-strength `bo_ucb`. It bounds how badly the agent can
lose, and it keeps the GP learning from good experiments.

```python
# PROPOSED: src/combo_agent/agent/assemble.py
class Pick(BaseModel):
    drug_a: str; drug_b: str; line: str
    hypothesis_id: str                       # must exist in the live set
    expected: Literal["hit", "high", "low"]  # a qualitative expectation, never a number (rule §1)
    reason: str

def assemble(ctx, picks: list[Pick], shortlist, ucb_order, batch_size, min_model_slots) -> list[Triplet]:
    batch = ctx.triplets(ucb_order[:min_model_slots])            # the safety net first
    for p in picks:
        t = resolve_pick(p)                                      # names -> IDs; must be untested + selectable
        if t not in batch and t is not None:
            batch.append(t)
        if len(batch) == batch_size:
            break
    for i in ucb_order:                                          # top up from UCB if the LLM came up short
        if len(batch) == batch_size:
            break
        t = ctx.triplets([i])[0]
        if t not in batch:
            batch.append(t)
    return batch
```

Notice `expected` is a word, not a number: the LLM states what it expects ("hit" / "high" / "low")
so the hypothesis can be checked later, without ever producing a numeric prediction.

### 9.3 Fallback: when the LLM fails

LLMs sometimes return broken JSON or cite hypotheses that don't exist. The design's rule (§8): if the
output fails schema checks **twice**, use `bo_ucb` for that round and log it. A campaign never crashes
and never stalls; the fallback rate is reported.

```python
# PROPOSED: inside AgentSelector.select
try:
    batch = asyncio.run(self._llm_round(ctx, shortlist, target))   # select() is sync; SHELDON's LLM is async
except AgentFailure as e:
    self.state.log_fallback(round_idx, str(e))
    batch = UCBSelector().select(ctx, batch_size, target, rng)
```

### 9.4 Calling the LLM with SHELDON

SHELDON's client gives us two calls (installed `sheldon/core/llm.py`):
- `LLM.complete(prompt, system=..., schema=SomePydanticModel)` (line 593): one call; with `schema`,
  the answer is validated JSON in `result.parsed`. Use it for Explore, Select, Assemble, Critic.
- `LLM.converse(prompt, tools=..., execute=..., max_iterations=...)` (line 622): a tool-calling loop.
  Use it for Candidate analysis, with `max_iterations=3`.

Its disk cache keys on the exact request (`_request`, line 563: "Also the cache key, so any edit is a
miss"). Re-running a campaign with the same prompts and state replays the same answers for free. That
gives the design's reproducibility check: "with a fixed seed, two runs give identical batches (the
agent with cached LLM calls)" (§7).

For tests, `FakeLLM` (line 955) returns scripted answers, so Steps 5–6 can be unit-tested with no API
key and no cost.

**Gate.** A full campaign with `FakeLLM` runs end to end; every LLM pick cites a live hypothesis; a
scripted broken answer triggers exactly one fallback round.

## 10. Step 6: safety rules for scored runs

A "scored run" is one whose numbers go into the report. These rules come from the agent-builder rules
in `known-issues.md`; each one closes a specific route by which the agent could cheat, or the result
could be wrong.

```diagram: leakage
 Route 1  DATA ACCESS   agent reads hidden results       ── outcome_guard(), no Oracle in context, no run_python, leak_scan on tool log
 Route 2  PAPERS        abstract reports the screen       ── leakage filter in search_literature (M5), audit log
 Route 3  LLM MEMORY    model already knows famous pairs  ── famous/middle/obscure split, memory probe, masked-name ablation
```

| Rule | Code | Why |
|:--|:--|:--|
| No `run_python` tool | `tools/probes.py:79-83` | its guard is a word filter; a snippet can still reach the labels file (A2, left open) |
| Log every tool call and scan the log | `ToolCallLog` (`probes.py:41`), `python -m combo_agent.eval.leak_scan <log>` | catches a hidden value showing up in any tool output (A4, fixed) |
| Run selection inside the runner's guarded loop | `lab/outcomes.py:149` `outcome_guard()`, armed at `runner.py:141` | any attempt to open an outcome file mid-campaign raises (A3, fixed) |
| Show only `candidate_frame()` columns | `lab/oracle.py:46` `CANDIDATE_COLUMNS` | don't join `pool.parquet` back in: it still has `n_reps` (A1, fixed) |
| Temperature 0 on selection calls | not in SHELDON's `_request` (`llm.py:563-591` sends no temperature) | reproducibility; needs a small wrapper (E4, open). Some models reject sampling parameters (`llm.py:582`), so check the chosen model |
| Literature off in masked-name runs | `"literature": None` in the backends | abstracts contain real drug names and would undo the masking (E7) |
| Token and dollar cap per campaign | PROPOSED: count `Usage` from each call; stop the LLM and fall back to `bo_ucb` at the cap | a runaway loop can't empty the budget; cost per hit is a reported metric (§11) |
| Version prompts and log their hash | PROPOSED: `src/combo_agent/agent/prompts/*.md`, hash in each log line | a reported number must trace to the exact prompt that made it |

> **In plain words.** Three locks on the answer sheet (the guard, the context that never holds the
> oracle, and the post-run log scan), plus a ban on the one tool known to pick a lock.

**Gate.** A deliberately "rogue" test agent that tries to open `labels.parquet` is stopped by the
guard, and a planted hidden value in a tool output is caught by `leak_scan`.

## 11. Step 7: the ablation variants

An **ablation** turns off one part of the system to measure what that part contributes. The design
lists three (§7, §10):

| Variant | What's removed | The question it answers |
|:--|:--|:--|
| `agent_no_lit` | literature search | does reading papers help, or is the agent just a fancier BO? |
| `agent_single_hyp` | SHELDON's separate observation space: one hypothesis list, no evidence labels | does SHELDON's dual search help? |
| masked names | drug names replaced by codes (targets and mechanism kept), literature off | is the gain reasoning or *memory*? |

The masked-name run is the most important for honesty. The M5 memory probe found that the LLM
(`gemini-3.5-flash-lite`), with no tools, can rank killing somewhat (Spearman ρ = 0.40, i.e. its
ranking agrees moderately with the truth) but not synergy (ρ = −0.05, no agreement). So any agent gain
on *killing* could partly be memory. If performance holds with masked names, the gain is reasoning; if
it collapses only on famous pairs, it was memory.

**Gate.** Each variant runs one campaign with `FakeLLM`, and the masked run's tool log contains no
real drug name (scan for the drug-synonym list).

## 12. Step 8: the M6 gate, a 3-seed pilot

The design's gate (§12): **a 3-seed pilot runs within the cost cap, and every batch pick cites a
hypothesis**. Run `agent` × 2 outcomes × seeds 0–2 with the cheap development model, then check:

1. every campaign finishes (fallback rounds are fine, but count them);
2. every non-safety-net pick cites a hypothesis that existed that round;
3. cost per campaign is under the cap;
4. `leak_scan` is clean on every tool log;
5. a rerun from cache reproduces the batches exactly.

**Correction to the plan:** the design says to pilot on OncoPolyPharmacology, but that second
benchmark was deferred in M1 (it has no synergy or killing scores). Pilot on our NCI-ALMANAC pool
instead, and record the change.

**Back-of-envelope cost (an estimate, not measured).** Per round, about 20 LLM calls (Explore, Select,
up to 5 × 3 tool turns, Compare, Assemble, Critic, a revision). That's about 400 calls per 20-round
campaign. At about 8,000 tokens in and 1,000 out per call, that's about 3.2 M input and 0.4 M output
tokens per campaign. With the README prices:

| Model (README) | Price per million tokens (in / out) | Per campaign | 80 campaigns (4 agent variants × 2 outcomes × 10 seeds) |
|:--|:--|--:|--:|
| `gemini-3.5-flash-lite` (development) | $0.30 / $2.50 | ≈ $2 | ≈ $160 |
| `gemini-4-hydrogen` (reported results) | $1.50 / $7.50 | ≈ $8 | ≈ $620 |

Prompt caching and the disk cache will lower this; long tool outputs will raise it. The pilot's job is
to replace these guesses with measured numbers, and then set the cost cap.

## 13. What comes after M6 (a preview)

- **M7, explanations and prediction checks (§9).** Every flagged hit gets an explanation with a
  level (mechanistic, cross-cancer, statistical). Each *mechanistic* one must carry a machine-checkable
  rule such as `KRAS_mut == 1 and PTEN_loss == 0`, **frozen before anyone looks at the held-out
  lines**. The rule grammar is already in the repo (`tools/rules.py:30-33`, at most 2 terms joined by
  `and`). M7 scores those rules on the 11 held-out lines and compares them with random rules and with
  the best rule a computer can mine from the training data.
- **M8, the full grid and the report (§11).** All selectors × 2 outcomes × 10 seeds, paired Wilcoxon
  tests (a test of whether one method wins on the same seeds more often than chance), Holm correction
  (a fix for running several tests at once), every number split by famous/middle/obscure pairs.

So M6 should already *store* what M7 needs: every hypothesis with its rule, its level and the round it
was registered in.

## 14. Decisions the team needs to make before Step 5

| Question | Options | Recommendation |
|:--|:--|:--|
| Which LLM, and what cost cap per campaign? | flash-lite for development, hydrogen for reported results (README) | keep that split; set the cap after the pilot measures real cost |
| May the agent see which lines are held out (A5)? | hide / allow and document | **hide them**: M7 needs predictions frozen without looking at those lines. Filter `find_lines`/`get_cell` output to selectable lines in scored runs |
| How do agent settings reach the runner? | env-var config / `selector_kw` on `run_campaign` | `selector_kw`, recorded in the run's settings |
| Pilot dataset | OncoPolyPharmacology (design) / our pool | our pool (the other set has no synergy/killing scores) |
| Budget, batch size, seed-set size | keep 320 / 16 / 32 or change | decide after Step 0's 10-seed grid, before any agent run |
| A2 (`run_python` can reach labels) | leave it out of scored runs / separate oracle process | leave it out (current rule); revisit only if the agent needs ad-hoc analysis |

## 15. Summary: the order of work

1. **Step 0:** rerun the GP baseline grid on 10 seeds; fix the bar and the campaign settings.
2. **Step 1:** `AgentSelector` that equals `bo_ucb`; identical campaigns prove the wiring.
3. **Step 2:** shortlist (200 UCB + 50 std + 50 wildcards) and surprise flags (|z| > 2).
4. **Step 3:** `query_model`, `resolve`, `get_history` on a read-only round view, never the oracle.
5. **Step 4:** hypothesis and observation records, the 20-hypothesis cap, the 3-round cooldown.
6. **Step 5:** the LLM round with SHELDON's client, ≥4 UCB slots, a critic, a `bo_ucb` fallback.
7. **Step 6:** scored-run safety: logs, leak scan, guard, no `run_python`, temperature 0, caps, prompt hashes.
8. **Step 7:** `agent_no_lit`, `agent_single_hyp`, masked names.
9. **Step 8:** a 3-seed pilot: every pick cites a hypothesis, cost under the cap, clean leak scan.

## Glossary

| Term | Plain meaning |
|:--|:--|
| Ablation | a version of the system with one part removed, to measure what that part adds |
| Batch | the 16 experiments chosen in one round |
| Bayesian optimization (BO) | choosing experiments using a model's guesses *and* its uncertainty |
| Budget | total experiments allowed per campaign (320) |
| Campaign | one full game: seed set, then rounds until the budget is spent |
| Critic | a second LLM call that checks the first one's batch for mistakes |
| Gaussian process (GP) | a statistical model that predicts a value and an error bar, and treats similar experiments as having similar results |
| Held-out lines | 11 cell lines no selector may choose, kept for testing explanations in M7 |
| Hit | an experiment in the top 5% for synergy (≥ 9.30) or killing (≥ 62.95) |
| Hypothesis | a claim "pair P works in context C because of mechanism M" |
| Leakage | any route by which the hidden answers reach the agent |
| LLM | Large Language Model, a text AI |
| Observation | a piece of evidence: a revealed result, a surprise, a paper, a database fact |
| Oracle | the simulated lab that reveals a result only when it is "run" |
| Probe | SHELDON's word for a tool the LLM can call |
| Seed set | 32 free results at the start of each campaign (round 0) |
| Selector | any strategy that picks a batch |
| SHELDON | Stanford OVAL's framework for agents that keep separate hypothesis and observation spaces |
| Shortlist | the 300 model-scored candidates the LLM reads each round |
| Standard deviation (std, σ) | the size of the model's error bar |
| Surprise | a result more than 2 error bars away from the model's prediction |
| Surrogate | a cheap stand-in for the lab: here, the GP |
| UCB | Upper Confidence Bound: guess + 2 × error bar; "how good might this plausibly be" |
| z-score | how many error bars the truth landed from the guess |
