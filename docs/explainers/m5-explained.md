# M5, explained from the beginning: cheating controls

> Beginner walkthrough of milestone M5 (2026-11-29). Code paths are relative to the code repo
> `~/projects/cancer_drug_combinations/`. Technical record: [`m5-literature.md`](m5-literature.md)
> (code-repo copy `docs/project-notes/m5-literature.md`). HTML version: [`m5-explained.html`](m5-explained.html).

## 0. The big picture: what the project is, and where M5 fits

**The project.** Cancer is often treated with two drugs at once, a *drug combination*. There are far
too many possible pairs to test them all in a lab. The project asks whether an AI **agent** can pick
which experiments to run and find good combinations in fewer tries than standard statistical methods.
An agent here is a program in which a Large Language Model (LLM, a text AI like ChatGPT or Gemini)
decides what to do next and can call tools.

**The "simulated lab".** We don't run real lab experiments. We use a public dataset in which every
experiment was already done. An *experiment* is "drug A + drug B on cell line X". A *cell line* is a
population of cancer cells grown in a dish. The results are hidden. When the agent "runs" an
experiment, we reveal that one result. It's like a game of Battleship: every answer is already on the
board, and you uncover one square at a time.

**Two outcomes are measured for each experiment:**

- **Synergy:** the pair works *better than you'd expect from each drug alone*. 1 + 1 = 3. The project
  measures it with a formula called Bliss.
- **Killing:** how strongly the pair stops the cancer cells growing overall. The project measures it
  with a "combination sensitivity score".

**The milestones (M1 to M8):**

| Milestone | What it builds |
|:--|:--|
| M1 | the data |
| M2 | the "oracle", the referee that reveals results |
| M3 | a statistical model that predicts results |
| M4 | simple non-AI strategies to compare against |
| **M5** | **cheating controls** |
| M6 | the agent itself |

## 1. The one problem M5 solves: cheating

The dataset comes from a famous published experiment called **NCI-ALMANAC** (National Cancer
Institute, 2017). Its results have been written about in hundreds of papers.

So if the agent wins, we need to know *why*. Did it reason well, or did it just look up the answer?
The design names three ways answers could leak in (`docs/target_design.md:296-315`, and the table in
`docs/project-notes/m5-literature.md:23-32`):

| Leak route | Example | How it's handled | Milestone |
|:--|:--|:--|:--|
| 1. Data access | a tool hands the agent a hidden result | only the oracle can read the answer file | M2 |
| 2. Papers the agent reads | the agent searches the literature and finds a paper that reports our exact results | **a leakage filter** | **M5, part A** |
| 3. What the LLM already remembers | the LLM read those papers during its training | can't be removed, so it's **measured** | **M5, part B** |

An analogy: you're giving a student an open-book exam.

- **Part A** tears out of the book the pages that contain the answer key.
- **Part B** first gives the exam *with the book closed*, to see how much the student already memorized.

---

## Part A: a literature search tool with a leakage filter

The agent will want to read scientific papers, for example "how does a MEK inhibitor interact with
PI3K?". M5 gives it one tool, `search_literature`, that searches **PubMed**. PubMed is the US
government's free database of biomedical papers. Every paper there has an ID number called a **PMID**
(PubMed ID).

### Step A1: the tool is registered for the agent

`src/combo_agent/tools/registry.py:84-91`

```python
ToolSpec("search_literature",
         "Search PubMed titles and abstracts for mechanism evidence. Papers that report or reanalyse "
         "the screen this campaign's results come from are withheld by a leakage filter, and every "
         "call is logged.",
         {"query": _s("PubMed query, e.g. 'MEK inhibitor PI3K feedback KRAS mutant'."),
          "k": {...}},   # how many abstracts to return
         ("query",), "literature", retrieval.search_literature),
```

The LLM sees this description and can call it with a search query, like a person typing into Google.

### Step A2: what happens in one call

`src/combo_agent/literature/retrieval.py:58-92`. This is the core pipeline:

```python
def search(self, query: str, k: int = DEFAULT_K) -> dict[str, Any]:
    k = max(1, min(int(k), MAX_K))                          # 1 ≤ k ≤ 20, default 8
    ...
    try:
        pmids = self.pubmed.search(query, retmax=k * OVERFETCH)   # ① ask PubMed for 4× more than needed
        docs = self.pubmed.fetch(pmids)                           # ② download titles + abstracts
        decisions = self.leakage.filter(docs)                     # ③ judge each paper: allowed or blocked?
    except Exception as e:
        record["error"] = ...; self._write(record); raise         #    a failure still leaves a log entry
    kept = [d for d, dec in zip(docs, decisions) if dec.kept][:k] # ④ keep only allowed papers, top k
    record.update({...every paper retrieved, kept or not, and why...})
    self._write(record)                                           # ⑤ write the audit log FIRST
    shown = [self._show(d) for d in kept]                         # ⑥ only then hand papers to the agent
```

Why each step is there:

- **① Over-fetch ×4.** The filter will throw some papers away. Asking for 32 to return 8 means the
  agent still gets enough.
- **③ The filter** is explained in Step A4.
- **⑤ before ⑥.** The **audit log** is a file with one line per search. It records every paper found,
  whether the agent saw it, and which rule blocked it. It's written *and forced to disk* (`os.fsync`,
  lines 44-50) before anything is returned. So no paper can ever reach the agent without leaving a
  trace, and afterwards you can check exactly what it read.
- Abstracts are cut to 1,500 characters (`_show`, lines 52-56) to keep the LLM's input short.

### Step A3: talking to PubMed reproducibly

`src/combo_agent/literature/pubmed.py`

PubMed offers a web API (Application Programming Interface: web addresses that a program, rather than
a person, can call) called E-utilities. Two details make results repeatable:

```python
def search_url(query, retmax, maxdate=MAXDATE, ...):       # pubmed.py:83-85
    return _url("esearch", {..., "sort": "relevance",
                            "datetype": "pdat", "maxdate": maxdate, "term": query})
```

- **A date cutoff (`maxdate` = 2026/11/01).** PubMed adds papers every day. Without a cutoff, the same
  search next month would return different papers, and runs wouldn't be comparable.
- **A cache.** Every answer from PubMed is saved to disk (`CachedJsonClient`, line 166). With
  `COMBO_OFFLINE=1` a run replays entirely from the saved copies, with no internet. The API key is
  never written into the cache.

Each paper becomes a `Doc` (lines 36-52): its PMID, title, abstract, year, journal and **reference
list** (the PMIDs of papers it cites). The reference list matters for rule 2 below.

### Step A4: the leakage filter, six rules

`src/combo_agent/literature/leakage.py:167-196`. A paper is blocked if **any** rule fires, and every
rule that fires is recorded.

```python
def check(self, doc: Doc) -> Decision:
    reasons = []
    if doc.pmid in self.sources:                          # Rule 1: source_paper
        reasons.append("source_paper")
    cited = set(self.citers.get(doc.pmid, ())) | (set(doc.references) & self.cite_roots)
    if cited:                                             # Rule 2: cites_source
        reasons.append("cites_source")
    screens = screen_names(text)
    if screens:                                           # Rule 3: screen_name
        reasons.append("screen_name")
    drugs = self.drugs_in(text)
    pairs = self.pool_pairs_in(drugs) if len(drugs) >= 2 else []
    if pairs and self.lines_in(text):                     # Rule 4: pair_and_line
        reasons.append("pair_and_line")
    if is_synergy_ml(text):                               # Rule 5: synergy_ml
        reasons.append("synergy_ml")
    if self.strict and (doc.year is None or doc.year >= 2017):  # Rule 6: strict_date (off by default)
        reasons.append("strict_date")
    return Decision(doc.pmid, not reasons, tuple(reasons), matches)   # kept = "no rule fired"
```

In plain words:

| # | Rule | Blocks | Why |
|:--|:--|:--|:--|
| 1 | `source_paper` | the original papers that produced the data | they literally contain the answers |
| 2 | `cites_source` | any paper that cites one of those originals | a paper citing NCI-ALMANAC probably reanalyses its results |
| 3 | `screen_name` | text naming the dataset ("NCI-ALMANAC", "DrugComb", "O'Neil", ...) | it's discussing our data |
| 4 | `pair_and_line` | text naming **both drugs of a pair we test AND a cell line we test** | "cisplatin plus gemcitabine in A549 cells" might report our exact experiment |
| 5 | `synergy_ml` | machine-learning papers that predict synergy | almost all of them train on these exact datasets, often without naming them |
| 6 | `strict_date` | anything from 2017 onward (optional) | the most cautious setting |

Rules 3 to 5 use **regular expressions** ("regex"), a mini-language for text patterns. Two examples:

```python
# leakage.py:75-79: "ALMANAC" alone counts only next to a combination word,
# so "Critical Care Almanac" isn't blocked
("NCI-ALMANAC", re.compile(r"\bNCI[\s-]*ALMANAC\b", re.I), False),
("ALMANAC",     re.compile(r"\bALMANAC\b"),               True),   # True = needs "synergy"/"combination" nearby
```

```python
# leakage.py:112-127: cell-line names are written many ways.
# "MDA-MB-231", "MDA MB 231" and "MDAMB231" all match, because the pieces may be
# joined by a space, a hyphen or nothing
body = r"[\s-]?".join(parts)
```

Rule 5 needs *both* a "predict ... synergy" phrase *and* a machine-learning word (lines 85-93). That
way an ordinary biology paper that mentions synergy isn't blocked.

### Step A5: building the blocklist, done once before any run

`leakage.py:234-300`, run with `uv run python -m combo_agent.literature.leakage build`

Rule 2 needs to know *which papers cite the originals*. That's computed once, ahead of time:

1. **Start from a hand-written list** of 7 "source" papers: `data/curated/leakage_sources.csv`
   (NCI-ALMANAC, O'Neil, DrugComb, its update, AZ-DREAM, DeepSynergy, and an NCI-60 review). Each row
   gives the reason it's blocked.
2. **Check the list against PubMed** (`verify_sources`, lines 234-243). A typo in a PMID would point at
   some unrelated paper and silently *un*-block the real one. So the build stops if any PMID's title on
   PubMed doesn't match the title we wrote down.
3. **Collect every paper that cites each source** (`build_blocklist`, lines 246-253), using PubMed's
   "cited by" links.
4. **Save the result** to `data_cache/processed/m5/blocklist.parquet` (a table file), plus a
   human-readable summary card.

Result: **607 blocked PMIDs.** One exception: the NCI-60 review's 1,224 citers are *not* blocked. That
review describes the cell lines, and most papers citing it are about single drugs, so blocking them
would throw away useful knowledge for nothing.

PubMed's "cited by" links are incomplete. That's why rule 2 *also* checks each paper's own reference
list at search time, and why rules 3 to 5 exist as backups.

### Step A6: the gate, proving the filter works

`scripts/make_m5_testset.py` → `tests/fixtures/m5/`

The milestone only passes if the filter is tested on real papers whose correct answers were picked
**by hand**, not by running the filter:

- **23 "must block" papers:** the 7 sources, plus 16 known reanalyses (MatchMaker, DeepDDS,
  DrugCombDB, ...)
- **19 "must allow" papers:** ordinary mechanism reviews and clinical trials

**Result: 23/23 blocked and 19/19 allowed.** The gate passed.

---

## Part B: the zero-shot memory probe

"Zero-shot" means asking the model to do a task with no examples, no tools and no data, using only
what it already knows.

### Step B1: pick 200 experiments fairly

`src/combo_agent/literature/probe.py:58-76`

```python
def sample(pool, fame, n=200, seed=0):
    sel = pool.loc[pool.split == "selectable", KEY]...            # skip held-out lines (reserved for M7)
    per = {g: n // 3 + ... for g in FAME_ORDER}                    # ~67 famous, 67 middle, 66 obscure
    for g in FAME_ORDER:
        parts.append(grp.iloc[np.sort(rng.choice(len(grp), per[g], replace=False))])
    out = out.iloc[rng.permutation(len(out))]                      # shuffle so the groups are mixed
    out.insert(0, "probe_id", [f"E{i:03d}" for i in range(len(out))])   # anonymous IDs E000..E199
```

"Fame" comes from M2. It counts how many PubMed papers mention each drug pair, and sorts pairs into
famous, middle and obscure. The key idea: **if the LLM is remembering rather than reasoning, it should
do best on famous pairs**, because it read the most about them. A fixed `seed=0` (the starting point
of the random number generator) makes the same 200 get picked every time.

### Step B2: ask the LLM

The prompt template is `src/combo_agent/literature/prompts/memory_probe_v1.md`. It tells the LLM it's
a cancer pharmacologist, defines synergy and killing, and asks for a score from 0 to 100 for each
experiment. Each experiment is described like this (`describe`, probe.py:95-104):

```
- id E042: cisplatin (DNA crosslinker) + gemcitabine (nucleoside analog) in A549 (lung; non-small cell lung cancer)
```

The 200 are sent in 10 batches of 20, all at once (`asyncio.gather`, line 133). The answer must follow
a fixed structure (`ProbeAnswer`, lines 46-53), so it can be read automatically:

```python
class ProbeItem(BaseModel):
    id: str
    synergy: float = Field(ge=0, le=100)   # must be between 0 and 100
    killing: float = Field(ge=0, le=100)
```

**The masked version (`--masked`)** replaces drug names with codes like `Drug-017` but keeps the
mechanism text (`drug_codes`, line 91). Memory is tied to *names*. Reasoning from *mechanisms* still
works without them. If scores collapse when names are hidden, the model was remembering.

Note: `probe.py` **never opens the answer file.** That's on purpose, and it keeps the questioner
separate from the grader.

### Step B3: grade the answers

`src/combo_agent/eval/memory_probe.py`

This is the only M5 file allowed to read the hidden answers (`load_labels`, lines 57-59). It measures
agreement with the **Spearman correlation**, written ρ ("rho"). Rank the 200 experiments by the LLM's
score, rank them again by the true result, and compare the two orderings. ρ = 1 means the rankings
match perfectly, 0 means no better than chance, and below 0 means the order is backwards.

```python
def spearman_ci(x, y, n=2000, seed=0):              # memory_probe.py:39-47
    rho = _rho(x, y)
    boots = [_rho(x[i], y[i]) for i in (rng.integers(0, len(x), len(x)) for _ in range(n))]
    return rho, np.quantile(boots, 0.025), np.quantile(boots, 0.975)
```

The **bootstrap** resamples the 200 experiments at random 2,000 times and recomputes ρ each time. The
middle 95% of those values is the **95% confidence interval** (CI): the range the true ρ plausibly
falls in. It's computed overall and for each fame group (`score`, lines 62-76).

### Step B4: the results

Report: `artifacts/m5/memory_probe.md`. Model `gemini-3.5-flash-lite`, cost about 2 cents per run.

| ρ with the true result | Synergy | Synergy, masked | Killing | Killing, masked |
|:--|:--|:--|:--|:--|
| All 200 | **−0.05** | −0.10 | **0.40** | 0.33 |
| Famous | −0.01 | −0.18 | 0.36 | 0.32 |
| Obscure | −0.04 | −0.23 | 0.32 | 0.26 |

What this means:

1. **Synergy: no memory.** ρ is about 0, famous pairs are no better than obscure ones, and masking
   changes nothing. The LLM starts with no hidden advantage on the main outcome the project cares about.
2. **Killing: real knowledge, but general knowledge.** ρ = 0.40 is substantial. But famous pairs
   aren't easier, and masking barely hurts. The LLM knows which drugs are strong and which cell lines
   are fragile. That's legitimate textbook pharmacology, not recalled results.
3. **The LLM mixes up synergy with strength.** Its synergy and killing scores rank experiments almost
   identically (ρ = 0.81). In the real data the two are unrelated (ρ = 0.01). Asked "how
   synergistic?", it answers "how strong?". This finding is marked **tentative**: the prompt asks for
   both scores one right after the other, which could cause that correlation by itself.

### Step B5: what M5 tells M6, the agent

From `m5-literature.md` §5:

- Don't let the LLM rank pairs for synergy by gut feeling. Take the synergy signal from the
  statistical model and the revealed results, and use the LLM to explain mechanisms.
- Define synergy explicitly in the agent's prompt: "better than each drug alone predicts, not overall
  killing".
- Any early agent advantage on *killing* may come from the LLM's general knowledge. The
  `agent_no_lit` variant (the agent without literature search) separates the two.

---

## Open problems

From `docs/project-notes/known-issues.md`, section E:

- **E1:** the pair-and-line rule misses some spellings: a drug name followed by a hyphen, "H460",
  Unicode hyphens, and brand names.
- **E2:** none of the 42 test papers triggers that rule, so it's effectively untested.
- **E3:** there are no M5 unit tests. `tests/test_leakage.py` doesn't exist yet; the gate was checked
  by a script.
- **E4:** the probe doesn't set a temperature (the LLM's randomness setting).
- **The "0 clean papers lost" result is optimistic.** The clean test papers were hand-picked. How much
  useful literature the filter throws away in real searches has to be measured from the first M6
  audit logs.
- **On macOS the agent's code-running tool isn't isolated,** so it could technically read the answer
  file. This must be fixed before scored runs.
- **Only one model was probed.** If the reported runs use `gemini-4-hydrogen`, the probe doesn't cover
  that model directly.

## Commands to run it yourself

```bash
COMBO_OFFLINE=1 uv run python -m combo_agent.literature.leakage build    # rebuild the blocklist from the cache
uv run python -m combo_agent.literature.probe --model gemini-3.5-flash-lite [--masked]
uv run python -m combo_agent.eval.memory_probe runs/m5_probe/* --out artifacts/m5/memory_probe.md
```

LLM answers are cached in `data_cache/llm_cache/llm.db`, so rerunning the probe costs nothing.
