# Where the agent stands (M6), explained from the beginning

> Beginner walkthrough, 2026-12-01 (morning). Written after the capped baseline grid finished and after
> an audit of everything built for M6 so far. Code paths are relative to the code repo
> `~/projects/cancer_drug_combinations/`. HTML version with diagrams:
> [`m6-status-explained-2026-12-01.html`](m6-status-explained-2026-12-01.html).
> Sources: `docs/HANDOFF-m6.md`, `docs/project-notes/m6-decisions.md`, `docs/project-notes/known-issues.md`
> (issue IDs such as H24 point there), `artifacts/m4/gp_cap5_report.md`, `artifacts/m6/verdict_replay_m4_gp_cap5.md`.

## 0. The short version

**What M6 is.** M6 is the milestone where we build the *agent*: a program that uses a large language
model to choose which drug-combination experiments to run next, and that has to beat a standard
statistical method at finding good combinations.

**Where we are.**

- All the code for the agent is built and tested with a scripted stand-in for the language model.
- The baselines (the methods the agent must beat) have finished running under our new game rule.
- Every check that was waiting for them has passed.
- **The agent has not yet made a single real call to the language model.** So we still know nothing
  about how good it is. That is on purpose: we want every rule fixed before we look.

**What needs the team now:**

1. Approve committing the work, which is not yet in git.
2. Decide about ten settings, listed in §9. Each one has a recommended answer.
3. Close the literature leakage tests (E1–E3).
4. Approve one paid test call, which costs cents.

Then the pilot (6 short campaigns, at most $40) can run.

**The bar the agent must beat** (synergy, mean of 10 seeds, under the 5-lines-per-drug-pair rule;
`capped3` is explained in §3):

| Strategy | `capped3` (primary) | confirmed pairs | all hits |
|:--|--:|--:|--:|
| `bo_ucb` (the comparator) | **85.7** | 23.7 | 99.1 |
| `bo_qei` | 83.1 | 24.8 | 96.8 |
| `greedy` | 76.3 | 22.2 | 87.0 |
| random | 14.4 | 0.1 | 14.4 |

## 1. The project in plain words

**The question.** Cancer is often treated with two drugs at once. There are far too many possible
pairs to test them all in a lab. Can an AI agent that reads about drug mechanisms, the way a
scientist would, find strong pairs in fewer experiments than a purely statistical method? And when
it explains *why* a pair works, do those explanations predict which other cancers will respond?

**Words we use all the time:**

| Word | Meaning |
|:--|:--|
| **Experiment** | one triplet: drug A + drug B, tested on one *cell line* |
| **Cell line** | a population of cancer cells grown in a dish, such as MCF-7 (a breast cancer line) |
| **Synergy** | the pair works better together than you'd expect from each drug alone ("1 + 1 = 3"). Our synergy number is the *Bliss* score, `y_syn` |
| **Killing** | how strongly the pair stops the cells from growing, for any reason (`y_inh`) |
| **Hit** | an experiment in the top 5% of all possible experiments. Synergy hit: `y_syn` ≥ 9.30. Killing hit: `y_inh` ≥ 62.9 |
| **Simulated lab (the oracle)** | a public dataset (NCI-ALMANAC) in which every experiment was already measured. The results are hidden, and one is shown only when a strategy "runs" that experiment. Like the game Battleship: the answers are on the board and you uncover one square at a time |
| **Campaign** | one complete game: 20 rounds, 16 experiments per round, 320 paid experiments, plus 32 free starter results (the *seed set*) |
| **Seed** | a number that fixes the random parts of a campaign (which 32 starter results, random tie-breaks). Running 10 seeds means playing 10 different games, so luck averages out |
| **Selector / strategy** | the thing that picks the next 16 experiments |
| **GP (Gaussian process)** | our statistical model. From the results seen so far it predicts every untested experiment, *and* says how unsure it is (a mean and an uncertainty) |
| **LLM** | large language model, here Google's `gemini-3.5-flash-lite`. It reads and writes text |
| **Agent** | our program in which the LLM decides which experiments to pick, using tools (small functions such as "look up this drug's targets") |
| **Held-out lines** | 11 cell lines kept completely out of the game. At the end (M7) we check whether the agent's explanations correctly predict them |

## 2. The game every strategy plays

```
   free starter results (32)
            │
            ▼
   ┌──────────────────────────────────────────────────────────────┐
   │  ROUND r (1 … 20)                                             │
   │   1. fit the GP on every result seen so far                   │
   │   2. the strategy picks 16 untested experiments               │
   │   3. the oracle checks the rules, reveals the 16 results      │
   │   4. results join the history ──────────────┐                 │
   └──────────────────────────────────────────────┼────────────────┘
            ▲                                     │
            └─────────────────────────────────────┘   repeat until 320 are paid for
```

**The baselines** are simple strategies that use only the GP's numbers:

- `random`: picks at random. It finds about 16 hits in 320, the 5% base rate. It's the floor.
- `greedy`: picks the experiments with the highest predicted value.
- `bo_ucb` ("upper confidence bound"): picks experiments whose *predicted value plus 2 × uncertainty*
  is highest, and spreads its picks so they aren't all near-copies. It balances "go where it looks
  good" with "go where we don't know yet". It's our **comparator**, the one the agent must beat.
- `bo_qei` ("expected improvement"): a related way to weigh value and uncertainty.
- `uncertainty`: picks what the GP is least sure about. It learns but doesn't hunt for hits.

## 3. Keeping score honestly: `capped3` and the 5-line rule

**The problem we found (2026-11-30).** Counting all hits rewards a cheap trick. Once one pair hits in
one cell line, testing that same pair in many more lines often hits again. A strategy can pile up
hits by "sweeping" one pair across lines, and learn nothing new. A model-free sweeper got 67% of
`bo_ucb`'s raw hits.

**The fix, in two parts (team decision D-3 and D-4):**

1. **The score `capped3`:** each drug pair can contribute at most 3 hits. After that, more hits from
   the same pair don't count. Two other scores come next: *confirmed pairs* (pairs with at least 2
   hit lines) and *all hits*.
2. **The game rule:** no strategy may test any drug pair in more than **5** cell lines in a campaign
   (the starter set counts). The oracle refuses a batch that breaks it.

```
   one drug pair, tested across cell lines:      H = hit, . = not a hit

   line:        1   2   3   4   5   6   7
   result:      H   H   H   H   .   ✗   ✗      ✗ = refused by the 5-line rule
   capped3:     1   1   1   0   0                → this pair counts 3, not 4
```

**Why both.** With only the cap on the score, a strategy could win just by *not* sweeping, without
better judgement: `bo_ucb` held to 5 lines per pair beat plain `bo_ucb` by 40% on `capped3`. With the
rule applied to everyone, only better choices can separate the strategies.

**What the capped grid shows** (5 strategies × 2 outcomes × 10 seeds = 100 campaigns, finished
2026-12-01 01:41, no errors; `artifacts/m4/gp_cap5_report.md`):

- `bo_ucb` reaches `capped3` 85.7 on synergy (95% interval 70.5–101.2). This exactly matches the earlier
  test arm `bo_ucb_cap5`, which is a good sign the rule was built the same way twice.
- `bo_qei` (83.1) and `greedy` (76.3) are close behind and not significantly different from `bo_ucb`
  at 10 seeds. So the comparator is strong, but not untouchable.
- Killing is near its ceiling: `bo_ucb` finds 221 hits in 320 experiments. It is reported, but only
  descriptively.

## 4. What the agent adds, and how one round works

The agent is "one more selector" in the same game, with the same GP, the same 16-pick batches and the
same rules. The difference is that the language model chooses most of the batch, and has to give a
*reason* (a hypothesis) for every pick.

**The LLM never writes numbers.** The code gives it a *shortlist* of 300 candidate experiments, each
with an ID like `C123` and the GP's opinion as whole numbers, so it can't accidentally copy a hidden
value. The LLM picks by ID. Code checks every pick.

**One round, step by step** (`src/combo_agent/selectors/agent/round.py`):

```
  code: fit GP ─► flag surprises ─► judge last round's results ─► build shortlist ─► bo_ucb's own batch
                                                                                          │
  LLM, seven stages:                                                                      ▼
   ① exploit      keep or set aside each hypothesis that already has results
   ② explore      propose new hypotheses  (code checks each one is well formed)
   ③ select       choose up to 5 hypotheses to work on this round
   ④ analysis     for each one: call tools (drug targets, cell mutations, the GP, literature),
                  file evidence, name candidate experiments that would test it
   ⑤ comparative  ask for experiments that tell rival hypotheses apart
   ⑥ assemble     choose up to 12 picks, each citing a hypothesis and what it expects
   ⑦ critic       check the picks; one optional revision
                                                                                          │
  code: batch = bo_ucb's first 4 picks ("safety net") + the valid LLM picks + bo_ucb top-up to 16
```

**Why the safety net and the top-up.** Four slots always go to `bo_ucb`'s own best picks, so the
agent can never do *much* worse than the comparator. Any LLM pick that breaks a rule is refused and
the empty slot is filled by `bo_ucb`. If a whole round fails (for example, an unreadable answer twice),
that round becomes a plain `bo_ucb` round, and the memory is restored to how it was before.

**A pick is valid only if** (enforced in code, `assemble.py`): it is an issued ID, untested, not
already in the batch, within the pair's 5-line allowance, citing a live hypothesis whose drug pairs
include this pair, at most 6 picks per hypothesis, with a valid expectation (`hit`, `above_median` or
`below_median`).

## 5. Memory, and who judges a result

The agent keeps a notebook (`memory.py`): hypotheses, each with a frozen *scope* (which drug pairs and
cell lines it is about), evidence, and status (live, set aside, revived).

**Code, not the LLM, judges each result.** This matters a lot. If the LLM could mark its own
hypotheses as "supported", it could talk itself into anything. So after each round, code compares the
measured result with what the GP predicted *before* the pick:

```
          measured value − GP's prediction
   z  =  ─────────────────────────────────          (how surprising the result is)
               GP's uncertainty

   expectation "hit":  supports if the result is a hit AND z ≥ +1, refutes if it isn't a hit AND z ≤ −1
   otherwise:          neutral
```

**Why compare against the GP's prediction, not just "was it a hit?"** Because the GP already rates
many picks as likely hits. If "hit = support", a hypothesis would get credit for what the GP already
knew. Comparing with the prediction asks: did the hypothesis know something the GP didn't?

**Chance rates.** Even a hypothesis with no insight gets "supported" sometimes, just by noise. We
measured how often on 3,200 `bo_ucb` picks (`artifacts/m6/verdict_replay_m4_gp_cap5.md`): at z = 1,
about 18% support, 15% refute and 68% neutral for `hit`. The prompts show the LLM these chance rates
next to each hypothesis' tally, so a run of "supports" that is no better than chance isn't
mistaken for evidence.

**One known wrinkle (H19).** The GP is about 24% too confident on the experiments it picks (the spread
of z is 1.235, where 1.0 would be perfect). The chance rates already absorb this, so the recommendation
is not to correct the uncertainty separately.

## 6. Safety: no peeking, no runaway cost

| Risk | What stops it |
|:--|:--|
| The agent sees a hidden result | tools see only what the game allows; every tool call and every prompt is logged and scanned for any hidden value (a "leak scan"); a read of a hidden-results file **stops the campaign** (H31) |
| The agent sees the held-out lines | they are removed from every tool (A5); the scan also looks for their names |
| A paper reports our exact test results | the literature search runs through a leakage filter (M5); its tests E1–E3 are still to do |
| The LLM gives different answers on a rerun | temperature 0, and every answer is cached. A rerun replays from the cache with zero new calls |
| Cost runs away | caps: $0.60 and 40 calls per round, $6 per campaign, $40 for the pilot |
| The LLM "knows" famous pairs from training | results are split by how famous each pair is; the `agent_masked` variant hides drug names behind codes (D001…) |

**Variants (ablations)**, to see which part of the agent helps:

- `agent_no_lit`: no literature search.
- `agent_single_hyp`: one hypothesis at a time, no separate evidence notebook.
- `agent_masked`: drug names hidden, and no literature search, since abstracts would reveal the names.

## 7. What the audit checked today, and what it found

### 7.1 Checks that passed (no API cost)

| Check | Result |
|:--|:--|
| Capped baseline grid | 100 / 100 campaigns, no errors, rule 5 in the manifest |
| Comparator reproduces the earlier capped test arm | `bo_ucb` 85.7 / 23.7 / 99.1 = `bo_ucb_cap5` exactly |
| **Skeleton gate**: the agent with the LLM switched off must equal `bo_ucb` exactly | **352 of 352 revealed experiments identical** on seed 0; memory files written every round |
| Unit tests | 427 passed, 37 skipped |
| Real-data tests (agent, guards, oracle, baselines) | 205 passed, 1 skipped |
| Dry run on real data with a scripted fake LLM, one per variant (3 rounds each) | no fallbacks, every leak scan clean, the masked run shows no real drug name; about 25,000 prompt tokens per round (first turns only) |
| Runner patch applied today (§8) | its tests pass (49), and `bo_ucb` seed 3 rerun on the patched code reproduces all 352 experiments |
| Literature search on real data | builds under the outcome guard and answers a cached query offline (no network) |

### 7.2 Problems found

An independent reviewer (a separate AI agent given the code, not our conclusions) read the agent's
code looking for new defects. **It found no way for a hidden result to leak, and nothing that makes the
comparison with `bo_ucb` unfair.** It checked that the 5-line rule holds on every path (LLM picks,
top-up, critic revision, fallback). It also checked that verdicts use the predictions saved at pick
time and that a fallback restores the memory correctly. It did find problems in the statistics and in
the stage logic:

| # | Problem, in plain words | Why it matters | Status |
|:-:|:--|:--|:--|
| H48 | **The chance figure was the same for every pick, but chance depends on the pick.** Under the recommended judging rule, a `hit` pick that the GP already rates far above the bar (say 25 ± 6) is "supported" about 16% of the time by luck and almost never refuted. We stated one average (+2.8% net) for all picks | a hypothesis that only cites sure things looked skilled while knowing nothing; exploit would keep it | **fixed:** chance is now worked out per pick from the GP's own prediction, and shown with its spread (± how much luck alone moves it) |
| H49 | **The critic was told to find "a better batch among the IDs shown", but it was shown no IDs** except the assembled picks. Any new ID was a guess, and a revision could replace 12 good picks with 3 | the LLM's slots would quietly go to the `bo_ucb` top-up, and the pilot's "LLM fills its slots" test would fail for the wrong reason | **fixed:** a revision may only keep, drop or re-cite the proposed picks. An unreadable critic answer keeps the assembled picks instead of throwing the round away (team to confirm: O-14) |
| H50 | **A hypothesis that was set aside could come straight back by rewording it**, skipping its 3-round wait and wiping its refutes | the "cooldown" had no force | **fixed:** the same scope and rule as a set-aside hypothesis is refused ("revive it instead") |
| H51 | **The run's settings fingerprint missed most of the text the LLM reads** (the code that writes the status, the results, the shortlist, the tool outputs) | after editing that code, a rerun in the same folder would wrongly be treated as "the same settings" | **fixed:** those files are now in the fingerprint |
| H53 | Two prompt sentences asked for things the code never shows (lines left per scope; untested hypotheses in exploit) | the LLM is asked to judge on information it doesn't have | **fixed** |
| H52 | The stated average chance rates don't record which judging rule and threshold they were measured at | a later change of threshold would state wrong averages | open, small |
| H54 | Several picks of one hypothesis are often the same drug pair on different lines, so their results move together; the ± spread assumes they're independent | the spread shown is too narrow, so luck can still look like skill | open; fix before the full comparison |
| H55 | The leak scan flags a held-out line name if **the LLM itself** wrote it and it was echoed back | a false alarm, not a leak, but it fails the scan | open, small |
| H56 (also A-1, my own audit) | Every chance figure was measured on `bo_ucb`'s picks. The LLM picks from the shortlist, where the GP's reliability hasn't been measured | the chance figures may be off for the LLM's picks | open: experiment 6 makes exactly those picks; rerun the replay on them |

**How the H48 fix was checked.** On the 3,200 real `bo_ucb` picks, the per-pick chance model (with
the GP's uncertainty widened by 7%, the amount that matches how often surprises of one standard
deviation really happen) predicts 15.8% supports and 16.4% refutes for `hit`. The observed figures
are 17.6% and 14.8%: close, though not exact.

Still open from the previous audit, all minor: H44 (an evidence label isn't checked against the tool
used), H45 (some tool errors aren't logged) and H46 (the token cap undercounts cached tokens).

**My own observations as the auditor:**

- The work matches the plan. Every step of §9f that could run without the team has been run, and
  the documents were accurate except for the status line, which still said the grid was running (now
  updated).
- The comparator is strong. `bo_qei` and `greedy` are statistically indistinguishable from `bo_ucb`
  at 10 seeds. Even if the agent were truly 20% better, 10 seeds would detect it only 30–60%
  of the time (the earlier power analysis, F-1). So a null result at 10 seeds will say little.
  Experiment 6 redoes that estimate under the rule.
- In the scripted dry run, 4–5 of the stand-in model's picks were refused every round. That comes from
  the scripted model, not a real one, but it shows how quickly refused picks hand slots back to
  `bo_ucb`. The pilot's criterion "on average at least 10 of the 12 LLM slots are valid LLM picks" will
  be the first real test.

## 8. What was built today

1. **The staged runner patch is applied** (H14, H26, H36):
   - every strategy is now told how many paid experiments are left, so the agent's prompts can say
     "round 7 of 20". The baselines ignore it, and the reproduction check proves they are unchanged.
   - the pilot command now refuses to run if the agent is in its no-LLM skeleton mode. Without
     that, a pilot could "pass" without the LLM doing anything. The skeleton gate has its own grid
     name (`agent_gate`).
   - the leak scanner learnt to add extra names (the mask codes) cleanly.
2. **Experiment 6: the no-skill stand-ins under the rule** (`src/combo_agent/experiments/endpoint.py`,
   `--only exp6`; tests `tests/test_endpoint_cap5.py`). This is the baseline-only evidence for two
   open questions:
   - **O-12: how many safety-net slots?** A *stand-in* is a fake agent whose "LLM" picks at random
     from the same shortlist. `standin_k4` keeps 4 `bo_ucb` slots (today's setting), `k8` keeps 8 and
     `k12` keeps 12. How far each falls behind `bo_ucb` shows how much a useless LLM would cost. Earlier,
     without the rule, `k4` lost about 24% on `capped3`.
   - **F-1: how many seeds?** The spread of (stand-in − `bo_ucb`) across seeds tells us how many seeds
     we need to detect a real gain, now under the rule.
   - It is running now (`runs/endpoint_cap5`): 150 campaigns. Seeds 0–9 of the stand-ins come first
     (an answer for O-12 after about 2 hours), then seeds 10–39.
   - It also records the code fully, untracked files included (H16).
3. **The audit fixes** in §7.2 (H48–H51, H53), with new tests. The full unit suite passes:
   445 passed, 37 skipped.
4. **The literature tool checked on real data:** it builds under the guard and works offline from
   the cache.

## 9. Decisions waiting for the team

Each must be written into `docs/project-notes/m6-decisions.md` before the prompts are frozen (the
moment the pilot starts). None may be tuned from agent results: only from baseline-only evidence.

| # | Question, in plain words | Recommended | Why it matters |
|:-:|:--|:--|:--|
| O-1 | Should synergy hits that barely kill any cells count? | count all hits; report the strict version next to it | a "synergistic" pair that doesn't harm the cancer is less useful |
| O-4 | At the end, are explanations scored on the 11 held-out lines only, or also on never-tested lines? | held-out only (the design) | the pilot already records predictions, so this must be fixed first |
| O-6 | How does code judge a result, and how wide is the GP's real uncertainty? | `per_expectation`, z = 1, `chance_inflation` 1.07 (to confirm on experiment 6's stand-in picks, H56) | it decides which hypotheses the agent keeps |
| O-7 | Must a pick be inside its hypothesis' scope? | yes (built) | otherwise a hypothesis collects credit for unrelated experiments |
| O-8 | If one of five analyses fails, drop just it, or the whole round? | drop just it (built) | a whole-round fallback for one failure wastes LLM slots |
| O-9 | How much hidden "thinking" should flash-lite do? | decide after the paid test call | changes cost and behaviour |
| O-10 | Must a literature claim cite a paper the search actually returned? | yes | otherwise the "no literature" variant can still cite from memory |
| O-11 | Does the one-hypothesis variant see its own results? | yes (built) | without it, the variant measured "no feedback" by mistake |
| O-12 | How many of the 16 slots go to `bo_ucb`? | wait for experiment 6, seeds 0–9 | if a random LLM loses 24% with 4 slots, more slots may be safer |
| O-13 | Must an evidence label match the tool used (paper vs database)? | yes, with O-10 | stops a paper finding being filed as stronger database evidence |
| O-14 | If the critic's answer is unreadable, keep the assembled picks or drop the round? | keep them (built) | the critic only reviews; dropping the round wastes every good pick |
| — | Commit the work | yes, now | everything since `e5cc2a4` is uncommitted |

Later: O-2 (one- or two-sided test) and O-3 (which comparison is the confirmatory one) before the full
grid, M8; F-1 (seed count) from experiment 6; F-2 (a stronger model).

## 10. Next steps, in order

| # | Step | Cost | Who |
|:-:|:--|:--|:--|
| 1 | Commit the work (Steps 3b–7, audit fixes, runner patch, experiment 6) | free | team asks, then build |
| 2 | Restart experiment 6 with 4 workers in a normal terminal (the sandbox allows only 1; finished campaigns are kept) | free, ~5 h | anyone |
| 3 | Fix the small open items (H52, H55) | free | build |
| 4 | When experiment 6 seeds 0–9 finish (about 2 h on 1 worker): stand-in report → O-12; verdict replay on stand-in picks → `chance_inflation` (H56) | free | build, then team |
| 5 | Decide O-1, O-4, O-6 to O-13 and write them down; set them in `configs/agent_pilot.yaml` | free | team |
| 6 | E1–E3: leakage-filter tests | free | a second person |
| 7 | One paid test round: `agent_no_lit`, seed 0, 48 experiments | cents | team approves |
| 8 | The pilot: 6 campaigns, seeds 0–2, both outcomes, with the six pass criteria | ≤ $40 | team approves |
| 9 | M7 (score the explanations on held-out lines), then M8 (the full comparison) | ~$200–280 | later |

Commands:

```bash
# 2. experiment 6 with 4 workers (stop the 1-worker run first; finished campaigns are skipped)
pkill -f "combo_agent.experiments.endpoint run"
caffeinate -i nohup .venv/bin/python -m combo_agent.experiments.endpoint run --only exp6 \
    --out runs/endpoint_cap5 --workers 4 > runs/endpoint_cap5.console.log 2>&1 &
.venv/bin/python -m combo_agent.experiments.endpoint status  --out runs/endpoint_cap5
.venv/bin/python -m combo_agent.experiments.endpoint analyze --out runs/endpoint_cap5   # any time

# 4. chance rates on stand-in picks (A-1), once seeds 0-9 of standin_k4 exist
.venv/bin/python scripts/verdict_replay.py runs/endpoint_cap5/exp6_capped --selector standin_k4 \
    --z0 0.5 1.0 1.5 --out artifacts/m6/verdict_replay_standin_k4.md
```
