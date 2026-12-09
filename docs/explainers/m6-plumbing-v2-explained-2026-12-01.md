# The second test run of the agent's pipes (M6), explained from the beginning

> Beginner walkthrough, 2026-12-01 (late night). Written after the second paid "plumbing round" and
> an audit of its logs. Code paths are relative to the code repo `~/projects/cancer_drug_combinations/`.
> HTML version with diagrams: [`m6-plumbing-v2-explained-2026-12-01.html`](m6-plumbing-v2-explained-2026-12-01.html).
> Sources: `runs/m6_plumbing_v2/` (the run's logs), `artifacts/m6/plumbing_report.md` (v1) and
> `artifacts/m6/plumbing_report_v2.md` (v2), `docs/HANDOFF-m6.md` §9i–9j,
> `docs/project-notes/known-issues.md` (issue IDs such as H63 point there),
> `docs/project-notes/m6-decisions.md` (O- and D- items).

## 0. The short version

**What we ran.** A tiny paid test of the agent on the real language model: one campaign of 3 rounds
(48 experiments). It is a test of the *pipes*: does every message go out, come back, get understood and
get logged, and can we replay it for free? It says nothing about whether the agent is any good.

**Verdict: PASS.** All five pass criteria held: no round fell back to the plain method, every call was
logged with its cost, nothing hidden leaked into the prompts, and the free replay repeated the paid run
exactly with zero new calls. It cost **11 cents** for 3 rounds, about **$0.73 for a full 20-round
campaign**.

**The fixes from the first test worked.** In the first test (v1), one whole round lost all 12 of the
agent's picks to a rule-matching mistake. In v2 no pick was refused for that reason, and refused picks
fell from 14 to 7.

**But the audit of v2 found three more problems, now fixed:**

1. **H63.** After some picks are refused, the agent gets one "repair" try. That try was shown an
   out-of-date list, so it picked drug pairs that had just run out of room. 3 of its 4 repair picks were
   refused.
2. **H64, the important one.** The agent is supposed to file *observations* (checkable findings,
   like "this drug targets EGFR"). **v2 filed not one observation, and v1 only 8 of 24.** The model
   wrote its finding under the wrong field name, the code read an empty finding, and threw it away. So
   a whole part of the agent, its evidence notebook, has barely run on the real model.
3. **H65.** 2 of 9 new hypotheses were rejected because their cell-line rule used the word `or`, which
   the rule language does not allow.

All three fixes are behind the existing switch `plumbing_fixes`. With it off, the code behaves exactly
as before. The unit tests pass (470 passed, 37 skipped), and a free dry run on real data with a scripted
stand-in model is clean.

**What has to happen next:**

1. Run the plumbing test a third time (v3, cents), because the prompts changed.
2. Run it once more with a "think a little" setting (`low` reasoning) to compare cost (O-9).
3. The team decides three settings: O-6 (how results are judged), O-12 (how many of the 16 slots the
   model gets) and O-9 (reasoning). Each has a recommendation in §9.
4. Restate one pilot pass rule (H8) for the chosen O-12, because v2 would have failed it as written.
5. Freeze the prompts, commit, then run the pilot.

## 1. The project in plain words

We are testing whether an AI "scientist" can choose better cancer drug-combination experiments than a
standard statistical method.

- A **drug pair** is two drugs given together.
- A **cell line** is a population of cancer cells grown in a dish, for example `MCF-7` (breast cancer).
- An **experiment** is one drug pair tested on one cell line.
- **Synergy** is how much better the pair works than you would expect from each drug alone. A **hit**
  is an experiment whose synergy is in the top 5% (a score of 9.30 or more).
- All the results already exist in a public dataset (NCI-ALMANAC). They are **hidden**. A strategy
  "runs" an experiment and only then sees its result, like uncovering one square at a time.
- A **campaign** is one game: 32 free starter results (the *seed set*), then 20 rounds of 16 picks,
  320 paid experiments in all. Each strategy plays 10 games with different starter sets (*seeds*), so
  luck averages out.
- **The rule of the game (D-4):** at most 5 cell lines per drug pair per campaign, for every strategy.
  It stops anyone from scoring by testing one good pair on every cell line.
- **The score (D-3):** `capped3`, hits counted at most 3 per drug pair. It rewards finding *many
  different* good pairs.

**The comparator** is `bo_ucb` ("Bayesian optimisation, upper confidence bound"). It uses a
**Gaussian process** (GP), a statistical model that predicts each untested experiment's synergy *and*
how unsure it is. Each round `bo_ucb` picks the experiments with the best "prediction plus a bonus for
uncertainty". Under the 5-line rule it scores **84.9 `capped3`** on average over 40 seeds. That is the
bar.

**The agent** plays the same game with the same GP. The difference: a **large language model** (LLM;
here Google's `gemini-3.5-flash-lite`) chooses most of each batch, and must give a reason, a
*hypothesis*, for every pick. The hope is that biology knowledge finds good pairs the GP would miss.

## 2. What a "plumbing round" is, and why we run it

Before you fill a new building with water, you test the pipes with a little water. The plumbing round is
the little water: one campaign, synergy target, seed 0, **3 rounds instead of 20**, with the cheapest
agent variant (`agent_no_lit`, no literature search) and a $1 spending cap.

It answers practical questions only:

- Does every message to the model come back in a form the code can read?
- What does one round cost, in calls, words (*tokens*) and dollars?
- Does any hidden result slip into what the model sees?
- If we rerun the campaign, do we get exactly the same batches without paying again?

**Why the replay matters.** Every answer from the model is saved in a **cache** (a local database).
The model runs at *temperature 0* (no deliberate randomness). So a rerun can read every answer from the
cache instead of asking the model again. If the replay picks exactly the same 80 experiments with zero
new requests, the run is *reproducible*: anyone can check our results later for free.

**The five pass criteria, and v2's result:**

| # | Criterion | In plain words | v2 |
|:-:|:--|:--|:--|
| 1 | every round ran on the LLM | no round broke and fell back to plain `bo_ucb` | pass, 3 of 3 |
| 2 | calls logged with tokens and cost | we know exactly what we paid for | pass, 62 calls, $0.109 |
| 3 | leak scan clean | no hidden result appears in any prompt or tool output | pass, 0 flagged |
| 4 | replay made 0 live requests | the rerun came entirely from the cache | pass, 0 |
| 5 | replay reproduced the paid batches | same 80 experiments revealed, same per-round records | pass, identical |

**What a plumbing round cannot tell us.** Three rounds are far too few to say anything about whether the
agent finds more hits. The v2 run found 10 synergy hits, and v1 found 14. That difference is noise and
means nothing. We deliberately do **not** tune any setting from these numbers (see §8).

## 3. One agent round, step by step

Each round the code and the model take turns. Here is one v2 round, with roughly how many model calls
each stage used across the 3 rounds:

```
 CODE   fit the GP on every result so far
        judge last round's results (supports / refutes / neutral, see §5)
        build the shortlist: ~300 candidate experiments, each with an ID like C123
        bo_ucb's own top 4 picks are reserved ("model slots", the safety net)
                                   │
 MODEL  ① exploit      keep or set aside each hypothesis that has results        2 calls
        ② explore      propose new hypotheses (code checks each one)              3 calls
        ③ select       choose up to 5 hypotheses to study this round              3 calls
        ④ analysis     per hypothesis: use tools, file observations,             44 calls
                       name candidate experiments                                (12 analyses)
        ⑤ comparative  ask for experiments that tell hypotheses apart             3 calls
        ⑥ assemble     choose up to 12 picks by ID, each citing a hypothesis      3 calls
        ⑥b repair      one second try if picks were refused (new in v2)          1 call
        ⑦ critic       review the picks; may revise once                         3 calls
                                   │
 CODE   check every pick; refuse broken ones with a reason
        batch = 4 reserved + valid model picks + bo_ucb "top-up" for empty slots = 16
```

**Why the model never writes numbers.** It picks by ID (`C305`), never by typing a drug, a line or a
value. Code turns the ID back into an experiment. So the model cannot copy a hidden value or invent an
experiment that does not exist.

**Why code checks every pick.** A pick is valid only if: the ID was issued this round, it is untested and
not already in the batch, its drug pair still has room under the 5-line rule, it cites a *live*
hypothesis whose declared drug pairs include this pair (D-8), at most 6 picks per hypothesis, and it
states what it expects (`hit`, `above_median` or `below_median`). Anything else is refused, and its slot
goes to the top-up.

## 4. The 16 slots, round by round

Every batch has 16 slots. 4 always go to `bo_ucb`'s own best picks. The model may fill up to 12. Any
slot the model leaves empty, or loses to a refusal, is "topped up" with `bo_ucb`'s next best pick.

| round | v1: model / LLM / top-up | v1 refused | v2: model / LLM / top-up | v2 refused |
|--:|:--|--:|:--|--:|
| 1 | 4 / 10 / 2 | 0 | 4 / 9 / 3 | 0 |
| 2 | 4 / **0** / 12 | **12** | 4 / 9 / 3 | 7 |
| 3 | 4 / 10 / 2 | 2 | 4 / 11 / 1 | 0 |
| total LLM picks | 20 of 36 | 14 | **29 of 36** | 7 |

So v2 used the model much more. Round 2 of v1 had turned into a plain `bo_ucb` round. In v2 round 2 it
kept 9 picks.

## 5. How results are judged (needed for §6 and §9)

**Code, not the model, decides whether a result supports a hypothesis.** If the model could grade its
own hypotheses, it could talk itself into anything.

Before a pick runs, the GP's prediction for it is saved. After it runs:

```
            measured synergy − GP's saved prediction
     z  =  ──────────────────────────────────────────      "how surprising is the result?"
                   GP's uncertainty

     z ≥ +1 and in the expected direction  → supports
     z ≤ −1 against the expected direction → refutes
     otherwise                             → neutral
```

Comparing with the GP's prediction asks: *did the hypothesis know something the GP did not?* A
hypothesis that only picks what the GP already rates highly earns nothing.

**Chance.** Even a hypothesis with no insight gets some "supports" by luck. The code works out, for each
hypothesis' own picks, what chance alone would give (for example "about 0.8 supports and 0.8 refutes,
±1.3"), and shows that next to its tally.

## 6. What v1 found, and whether the fixes worked in v2

The first plumbing round (v1) exposed four problems (H59–H62). They were fixed before v2. Here is how
each did:

| Issue | Problem in v1 | Fix | In v2 |
|:--|:--|:--|:--|
| H59 | The model had to match each pick to a hypothesis' drug pairs itself, and failed: round 2 lost all 12 picks to "not in the scope of h2/h5/h8" | the assemble prompt now lists, per hypothesis, exactly which IDs it may cite | **worked:** 0 scope refusals |
| H60 | a refused pick's slot went straight to `bo_ucb` | one repair call, shown why each pick was refused | **ran**, but added only 1 of 4 picks (see H63) |
| H61 | 14 "empty observation" refusals | skip blank observations quietly | ran, but the diagnosis was wrong (see H64) |
| H62 | 4 picks of slots already taken; 4 failed `resolve` tool calls from a bad rule (`line_type == 'Lung'`) | show taken slots by ID; state the rule grammar | **worked:** 0 taken-slot picks, 0 failed tool calls |

## 7. What the audit of v2 found

### 7.1 H63: the repair try was shown an out-of-date list (Major, fixed)

In round 2 the model proposed 12 picks. Eight of them were on one drug pair, CAPECITABINE + EVEROLIMUS,
which had only 4 lines of room left.

```
 CAPECITABINE + EVEROLIMUS   room: ■ ■ ■ ■            (4 lines left under the 5-line rule)
 first try:                        ✓ ✓ ✓ ✓ ✗ ✗ ✗ ✗     4 accepted, 4 refused "no lines left"

 repair try was shown:   "ETOPOSIDE + DOXORUBICIN, 5 line(s) left"   ← stale
 really left:            1 (4 had just been accepted)
 repair picked 4 there:  ✓ ✗ ✗ ✗                       1 added, 3 refused
```

**Why.** The repair call was handed the list made *before* the first try's picks were accepted, so it
still counted lines the accepted picks had used. The first list also had a milder trap: under "4 line(s)
left" it showed 42 IDs. A careful reader would pick 4. flash-lite picked 8.

**Fix.** The repair call now rebuilds the list after the accepted picks. Every count now reads "4 line(s)
left, so at most 4 of these". A new test makes a fake model accept some picks on its first try. It fails
on the old code and passes on the new.

### 7.2 H64: no observation was ever filed (Major, fixed)

**What an observation is.** During analysis, the model looks things up with tools: what a drug targets,
which cell lines carry a mutation, what a gene's expression is. When it finds something checkable, it
files an **observation**: a short finding (the `content` field), its kind (`database` here), its sources,
and its verdicts ("this supports h1"). Observations are the agent's evidence notebook. The `agent_single_hyp`
variant exists precisely to test whether that notebook helps.

**What the logs show.** v2 reported 13 "blank observations". Reading the model's raw answers from the
cache:

```
 what the schema asks for          what flash-lite sent (12 of 13 like this)
 ┌──────────────────────────┐      ┌──────────────────────────────────────────────────┐
 │ content:  "…finding…"    │      │ (no content field at all)                        │
 │ kind:     database       │      │ kind:     database                               │
 │ sources:  [get_drug]     │      │ sources:  [find_lines]                           │
 │ verdicts: [h1 supports,  │      │ verdicts: [h1 supports, why: "The PIK3CA_mut ==  │
 │            why: "…"]     │      │            1 context is testable with 5 lines"]  │
 └──────────────────────────┘      └──────────────────────────────────────────────────┘
```

**None of the 13 had a `content` field.** The model put its finding in a field called `title` or `why`,
or only inside its verdict's reason. The code ignores fields it does not know, read the finding as empty,
and skipped it. v1 had the same fault in 14 of its 22 observations (the "empty observation" refusals the
v1 fix H61 was aimed at), and filed only the other 8. So **in v2 the evidence notebook stayed empty**,
and every "supports" or "refutes" the model attached to those observations was lost.

**Why the model did this.** Every field in our answer formats has a default value, on purpose, so that
one bad item never breaks a whole answer. But that also means the format sent to the model marks no
field as *required*, and a small, cheap model leaves out what it is not told it must give.

**Fix, three layers:**

1. The answer format offered to the model now marks `content`, `kind`, `sources` and `verdicts` as
   required. The code still accepts answers with fields missing.
2. The analysis prompt names the field: "Write each observation's finding in its `content` field".
3. As a backstop, if `content` is still empty, the code files the text the model put under another
   name, or else its verdicts' reasons, and logs an `observation_salvaged` event saying where the text
   came from. Only a truly empty observation is skipped.

**What to check in v3:** observations actually filed (more than 0); `observation_salvaged` and
`observation_blank` near 0.

### 7.3 H65: hypotheses lost to the word "or" (Minor, fixed)

A hypothesis can say where it should hold, as a **cell-line rule** such as `PIK3CA_mut == 1`
("lines with a PIK3CA mutation"). The rule language allows only `==` and `and`, at most 2 terms. Two
round-2 hypotheses wrote `lineage == Lymphoid or lineage == Myeloid` and were rejected, so 2 of 9 were
lost. The grammar was in the prompt, but the model reached for `or` anyway. The explore prompt now says:
there is no `or`; name one lineage or a gene feature, or register two hypotheses.

Also fixed: one reserved slot was shown without its "(taken: do not pick)" label. This was harmless,
because without an ID it could not be picked, but it was inconsistent.

### 7.4 How the fixes were checked (no money spent)

| Check | Result |
|:--|:--|
| new tests for H63–H65 (`tests/test_agent_plumbing_fixes.py`, now 11) | all pass; the H63 test fails on the old code |
| full unit suite | 470 passed, 37 skipped |
| dry run on real data with a scripted stand-in model, using the pilot settings (`runs/m6_fake_pilot_v3`) | no fallback, leak scan clean, the repair call runs |
| commit check (`scripts/commit_m6.sh check`) | clean |

The prompts changed, so the saved answers from v2 no longer match the new prompts. That is why a v3
paid round is needed (§10).

## 8. Things noticed but deliberately not changed

**The agent drops hypotheses fast.** After one round of results, exploit set aside h3, then h1 and h2.
For example h2 had 0 supports, 0 refutes and 8 neutral, where chance alone gives about 1.3 and 1.3
(±1.6). That is what its prompt asks for: "set aside a hypothesis whose supports minus refutes is not
clearly above what chance gives". So it is behaving as designed. A set-aside hypothesis can come back
after 3 rounds. In the pilot, look at how often hypotheses churn.

**The model's batches looked weaker than `bo_ucb`'s, by the GP's own estimate.** The code logs how many
hits the GP expects in the final batch and in `bo_ucb`'s own batch: round 1 4.0 vs 4.3, round 2 6.0 vs
7.9, round 3 7.7 vs 10.4. For example, in round 2 the model put 8 picks on pairs the GP rated at about
an 11–20% hit chance, to test its own hypotheses. This is the agent exploring, and it might pay off or
not. **We do not act on it.** Three rounds are noise. More importantly, the rule we set ourselves
(m6-decisions, O-12) is that settings are chosen from baseline-only evidence, never from the agent's
results. Otherwise we would be tuning the agent on the test it is graded on.

**The model sometimes leaves slots empty on purpose.** In round 1 it proposed only 9 picks for 12 slots.
The prompt allows this ("slots you leave go to the model"). It matters for the pilot rule in §9 (H8).

## 9. Decisions waiting for the team

| # | Question | What it means | Recommendation | Evidence |
|:--|:--|:--|:--|:--|
| **O-12** | How many of the 16 slots go to `bo_ucb`? (`min_model_slots`) | today 4, so the model fills up to 12. The more slots the model gets, the more a careless model costs, and the more a skilled one can gain | **8** (the model fills up to 8) | experiment 6: random picks from the shortlist cost −27% at 4 reserved slots, −14% at 8, −8% at 12. The cost per random slot is the same at every setting, but the effect we could detect shrinks with the model's share. At 12 the model gets only 4 slots, and a real gain would be too small to see |
| **O-6** | How code judges a result | which comparison drives "supports/refutes" (`per_expectation`: for `hit` the result must be a hit *and* surprise the GP; for the median expectations, surprise alone), the surprise threshold (z = 1), and a small widening of chance for the GP's overconfidence | `per_expectation`, `verdict_z: 1.0`, `chance_inflation: 1.07` | replays on 3,200 `bo_ucb` picks and 3,200 random-shortlist picks: every expectation meets the bar (neutral under 80%, supports and refutes each at least 10%) |
| **O-9** | Let flash-lite "think" before it answers? (`reasoning_effort`) | thinking may improve picks, but it costs tokens we may not even see | decide after v3 and the `low` rerun; keep the default unless `low` is clearly better at a similar cost | v1 $0.042 per round, v2 $0.036 per round. Compare both with the billing console: hidden thinking tokens would show up there and not in our logs |
| **H8 rule** | the pilot's "the LLM really picks" rule | as written: on average at least 10 of 12 LLM slots hold valid LLM picks. v2 averaged **9.7** (9, 9, 11), so it **would fail** | restate it as a share once O-12 is set (for example at least 10 of 12 → about 83% of the LLM's slots, so about 7 of 8 at O-12 = 8). Decide whether slots the model leaves empty on purpose count against it | v2 rounds table (§4) |

**Before the final comparison (M8), not now:** O-2 (one- or two-sided test), O-3 (which comparison is
the main one), F-1 (20 seeds for the main agent-vs-`bo_ucb` comparison; experiment 6 shows 20 seeds give
at least 80% power to detect a true +20% gain), F-2 (a stronger model later).

**Small items before the prompts are frozen:** H52 (record the basis of the chance rates or drop them),
H55 (the leak scan flags held-out cell-line names the model wrote itself, which is a false alarm).

## 10. Next steps, in order

```bash
# 1. plumbing round v3 (cents; from a normal terminal: the sandbox blocks the provider's TLS check)
.venv/bin/python scripts/m6_plumbing.py --yes --out runs/m6_plumbing_v3
#    Check: Verdict PASS; observations filed > 0; observation_salvaged / observation_blank near 0;
#    repair adds picks; no "no lines left" refusals after repair. Then:
cp runs/m6_plumbing_v3/plumbing_report.md artifacts/m6/plumbing_report_v3.md

# 2. O-9: the same round with low reasoning (cents)
.venv/bin/python scripts/m6_plumbing.py --yes --reasoning-effort low --out runs/m6_plumbing_low

# 3. compare the reports' USD (v1 $0.127, v2 $0.109, v3, low) with the billing console

# 4. team: O-6, O-12, O-9, and the H8 rule; set them in configs/agent_pilot.yaml and agent_report.yaml,
#    then the free dry run
.venv/bin/python scripts/m6_fake_real.py --config configs/agent_pilot.yaml --out runs/m6_fake_pilot4

# 5. H52, H55; freeze the prompts (no prompt change once the pilot starts)
# 6. commit (team asks): scripts/commit_m6.sh check, then commit
# 7. the pilot: agent x 2 targets x seeds 0-2 (6 campaigns), roughly $1 each at the measured rate
.venv/bin/python -m combo_agent.eval.runner --grid agent_pilot --agent-config configs/agent_pilot.yaml --out runs/m6_pilot
```

**Why v3 before the decisions?** O-9 compares reasoning settings on the *fixed* prompts. And v3 is the
first run in which the evidence notebook can actually fill. If observations still do not file, that has
to be fixed before the prompts are frozen.

## 12. Update, 2 December: plumbing round v3

v3 ran with the fixes above and **passed all five checks** again, at $0.024 per round.

**The fixes worked.** 7 observations were filed (v2: none), and none had to be salvaged. All 5 new
hypotheses were valid (v2 lost 2 to `or`). The repair try now sees how many lines are really left.

**One small new defect, fixed (H66).** The repair try's list also has to respect "at most 6 picks per
hypothesis". It didn't, so 3 repair picks for a hypothesis that already had 6 were refused. Each
hypothesis now shows how many more picks it may take, and one at its limit is shown as closed.

**One bigger finding, open (H67): the model can only fill slots its hypotheses can supply.** Think of
each hypothesis as a bucket of candidate experiments: its drug pairs, limited by each pair's lines left
and by 6 picks per hypothesis. The model can pick only from the buckets.

| | v2 | v3 |
|:--|:--|:--|
| live hypotheses at assembly, rounds 1 / 2 / 3 | 5 / 4 / 4 | 1 / 3 / 2 |
| picks the hypotheses could supply (of 12) | 12 / 9 / 12 | 5 / 9 / 3 |
| picks the model made | 9 / 9 / 11 | 5 / 9 / 3 |

In v3 the model used **all** of its buckets, but the buckets were small. It proposed few hypotheses (1,
3, 1), most covered a single drug pair (full after 5 lines), and three were set aside after one round.
So only 17 of 36 slots were the model's, and the pilot rule H8 (about 83%) would fail.

A likely trigger: v3's round-1 explore prompt differed from v2's only by the sentence warning that a
rule with `or` "is refused and the hypothesis is lost". With it, the model proposed 1 hypothesis
instead of 5. That sentence is now neutral. The explore prompt also now states the bucket rule
plainly. Every round now records its capacity (`llm_capacity`), and the plumbing report prints it with
the H8 share.

**Next:** plumbing round v4. If the buckets are still much smaller than 12, the team picks one of three
options:
- (a) show explore the computed capacity;
- (b) require a fair test before a hypothesis can be set aside, for example 2 rounds or 8 results;
- (c) count H8 only in rounds where the buckets could fill the slots.

Decide from this plumbing behaviour, never from hit counts.

```bash
.venv/bin/python scripts/m6_plumbing.py --yes --out runs/m6_plumbing_v4
```

## 13. Update, 2 December (later): plumbing round v4, the pipes work

v4 passed all five checks at $0.028 per round (about $0.57 per campaign). For the first time **the model
filled nearly all its slots: 32 of 36 (89%)**. The pilot rule H8 asks for about 83%. The buckets could
supply 10, 12 and 12 of 12. 6 observations were filed, every hypothesis was valid, and the one refused
pick was replaced by the repair try.

| | v1 | v2 | v3 | v4 |
|:--|:--|:--|:--|:--|
| model's picks, of 36 slots | 20 | 29 | 17 | **32** |
| refused picks | 14 | 7 | 5 | 1 (repaired) |
| observations filed | 8 | 0 | 7 | 6 |
| dollars per round | 0.042 | 0.036 | 0.024 | 0.028 |

**One thing to watch in the pilot:** later hypotheses grow narrow. In rounds 2–3 they were all about
lymphoid cell lines, and the last two covered a single drug pair each. Three rounds can't show whether
the buckets stay full over 20. Each round now records its capacity, so the pilot will show it. We
change nothing now, because the rule is to decide from baseline evidence and behaviour, not from hits.

**The plumbing phase is done.** What remains before the pilot:

1. one round with `low` reasoning (O-9);
2. check the billing console against the $0.39 logged for the four paid rounds;
3. the team decides O-6, O-12 and O-9, and writes H8 as a share;
4. H52 and H55, then freeze the prompts;
5. commit;
6. the pilot: 6 campaigns, about $0.6–0.9 each.

```bash
.venv/bin/python scripts/m6_plumbing.py --yes --reasoning-effort low --out runs/m6_plumbing_low
```

## 11. Glossary

| Term | Meaning |
|:--|:--|
| agent | our program that lets a language model choose experiments, with code checking every step |
| `bo_ucb` | the comparator: picks by GP prediction plus an uncertainty bonus |
| cache | the local database of every model answer, so reruns are free and identical |
| `capped3` | the main score: hits, counted at most 3 per drug pair |
| cell line | a population of cancer cells grown in a dish |
| fallback | a round where the model's part failed and plain `bo_ucb` picked instead |
| GP | Gaussian process: a statistical model that predicts a value and its uncertainty |
| hit | an experiment in the top 5% of synergy (9.30 or more) |
| hypothesis | the model's claim, e.g. "mTOR inhibitors + antimetabolites synergise in PIK3CA-mutant lines", with a frozen list of drug pairs |
| leak scan | a check that no hidden result appears anywhere the model can see |
| LLM | large language model; here `gemini-3.5-flash-lite` |
| observation | a checkable finding the model files from a tool, with verdicts on hypotheses |
| plumbing round | a 3-round paid test of the pipes, not of quality |
| replay | rerunning a campaign from the cache with no new model calls |
| reserved / model slots | the 4 slots that always take `bo_ucb`'s own best picks |
| scope | the drug pairs a hypothesis is about; a pick must lie inside its cited hypothesis' scope |
| seed | which random starter set a campaign begins from |
| shortlist | the ~300 candidate experiments, with IDs, shown to the model each round |
| synergy | how much better two drugs work together than expected from each alone |
| token | a piece of a word; models are billed per token in and out |
| top-up | `bo_ucb` filling slots the model left empty or lost to refusals |
| z | how many "uncertainties" a result is away from the GP's prediction |
