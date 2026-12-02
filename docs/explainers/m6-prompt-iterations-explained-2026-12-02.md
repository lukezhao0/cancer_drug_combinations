# Teaching the agent to follow the rules: five paid test rounds, explained from the beginning

> Beginner walkthrough, 2026-12-02. It covers how we iterated on the agent's prompts and the model's
> settings across five short paid test runs ("plumbing rounds"): what each run showed, what we changed in
> the code, and why. Code paths are relative to the code repo `~/projects/cancer_drug_combinations/`; line
> numbers are as of 2026-12-02 (uncommitted work on branch `m6-agent`).
> HTML version with diagrams and plots: [`m6-prompt-iterations-explained-2026-12-02.html`](m6-prompt-iterations-explained-2026-12-02.html).
> Run reports: `artifacts/m6/plumbing_report.md` (v1), `plumbing_report_v2.md`, `_v3.md`, `_v4.md`,
> `_low.md`. Issue IDs (H58–H67) are in `docs/project-notes/known-issues.md`; O- items in
> `docs/project-notes/m6-decisions.md`.

## 0. The short version

We have built an *agent*: a program in which a large language model chooses which cancer drug-combination
experiments to run, while ordinary code checks every choice. Before the real test (the *pilot*), we ran it
on the real model five times. Each run was 3 rounds and cost a few cents. The goal was to make sure the model
and the code understand each other.

**The model is rarely "wrong". It usually just doesn't do what the format or the rules need.** Each run
exposed a new way it slipped, and each time we changed the code so that the model is *shown* what the
rules need, rather than trusting it to work it out:

| run | what changed before it | the model's share of the slots it was offered | main problem found |
|:--|:--|--:|:--|
| v1 | first real run | 20 of 36 (56%) | the model couldn't match its picks to its own hypotheses (one round lost all 12 picks) |
| v2 | list each hypothesis' allowed picks; a repair try; show reserved slots by ID | 29 of 36 (81%) | the repair try saw an old list; **findings written in the wrong field, so none were saved** |
| v3 | rebuild the repair list; mark fields required; forbid `or` in rules | 17 of 36 (47%) | too few, too narrow hypotheses; a warning sentence made the model timid |
| v4 | neutral wording; tell the model where its picks can come from | **32 of 36 (89%)** | none blocking; the pipes work |
| low | v4, but the model set to "think less" (`reasoning_effort: low`) | 1 of 36 (3%) | the model went nearly silent |

![The model's share of its 36 slots per run: v1 56%, v2 81%, v3 47%, v4 89%, low 3%; the pilot rule is 83%](figures/m6pi_share.png)

*Figures on this page are made by `scripts/explainer_figures/plot_m6_prompt_iterations.py` from the run logs and the answer cache; numbers in `figures/m6pi_numbers.json`.*

**What we decided or recommend:**

- Keep the prompts as they are after v4. They go behind one switch, `plumbing_fixes: true`.
- Keep the model's default "thinking" setting, because `low` collapses it (decision O-9).
- The plumbing report now fails any run in which the model fills less than 83% of its slots. That is the
  pilot rule H8. Before this change, the `low` run had printed "PASS".

**What remains before the pilot:**

1. Check the billing console against our logged cost.
2. The team sets three numbers (O-6, O-12, O-9) and the H8 rule.
3. Two small fixes (H52, H55), then freeze the prompts.
4. Commit, then run the pilot.

## 1. Words you will need

| word | meaning |
|:--|:--|
| **experiment** | one drug pair tested on one cell line (a population of cancer cells grown in a dish) |
| **synergy**, **hit** | how much better two drugs work together than expected from each alone; a hit is the top 5% |
| **campaign** | one game: 32 free starter results, then 20 rounds of 16 picks; the results are hidden until picked |
| **GP** (Gaussian process) | the statistical model that predicts every untested experiment and how unsure it is |
| **`bo_ucb`** | the method to beat: it picks by "GP prediction plus a bonus for uncertainty" |
| **LLM** (large language model) | the AI model that reads text and writes text; here Google's `gemini-3.5-flash-lite` |
| **prompt** | the text we send the model: instructions plus the current state of the game |
| **template** | a prompt with blanks (`{{ slots }}`) that code fills in each round |
| **schema** | the exact shape an answer must have (which fields, which types), like a form to fill |
| **token** | a piece of a word; the model is billed per token read (input) and written (output) |
| **temperature** | how much randomness the model adds; we use 0, so the same prompt gets the same answer |
| **reasoning effort** | how long the model "thinks" privately before answering (none / low / medium / high, or the provider's default) |
| **cache** | a local database of every answer, so a rerun is free and identical |
| **hypothesis** | the model's claim, e.g. "mTOR inhibitors plus antimetabolites synergise in PIK3CA-mutant lines", with a frozen list of drug pairs (its **scope**) |
| **observation** | a checkable finding the model files from a lookup tool, e.g. "daunorubicin targets topoisomerase II" |
| **slot** | one of the 16 places in a batch; 4 always go to `bo_ucb`, the model may fill up to 12 |

## 2. Where the prompts sit in the agent

The agent alternates between code and the model. Code holds every rule and every number. The model only
reads text and answers in fixed forms.

```
  CODE                                   MODEL (flash-lite)                       CODE
  fit GP, judge last round's results ──► exploit: keep or set aside hypotheses
  build the shortlist (~300 IDs)    ──► explore: propose new hypotheses     ──► check each hypothesis
                                        select: which to study
                                        analysis: look things up with tools ──► file observations
                                        comparative: experiments that tell hypotheses apart
                                        assemble: choose up to 12 picks by ID ─► check every pick
                                        (repair: one second try if refused)  ─► top up empty slots with bo_ucb
                                        critic: review
```

Each stage is one **template** in `src/combo_agent/selectors/agent/prompts/` (for example
`assemble_v1.prompt`), plus one **schema** in `src/combo_agent/selectors/agent/schemas.py`. The code
that runs the stages in order is `LLMRound.run` in `src/combo_agent/selectors/agent/round.py:528`.

A template is mostly fixed text with blanks. This is the end of the assemble template
(`prompts/assemble_v1.prompt`):

```jinja
Choose up to {{ slots }} experiments by candidate ID. Each pick cites one live hypothesis
({{ live_ids }}) whose scope includes the pick's drug pair ..., at most {{ max_per_hyp }} picks per
hypothesis, and states `expected`: `hit`, `above_median` or `below_median`. ...
Slots you leave go to the model.
```

**Why the model picks by ID and never types a number.** Code shows it IDs like `C305`, and turns each ID
back into an experiment. The model can't copy a hidden result or invent an experiment that doesn't exist.

**Why code checks every pick.** A model can be confidently wrong, so every pick goes through
`validate_picks` (`src/combo_agent/selectors/agent/assemble.py:61`). Each rule refuses with a reason the
model will see:

```python
# src/combo_agent/selectors/agent/assemble.py (excerpt)
if in_scope is not None and not in_scope(hid, t):
    refuse(f"its drug pair is not in the scope of {hid}")
    continue
if per_hyp[hid] >= max_per_hypothesis:
    refuse(f"{hid} already has {max_per_hypothesis} picks this round")
    continue
...
if left[c] <= 0:
    refuse("its drug pair has no lines left under the per-pair rule")
    continue
```

A refused pick's slot is filled by `bo_ucb`'s next best pick (`ucb_topup`, `assemble.py:127`). So a
careless model makes the agent look like `bo_ucb`, never worse than random. But it also means **a model that
breaks rules quietly stops being tested.** That is why we count how many slots the model really fills.

## 3. The model and its settings

| setting | value | why | where |
|:--|:--|:--|:--|
| model | `gemini-3.5-flash-lite` | cheap enough to build and test on, and to run the full grid (decision D-2); a stronger model is deferred (F-2) | `configs/agent_pilot.yaml` |
| temperature | 0 | the same prompt gives the same answer, so a rerun from the cache is identical | same |
| reasoning effort | provider default (`null`) | measured in the `low` run (§6.6) | same |
| price | $0.30 in / $2.50 out per million tokens | our own table; the library we build on charges unknown models $2.50 / $15, so we recompute every cost from token counts | `src/combo_agent/selectors/agent/llm.py:46` |

```python
# src/combo_agent/selectors/agent/llm.py:46
PRICES: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-4-hydrogen": (1.50, 7.50),
}
```

**Why the cache key includes the settings.** A cached answer is found again by a fingerprint ("key") of the
request. Our `AgentLLM` (`llm.py`) adds the temperature, the reasoning setting and a hash of the answer
schema to that key. So changing any of them, or editing a prompt, never replays a stale answer. The flip
side: **after every prompt change, the old cache no longer applies, and we need a new paid run.** That
is why we ran five rounds.

**Hidden thinking tokens.** Some models think privately before answering. The provider may bill those
tokens without reporting them to us. Our logs can't see them. The only check is the billing console:
compare it with the $0.43 we logged across the five runs.

## 4. How a test run is judged

`scripts/m6_plumbing.py` runs one campaign of 3 rounds on the real model with a $1 cap. Then it reruns
the same campaign from the cache and writes a report with a verdict at the top. Since today there are six
criteria:

```python
# scripts/m6_plumbing.py:146 (excerpt)
H8_SHARE = 10 / 12   # the pilot rule H8: at least 10 of 12 LLM slots hold valid LLM picks

rows = [("every round ran on the LLM (no fallback to bo_ucb)", not fb and n_rounds > 0, ...),
        ("calls were logged with tokens and cost", ...),
        ("leak scan clean", flagged == 0, ...)]
rows.append(("the LLM filled its slots (H8: at least 83%)", slots > 0 and llm >= H8_SHARE * slots, ...))
rows += [("replay made 0 live requests", replay_live == 0, ...),
         ("replay reproduced the paid batches", bool(same_ok) and not rfb and not fb, ...)]
```

- **Fallback:** a round whose model part broke, so plain `bo_ucb` picked instead.
- **Leak scan:** a search of every prompt and tool output for any hidden result.
- **Replay:** the free rerun from the cache. It must make zero new requests and reveal exactly the same 80
  experiments, which shows the run can be reproduced.
- **The H8 row is new.** Before it, a run in which the model picked almost nothing still printed PASS,
  because nothing *broke*. Re-applied to the old runs: v4 PASS (89%), v3 FAIL (47%), `low` FAIL (3%).

**The most useful evidence was not in the report.** Every model answer sits in the cache
(`data_cache/llm_cache/agent.db`). Reading the raw answers showed problems that the counts hid (§6.2).

## 5. The loop we followed each time

```
  paid run (cents) ─► read the report ─► read the raw answers ─► find the root cause
        ▲                                                              │
        │                                                              ▼
  free dry run on real data ◄─ unit tests (one that FAILS on the old code) ◄─ fix behind plumbing_fixes
```

1. **Read the raw answers, not just the counts.** "13 blank observations" turned out not to be blank.
2. **Fix by showing, not by asking.** If the model must match picks to rules, give it the matched list.
3. **Prove the test bites.** For each fix we checked that its test fails when the fix is removed.
4. **Free dry run first.** `scripts/m6_fake_real.py` plays a campaign on real data with a scripted fake
   model ($0). It catches crashes, leaks and broken prompts before we pay.
5. **Everything behind one switch.** `plumbing_fixes` (`src/combo_agent/selectors/agent/config.py`)
   is off in code and on in the two agent configs. With it off, every prompt renders exactly as before, so
   older runs still replay.

```yaml
# configs/agent_pilot.yaml
plumbing_fixes: true   # H59-H67 (plumbing rounds v1-v3): scope index (lines and picks left) and repair
                       # call at assembly, observation content required/salvaged, rule limits and pick
                       # capacity in explore/comparative, llm_capacity logged
```

## 6. Run by run

### 6.0 Two attempts that never reached the model (H58)

The first two attempts ran inside a security sandbox. In the first, the network blocked the provider's
address. In the second, the address was allowed but the encryption check (TLS) was blocked. Every round
fell back to `bo_ucb`, and $0 was spent. Worse, the old report said "replay identical: yes", which was
true but meaningless: both runs were plain `bo_ucb`. **Fix:** the script now checks that the provider is
reachable before any paid call (it exits with code 3 if not), and opens the report with a PASS/FAIL verdict.
The replay criterion fails when rounds fell back. Paid runs are now started from a normal terminal.

### 6.1 v1: the model couldn't match picks to hypotheses (H59–H62)

The rule (decision D-8): a pick must cite a hypothesis whose scope includes the pick's drug pair. The
assemble prompt showed ~300 shortlist IDs in one place and the hypotheses' scopes in another, and left the
matching to the model. In round 2 it failed every time: all 12 picks were refused ("not in the scope of
h2/h5/h8"), and the round became plain `bo_ucb`.

**Fix H59: do the matching in code and show the result.** `scope_text`
(`round.py:746`) lists, per live hypothesis, exactly the IDs it may cite:

```
## Which IDs each hypothesis can cite (its scope, this round)
- h3 (at most 6 more pick(s) this round): 4 of its 6 pair(s) have IDs this round
  VEMURAFENIB + DACTINOMYCIN, 4 line(s) left, so at most 4 of these: C008, C009, C010, C011
  DASATINIB ANHYDROUS + DACTINOMYCIN, 5 line(s) left, so at most 5 of these: C022, C023, ...
- h5 (at most 6 more pick(s) this round): 1 of its 1 pair(s) have IDs this round
  DACTINOMYCIN + VORINOSTAT, 5 line(s) left, so at most 5 of these: C017, C018, ...
```

(real text from v4 round 3; the "at most" parts came later, §6.2 and §6.3)

- **H60: a second chance.** After refusals, one `assemble_repair` call is shown each refusal's reason and
  may fill the free slots. The accepted and new picks are checked together by the same rules.
- **H61:** blank observations are skipped quietly. This diagnosis turned out to be wrong; see §6.2.
- **H62:** reserved slots are shown with their ID and "(taken: do not pick)", and the comparative prompt
  states the rule grammar.

![Refused picks per run, by reason](figures/m6pi_refusals.png)

### 6.2 v2: the repair list was out of date, and the findings were thrown away (H63–H65)

v2 confirmed H59: zero scope refusals. Two new problems appeared.

**H63: the repair try saw the old list.** In round 2 the model put 8 picks on a pair with room for 4. Four
were accepted. The repair try was then given the list from *before* those were accepted, so it still offered
the used-up room, and 3 of its 4 picks were refused. **Fix:** rebuild the list after counting the accepted
picks. Every count also now states what it implies ("4 line(s) left, so at most 4 of these").

```python
# src/combo_agent/selectors/agent/round.py:646 (excerpt)
if repair and refusals and len(picks) < self.slots:
    rep = await self.complete("assemble_repair", "assemble_v1", S.AssembleOutV1,
        **{**asm_ctx, "refused": self.refused_text(refusals),
           # H63: the index again, after the accepted picks: their lines are used up
           # H66: and each hypothesis' picks left under max_picks_per_hypothesis
           "scope_index": self.scope_text([*model_slots, *(t for _, t in picks)],
                                          used=Counter(pk.hypothesis_id for pk, _ in picks)),
           "accepted": self.picks_text(picks, model_slots), "slots": self.slots - len(picks)})
```

**H64: every finding was written in the wrong field.** The report said 13 "blank observations". The
cache showed that none of the 13 had a `content` field at all. The model wrote its finding under `title` or
`why`, or only inside the verdict's reason. The code ignores fields it doesn't know, saw an empty finding,
and dropped it. **v2 saved no observations; v1 saved only 8 of 24.**

**Why.** On purpose, every field in our schemas has a default, so one bad item never breaks a whole answer.
The side effect: the form the model sees marks nothing as *required*, and a small model leaves out what it
isn't told it must give. **Fix, three layers:**

```python
# src/combo_agent/selectors/agent/schemas.py:156, simplified: (1) mark the fields required in the form the model sees
def _with_required(tool):
    out = copy.deepcopy(tool)
    out["input_schema"]["required"] = ["observations", "candidates", "summary"]
    out["input_schema"]["$defs"]["ObservationProposal"]["required"] = ["content", "kind", "sources", "verdicts"]
    ...
SUBMIT_ANALYSIS_REQUIRED = _with_required(SUBMIT_ANALYSIS)   # offered only with plumbing_fixes
```

```python
# src/combo_agent/selectors/agent/schemas.py:98 (3) backstop: keep text the model put elsewhere
def salvaged_content(self) -> tuple[str, str]:
    if self._alt_content:                    # from title / why / text / ... (CONTENT_ALIASES)
        return self._alt_content, "other_key"
    whys = [v.why.strip() for v in self.verdicts if v.why.strip()]
    if whys:
        return " ".join(dict.fromkeys(whys)), "verdict_why"
    return "", ""
```

![Findings proposed per run, with and without a content field, and how many were saved](figures/m6pi_observations.png)

Layer (2) is one sentence in `prompts/analysis_v1.prompt`: "Write each observation's finding in its
`content` field". Parsing still accepts gaps, so the design rule "one bad item never breaks an answer"
holds.

**H65: hypotheses lost to the word "or".** A hypothesis can say where it should hold with a cell-line
rule, such as `PIK3CA_mut == 1`. The rule language has only `==` and `and`. Two hypotheses wrote
`lineage == Lymphoid or lineage == Myeloid` and were rejected. We added a sentence to the explore prompt.
Its first wording caused the next problem.

### 6.3 v3: the model had too few places to put picks (H66, H67)

v3 confirmed the fixes: 7 observations saved, every hypothesis valid. But the model's share fell to 17 of 36.

**H67: think of each hypothesis as a bucket.** The model can only pick experiments inside a live
hypothesis' drug pairs, at most 5 lines per pair and 6 picks per hypothesis. In v3 the buckets were tiny:
explore proposed 1, 3 and 1 hypotheses, most with a single drug pair. **The model filled every bucket
completely** (5 of 5, 9 of 9, 3 of 3). The shortfall was the size of the buckets, not the model's picking.
So code now measures the bucket size each round:

```python
# src/combo_agent/selectors/agent/round.py:783 (simplified)
def scope_capacity(self, taken) -> int:
    """How many LLM picks the live hypotheses could supply this round (H67)."""
    for h in self.memory.live():
        n = sum(min(n_ids[pr], left.get(pr, n_ids[pr])) for pr in pairs)   # IDs, capped by lines left
        total += min(n, self.cfg.max_picks_per_hypothesis)                   # capped at 6 per hypothesis
    return min(total, self.slots)
```

It is saved per round as `llm_capacity` in `rounds.jsonl`, and the plumbing report prints it.

![Room vs picks, round by round](figures/m6pi_capacity.png)

![The hypothesis pool: how many per round, and how many drug pairs each covers](figures/m6pi_hypotheses.png)

**A lesson about wording.** v2's and v3's round-1 explore prompts were identical except for one
sentence: a rule with `or` "is refused **and the hypothesis is lost**". With that warning the model
proposed **1** hypothesis. Without it, in v2, it proposed **5**. At temperature 0, one sentence can change
the answer a lot. A warning about loss seems to have made the model cautious. We made it neutral and
added a plain statement of where picks can come from:

```jinja
{# prompts/explore_v1.prompt, with plumbing_fixes #}
Context rules use this grammar: {{ grammar }} A rule has no `or` and no `!=`: to cover two lineages,
write one hypothesis per lineage.
...
This round's {{ slots }} LLM picks can only cite live hypotheses, at most {{ max_per_hyp }} picks each,
and only on drug pairs with lines left; slots no live hypothesis can fill go to the model.
```

**H66 (small):** the repair list counted lines but not the 6-picks-per-hypothesis limit, so 3 repair
picks for a full hypothesis were refused. Each hypothesis now says "at most N more pick(s)", and one at its
limit is shown as closed.

### 6.4 v4: the pipes work

| | v4 |
|:--|:--|
| buckets (capacity) per round, of 12 | 10 / 12 / 12 |
| model picks | 10 / 10 / 12 = **32 of 36 (89%)** |
| refused picks | 1, replaced by the repair try |
| observations saved | 6 |
| invalid hypotheses | 0 |
| cost | $0.028 per round, about $0.57 per 20-round campaign |

A real observation from v4, now with its `content`:

```json
{"kind": "database",
 "content": "Daunorubicin is an anthracycline targeting DNA topoisomerase II alpha and DNA, while carmustine is an alkylating agent targeting DNA and glutathione reductase.",
 "sources": ["DAUNORUBICIN", "CARMUSTINE"],
 "verdicts": [{"hypothesis": "h1", "relation": "supports", "why": "...fitting the mechanistic rationale of h1."}]}
```

**Watch in the pilot (we change nothing now):**

- Later hypotheses narrow. Round 3's were all "DACTINOMYCIN + something" in lymphoid lines, the last two
  with one drug pair each.
- 3 of 6 hypotheses were set aside after a single round.
- Observations like the one above "support" a hypothesis by restating its premise. That is fine as
  long as code verdicts on real results stay separate: the prompts label observations "a reading of tools
  and papers, not a test".

### 6.5 Did any of this tune the agent to score better?

No. Every change above makes the model *follow the rules* or *fill its slots*. Those are properties of the
pipeline, measured by counts of refusals, saved observations and filled slots. We never looked at hit counts
to decide anything, and the hits in 3-round runs (10–15) are noise anyway. This rule is written down
(m6-decisions, O-12): settings come from baseline-only evidence, never from the agent's own results.
Otherwise we would be tuning the agent on the test it is graded on.

### 6.6 The `low` reasoning run: the model went quiet (O-9)

Same prompts as v4, but `reasoning_effort: low`. The model answered almost nothing:

```
round 1 explore:  1 hypothesis          round 2 explore: {"hypotheses": [], "revive": []}
round 1 assemble: 1 pick                round 2 assemble: {"picks": []}
                                        round 3: the same
```

![Output tokens per call by stage, v4 vs low reasoning; cost per round per run](figures/m6pi_tokens.png)

Why an empty answer can "pass": every field in our forms has a default, so `{"picks": []}` is a valid answer. Without much thinking, the model took the shortest valid answer.

1 of 36 slots was the model's, and output was 490 tokens per round against v4's 2,241. It was cheaper
($0.013 per round) only because it said nothing. **Recommendation for O-9: keep the provider default**
(`reasoning_effort: null`), which is already in both configs. The billing console will show whether the
default bills hidden thinking tokens.

## 7. Everything in one table

| | v1 | v2 | v3 | v4 | low |
|:--|--:|--:|--:|--:|--:|
| model's picks, of 36 slots | 20 | 29 | 17 | **32** | 1 |
| what the buckets could supply | — | 33 | 17 | 34 | 1 |
| refused picks | 14 | 7 | 5 | 1 | 0 |
| observations saved | 8 | 0 | 7 | 6 | 3 |
| invalid hypotheses | 0 | 2 | 0 | 0 | 0 |
| model calls | 73 | 62 | 38 | 46 | 22 |
| logged dollars per round | 0.042 | 0.036 | 0.024 | 0.028 | 0.013 |
| verdict (with the H8 row) | FAIL* | FAIL* | FAIL | **PASS** | FAIL |

\* v1 and v2 would fail H8 on the share (56% and 81%) if recomputed today. They printed PASS at the time,
before the H8 row existed. (v2's bucket total of 33 is reconstructed from its prompts; v1 predates the
bucket count.)

## 8. What we learned about prompting a small model

1. **Small models fill forms literally.** If a field isn't required, it may be left out. Mark what you
   need as required, and keep a backstop.
2. **Show, don't ask.** Matching IDs to rules is easy for code and error-prone for the model. Hand the
   model the matched list.
3. **State the consequence, not a threat.** "At most 4 of these" worked. "The hypothesis is lost" made
   it timid.
4. **Measure the room separately from the behaviour.** A low share can mean the model picks badly *or*
   that it had nowhere to pick. `llm_capacity` tells the two apart.
5. **Read raw answers.** The counts said "blank"; the answers said "wrong field".
6. **A PASS must mean the thing you care about.** "Nothing broke" isn't "the model took part", so H8
   is now in the verdict.

## 9. What remains before the pilot

| # | what | who / cost |
|:-:|:--|:--|
| 1 | compare the billing console with the logged $0.43 (v1–v4 and `low`) | anyone |
| 2 | decide O-6 (how results are judged: recommended `per_expectation`, z = 1.0, inflation 1.07), O-12 (reserved slots for `bo_ucb`: recommended 8), O-9 (keep default), and H8 as a share (at least 83% of the model's slots) | team |
| 3 | set them in `configs/agent_pilot.yaml` and `configs/agent_report.yaml`; free dry run: `.venv/bin/python scripts/m6_fake_real.py --config configs/agent_pilot.yaml --out runs/m6_fake_pilot5` | $0 |
| 4 | H52 (the basis of the chance rates), H55 (the leak scan flags held-out names the model wrote); freeze the prompts | $0 |
| 5 | commit: `scripts/commit_m6.sh check`, then `commit` | team |
| 6 | the pilot: `.venv/bin/python -m combo_agent.eval.runner --grid agent_pilot --agent-config configs/agent_pilot.yaml --out runs/m6_pilot` (6 campaigns) | about $0.6–0.9 each |

Note on O-12: if the team picks 8 reserved slots, the model gets 8 slots instead of 12. Its buckets then
fill more easily, so H8 should be judged as a share (83%), not "10 of 12".

## 10. Code map

| file | what it does | changed in these runs |
|:--|:--|:--|
| `src/combo_agent/selectors/agent/round.py` | runs the seven stages; renders prompts; files observations; repair; capacity | H59–H67 |
| `src/combo_agent/selectors/agent/prompts/*.prompt` | the templates, one per stage | assemble, analysis, explore, comparative |
| `src/combo_agent/selectors/agent/schemas.py` | the answer forms; required-field tool; salvage | H64 |
| `src/combo_agent/selectors/agent/assemble.py` | `validate_picks` (every rule), `ucb_topup` | unchanged (the rules never moved) |
| `src/combo_agent/selectors/agent/config.py` | every setting, including `plumbing_fixes` | the switch |
| `src/combo_agent/selectors/agent/llm.py` | prices, cost meter, cache key with temperature / reasoning / schema hash | — |
| `scripts/m6_plumbing.py` | the paid 3-round test, replay and report | H58, capacity column, H8 criterion |
| `scripts/m6_fake_real.py` | the free dry run with a scripted model on real data | `--config` |
| `tests/test_agent_plumbing_fixes.py` | 13 tests for H59–H67 | new |
| `configs/agent_pilot.yaml` | the pilot's settings | `plumbing_fixes: true` |

## 11. Glossary

| term | meaning |
|:--|:--|
| bucket / capacity | the picks the live hypotheses could supply this round (`llm_capacity`) |
| `capped3` | the main score: hits, counted at most 3 per drug pair |
| D-, O-, F- items | decisions taken, open questions, and choices flagged for later (`m6-decisions.md`) |
| dry run | a campaign on real data with a scripted fake model; free |
| fallback | a round where the model's part failed and `bo_ucb` picked instead |
| H-items | entries in the known-issues list |
| pilot | the first real test of the agent: 6 short campaigns, 3 seeds on each of two targets |
| plumbing round | a 3-round paid test of the pipes, not of quality |
| repair | one second assemble try after refused picks |
| replay | rerunning from the cache with no new model calls |
| scope | the frozen list of drug pairs a hypothesis is about |
| top-up | `bo_ucb` filling slots the model left empty or lost |
