# What must be fixed before we build the agent: a from-zero walkthrough

*Written 2026-11-29. Companion page: [`critical-issues-explained.html`](critical-issues-explained.html),
the same content as a styled web page. The team's short version of these issues, with the official
IDs (A1, C4, …) used below, is in the code repo at `docs/project-notes/known-issues.md`.*

No background is assumed. Every abbreviation is spelled out the first time it appears, and there is a
glossary at the end (§9). Code locations are written `file:line` and are relative to
`~/projects/cancer_drug_combinations/` (the code repo).

The problems in §3–§6 were checked against the code on 2026-11-29 (`main` = `538e8a8`), before any
fix. §8 describes the fixes made later that day, with the code that makes them. Numbers marked *recomputed* were
recalculated from the data for this document, not copied from earlier notes.

---

> **Status 2026-11-29:** A1, A3, A4, C4, D1, G1 and G2 are fixed. Each section says so, and **§8
> explains every fix step by step, with code**. A2 was left open on purpose. Every other issue here is
> still open. Baseline numbers from before this date are out of date and need a rerun (§8.9).

## 0. The answer first

| Question | Short answer |
|:--|:--|
| What are we building? | A program (the **agent**) that decides which cancer drug-combination experiments to run next, using both a statistical model and what scientists have published. We test it in a **simulated lab** where every result is already known but hidden. |
| What's done? | The data, the simulated lab, the statistical model, five simple competitor strategies (the **baselines**), and a guarded literature search. |
| What's not done? | The agent itself (milestone M6). |
| Can we start coding the agent? | Yes, the skeleton. But any **score** it gets would be meaningless until the problems below are fixed. |
| What kinds of problems? | **1. The exam can be cheated:** the agent can reach the hidden answers in several ways (§3). **2. The ruler is bent:** the statistical model and one competitor are mis-set, so "beating the baselines" doesn't mean much yet (§4). **3. The lab notebook is unreliable:** runs can't always be traced or replayed (§5). **4. Three settings are guesses** (§6). |
| Most urgent single fix? | **C4** (now fixed, §8.4): the statistical model currently treats every cell line as unrelated to every other one. The agent will use this same model as its calculator (§4.1). |

---

## 1. The project, step by step

### Step 1. The question

Cancers that resist one drug are often treated with **two drugs at once** (a *combination*). There
are far too many possible pairs to test them all, so real labs choose a few experiments at a time,
look at the results, then choose the next few.

We ask two questions:

1. Can a program that **reasons about how drugs work** (reading the literature, forming hypotheses)
   find strong combinations **in fewer experiments** than simple number-crunching strategies?
2. When the program says "this pair works *because of* mechanism X," does that explanation correctly
   predict which **other** cancer cells will respond?

### Step 2. The data: what one "experiment" is

We use the **NCI-ALMANAC** screen (NCI = the US National Cancer Institute; ALMANAC = "A Large Matrix
of Anti-Neoplastic Agent Combinations"). It measured many drug pairs on many cancer cell lines.

- A **cell line** is a population of cancer cells grown in the lab from one patient's tumour. We have
  **57**. Each belongs to a **lineage** (the tissue it came from: lung, breast, blood, …).
- An **experiment** is a *triplet*: (drug A, drug B, cell line). We have **272,357** of them:
  4,939 drug pairs × up to 57 lines, using 101 drugs.
- Each experiment has two measured numbers:
  - **Synergy** (the **Bliss** score, stored as `y_syn`): do the two drugs together do *more* than
    you'd expect from each one alone? Large and positive means the drugs help each other.
  - **Killing** (the **CSS** score, "combination sensitivity score", stored as `y_inh`, for
    "inhibition"): how strongly the pair kills or stops the cells, whatever the reason.
- A **hit** is an experiment in the top 5% of all experiments: synergy ≥ **9.30** or killing ≥
  **62.95**. Hits are what every strategy is trying to find.

### Step 3. The simulated lab (the "oracle")

We freeze all the measurements in a table that nobody may read except one piece of code, the
**oracle** (`src/combo_agent/lab/oracle.py`). The measured results are called **labels** (as in "the
answer label on each experiment"), and they live in `data_cache/processed/labels.parquet`
(*parquet* is just a file format for tables).

A strategy asks the oracle to "run" a batch of experiments. The oracle checks the request and only
then reveals those results:

```python
# src/combo_agent/lab/oracle.py:170-175
def run(self, batch):
    """Run a batch and reveal its outcomes, or raise OracleError and change nothing."""
    triplets = [_as_triplet(t) for t in batch]
    self._check(triplets, size_limit=self.batch_size, check_budget=True)
    self._round += 1
    return self._reveal(triplets, charge=True)
```

`_check` (`oracle.py:200-217`) refuses the **whole batch** if it is too big, repeats an experiment,
asks for one already run, asks for a **held-out** line (below), or would go over budget.

**Held-out lines.** 11 of the 57 cell lines are locked away for the whole campaign. They're used only
at the end, to test question 2: if the agent says "this works in cells with mutation X," we check that
prediction on lines it never saw. The other 46 lines are **selectable**.

### Step 4. A campaign: seed set, rounds, batches, budget

One simulated lab project is a **campaign**:

1. Every campaign starts with the same 32 free, already-revealed experiments, the **seed set**
   (round 0). There are 10 different seed sets, one per random **seed** (repeat number), so each
   strategy is tested 10 times.
2. Each **round**, the strategy picks a **batch** of 16 experiments, and the oracle reveals them.
3. This repeats until the **budget** of 320 experiments is spent (20 rounds).
4. Score: how many hits did it find?

For scale: hits are 5% of experiments, so pure random picking finds about 16 hits in 320 tries.

```
seed set (32, free) ──► round 1: pick 16 ──► reveal ──► round 2: pick 16 ──► … ──► 320 spent
                          ▲                    │
                          └── refit model ◄────┘
```

### Step 5. The statistical model (the "surrogate")

Before each round, a statistical model is retrained on everything revealed so far. It predicts, for
each of the ~219,000 untested experiments, a **best guess** and an **error bar** (how unsure it is).
It's called a **surrogate** because it stands in for the real lab: it's cheap to ask.

Ours is a **Gaussian process** (**GP**, `src/combo_agent/models/gp.py`). The intuition:

> A GP predicts an untested experiment by looking at **similar** experiments it has already seen. If
> a very similar experiment was a hit, it guesses "probably a hit" with a small error bar. If nothing
> similar has been seen, it falls back to "average" with a large error bar.

Everything therefore depends on **what the GP considers "similar"**. That is set by a **kernel**: a
function that scores how alike two experiments are, from 0 (unrelated) to 1 (identical). Ours
multiplies two parts:

- **Drug-pair similarity:** how alike the two drugs' chemical structures and protein targets are
  (measured with the **Tanimoto** score, the share of features two drugs have in common).
- **Cell-line similarity:** how alike the two cell lines' gene-activity profiles are. The profiles
  are compressed into 16 summary numbers per line (**principal components**, or **PCs**: the 16
  directions in which the lines differ most).

### Step 6. The competitors (the "baselines")

The agent must beat five simple strategies, all in `src/combo_agent/selectors/baselines.py`:

| Name | What it picks | Code |
|:--|:--|:--|
| `random` | experiments at random | `baselines.py:59` |
| `greedy` | the highest best guesses ("go where the model expects the most") | `baselines.py:70-76` |
| `uncertainty` | the biggest error bars ("go where the model knows least") | `baselines.py:80-86` |
| `bo_ucb` | best guess + 2 × error bar, spread out so the batch isn't 16 near-copies | `baselines.py:117` |
| `bo_qei` | the batch with the largest expected improvement over a reference value | `baselines.py:154-169` |

**BO** = **Bayesian optimization**: the family of methods that use a model with error bars to balance
*exploiting* (picking what looks good) against *exploring* (picking what's unknown). **UCB** = "upper
confidence bound" (optimistic guess = best guess + some of the error bar). **qEI** = "batch expected
improvement" (*q* is the batch size).

Today, `bo_ucb` is the strategy to beat. With the GP, over seeds 0–4, it finds **94.0 synergy / 202.2
killing hits** in 320 experiments, against 16.2 / 15.2 for random. These numbers are **provisional**
for the reasons in §4.

### Step 7. Every strategy sees the same, limited information

A strategy never touches the oracle. Each round it receives a `SelectionContext`:

```python
# src/combo_agent/selectors/base.py:20-35
@dataclass(frozen=True)
class SelectionContext:
    candidates: pd.DataFrame       # untested, selectable experiments ("keys and metadata, no outcomes")
    history: Sequence[Result]      # every revealed result so far
    model: Surrogate | None = None # the shared GP, refit this round
    pred: Prediction | None = None # its best guess and error bar for every candidate
```

and must return 16 experiments. The agent will be one more strategy with this same interface.

### Step 8. The literature search and its leakage filter

The agent may search **PubMed** (the US National Library of Medicine's database of biomedical paper
abstracts) through a tool, `search_literature` (`src/combo_agent/literature/retrieval.py`). Some
papers report the very screen we're using, or retrain models on it. Reading them would be like
reading the answer key, so a **leakage filter** (`src/combo_agent/literature/leakage.py`) blocks
them. *Leakage* means hidden answers reaching the agent by a side route.

### Step 9. The agent (not built yet)

The agent will use an **LLM** (large language model; here Google's Gemini, through the **SHELDON**
framework from Stanford's OVAL lab) to:

1. read the model's predictions (tool `query_model`) and the literature;
2. propose hypotheses ("MEK inhibitors plus PI3K inhibitors should synergize in KRAS-mutant lines");
3. turn hypotheses into experiments (tool `resolve`);
4. pick the batch, look at the results (tool `get_history`), and update.

Those three tools are declared but not written yet (`src/combo_agent/tools/registry.py:73-83`).

---

## 2. Why "fix first" matters: two promises

The whole project rests on two promises:

1. **The agent can't see the answers before it "runs" an experiment.** If it can, a high score
   measures cheating, not reasoning.
2. **The competitors are as good as they should be, and the scoring is fair.** If the competitors are
   crippled, beating them proves nothing.

§3 covers threats to promise 1, §4 to promise 2, and §5–6 to our ability to trust and repeat any
number at all.

Each issue below follows the same pattern: **the idea in plain words**, **where it is in the code**,
**why it matters for the agent**, and **the fix**. Issue IDs match `known-issues.md`.

---

## 3. Group 1: the exam can be cheated (label leakage)

These must be fixed **before the first scored agent run**.

### 3.1 A1: the candidate list carries a hint (`n_reps`)

> **Fixed 2026-11-29.** The oracle now keeps `n_reps` private and shows it only in a reveal; `candidate_frame()` returns only the triplet keys, split and line metadata (`src/combo_agent/lab/oracle.py`, `CANDIDATE_COLUMNS`). The section below describes the problem as it was.

> **In plain words.** NCI measured some experiments twice, and our data records that as
> `n_reps = 2` ("number of replicates"). NCI didn't repeat experiments at random: it tended to re-test
> the interesting ones. So "measured twice" is a clue about the result, and that clue is printed next
> to every **untested** experiment the agent can choose from.

> **Analogy.** An exam where the teacher has quietly underlined some questions, and the underlined
> ones tend to be worth more points.

**The numbers** (*recomputed*, selectable experiments only):

| `n_reps` | Experiments | Mean synergy | Share that are synergy hits |
|--:|--:|--:|--:|
| 1 | 211,804 | 0.004 | 5.0% |
| 2 | 7,435 (171 drug pairs) | **1.42** | 5.8% |

The average synergy is more than 300 times higher when `n_reps = 2`. The hit rate is only slightly
higher, but a model or an LLM that notices the column gets a free signal it shouldn't have.

**Where it is.** `n_reps` is written into the *public* pool table instead of the private labels table:

```python
# src/combo_agent/data/freeze_pool.py:176
pool = e[KEY + ["split", "lineage", "depmap_id", "depmap_is_proxy", "family_id", "study_id", "n_reps"]]
```

and the oracle hands those pool rows out as the candidate list:

```python
# src/combo_agent/lab/oracle.py:166-168
def candidate_frame(self) -> pd.DataFrame:
    """The same candidates as pool rows (keys and metadata, no outcomes). Faster for big pools."""
    return self._pool.loc[self._selectable & ~self._revealed].copy()
```

The docstring says "no outcomes," but `n_reps` behaves like part of one. The project design (§5)
says `n_reps` should be returned only when an experiment is revealed.

**Why it matters for the agent.** Nothing uses `n_reps` on candidates today. But the agent will read
the candidate table, and an LLM is very good at spotting a column that correlates with success.

**The fix.** Drop `n_reps` from `candidate_frame()` (quick), or move it into the labels file in a new
data version, `m1-data-v2` (clean). Add a test that candidates carry only the triplet keys, the split
and line information.

### 3.2 A2: the Python sandbox can open the answer key

> **Still open (left unfixed on purpose, 2026-11-29).** Don't offer `run_python` in scored runs.

> **In plain words.** The agent may get a tool, `run_python`, that runs small Python programs it
> writes. Those programs run on the same computer, with the same file access, as the hidden labels
> file. The only protection is a **word filter**: it refuses programs containing words like
> `parquet` or `data_cache`.

> **Analogy.** Locking the answer key in a drawer, then telling students "don't say the word
> *drawer*." A student can still open it.

**Where it is.**

```python
# src/combo_agent/tools/probes.py:21
BLOCKED_IN_CODE = (*sorted(DENIED_FILES), "data_cache", "parquet", "COMBO_DATA_CACHE")

# src/combo_agent/tools/probes.py:50-62
class GuardedPythonProbe(PythonProbe):
    async def run(self, **kwargs):
        code = str(kwargs.get("code", ""))
        hit = next((s for s in BLOCKED_IN_CODE if s.lower() in code.lower()), None)
        if hit:
            return ProbeResult(summary=f"snippet refused: it mentions {hit!r}. ...", ok=False)
        return await super().run(**kwargs)
```

A program can avoid the forbidden words by building them from pieces (`"par" + "quet"`), listing
folders, or working out the project folder from where Python is installed. The code's own comment
admits this is "a tripwire, … not a guarantee" (`probes.py:18-20`).

**Why it matters for the agent.** An LLM that writes code to "look around" could find the file
without meaning to cheat. One accidental read invalidates the whole run.

**The fix.** Put the labels where the agent's process physically can't reach them: run the oracle as
a **separate process** (a small server the agent talks to), so the agent process never has the file
on its disk view. This works on macOS too. Until then, rule 2 of the team's agent-builder rules
applies: **don't offer `run_python` in scored runs.**

### 3.3 A3: the "who reads the labels" test only looks for one spelling

> **Fixed 2026-11-29.** One list of every outcome file (`src/combo_agent/lab/outcomes.py:OUTCOME_FILES`), a static test that scans for all of them and `_Oracle__`, and a runtime guard, `outcome_guard()`, that refuses to open them while a campaign is selecting, even when the path is built from pieces. The section below describes the problem as it was.

> **In plain words.** A test checks that only approved files mention the labels file. But it looks
> for the literal text `labels.parquet`, so code that spells it differently, or reads one of the
> *other* files that also contain results, passes unnoticed.

```python
# tests/test_label_access.py:29
PATTERN = re.compile(r"labels\.parquet|LABELS_FILE|[\"']labels[\"']")
```

(A **regex**, short for *regular expression*, is a text-search pattern; this one matches three
spellings.) It doesn't catch, for example:

- `"label" + "s.parquet"`;
- `oracle._Oracle__y`, the oracle's private copy of the answers (Python lets you reach "private"
  attributes by that longer name);
- other files that also hold results: `interim/experiments.parquet`, the raw downloads,
  `processed/self_pairs.parquet`, and the `runs/**/*.reveals.parquet` files every campaign writes.

The test meant to prove the check works only runs the pattern on a string:

```python
# tests/test_label_access.py:47-50
def test_scan_catches_a_selector_that_reads_labels(tmp_path):
    rogue = 'import pandas as pd\nlab = pd.read_parquet("data_cache/processed/labels.parquet")\n'
    assert PATTERN.search(rogue)
```

> **Analogy.** A spam filter that only blocks one exact phrase, tested only on that phrase.

**Why it matters for the agent.** The agent's code will be new and large. This test is our main
automatic guard against someone (or the agent's own tools) quietly reading answers.

**The fix.** Keep one list of all result-bearing files (`OUTCOME_FILES`) and scan for every name on
it plus `_Oracle__`. Add a runtime guard: Python's `sys.addaudithook` lets us intercept every file
`open` during a campaign and stop any attempt to open a result file. Make the "rogue" test scan a
real file.

### 3.4 A4: the tool-output leak scan can't fail

> **Fixed 2026-11-29.** Tool calls can be logged (`ToolCallLog`), and `src/combo_agent/eval/leak_scan.py` flags any output that names an experiment next to its measured value, at any rounding. The section below describes the problem as it was.

> **In plain words.** A second test is supposed to catch tools that print a hidden result. It runs
> the tools on made-up calls, then searches the output for any number with **exactly 3 decimals**
> that matches a label. But the tools round to 2 decimals, so a leaked result printed as `12.35`
> slips through. And it never checks the two richest outputs: the `run_python` preload and
> `search_literature`.

```python
# tests/test_tools.py:249-251
def _label_matches(text: str, labels: set[str]) -> set[str]:
    text = _P_VALUE.sub(r"\1<p>", text)
    return {m for m in re.findall(r"-?\d+\.\d{3}", text) if m in labels}
```

`_all_outputs` (`tests/test_tools.py:225-240`) builds the text from scripted calls, not from what
tools actually returned in a real run.

> **Analogy.** Testing a smoke alarm by holding it next to a cold candle.

**The fix.** Scan the **real tool-call logs** of agent runs. Flag any output that names a specific
experiment together with a number for it, at any rounding.

### 3.5 A5: the tools tell the agent which lines are held out

> **In plain words.** The `get_cell` tool prints each cell line's split ("selectable" or
> "heldout"), and `find_lines` can list held-out lines. No results leak. But question 2 of the
> project needs the agent to commit to its predictions *before* anyone looks at the held-out lines.
> If it can study those lines' genetics while forming hypotheses, it can tailor explanations to them.

```python
# src/combo_agent/tools/omics.py:93  (inside get_cell)
"split": row["split"], "mutated_drivers": mutated, ...
```

**The fix.** This needs a **team decision**. The handoff recommends hiding held-out lines from the
tools (`docs/HANDOFF-m2-m5.md` §8).

### 3.6 E1, E2, E3: the literature filter has holes, and its test can't see them

> **In plain words.** One of the filter's rules, `pair_and_line`, blocks any abstract that names
> **both drugs of a pair in our pool and one of our cell lines**. Such an abstract may well report the
> exact result we're hiding. The rule finds names with text patterns, and those patterns miss common
> ways people write them.

What the patterns miss (E1):

| Written as | Why it's missed | Where |
|:--|:--|:--|
| "cisplatin-resistant" | a drug name followed by a hyphen doesn't count as a match | `leakage.py:101-104`: the `(?![\w-])` part means "not followed by a letter or hyphen" |
| "H460" (for NCI-H460) | the `NCI-` prefix is required | `leakage.py:112-127` |
| "MDA‐MB‐231" with a Unicode hyphen (‐ instead of -) | only the plain hyphen is allowed between parts | `leakage.py:120`, `[\s-]?` |
| Gleevec, Taxotere, DOX, PTX, CBDCA | brand names and abbreviations aren't in the name list | `src/combo_agent/data/curated/drug_pubmed_terms.csv` |

```python
# src/combo_agent/literature/leakage.py:101-104
def _drug_pattern(terms):
    alts = sorted({re.escape(t) for t in terms}, key=len, reverse=True)
    # (?<![\w-]) / (?![\w-]): "5-FU" must not match inside "15-FU1"; hyphens count as word characters.
    return re.compile(r"(?<![\w-])(?:" + "|".join(alts) + r")(?![\w-])", re.I)
```

**E2.** The filter "passed its gate": it blocked 23 of 23 known leaky papers in the test set
(`tests/fixtures/m5/leakage_testset.jsonl`). But **no paper in that set is caught only by
`pair_and_line`**, so the gate never tested the rule with the holes. Also, 7 of the 16 reanalysis
papers are caught only by a rule (`synergy_ml`) that was added *after* looking at the set, and the
"clean" papers are all easy to tell apart.

> **Analogy.** A goalkeeper who saved every shot in practice, when every shot was aimed straight at
> them.

**E3.** There are **no unit tests** for the filter or the search tool (`tests/test_leakage.py`
doesn't exist), including the audit log that records every search.

**The fix.** Allow a trailing hyphen, make `NCI-` optional, turn all hyphen variants into a plain
hyphen before matching, and add brand names and abbreviations. Add test papers that only
`pair_and_line` can catch, plus hard "clean" papers. Write `test_leakage.py` and `test_retrieval.py`.

### 3.7 E7: in "masked-name" runs, the literature search unmasks the drugs

> **In plain words.** One planned experiment hides real drug names from the LLM (calling them
> "drug 17") to test whether it relies on memorized facts. But abstracts returned by
> `search_literature` contain the real names, which undoes the masking.

**The fix.** Turn `search_literature` off in masked-name runs, or replace drug names in its output.

### 3.8 E4: no "temperature" is sent to the LLM

> **In plain words.** An LLM's **temperature** controls randomness: at 0 it gives the same answer to
> the same question every time; higher values make it vary. The design requires temperature 0 and a
> cache keyed by (prompt, model, temperature), so any run can be replayed exactly. Our calls don't
> send a temperature, so the provider's default (usually above 0) applies.

```python
# src/combo_agent/literature/probe.py:124
res = await llm.complete(prompt, model=model, schema=ProbeAnswer, tag="memory_probe", cache_prompt=False)
```

**Why it matters for the agent.** Every agent decision is an LLM call. Without temperature 0, two
runs of the same campaign can pick different experiments, and we can't tell a real effect from luck
or replay a run to debug it.

**The fix.** Pass `temperature=0` explicitly on every selection and probe call, and include it in the
cache key.

---

## 4. Group 2: the ruler is bent (the model and the baselines)

These must be fixed **before any comparison between the agent and the baselines**. Several also
matter for the agent itself, because the agent will use the **same GP** as its calculator.

### 4.1 C4 (top priority): the GP treats every cell line as unrelated

> **Fixed 2026-11-29.** The cell kernel now reads the components scaled to [0, 1] (`GPFeatures.cell_unit`). On the real seed sets, two different lines now have mean similarity 0.22–0.42 (was 0.0008). The section below describes the problem as it was.

> **In plain words.** The GP needs to know how far apart two cell lines can be and still count as
> "similar." That distance is the **lengthscale**: small means "only near-identical lines are
> similar," large means "even fairly different lines inform each other." The GP learns the
> lengthscale from data, but it starts from a **prior**, a built-in default belief about what values
> are reasonable. Our prior was designed for inputs that run from 0 to 1. Our inputs actually run from
> about −3 to +4. With only 32 to 352 data points, the GP stays near the default, so every other cell
> line looks infinitely far away.

> **Analogy.** Judging whether two cities are "nearby" with a rule tuned for meters, when the map is
> in kilometers. Every other city looks impossibly far, so you never use what you know about one city
> to guess about another.

**Where it is.** The cell inputs are **standardized** (rescaled so each has average 0 and spread 1):

```python
# src/combo_agent/models/gp.py:138-139
sd = pcs.std(0)
pcs = (pcs - pcs.mean(0)) / np.where(sd > 1e-12, sd, 1.0)
```

but the prior on the lengthscale assumes inputs scaled to the range 0 to 1:

```python
# src/combo_agent/models/gp.py:173   (d = 16 summary numbers per line)
lengthscale_prior=LogNormalPrior(math.sqrt(2) + math.log(d) / 2, math.sqrt(3)),
```

This prior's most likely value (its *mode*) is **0.82**. The review found that at 32 data points all
16 lengthscales sit right there.

**What that does** (*recomputed* on the real 57 lines). The table shows the average cell-line
similarity the GP uses between two *different* lines (1 = identical, 0 = unrelated):

| Lengthscale | Average similarity between two different lines | Most similar pair |
|--:|--:|--:|
| **0.82** (where it sits now) | **0.0008** | 0.12 |
| 4 | 0.34 | 0.87 |
| 16.4 (the prior's median) | 0.91 | 0.99 |

At 0.82 the cell-line part of the kernel is nearly **"identical to itself, unrelated to everything
else."** For synergy, the GP learns nothing from line A about line B. Each line is an island, so it
has to rediscover every pattern separately in every line.

**Why it matters for the agent.**

- The agent's "calculator" (`query_model`) will be this GP. Fed hypotheses like "this works in
  KRAS-mutant lines," a GP that can't carry information across lines can't back them up.
- It's the most likely reason the GP's synergy results are only a tie with the old model (G3), so
  the baseline numbers will change once it's fixed.

**The fix.** Rescale the cell inputs to 0–1 (or rescale the prior to match standardized inputs).
Consider adding a separate "this line responds to everything" term to the kernel. Then re-run the
baselines (G4).

### 4.2 D1: `bo_qei` aims at the wrong target

> **Fixed 2026-11-29.** `bo_qei` now scores expected improvement over the public hit threshold, in closed form, over all candidates. The old version is kept as `bo_qei_best`. The section below describes the problem as it was.

> **In plain words.** `bo_qei` scores a batch by how much it is expected to **improve on a reference
> value**. The reference it uses is the **best value seen so far** (the *incumbent*). But we score
> strategies by **number of hits**, and a hit only has to clear 9.30 (synergy). In most seed sets the
> best value already seen is far above 9.30, so `bo_qei` hunts for record-breakers and ignores
> experiments that are near-certain hits but not records.

> **Analogy.** A talent scout told to find people who can run 100 m in under 12 seconds, who only
> recruits people likely to beat the world record. They'll recruit very few.

```python
# src/combo_agent/selectors/baselines.py:167-169
values = [r.y_syn if target == "syn" else r.y_inh for r in ctx.history]
incumbent = max(values) if values else -np.inf
return ctx.triplets(short[greedy_qei(samples, incumbent, batch_size)])
```

Best value in each seed set (*recomputed*):

| Seed | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| Best synergy in seed set (hit threshold 9.30) | **48.6** | 14.4 | 12.2 | 19.1 | 16.8 | 10.9 | 7.0 | 10.2 | 15.9 | 7.4 |
| Best killing in seed set (hit threshold 62.95) | 72.4 | 68.6 | 90.5 | 87.3 | 75.5 | 88.9 | 69.0 | 72.4 | 79.7 | 58.9 |

In seed 0, a candidate the model expects at 20 (a likely hit) is worth almost nothing to `bo_qei`,
because 20 is far below the reference of 48.6.

**Why it matters for the agent.** A baseline that is weak by mistake makes the agent look better than
it is. Reviewers would rightly say "you beat a broken baseline."

**The fix.** Add a hit-aware version: *probability of a hit*, or expected improvement measured from
the hit threshold. Keep the current version under its own name as the "literal design" variant.

### 4.3 G2: the GP piles its picks into one easy cell line

> **Fixed 2026-11-29 (reporting).** The metrics report now shows distinct hit pairs, lines with hits and the share of picks in the most-picked line next to raw hits. No cap per line was added. The section below describes the problem as it was.

> **In plain words.** A hit is defined with **one cutoff for the whole pool**, but some cell lines
> are much easier to kill than others. For killing, two lines clear the cutoff in 33% of their
> experiments, while the median line does so in 3%. A strategy that finds one fragile line and stays
> there scores many hits without learning much about drug pairs.

From `docs/project-notes/gp-surrogate.md` §9.4 (killing, average per campaign):

| Strategy | Hits | Distinct hit drug pairs | Lines with hits | Share of picks in the single most-picked line |
|:--|--:|--:|--:|--:|
| greedy, old ensemble model | 104 | 56 | 19 | 26% |
| greedy, GP | 186 | 186 | **1.6** | **98%** |
| bo_ucb, old ensemble model | 61 | 38 | 18 | 16% |
| bo_ucb, GP | 202 | 133 | 10 | 43% |

> **Analogy.** A fisher who scores "fish caught" by emptying one stocked pond. The number is high, but
> it says little about fishing skill.

**Why it matters for the agent.** Suppose the agent explores many lines, as a scientist would, and
finds fewer raw hits than GP greedy. It would "lose" on a metric that rewards camping. The comparison
needs metrics that show this.

**The fix.** Report **distinct hit pairs** and **lines covered** next to raw hits (together with
issue D6, diversity by target class). Decide as a team whether to cap picks per line.

### 4.4 G1, G3, G4, C8: the GP hasn't passed its own checks yet

> **G1 fixed 2026-11-29** (`src/combo_agent/models/calibrate.py`, report `artifacts/m3/gp_calibration.md`): the gate passes (80% coverage 0.86 synergy / 0.82 killing, swap test exact, refit under 20 s). G3, G4 and C8 are still open.

- **G1: no formal calibration check.** *Calibration* means "when the model says 80% sure, it is right
  80% of the time." The design's gate (80% coverage on a test split, a swap test, refit under 60 s)
  was only ever run on the old ensemble model (`src/combo_agent/models/legacy/calibrate.py`). The GP
  looks well calibrated inside campaigns (±1 error bar covers 68–70%, as it should), but the formal
  gate hasn't been run.
- **G3: the synergy advantage isn't established.** For synergy, the GP and the old model tie within
  noise. Re-test after C4.
- **G4: the reference results have only 5 repeats** (seeds 0–4, folder `runs/gp_compare/`, not in
  git). The final comparison needs all 10 seeds, in a new folder: `--grid main --out runs/m4_gp_main`.
- **C8: the error bars favour near-duplicate drug pairs.** Two details make the GP's uncertainty
  depend on the *shape* of a drug pair rather than on what's been seen:
  - the starting ("prior") uncertainty grows with how similar the pair's two drugs are to each other
    (`gp.py:304-309`: `s_int * (1.0 + kab ** 2)`);
  - the predicted noise ignores how many times an experiment was measured (`gp.py:456`).

  So the `uncertainty` baseline gravitates to near-duplicate pairs. The fix is to normalize the pair
  kernel.

---

## 5. Group 3: the lab notebook is unreliable (bookkeeping)

These must be fixed **before comparisons** (D2–D4) or **before scored runs** (C13). They don't change
any result; they decide whether we can trust, trace and repeat one.

### 5.1 D3: "resume" silently reuses old runs with different settings

> **In plain words.** A full comparison is hundreds of campaigns, so the runner can resume after a
> crash: it skips any campaign whose output file already exists. It doesn't check that the file was
> made **with the same settings**. Change the model or a parameter, reuse the folder, and the old
> results are silently mixed with the new ones.

```python
# src/combo_agent/eval/runner.py:208-209
if rounds_path.exists():
    return f"skip {spec.run_id}"
```

The run's summary file (the *manifest*) is also overwritten on every start
(`runner.py:274-275`), so the record of the earlier settings is lost.

**The fix.** Store a fingerprint (a *hash*) of each run's settings next to its output and refuse to
resume on a mismatch. Until then: **a new `--out` folder for every configuration.**

### 5.2 D2, D4: a run can't say exactly which code and settings made it

- **D2.** The manifest records the git commit and whether there were uncommitted changes
  (`runner.py:238-249`), but not *what* the changes were. The old M4 results say "commit `ac79169`,
  dirty," while M4 itself wasn't committed yet. **Fix:** commit before a grid run, or save the
  `git diff` and a hash of `src/`, plus hashes of the drug and cell feature tables.
- **D4.** There's no settings file per run; settings come from built-in presets plus command-line
  flags (`runner.py:71-77, 297-315`). **Fix:** one YAML (a plain-text settings format) or pydantic
  config per run, copied into the run folder.

### 5.3 C13: the oracle's own log is never switched on

> **In plain words.** The oracle can write a line to a log file (a **JSONL** file: one JSON record
> per line) for every batch it reveals (`oracle.py:228-233`). Campaigns never turn this on
> (`runner.py:130` doesn't pass a log path), and refused requests aren't logged at all. For the
> agent, this log is the independent record of exactly what it asked for and when, which is what an
> auditor would want.

**The fix.** Pass `log_path` in campaigns, and log refusals too.

---

## 6. Group 4: three settings are still guesses

| Setting | Value | Where |
|:--|--:|:--|
| Batch size | 16 | `src/combo_agent/lab/oracle.py:40` |
| Budget | 320 | `src/combo_agent/lab/oracle.py:39` |
| Seed-set size | 32 | `src/combo_agent/lab/splits.py:69` |

> **In plain words.** The design calls "320 × 16" a guess, and the seed-set size was never justified.
> Every agent result will be reported at these values, and they change the story:
> - too small a budget, and nobody can be told apart from luck (random finds 1.6 hits in 32 tries);
> - too large, and every strategy looks good;
> - batch size trades "more rounds of learning" against "more LLM calls and cost."

**The fix.** Cheap sweeps with the baselines only, no LLM (plan in this repo:
[`open-parameters.md`](open-parameters.md)). For example, run `random` and `bo_ucb` at budgets
80 / 160 / 320 / 640 and see where the curves separate and flatten. Do this **after C4 and D1**, so
the sweep uses the corrected model and baseline.

---

## 7. What to do, in order

| Step | Fix | Why this order |
|--:|:--|:--|
| 1 | **C4** (rescale the GP's cell inputs), then **D1** (hit-aware `bo_qei`), then the GP calibration gate (**G1**) | These fix the model that the agent and every baseline share. Everything downstream depends on them |
| 2 | **A1** (drop `n_reps` from candidates), **A2** (oracle in a separate process), **A3** (scan all outcome files, runtime file-open guard) | Structural fixes that the agent code will be written against. Cheaper before the agent exists than after |
| 3 | **D2–D4, C13, E4** (traceable runs, settings check on resume, oracle log, temperature 0) | So that every run from now on can be trusted and replayed |
| 4 | Parameter sweeps (§6), then the 10-seed GP baseline grid (**G4**) with diversity metrics (**G2**) | Gives the final numbers the agent must beat |
| 5 | **E1–E3, E7, A4, A5** (filter holes and tests, masked runs, real-log leak scan, held-out decision), in parallel with building the agent skeleton | These guard the agent's tools; they can be built alongside it, but must be done before the first scored run |

What can wait until the report: most data issues (B-series, for example pemetrexed carrying a
bacterial target), the explanation-rule issues (C11, C12), and the extra metric splits (D5–D8).

---

## 8. What we fixed on 2026-11-29

Seven of the issues above were fixed on 2026-11-29: **A1, A3, A4, C4, D1, G1 and G2**. **A2 was left
open on purpose**, and every other issue in §3–§6 is still open. The changes are in the code repo and
were not yet committed when this was written.

This section explains each fix the same way §3–§4 explained each problem: the idea in plain words,
the code that does it, and how we checked that it works. Code is quoted from the code repo
(`~/projects/cancer_drug_combinations/`) with `file:line`.

### 8.0 The fixes at a glance

| Issue | The problem, in one line | What we changed | How we know it works |
|:--|:--|:--|:--|
| A1 | The candidate list showed `n_reps`, a hint about the result | The oracle keeps `n_reps` private and only returns it when an experiment is run | A test checks the exact columns a candidate may carry, on toy and real data |
| A3 | The "who reads the answers" test looked for one file name | One list of **every** file with results; a test that scans for all of them; a **runtime guard** that blocks opening them during a campaign | The guard stops 10 different ways of reading a file, including a name built from pieces; a rogue strategy is stopped mid-campaign |
| A4 | The tool-output leak test could never fail | Every tool call can be logged; a new scanner checks the logs for a result printed next to its own experiment, at any rounding | Planted leaks at 1, 2 and 3 decimals are caught; a real logged session comes back clean |
| C4 | The model treated every cell line as unrelated | The cell-line inputs are rescaled to the range 0 to 1, which is what the model's default belief assumes | Average similarity between two different lines: **0.0008 → 0.22–0.42** |
| D1 | `bo_qei` chased record-breakers instead of hits | `bo_qei` now measures improvement from the **hit threshold**; the old version is kept as `bo_qei_best` | A sure hit now outranks a long shot; tests check the ordering |
| G1 | The model had never passed its formal calibration check | A calibration gate for the model, run on the real data | **Passed:** 80% error bars contain the truth 86% (synergy) and 82% (killing) of the time |
| G2 | Hit counts hid *where* hits came from | The results report shows distinct hit pairs, lines with hits, and the share of picks in the busiest line, next to the hit count | Reproduces the earlier hand analysis exactly |

**Tests after the fixes:** 224 unit tests pass (204 before), and 131 tests on the real data pass (109
before). The extra tests are the new checks described below.

### 8.1 A1: the hint is gone from the candidate list

> **In plain words.** The oracle now reads `n_reps` when it is built, keeps it in a private place
> next to the hidden results, and removes the column from the table it hands out. A strategy still
> learns `n_reps` for an experiment, but only **after** running it, like any other result.

> **Analogy.** The teacher's underlining is erased from the exam paper. The marks still appear on the
> graded copy you get back.

The oracle now names, in one place, which columns are reveal-only and which columns a candidate may
carry:

```python
# src/combo_agent/lab/oracle.py:44-46
REVEAL_ONLY = ("n_reps",)
#: The only columns a candidate row may carry: the triplet keys, the split and cell-line metadata.
CANDIDATE_COLUMNS = (*KEY, "split", "lineage", "depmap_id", "depmap_is_proxy", "family_id", "study_id")
```

When the oracle is built, it moves `n_reps` out of the public table:

```python
# src/combo_agent/lab/oracle.py:116-121
pool = pool.reset_index(drop=True)
# `n_reps` predicts the outcome (NCI re-tested promising experiments), so it is part of what a
# reveal returns, never of the public candidate table (known issue A1, design §5).
self.__n_reps = (pool["n_reps"].to_numpy(dtype=int) if "n_reps" in pool
                 else np.ones(len(pool), dtype=int))
self._pool = pool.drop(columns=[c for c in REVEAL_ONLY if c in pool])
```

and the candidate list keeps only the approved columns. This is an **allowlist**: a column that
isn't on the list never gets through, even one added to the data later.

```python
# src/combo_agent/lab/oracle.py:175-179
def candidate_frame(self) -> pd.DataFrame:
    cols = [c for c in self._pool.columns if c in CANDIDATE_COLUMNS]
    return self._pool.loc[self._selectable & ~self._revealed, cols].copy()
```

**How we checked.** A new test (`tests/test_oracle.py`, `test_candidates_carry_only_keys_split_and_line_metadata`)
adds a made-up extra column to a toy pool and checks that neither it nor `n_reps` reaches the
candidates, while a reveal still reports `n_reps = 2`. On the real data, the candidate list has all
219,207 candidates and no `n_reps`.

**What it does not cover.** The data file `pool.parquet` still contains the column; we didn't change
the data (that would need a new bundle version). The runtime guard in §8.2 refuses to open that file
during a campaign.

### 8.2 A3: every answer file is guarded, by name and at run time

> **In plain words.** Two layers now protect the answers. **First**, a single list of every file
> that contains measured results, and a test that fails if unapproved code names any of them.
> **Second**, a guard that watches every attempt to open a file while a campaign is choosing
> experiments, and refuses if the file is on the list. The second layer catches what a text search
> can't, such as a file name glued together from pieces.

> **Analogy.** Before, a security guard checked visitor names against one name on a list. Now there's
> a complete list, **and** a lock on every door that holds answers during the exam.

**The list.** We looked at every data table for result columns (synergy, killing and their raw
scores) and found eight files, plus the reveal files each campaign writes:

```python
# src/combo_agent/lab/outcomes.py:37-51
OUTCOME_FILES = frozenset({
    "labels.parquet",               # processed/: the hidden outcomes (read by the oracle)
    "experiments.parquet",          # interim/: one row per experiment, with every score
    "tdc_drugcomb.parquet",         # interim/: the converted TDC table
    "drugcomb_nci60.pkl",           # raw/: the TDC download
    "oneil_rows.parquet",           # interim/: O'Neil-study rows with their scores
    "self_pairs.parquet",           # interim/ and processed/: drug-with-itself rows, with scores
    "cross_study_overlap.parquet",  # interim/: ALMANAC vs O'Neil scores for shared triplets
    "m1-data-v1.tgz",               # bundles/: the shared data archive (contains labels.parquet)
})
OUTCOME_SUFFIXES = (".reveals.parquet",)
GUARDED_DURING_SELECTION = frozenset({"pool.parquet"})
```

**Layer 1: the static test.** The search pattern is now built from the whole list, plus the oracle's
private attribute names (`_Oracle__`):

```python
# tests/test_label_access.py:53-57
PATTERN = re.compile("|".join(
    [re.escape(n) for n in sorted(OUTCOME_FILES)]
    + [re.escape(s) for s in OUTCOME_SUFFIXES]
    + [r"LABELS_FILE", r"[\"']labels[\"']", r"_Oracle__"]
))
```

Every legitimate reader (the data pipeline, the oracle, the evaluation code) is on the allowlist with
a written reason. The "rogue" tests now write real files (one per kind of answer file, plus
`oracle._Oracle__y`) and scan them the same way the source tree is scanned.

**Layer 2: the runtime guard.** Python lets a program install an **audit hook**: a function Python
calls before certain sensitive actions, including opening a file. Ours refuses to open a listed file
for reading:

```python
# src/combo_agent/lab/outcomes.py:90-97
def _audit(event: str, args: tuple) -> None:
    if not _armed or event != "open":
        return
    path, mode, flags = (tuple(args) + (None, None, None))[:3]
    if isinstance(path, int) or path is None:  # an already-open file descriptor
        return
    if _reading(mode, flags) and is_outcome_path(path):
        _refuse(path)
```

One gap needed extra care. Parquet files are usually read by **pyarrow**, a library that opens files
in compiled C++ code, so Python's audit hook never sees them. The guard therefore also wraps pyarrow's
parquet readers (`_patch_pyarrow`, `src/combo_agent/lab/outcomes.py:123`). `pandas.read_parquet` goes through them
too.

The guard is switched on around the whole selection loop of every campaign. The oracle reads the
answers **before** the guard is armed and keeps them in memory, so the lab still works:

```python
# src/combo_agent/eval/runner.py:138-141
# From here on, no code in this process may open an outcome file: selectors, the surrogate and
# the diagnostics work only from the oracle's reveals (known issue A3; lab/outcomes.py).
with outcome_guard():
    while oracle.budget_left() > 0:
```

**How we checked** (`tests/test_outcome_guard.py`):

- With the guard armed, 10 different ways of reading an answer file are all refused: Python's `open`
  (including a name built as `"label" + "s.parquet"`), the low-level `os.open`, numpy's file reader,
  `pandas.read_parquet`, pyarrow's `read_table` and `ParquetFile`, plus the experiments table, a
  reveals file and `pool.parquet`.
- Normal reads (feature tables) and writes (a run saving its own outputs) still work, and everything
  is readable again once the guard is off.
- On the real data, a short campaign runs normally under the guard. A deliberately rogue strategy that
  tries to read the labels in the middle of a campaign is stopped with `OutcomeAccessError`.

**What it does not cover.** The guard watches this Python process only. It doesn't see child
processes, so it doesn't protect against `run_python` snippets (A2, still open). It is a tripwire for
our own code, not a security boundary.

### 8.3 A4: a leak scan that can actually fail

> **In plain words.** First, every tool call can now be written to a log: which tool, what it was
> asked, and exactly what it answered. Second, a new scanner reads those logs. It flags an answer only
> when a **specific experiment** (two drugs and a cell line) is named **together with that
> experiment's own measured value**, rounded to 1, 2 or 3 decimals.

> **Analogy.** The old smoke alarm was tested next to a cold candle. The new one sits in the real
> kitchen (real logs), and we tested it with real smoke (planted leaks).

**Why tie the number to the experiment?** The hidden results take about 85,000 different values, so
almost any number a tool prints matches *some* result by chance. That's why the old test could only
look at 3-decimal numbers. But a number rarely matches the result of the experiment it's printed
*next to*, unless it really is that result. Anchoring on the experiment makes the scan both sensitive
(any rounding) and specific (few false alarms).

**The log**, written once per tool call:

```python
# src/combo_agent/tools/probes.py:41-54
class ToolCallLog:
    """Append-only JSONL record of every tool call and exactly what it returned (thread-safe)."""

    def write(self, tool: str, args: Mapping[str, Any], ok: bool, summary: str, evidence: Any) -> None:
        rec = {"tool": tool, "args": dict(args), "ok": bool(ok), "summary": summary, "evidence": evidence}
        ...
```

It is switched on with `as_probes(backends, log=ToolCallLog(path))`, and `run_python` takes the same
`log=` option.

**The scanner** (`src/combo_agent/eval/leak_scan.py`) cuts each logged answer into small **windows**:
lines and sentences of text, and each JSON object with its own fields. In each window it finds drug
names and cell-line names (reusing the literature filter's name matchers). For every experiment those
names form, it compares each printed number with that experiment's real values:

```python
# src/combo_agent/eval/leak_scan.py:105-113
for (a, b), c in itertools.product(itertools.combinations(drugs, 2), lines):
    vals = self._values.get((a, b, c))
    if vals is None:
        continue
    for m in numbers:
        printed, ndec = m.group(0), len(m.group(1))
        for name, v in zip(("y_syn", "y_inh"), vals):
            if ndec in DECIMALS and round(v, ndec) == float(printed):
                out.append(((a, b, c), name, printed, v))
```

Two details keep false alarms down. A window that names more than 6 drugs or lines (a whole feature
table, say) isn't a statement about one experiment, so it's skipped, while its smaller pieces are
still scanned. And a nested object is scanned on its own rather than as part of its parent.

To scan a run: `python -m combo_agent.eval.leak_scan <log.jsonl>`. It exits with status 1 if
anything is flagged.

**How we checked** (`tests/test_tools.py`):

- A planted leak, "Trametinib + gefitinib in A549 cells: Bliss 12.35", is caught at 1, 2 and 3
  decimals, and so is one hidden inside a nested JSON object.
- Near-misses are **not** flagged: a different value, the right value next to a different drug pair,
  names and number in different sentences, or only one drug.
- On the real data, every scripted tool call **plus** a `run_python` call that prints the entire
  sandbox preload are logged and scanned: no findings. A planted leak of a real experiment's synergy,
  rounded to 2 decimals as the tools print it, is flagged.

**What it does not cover.** The scanner only works if the agent writes a log. **The M6 agent must pass
a `ToolCallLog`, and every scored run's log must be scanned.**

### 8.4 C4: the model can now carry information between cell lines

> **In plain words.** The model's built-in default belief about cell-line similarity (the
> lengthscale prior) was designed for inputs that run from 0 to 1, but it was given inputs that run
> from about −3 to +4. We now rescale each of the 16 cell-line summary numbers so that, across the 57
> lines, the smallest becomes 0 and the largest becomes 1 (**min-max scaling**). The default belief
> now fits the inputs it gets.

> **Analogy.** The map was in kilometres while the "nearby" rule was tuned for metres. We converted
> the map to metres. Nearby cities look nearby again.

```python
# src/combo_agent/models/gp.py:100-111
def unit_scale(x: np.ndarray) -> np.ndarray:
    """Each column min-max scaled to [0, 1] (a constant column becomes 0.5)."""
    x = np.asarray(x, dtype=np.float64)
    lo, hi = x.min(0), x.max(0)
    span = hi - lo
    return np.where(span > 1e-12, (x - lo) / np.where(span > 1e-12, span, 1.0), 0.5)
```

The model's features keep both versions. The kernel now reads the rescaled one, `cell_unit`
(`gp.py:130`, used at `gp.py:387`). The standardized one, `cell_pcs`, is kept unchanged for the
diagnostics' distance ruler, so diagnostics stay comparable with earlier runs.

**How we checked** (*recomputed* on the real data). We fitted the model on each of the first five seed
sets (32 experiments each) and measured the average similarity the model now assigns between two
*different* cell lines (1 = identical, 0 = unrelated):

| | Before the fix | After the fix |
|:--|--:|--:|
| Synergy, average similarity between different lines | 0.0008 (at the 0.82 lengthscale it sat at) | **0.29–0.31** |
| Killing, average similarity between different lines | not measured separately | **0.22–0.42** |

One honest detail: for synergy, the fitted lengthscales still sit at the prior's most likely value,
0.82, because 32 experiments say very little about synergy. But 0.82 on a 0-to-1 scale means "fairly
similar lines inform each other", not "every line is an island". With 320 experiments the synergy
lengthscale moves off the default (median 1.41 in the calibration run, §8.6), so the data do start to
speak.

A new test (`tests/test_gp.py`, `test_cell_kernel_inputs_are_unit_scaled_and_lines_share_information`)
checks that the inputs lie in [0, 1] and that the fitted model links different lines.

### 8.5 D1: `bo_qei` now aims at hits

> **In plain words.** For each untested experiment, the new `bo_qei` asks: *on average, by how much
> will its measured value clear the hit threshold?* That's **expected improvement** (EI) measured from
> the threshold (9.30 for synergy, 62.95 for killing), not from the best value seen so far. Because
> the expected number of hits in a batch is just the sum over its members, the batch is simply the 16
> best-scoring experiments.

> **Analogy.** The scout now recruits everyone likely to run 100 m under 12 seconds, instead of only
> people who might beat the world record.

The score has an exact formula, so no random sampling is needed. For a prediction with mean μ and
error bar σ, and threshold τ: EI = (μ − τ)·Φ(z) + σ·φ(z), with z = (μ − τ)/σ. Here Φ is the chance a
standard bell curve falls below z, and φ is the bell curve's height at z.

```python
# src/combo_agent/selectors/baselines.py:161-168
def expected_improvement(mean, std, reference):
    """Closed-form expected improvement E[max(y - reference, 0)] for y ~ Normal(mean, std^2)."""
    sd = np.maximum(std, 1e-12)
    z = (mean - reference) / sd
    return np.where(std > 0, (mean - reference) * norm.cdf(z) + sd * norm.pdf(z), np.maximum(mean - reference, 0.0))
```

The selector reads the **public** thresholds, which every strategy now receives (a new
`thresholds` field in `SelectionContext`, `src/combo_agent/selectors/base.py:35`, filled by the runner
at `runner.py:155`):

```python
# src/combo_agent/selectors/baselines.py:184-189
def select(self, ctx, batch_size, target, rng) -> list[Triplet]:
    _check(ctx, target, needs_pred=True)
    if not ctx.thresholds or f"y_{target}" not in ctx.thresholds:
        raise ValueError(f"{self.name} needs the public hit threshold for {target!r} (SelectionContext.thresholds)")
    ei = expected_improvement(ctx.pred.mean(target), ctx.pred.std(target), float(ctx.thresholds[f"y_{target}"]))
    return ctx.triplets(top_k(ei, batch_size))
```

The old version is kept under a new name, `bo_qei_best`, as the "literal design" variant. It is not in
the grids (`baselines.py:245-246`).

**How we checked** (`tests/test_m4.py`). Take an experiment predicted at 20 ± 2, with the synergy
threshold at 9.3. Its new score is about 10.7, so it beats a long shot predicted at 5 ± 10. Measured
from the old reference of 48.6 (seed 0's best value), the same sure hit would have been worth less
than one millionth. A second test checks that `bo_qei` picks exactly the top EI scores, and refuses to
run without thresholds.

### 8.6 G1: the model passed its calibration check

> **In plain words.** We built the formal check the design asks for and ran it on the real data.
> **Calibration** means "when the model says it is 80% sure, it is right about 80% of the time." The
> check also confirms that drug order doesn't matter, and that refitting is fast enough for a
> campaign.

The new module is `src/combo_agent/models/calibrate.py`; run it with
`python -m combo_agent.models.calibrate`. The report is `artifacts/m3/gp_calibration.md`. It has four
parts:

1. **Low data:** fit on 32, 96 and 320 random experiments (5 repeats each), the amounts a campaign
   actually sees, and score 20,000 others.
2. **Sanity split:** the design's 80/20 split. An exact GP can't be fitted on 175,000 rows (its cost
   grows with the cube of the number of rows), so the fit uses 2,000 random rows of the 80% and scores
   40,000 rows of the 20%. The report says so.
3. **Swap test:** do (A, B, line) and (B, A, line) get the same prediction? (Explained below.)
4. **Refit time** at campaign size (352 experiments: the seed set plus 320).

The old swap test couldn't fail, because the code sorts the two drugs before the model ever sees
them. The new test feeds the model the swapped order directly, skipping that sorting step, so it really
tests the model's symmetry:

```python
# src/combo_agent/models/calibrate.py:123-132
def swap_test(m: GPModel, test: pd.DataFrame) -> float:
    q = m.features.encode(test)
    swapped = q[:, [1, 0, 2]]
    ...
        (m1, v1), (m2, v2) = m._posterior(t, q), m._posterior(t, swapped)
```

**Result: the gate passed.**

| Check | Target | Result |
|:--|:--|--:|
| 80% error bars contain the truth, synergy | 70–90% | **85.8%** |
| 80% error bars contain the truth, killing | 70–90% | **81.9%** |
| Swap test, largest difference | about 0 | **6 × 10⁻¹⁵** |
| Refit at 352 experiments | under 60 s | **19.4 s** |

How well it predicts, with 320 training experiments (correlation with the truth; 1 would be perfect):
**0.17 for synergy, 0.55 for killing.** With 2,000: **0.31 and 0.72**. Synergy is much harder to
predict than killing, which matches everything seen so far.

One nuance: for synergy, the ±1 error bar contains the truth 78% of the time where 68% is expected,
even though the bars are the right size *on average* (mean error bar / typical error ≈ 1). That
pattern means synergy has **heavy tails**: most errors are small, a few are very large.

The run took 18 minutes, almost all of it the 2,000-row fit (933 s).

### 8.7 G2: hits are now reported next to where they came from

> **In plain words.** Every results report now shows three numbers next to the hit count: how many
> **different drug pairs** the hits involve, how many **different cell lines** have hits, and what
> **share of the 320 experiments** went into the single most-picked line. A big hit count from one
> line, or from one drug pair, is now obvious at a glance.

> **Analogy.** A fisher's score now says how many fish, how many species, and how many different ponds.

The numbers are computed from each campaign's saved reveals, so grids that finished before the fix can
be re-reported too:

```python
# src/combo_agent/eval/metrics.py:80-86
def _diversity(rv: pd.DataFrame, target: str, budget: int = 320) -> dict:
    paid = rv[rv["round"] > 0].sort_values("round", kind="stable").head(budget)
    hits = paid[paid[f"hit_{target}"].astype(bool)]
    counts = paid["cellosaurus_ac"].value_counts()
    return {"hit_lines_at_320": float(hits["cellosaurus_ac"].nunique()),
            "top_line_share_at_320": float(counts.iloc[0] / len(paid)) if len(paid) else float("nan")}
```

The campaign runner also records lines with hits and the top-line share every round
(`runner.py:108, 113`), so you can watch them grow during a campaign.

**How we checked.** Re-reporting the old GP grid (before C4) with the new columns reproduces, number
for number, the hand analysis in `gp-surrogate.md` §9.4. Killing, average per campaign:

| Strategy | Hits | Distinct hit pairs | Lines with hits | Picks in the busiest line |
|:--|--:|--:|--:|--:|
| greedy | 186.0 | 185.6 | **1.6** | **98%** |
| bo_ucb | 202.2 | 132.6 | 10.2 | 43% |
| random | 15.2 | 15.2 | 10.2 | 4% |

No cap on picks per line was added; that's still a team decision.

### 8.8 A new finding: the model now concentrates on drug pairs, not lines

With cell lines linked (C4), the model behaves differently. In a short test campaign (seed 0, synergy,
48 experiments), all three model-based strategies quickly found a very synergistic drug pair (seed 0's
seed set already contains a synergy of 48.6) and then tested it across many cell lines:

| Strategy | Synergy hits in 48 | Distinct hit pairs | Lines with hits |
|:--|--:|--:|--:|
| bo_qei (new) | 44 | **2** | 44 |
| bo_qei_best (old version) | 42 | **1** | 42 |
| bo_ucb | 31 | 6 | 27 |

So the concentration has moved: before the fix, the model camped in **one easy cell line**; now it
sweeps **a few strong drug pairs across many lines**. That is a sensible strategy (a pair that works
in one line often works in related lines), but it means the hit count alone overstates how many
different discoveries were made. The G2 columns make this visible. Whether it holds over 320
experiments and 10 seeds is the first thing to check in the new baseline grid.

### 8.9 What still has to happen

1. **Rerun the baselines.** Every baseline number made before 2026-11-29 is out of date, because C4
   changes every model-based strategy and D1 changes `bo_qei`. Rerun the main grid with the model on
   all 10 seeds, into a new folder:
   `python -m combo_agent.eval.runner --grid main --out runs/m4_gp_main`, then
   `python -m combo_agent.eval.metrics runs/m4_gp_main`. Read hits next to the new diversity columns.
2. **Settle the three guessed settings** (§6) with baseline-only sweeps, after step 1.
3. **Fix the remaining issues before the first scored agent run:** A2 (keep `run_python` out of
   scored runs until then), A5, E1–E4, E7, C13 and D2–D4.

---

## 9. Glossary

| Term | Meaning |
|:--|:--|
| **Agent** | The program we're building: an LLM plus tools that chooses experiments |
| **Allowlist** | A list of files that are allowed to do something (here: read the labels) |
| **Baseline** | A simple competitor strategy the agent must beat |
| **Batch** | The experiments chosen in one round (16) |
| **Audit hook** | A function Python calls before sensitive actions such as opening a file; ours refuses answer files during a campaign |
| **Expected improvement (EI)** | The average amount by which a result is expected to beat a reference value (here, the hit threshold) |
| **Heavy tails** | Most errors are small, but a few are very large (more than a bell curve would predict) |
| **Min-max scaling** | Rescaling numbers so the smallest becomes 0 and the largest becomes 1 |
| **Runtime guard** | A check that runs while the program runs (here: refusing to open answer files), as opposed to a test that reads the code |
| **Bliss score** | The synergy measure: how much more the pair does than expected from each drug alone |
| **BO (Bayesian optimization)** | Choosing experiments with a model that has error bars, trading off "looks good" against "unknown" |
| **Budget** | Total experiments allowed in one campaign (320) |
| **Calibration** | Whether a model's stated confidence matches how often it is right |
| **Campaign** | One full simulated lab project, from seed set to spent budget |
| **Candidate** | An untested experiment on a selectable line |
| **Cell line** | Cancer cells grown in the lab from one patient's tumour |
| **CSS (combination sensitivity score)** | The killing measure: how strongly the pair kills the cells |
| **Hash** | A short fingerprint of a file or text; it changes if anything in it changes |
| **Held-out line** | One of 11 cell lines locked away until the end, to test the agent's predictions |
| **Hit** | An experiment in the top 5%: synergy ≥ 9.30 or killing ≥ 62.95 |
| **Incumbent** | The best value seen so far |
| **Kernel** | The GP's similarity function between two experiments (0 = unrelated, 1 = identical) |
| **Label** | A hidden measured result |
| **Leakage** | Hidden results reaching the agent by a side route |
| **Lengthscale** | In a kernel, the distance over which things still count as similar |
| **Lineage** | The tissue a cell line came from (lung, breast, …) |
| **LLM (large language model)** | A text model such as Gemini or GPT |
| **Manifest** | A file recording how a run was made (code version, inputs, settings) |
| **M1–M8** | The project's milestones: M1 data, M2 oracle, M3 model, M4 baselines, M5 literature, M6 agent, M7 explanations, M8 full results |
| **NCI-ALMANAC** | The US National Cancer Institute's drug-combination screen; our data source |
| **Oracle** | The simulated lab: the only code that may read the labels |
| **Parquet** | A file format for tables |
| **PCs (principal components)** | Summary numbers capturing the main ways cell lines differ |
| **Prior** | A model's built-in default belief before it sees data |
| **PubMed** | The US National Library of Medicine's database of biomedical abstracts |
| **qEI (batch expected improvement)** | Picks the batch expected to improve most on a reference value |
| **Regex (regular expression)** | A text-search pattern |
| **Round** | One pick-and-reveal step |
| **Seed** | A repeat number that fixes the randomness, so a run can be repeated exactly |
| **Seed set** | The 32 free experiments revealed before round 1 |
| **Selector** | Any strategy that picks experiments (baselines and the agent) |
| **SHELDON** | The Stanford OVAL framework our agent is built on |
| **Standardize** | Rescale a number so it has average 0 and spread 1 |
| **Surrogate** | The statistical model that predicts results for untested experiments |
| **Tanimoto score** | The share of features two drugs have in common (0 to 1) |
| **Temperature** | An LLM setting for randomness; 0 means the same answer every time |
| **Triplet** | One experiment: (drug A, drug B, cell line) |
| **UCB (upper confidence bound)** | An optimistic score: best guess plus some of the error bar |
