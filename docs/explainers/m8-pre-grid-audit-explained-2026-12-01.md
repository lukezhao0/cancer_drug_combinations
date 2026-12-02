# Before the full agent grid: an audit, and the whole project explained from the beginning

> Audit and beginner walkthrough, 2026-12-01 (afternoon, about 14:30 PST). Written just before the full
> agent grid `runs/m8_agent_v3` is launched. Code paths are relative to the code repo
> `~/projects/cancer_drug_combinations/` (branch `m6-agent`, everything since `3393ee6` uncommitted).
> HTML version with diagrams: [`m8-pre-grid-audit-explained-2026-12-01.html`](m8-pre-grid-audit-explained-2026-12-01.html).
> Issue IDs (H…) are in the code repo's `docs/project-notes/known-issues.md`; decision IDs (D-…, O-…, F-…)
> in `docs/project-notes/m6-decisions.md`; the run book is `docs/HANDOFF-m6.md` §9o.

## 0. The short version

**Verdict: nearly ready. Nothing in the code blocks the launch; four small things should be done first
(about 20 minutes of work, $0), and the launch itself should be done in two steps.**

What we have: every part of the project up to the agent is built and tested. The baselines the agent must
beat have finished (the bar: `bo_ucb` scores **85.7** on the main synergy score). The agent ran a full-length
20-round check on the real model this afternoon and passed it: the model filled **88–95%** of the slots it
was offered (the rule asks for 83%), there were no failed rounds, no leaks, and it cost about **$0.92 per
campaign**.

What changed after that check: one more fix, `stale_rounds: 3` (decision D-22), which clears out hypotheses
the model has stopped using. It has passed its unit tests, **but it has never run on the real model**, and it
changes how the agent behaves from about round 7 onward. The killing target has also never run with this
afternoon's fixes.

**Do before launching (all $0):**

| # | What | Why |
|:-:|:--|:--|
| 1 | **Fix the run book's folder names.** `HANDOFF-m6.md` §9o steps 4–5 tell you to check and score `runs/m8_agent_v2`. The grid now runs in `runs/m8_agent_v3` | Following the run book as written, the mid-grid check would re-read the old, already-passed check campaigns and report PASS without looking at the new grid at all |
| 2 | **Write down the statistical test (O-2) and which comparison counts (O-3).** | The decisions page says a one-sided test is allowed "only if written down before the full grid". After launch it's too late to choose without looking |
| 3 | **Commit, and add the three files the commit script misses** (`tests/test_agent_capacity_fixes.py`, `tests/test_agent_stale.py`, `scripts/m8_status.py`) | The runner records only the commit hash and a "dirty" flag. It does not save the code. With 31 files uncommitted, the grid's numbers could not be traced to exact code |
| 4 | **Check the billing console** against the logged $3.68 of the 20-round check | The spending caps use our logged cost. If the provider charges hidden "reasoning" tokens, the real bill for 80 campaigns could be higher than the ~$75 we expect |

**Then launch in two steps:**

1. **Seed 0 only** (8 campaigns: 4 variants × 2 targets, about 30 min, about $8) into `runs/m8_agent_v3`.
   Judge it with `scripts/m6_pilot_check.py runs/m8_agent_v3 --seeds 0 --expect 8`.
2. If it passes, **the same command without `--seeds 0`** into the same folder. The 8 finished campaigns are
   reused; 72 remain (about 4.5 h, about $65).

This costs about 5 minutes of idle time compared with launching everything at once, and it means a problem
with the new rule or the killing target costs $8, not a contaminated grid.

## 1. Words you will need

| word | meaning |
|:--|:--|
| **drug combination** | two cancer drugs given together. Some pairs work much better together than either alone |
| **cell line** | a population of cancer cells grown in a dish, descended from one patient's tumour; e.g. `MCF7` (breast) |
| **experiment** | one drug pair tested on one cell line |
| **synergy** | how much better the pair works than you would expect from each drug alone. Our main outcome |
| **killing** (`inh`) | how many cells the pair kills, regardless of synergy. Our second outcome |
| **hit** | an experiment in the top 5% of its outcome (synergy 9.30 or more) |
| **simulated lab** / **oracle** | a public dataset (NCI-ALMANAC) where thousands of experiments were already measured. We hide the results and reveal one only when a strategy "pays" for it |
| **campaign** | one game: 32 free starter results (the **seed set**), then 20 rounds of 16 picks = 320 paid experiments |
| **seed** | which random starter set a campaign begins from. We play every strategy on the same 10 seeds (0–9) so the comparison is fair |
| **GP** (Gaussian process) | the statistical model that predicts every untested experiment and says how unsure it is |
| **`bo_ucb`** | the strongest simple strategy: pick what the GP predicts high *plus* a bonus for uncertainty ("upper confidence bound"). The method to beat |
| **LLM** (large language model) | an AI model that reads and writes text. Here Google's `gemini-3.5-flash-lite` |
| **agent** | our strategy: the LLM proposes and picks experiments, ordinary code checks every step |
| **hypothesis** | a written claim the agent makes, e.g. "EGFR inhibitors plus antimetabolites are synergistic in breast lines". Every LLM pick must cite one |
| **live set** | the hypotheses currently in play (at most 20). Others are **set aside** |
| **slot** | one of the 16 places in a round's batch. 8 always go to `bo_ucb`, up to 8 to the LLM |
| **`capped3`** | the main score: hits, but a drug pair counts for at most 3 hit lines |
| **confirmed pair** | a drug pair with hits in 2 or more cell lines. Second score |
| **grid** | many campaigns: here 4 agent variants × 2 outcomes × 10 seeds = 80 |
| **fallback** | when an LLM round breaks, that round is played by `bo_ucb` instead, so the campaign continues |
| **leak** | any way a hidden result could reach the LLM. Checked by a scanner on every prompt |
| **settings digest** | a fingerprint of every setting and prompt. A folder refuses campaigns with a different fingerprint, so a grid can't mix two versions |
| **one-/two-sided test** | a one-sided test only asks "is the agent *better*?"; a two-sided one asks "is it *different*, better or worse?" |
| **power** | the chance that a real improvement of a given size shows up as statistically significant |

## 2. What the project is

The project asks one question in two parts:

1. **Discovery.** Does an agent that reads the literature and reasons about mechanisms find strong drug
   combinations in fewer experiments than standard methods (random picking, uncertainty sampling, Bayesian
   optimisation such as `bo_ucb`)?
2. **Explanation.** When the agent says *why* a combination should work ("because these lines carry a KRAS
   mutation"), is it right on cell lines it never saw?

Picture a game of Battleship on a board of about 100,000 squares (drug pair × cell line). Most squares are
empty; 5% are hits. Each strategy gets 320 shots. The agent is one more player, and it plays under exactly the
same rules, with the same GP, as the others.

## 3. What has been built, milestone by milestone

```
 M1 data ──► M2 simulated lab ──► M3 response model (GP) ──► M4 baselines ──► M5 literature
                                                                             │
                     M6 agent: steps 0–7, 5 plumbing rounds, 2 checks ◄───────┘
                                    │
                 ★ YOU ARE HERE: full agent grid (M8 data) ──► M7 explanation scorer ──► M8 report
```

| milestone | what it is | status |
|:--|:--|:--|
| **M1** | the data pool: NCI-ALMANAC synergy and killing scores, cleaned, drugs and lines identified; 11 cell lines held out for M7 | done |
| **M2** | the simulated lab: hides results, reveals one when paid for, enforces the rules | done |
| **M3** | the response model: a Gaussian process (chosen over a neural-network ensemble on 2026-11-26) | done; calibration gate passed (80% intervals cover 86% / 82%) |
| **M4** | baselines: `random`, `uncertainty`, `greedy`, `bo_ucb`, `bo_qei`, 10 seeds each | done twice; the current one is under the 5-line rule (`runs/m4_gp_cap5`) |
| **M5** | literature: a PubMed search tool with a filter that blocks papers that would reveal our hidden results | built; its extra leakage tests (E1–E3) are deferred to before any literature result is reported |
| **M6** | the agent, built in gated steps (below) | built; 20-round check passed |
| **M7** | scoring the agent's explanations on the 11 held-out lines | **not built**; the data it needs is being saved (about 100 frozen predictions per campaign) |
| **M8** | the full grid and the final comparison | **next** |

### Two decisions from 30 November that shape everything

**The score.** Once a drug pair hits in one cell line it often hits in many. A strategy could pile up hits by
testing one good pair everywhere and learn nothing. A strategy with no model at all reached 67% of `bo_ucb`'s
raw hits that way. So the main score is `capped3`: each drug pair counts for at most 3 hits.

**The rule.** At most **5 cell lines per drug pair**, for every strategy. Capping only the score would have let
a strategy win just by not sweeping (a capped `bo_ucb` beat plain `bo_ucb` by 40% on `capped3`). With the rule
in the game itself, only better choices separate the strategies.

### The bar the agent must beat (synergy, 10 seeds, 5-line rule)

| strategy | `capped3` | confirmed pairs | all hits |
|:--|--:|--:|--:|
| **`bo_ucb`** | **85.7** (70.5–101.2) | 23.7 | 99.1 |
| `bo_qei` | 83.1 | 24.8 | 96.8 |
| `greedy` | 76.3 | 22.2 | 87.0 |
| `uncertainty` | 19.2 | 3.0 | 19.2 |
| `random` | 14.4 | 0.1 | 14.4 |

Numbers in brackets: 95% bootstrap confidence interval (`artifacts/m4/gp_cap5_report.md`). On killing,
`bo_ucb` already scores 212 of 320, close to the ceiling, so killing is reported as description only.

## 4. How the agent plays one round

Each round the agent has 16 slots:

```
 slot:  1  2  3  4  5  6  7  8 | 9 10 11 12 13 14 15 16
        ■  ■  ■  ■  ■  ■  ■  ■ | □  □  □  □  □  □  □  □
        bo_ucb's top 8 picks    | up to 8 LLM picks; a refused or missing
        (the safety net)        | pick is refilled by bo_ucb's next pick
```

Why 8 and 8 (decision D-15)? Experiment 6 replaced the LLM with a random picker ("no-skill stand-in"). With 8
LLM slots, a useless LLM would cost about 14% on `capped3`. With 4, the downside is smaller but so is the room
for a real gain. 8 was chosen before any agent result was seen.

The round has seven stages. The LLM writes text; code does everything that involves numbers or rules:

| # | stage | LLM does | code does |
|:-:|:--|:--|:--|
| 1 | Exploit | keep or set aside hypotheses that have results | refuses set-asides before 8 results (D-17); **sets aside hypotheses with no open pairs (D-21) or unused for 3 rounds (D-22)** |
| 2 | Explore | proposes new hypotheses | checks each is well formed, freezes its scope and its predictions; refuses duplicates and untestable ones (D-21) |
| 3 | Select | chooses up to 5 hypotheses to work on | |
| 4 | Analyse | calls tools: drug targets, mutations, the GP, PubMed | runs the tools; blocks any hidden value |
| 5 | Compare | asks which experiments tell rival hypotheses apart | |
| 6 | Assemble | picks up to 8 candidate IDs, each citing a hypothesis and what it expects | **issues the IDs** (the LLM never writes numbers), checks every pick against the rules |
| 7 | Critic | flags weak picks; one revision | keeps the batch if the critic's answer is unreadable |

Then the lab reveals 16 results. **Code, not the LLM, judges each result** against what the GP predicted
before the pick (a z-score, decision D-14). Otherwise the LLM could mark its own hypotheses as confirmed.

The four **variants** (all in the grid) answer "what is each ingredient worth?":

| variant | what is removed | tests |
|:--|:--|:--|
| `agent` | nothing | the full system |
| `agent_no_lit` | the PubMed tool | is the literature worth anything? |
| `agent_masked` | real drug names (shown as codes D001…) | does the LLM use memorised knowledge about named drugs? |
| `agent_single_hyp` | the shared evidence store | does structured memory matter? |

## 5. How we got here today: three grids in one afternoon

| time (PST) | run | what happened | LLM's share of its slots |
|:--|:--|:--|--:|
| morning | `runs/m8_agent_freetier` | free tier of the provider: 60 rate-limit fallbacks in 6 campaigns. Not usable. Paid plan bought (D-20) | — |
| 13:17 | `runs/m8_agent` | first paid grid. **Stopped at 13:29**: the LLM filled only 24–45% of its slots | 24–45% |
| afternoon | fixes D-21 (`capacity_fixes`) | code hands out IDs for every open pair before assembly; clears out exhausted hypotheses; refuses duplicates; stops repeated 0-paper searches | |
| 14:14 | `runs/m8_agent_v2` (20-round check, synergy, seed 0) | **PASS**: 0 fallbacks, scans clean, $0.82–1.03 per campaign, about 15 min each | **88–95%** |
| afternoon | fix D-22 (`stale_rounds: 3`) | the live set had filled to 20 by round 10–13; new hypotheses were then refused as "full" 12–27 times per campaign | not yet run |

Why did the first paid grid fail when the 3-round "plumbing" tests had passed? Three rounds are too short to
show a pile-up. Hypotheses accumulate: in the 20-round check the live set grew like this (agent variant):

```
 round:   1  2  3  4  5  6  7  8  9 10 11 12 13 14 15 16 17 18 19 20
 live:    1  3  4  5  5  6  4  9 13 18 19 20 20 20 20 20 20 20 19 20   ← the 20 cap
 refused
 "full":  0  0  0  0  0  0  0  0  0  0  0  3  2  0  4  5  4  0  0  2
```

Once the set is full, new ideas are refused while old ones that nobody picks any more stay. D-22 sets aside a
hypothesis no LLM pick has cited for 3 rounds; it can come back after a cooldown. Raising the cap to 30 was
rejected: it only delays the pile-up by 3–6 rounds.

**What the new rule will do (my estimate from the check's logs):** by rounds 10–19, between 5 and 15 live
hypotheses per campaign had gone 3 or more rounds without a pick. Under D-22 these will be set aside. So the
agent will turn over its hypotheses much more from round 7 onward than in the check that passed. That is the
intended effect, but it means more registrations, more frozen predictions and probably more LLM calls. **The
check's 88–95% share and $0.92 cost do not yet describe this version.**

## 6. The audit

I checked the state of the code, configs, run folders and documents against the plan, re-ran the tests, and
had an independent reviewer (a separate agent given the code but not my conclusions) read the two newest
fixes.

### 6a. What is right

- **The plan was followed.** Every decision D-1 to D-22 is in the configs that will run
  (`configs/agent_report.yaml`), and every one of them was decided from plumbing behaviour or baseline-only
  evidence, never from agent scores.
- **Fair comparison.** The agent's `bo_ucb` half is exactly `bo_ucb`: the skeleton gate reproduced all 352
  reveals, and the runner patch reproduced a baseline seed exactly. The 5-line rule is enforced by the lab for
  everyone.
- **No leaks.** Every prompt and tool output in the 20-round check was scanned: 0 hidden values, 0 held-out
  line names, 0 unmasked drug names in the masked variant.
- **The killing target is wired correctly.** The prompts are templated (`{{ target_label }}`,
  `{{ threshold }}`), and the code reads the right outcome (`selectors/agent/selector.py:248`,
  `round.py:310`).
- **The grid starts with seed 0.** Campaigns are ordered seed first (`eval/runner.py:394-395`), so the 8
  seed-0 campaigns run first, synergy then killing.
- **M7 is not blocked.** The explanation scorer isn't built, but what it needs is saved: each campaign's
  `state_final.json` holds the frozen per-pair predictions (106 in the check's `agent` campaign).
- **Cost and caps.** At $0.92 per campaign, 80 campaigns cost about $75. The caps ($6 per campaign, $0.60 per
  round, 40 calls per round) are about 6× the measured spend.
- **Tests.** The three suites for the newest fixes and the runner gates: 29 passed.
  Full unit suite: **509 passed, 37 skipped, 0 failed** (6 min).

### 6b. Problems found, most urgent first

**Before launch (blocking or nearly so):**

| # | problem | effect | fix |
|:-:|:--|:--|:--|
| P1 | `HANDOFF-m6.md` lines 483 and 496 still say `runs/m8_agent_v2` for the mid-grid check and the final scoring; `scripts/m8_status.py` and `scripts/m6_pilot_check.py` usage lines also name old folders | the check would re-read the 4 old campaigns and say PASS; the metrics would score 4 campaigns of a different version | use `runs/m8_agent_v3` everywhere |
| P2 | `stale_rounds` (D-22) has never run on the real model, and the killing target has never run with D-21/D-22 | a fault would show only on the real model, mid-grid | launch seed 0 alone first (§0) |
| P3 | O-2 (one- or two-sided test) and O-3 (which contrast is confirmatory) are still open; the decisions page says one-sided is allowed "only if written down before the full grid" | choosing after seeing results is p-hacking, even unintentionally | write both into `m6-decisions.md` now (recommendation in §7) |
| P4 | 31 modified and 12 untracked files; the runner saves the commit hash and a dirty flag but no code snapshot (`eval/runner.py:359`); `scripts/commit_m6.sh` does not include `tests/test_agent_capacity_fixes.py`, `tests/test_agent_stale.py`, `scripts/m8_status.py`, and its newest commit message describes older work | the reported numbers could not be tied to exact code | add a top commit group for D-21/D-22, commit, then launch |
| P5 | the billing-console check has not been done (open since plumbing v4) | caps and the cost estimate assume logged cost = real cost | compare the console with $3.68 logged for the check |

The independent review of the two newest fixes found **nothing blocking**. It confirmed, by reading the code:
a new hypothesis gets three full rounds to be picked before the stale rule can touch it; a failed round undoes
any set-aside it made and pauses every clock; the cooldown stops rapid churn (a hypothesis can go stale at most
once every 6 rounds); both new settings are inside the settings digest, so `runs/m8_agent_v3` cannot quietly
reuse a v2 campaign (the runner raises instead); and `agent_single_hyp` is not limited to one hypothesis, so it
cannot lose its only one.

**Important but not blocking:**

| # | problem | what to do |
|:-:|:--|:--|
| P6 | **Power.** Experiment 6 says 20 seeds give 80% power to detect a +20% gain on `capped3`. We run 10. With 8 of 16 slots, any real gain is also diluted by half. A "no significant difference" is the likely outcome even if the agent helps somewhat | say this in the report before results are seen; if the budget allows, seeds 10–19 cost about $75 more, same command with `--seeds` |
| P7 | **Seed 0 was the development seed.** All five plumbing rounds, both paid grids and the check ran on seed 0, and D-21/D-22 were decided from it (on capacity, not scores; but the check report also printed seed-0 scores) | report the result on seeds 1–9 as a sensitivity check next to seeds 0–9 |
| P8 | In the check, the GP rated the LLM's picks lower than `bo_ucb`'s would have been (expected hits 165–174 vs 174–188 over the LLM rounds) while the actual scores were level (`capped3` 113–120 vs 110 for `bo_ucb`, seed 0 only) | descriptive; one seed says nothing; never tune from it |
| P9 | Stale comments in `configs/agent_report.yaml`: "expected about $2.50–3.50 per campaign" (measured $0.92); "structural maximum of 37 calls" (it is 39, H76) | edit only after the grid; comments don't change the digest, but don't touch `src/` or configs during the run |
| P10 | PubMed: each worker process paces itself, but four processes together can exceed NCBI's limit. Only the `agent` variant searches, about 35 times per campaign | low risk; read `literature_audit.jsonl` for errors after seed 0 |
| P11 | The `registered` column of `scripts/m6_pilot_check.py:113` counts every attempt, refused ones included. The stale rule will raise attempts, so the column will overstate real registrations (independent review) | read it as "attempts"; fix after the grid (count `status == "added"`) |
| P12 | If every live hypothesis goes stale in the same round, that round's 8 LLM slots go to `bo_ucb`, yet it still counts as an LLM round, lowering the share (independent review) | expected to be rare; explore can refill in the same round. Watch the share in the seed-0 check |
| P13 | The stale rule ignores D-17 ("no set-aside before 8 results") on purpose (it is about inactivity, not evidence: `config.py:184-191`, H81), but the D-22 row in `m6-decisions.md` doesn't say so | add one clause to D-22 so the paper trail matches |

**Later (after the grid, before the report):** build the M7 scorer; E1–E3 (leakage-filter tests) before any
literature result is reported (D-18); H72–H76 (small replay and check-script issues); F-1 (30–40 seeds) and
F-2 (a stronger model) stay flagged.

## 7. Decisions the team needs to make now

| # | question | my recommendation | why |
|:-:|:--|:--|:--|
| O-2 | one- or two-sided test for "agent beats `bo_ucb`" | **one-sided paired Wilcoxon on `capped3`, α = 0.05, written down now**; also report the two-sided p and the bootstrap interval of the paired difference | the question is directional; the metrics code already does one-sided (`eval/metrics.py:149-154`); writing it before launch makes it legitimate |
| O-3 | which comparison is confirmatory | **only `agent` vs `bo_ucb`, synergy `capped3`, seeds 0–9**. Everything else (the three ablations, confirmed pairs, hits, killing, fame groups, seeds 1–9) is descriptive, with no multiple-test correction claimed | one confirmatory test keeps the result honest; the ablations are about *why*, not *whether* |
| launch | all 80 at once, or seed 0 first | **seed 0 first** (§0) | D-22 and killing are untested on the model; costs about 5 min |
| seeds | 10, or plan 20 now | **10 now; decide on 10 more after seeing only the cost and failure rate of the first 10** (never the scores) | keeps F-1 open without tying it to results |
| P7 | how to treat seed 0 | **pre-declare a seeds-1–9 sensitivity line** | seed 0 shaped the code |

## 8. What to run next, in order

From a normal terminal (the sandbox blocks the provider's network check).

```bash
cd ~/projects/cancer_drug_combinations

# 0. nothing else running (the H80 lesson)
pgrep -fl combo_agent.eval.runner        # must print nothing

# 1. commit (after adding the 3 missed files to scripts/commit_m6.sh), then confirm a clean tree
scripts/commit_m6.sh check && scripts/commit_m6.sh commit
git status --short                        # should be empty apart from run folders

# 2. seed 0 only: 8 campaigns, both targets, ~30 min, ~$8
caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid agent_main \
  --agent-config configs/agent_report.yaml --out runs/m8_agent_v3 --seeds 0 --workers 4 \
  > runs/m8_agent_v3.s0.console.log 2>&1 &
.venv/bin/python scripts/m8_status.py runs/m8_agent_v3 --every 60   # watch: live < 20, 'full' near 0

# 3. judge seed 0 (pass: all finished, <= 2 fallbacks, LLM share >= 83%, scans clean, ~$1/campaign)
.venv/bin/python scripts/m6_pilot_check.py runs/m8_agent_v3 --seeds 0 --expect 8

# 4. if PASS: the rest, same folder (the 8 are reused); ~4.5 h, ~$65. Don't edit src/ while it runs
caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid agent_main \
  --agent-config configs/agent_report.yaml --out runs/m8_agent_v3 --workers 4 \
  > runs/m8_agent_v3.console.log 2>&1 &

# 5. after it ends
.venv/bin/python scripts/m6_pilot_check.py runs/m8_agent_v3 --seeds 3 --selectors agent --replay --expect 1
.venv/bin/python -m combo_agent.eval.metrics runs/m8_agent_v3 --with runs/m4_gp_cap5
cat runs/m8_agent_v3/runs/*.agent/fallbacks.jsonl 2>/dev/null | grep -c RateLimit   # must be 0
```

**If seed 0 fails:** stop, keep the folder as a record, and decide from capacity and share only. A new attempt
needs a new folder (`runs/m8_agent_v4`).

**What to read in the seed-0 check beyond pass/fail:** for each campaign, the LLM share compared with the
check's 88–95%; the number of `stale` set-asides and revivals; whether `full` refusals stay near 0; the cost per
campaign compared with $0.92; for killing, whether the LLM still fills its slots (killing hits are so common
that the GP's top 8 may crowd the shortlist).

## 9. After the grid

1. M7: build the scorer for the frozen predictions on the 11 held-out lines (D-7). It needs no new runs.
2. E1–E3, the literature leakage tests, before any `agent` or `agent_single_hyp` result is reported (D-18).
3. The report: the confirmatory line first (O-2, O-3), then the ablations, killing, and the seeds-1–9 line.
4. Only then consider F-1 (more seeds) and F-2 (a stronger model), each with its own new folder.
