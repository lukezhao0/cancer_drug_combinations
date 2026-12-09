# The results, explained from the beginning: did the AI agent beat the statistics?

> Beginner walkthrough of milestones M7 and M8 (2026-12-01): what we ran, how we scored it, and what came out.
> Code paths are relative to the code repo `~/projects/cancer_drug_combinations/`. Figures:
> `figures/m8r_*.png`, made by `scripts/explainer_figures/make_m8_results_figures.py` from the finished runs.
> Full machine-made reports: `artifacts/m8/m8_report.md`, `artifacts/m7/m7_report.md`.
> HTML version: [`m8-results-explained.html`](m8-results-explained.html).

**The answer in one paragraph.** No. On the main score, the AI agent found **62.0** strong drug pairs per campaign,
against **85.7** for the plain statistical method it was supposed to beat. That is 28% fewer, and worse in 9 of 10
repeats. It even did worse than a version of itself whose AI part picks at random (80.3). The reason is
measurable: the AI's own choices hit about **half as often** as the statistical model's choices, whatever the
drugs' fame. The agent's written explanations ("this pair works in skin cancer because …") were then tested on
11 cell lines it never saw. **None** held up, and on average they did no better than random rules.

## 0. Words you need (no abbreviation is used before it is explained here)

| Term | Plain meaning |
|:--|:--|
| **Drug combination / pair** | two cancer drugs given together |
| **Cell line** | a population of cancer cells grown in a dish, e.g. "MCF-7" (a breast cancer line) |
| **Experiment** | one drug pair tested on one cell line: (drug A, drug B, cell line) |
| **Synergy** | the pair works *better than expected from each drug alone* (1 + 1 = 3). Measured by a formula called Bliss |
| **Killing** | how strongly the pair stops cells growing, whether or not it is synergy |
| **Hit** | an experiment in the top 5% of all experiments for that outcome |
| **LLM** (Large Language Model) | a text AI such as Gemini or ChatGPT. Ours: `gemini-3.5-flash-lite`, a cheap, fast Gemini |
| **Agent** | a program in which the LLM reads information, calls tools, and decides what to do |
| **GP** (Gaussian Process) | the statistical model. It predicts an experiment's result *and how unsure it is* |
| **BO** (Bayesian Optimisation) | a strategy that uses the GP to choose experiments. Ours is `bo_ucb` |
| **UCB** (Upper Confidence Bound) | BO's rule: pick experiments where "prediction + 2 × uncertainty" is highest |
| **Seed** | one repeat of the whole game with a different random start. We ran 10 |
| **CI** (Confidence Interval) | a range that, 95% of the time, contains the true value |
| **p-value** | how surprising the data would be if there were no real difference. Small = surprising |
| **AUROC** (Area Under the Receiver Operating Characteristic curve) | a 0-to-1 score for "does a rule separate high from low?". 0.5 = coin flip, 1 = perfect |

## 1. The big picture: the question and the game

**The question (from the project proposal).** Labs can't test every drug pair: there are far too many. Could an
AI that reads the scientific literature and reasons like a scientist ("these two drugs hit the same pathway from
two sides, so they should work together") find good combinations **with fewer experiments** than a purely
statistical method? And are its explanations **right**?

**The simulated lab.** We use a public dataset, NCI-ALMANAC (the National Cancer Institute's large screen of
drug pairs), in which every experiment was already done. The results are hidden. A strategy "runs" an
experiment and we reveal that one result. It is Battleship: every answer is on the board, you uncover one
square at a time.

**One campaign** (the code calls it a run):

```text
round 0      32 experiments, free and identical for every strategy  ("seed set")
rounds 1-20  choose 16 experiments -> reveal their results -> update the model -> repeat
end          320 paid experiments.  Score = how many strong results were found
```

> **Analogy.** Twenty days of lab work, sixteen wells a day. Everyone starts with the same notebook of 32 old
> results. Who has found the most good drug pairs by day twenty?

**One rule for everyone:** at most **5 cell lines per drug pair** per campaign (`lab/oracle.py`,
`CAMPAIGN_MAX_LINES_PER_PAIR = 5`). Without it, the easiest way to score is to find one good pair and test it on
every cell line. That is not discovery, it is repetition.

**The milestones:** M1 data · M2 the oracle (the referee that reveals results) · M3 the GP model ·
M4 non-AI strategies · M5 cheating controls · M6 the agent · **M7 testing the agent's explanations** ·
**M8 the full comparison and this report**.

## 2. The players

| Strategy (code name) | What it does | Why it is in the race |
|:--|:--|:--|
| `random` | picks experiments at random | the floor: anything useful must beat it |
| `bo_ucb` | the GP predicts every experiment; picks the 16 with the best "prediction + 2 × uncertainty", spread over different pairs | **the bar to beat**: standard active learning |
| `agent` | **8 slots by `bo_ucb`, 8 slots by the LLM**, which forms hypotheses, searches PubMed (the biomedical paper database), and chooses | the thing we are testing |
| `agent_no_lit` | the agent without the literature search tool | does reading papers help? |
| `agent_single_hyp` | the agent with only one hypothesis at a time | do competing ideas help? |
| `agent_masked` | the agent with drug names replaced by codes ("D017") | does the LLM just *remember* famous pairs? |
| `standin_k8` | 8 `bo_ucb` slots + 8 **random** picks from the agent's shortlist | **the no-skill bar**: an LLM with zero skill would score this |

Why does `bo_ucb` keep 8 of the 16 slots inside the agent? It is a safety net: if the LLM makes poor choices,
half the batch is still good. The share was decided before any agent result (decision D-15, from experiment 6).
It also means the agent can at worst lose a bounded amount, so the stand-in tells us exactly what "zero skill"
costs: about 5 points.

> **Plain words.** `standin_k8` is the most important comparison in this report. It answers: is the LLM better
> than throwing darts at the same shortlist it was given?

One agent round, in code (`src/combo_agent/selectors/agent/round.py`, `assemble.py`):

```text
1. bo_ucb fills 8 slots                         (assemble.ucb_topup)
2. LLM: analyse last round's results, update hypotheses, search PubMed
3. LLM: pick up to 8 experiments, each citing a live hypothesis
4. code checks every pick (in scope? rule of 5? not already run?)  (assemble.validate_picks)
5. empty or refused slots -> filled by bo_ucb again ("top-up")
6. reveal all 16 results; code (not the LLM) judges each hypothesis
```

## 3. How we score: three numbers, decided in advance

**Hit.** An experiment in the top 5% of the whole dataset (synergy: Bliss ≥ 9.30; killing: ≥ 62.95).

**Why raw hit counts mislead.** Once one pair is known to work, testing it again on four more lines gives four
easy hits that teach nothing new. So the scores reward breadth:

| Score | Rule | Example: pair A has 5 hit lines, pair B has 1 |
|:--|:--|:--|
| **`capped3`** (primary) | hits, but each pair counts at most 3 | 3 + 1 = **4** |
| confirmed pairs (secondary) | pairs with at least 2 hit lines | **1** (A only) |
| all hits (tertiary) | every hit | **6** |

The code (`src/combo_agent/eval/metrics.py:101`):

```python
def pair_scores(rv, hit_col, budget=320):
    paid = rv[rv["round"] > 0].sort_values("round", kind="stable").head(budget)   # the 320 paid ones
    per_pair = paid[paid[hit_col].astype(bool)].groupby(["drug_a", "drug_b"]).size()
    return {"capped3": float(np.minimum(per_pair, 3).sum()),     # a pair stops counting after 3
            "confirmed": float((per_pair >= 2).sum())}
```

**Paired seeds.** Seed 3 gives every strategy the same 32 starting results. So we compare agent-seed-3 with
BO-seed-3, then average the 10 differences. That removes the "lucky start" noise.

**Pre-registration.** Before looking at any result, we wrote down exactly one test that decides the question
(decision D-25 in `docs/project-notes/m6-decisions.md`):

> `agent` > `bo_ucb` on synergy `capped3`, one-sided paired Wilcoxon signed-rank test over 10 seeds, α = 0.05.

> **Plain words.** If you try twenty tests, one will look "significant" by luck. Fixing the one test in advance
> means a win can't be manufactured after the fact. A *Wilcoxon signed-rank test* asks: across the 10 paired
> differences, are the positive ones consistently bigger than the negative ones? It doesn't assume a bell curve,
> which is right for 10 noisy numbers. *One-sided* means we only test "agent better", the claim we set out to make.

The code (`src/combo_agent/eval/m8_report.py:171`):

```python
def confirmatory(runs, expected_seeds=10):
    r = paired(runs, "agent", "bo_ucb", "syn", "capped3_at_320")   # 10 paired differences
    if r["n"] < expected_seeds:
        verdict = "INCOMPLETE ... no verdict"                        # never judge a half-finished grid
    elif r["p"] < ALPHA and r["diff"] > 0:
        verdict = "`agent` beats `bo_ucb`"
    else:
        verdict = "not shown"
```

## 4. Result 1: the agent finds fewer good pairs than BO

| | Synergy `capped3` (mean of 10 seeds, 95% CI) |
|:--|--:|
| `bo_ucb` (bar to beat) | **85.7** (70.5–101.2) |
| no-skill stand-in | 80.3 (69.1–89.8) |
| `agent_masked` | 74.1 (56.7–93.6) |
| `agent_single_hyp` | 69.6 (52.1–86.3) |
| **`agent`** | **62.0** (43.2–80.8) |
| `agent_no_lit` | 57.5 (40.0–75.8) |
| `random` | 14.4 |

**The pre-registered test: not shown.** Agent minus BO = **−23.7** (95% CI −40.8 to −7.9); the agent was ahead
in **1 of 10** seeds; p = 0.99. The whole interval is below zero, so this is not "too little data to tell": the
agent is clearly worse.

![Primary score per seed for every strategy](figures/m8r_capped3_by_arm.png)

*Each dot is one seed; the black bar is the mean. The dashed line is BO. Every agent version sits left of BO on
both outcomes. On killing all of them lose about 24–33 points.*

![Paired difference from BO](figures/m8r_paired_vs_bo.png)

*Same seed, same start: each agent's score minus BO's. The black dot and bar are the mean and its 95% CI. Only the
stand-in's interval crosses zero comfortably.*

![Discovery curves](figures/m8r_discovery_curves.png)

*Hits found as experiments accumulate (shaded: 95% band over seeds). The agents fall behind BO after about 100
experiments and never catch up.*

> **Plain words.** The agent loses even to the no-skill stand-in (62.0 vs 80.3). Handing 8 slots to random
> darts from the shortlist costs about 5 points. Handing them to the LLM costs about 24. So the LLM's choices are
> not just unhelpful, they are worse than random choices from the same menu.

The secondary scores agree: confirmed pairs 17.1 vs 23.7, all hits 70.7 vs 99.1 (`artifacts/m8/m8_report.md` §2).

## 5. Result 2: why — the LLM's own picks hit half as often

Inside every agent campaign, 8 slots come from BO and up to 8 from the LLM, so we can compare them directly on
the same days, the same starting data, the same rules:

![Hit rate per pick](figures/m8r_pick_hit_rate.png)

| Synergy hit rate per pick | LLM's picks | BO's slots, same campaigns |
|:--|--:|--:|
| `agent` | **14%** | 30% |
| `agent_no_lit` | 12% | 28% |
| `agent_single_hyp` | 15% | 34% |
| `agent_masked` | 28% | 32% |

A random experiment hits 5% of the time, so the LLM is **not** clueless: it is almost 3× better than random. But
the GP is about 6× better than random, and every slot moved from the GP to the LLM costs hits.

**Is it fame?** The proposal worried the LLM would favour famous pairs it remembers. Each pair is labelled
famous / middle / obscure by how many papers mention it (milestone M2):

![Where the picks go and how often they hit](figures/m8r_fame.png)

- The LLM leans a little toward famous pairs: 51% of its picks against 47% for BO's slots, and 8% obscure
  against 13%.
- Famous pairs do hit less often in this screen (for BO: 26% famous vs 37% obscure).
- **But the bigger effect is in the right-hand panel:** within *every* fame group, the LLM's picks hit about half
  as often as BO's. So popularity explains a small part; the main problem is that the LLM's sense of "which
  combination is synergistic" is weak everywhere.

This matches milestone M5's memory probe: asked with no tools, the same LLM ranked experiments for synergy at
chance (correlation ≈ −0.05). It knows which drugs are *strong*, not which pairs are *synergistic*.

**Names hidden (`agent_masked`).** With drug names replaced by codes, the LLM's picks hit 28%, twice the named
agent's rate. That hints that names pull the LLM toward textbook combinations. **Caution:** the masked agent
filled only 39% of its slots (it struggled to form hypotheses without names), so it made fewer and possibly more
selective picks, and BO filled the rest. Its higher total score (74.1) is mostly BO's doing. Treat it as a hint.

![Share of slots filled vs score](figures/m8r_share_vs_score.png)

*Honest check: across individual campaigns, how much the LLM filled its slots barely predicts the score
(r = −0.09). Seed-to-seed luck is large, which is why we compare by paired seeds and not campaign by campaign.*

**Did reading papers help?** `agent` vs `agent_no_lit`: +4.5 (CI −3.3 to +16.8): not clearly. **Did competing
hypotheses help?** `agent` vs `agent_single_hyp`: −7.6: no. (Descriptive only; `artifacts/m8/m8_report.md` §3.)

## 6. Result 3 (M7): were the agent's explanations right?

The proposal's second question: do the agent's proposed **mechanisms** make correct predictions about cell lines
it has never seen?

**What a prediction is.** When the agent registers a hypothesis, it must attach a rule saying *which cells* the
mechanism applies to, in a fixed vocabulary that code can check (`src/combo_agent/tools/rules.py`):

```text
lineage == Skin                       # melanoma lines
KRAS_mut == 1 and PTEN_loss == 0      # at most 2 terms joined by "and"
EGFR_expr == high                     # top third of EGFR expression
```

The rule is frozen per drug pair the moment it is written (`selectors/agent/memory.py`, `register`), *before*
anyone looks at the test cells. Saved in each campaign's `state_final.json`:

```json
{"pair": ["CHEMBL1117", "CHEMBL1908360"], "outcome": "syn", "rule": "lineage == Skin",
 "direction": "rule_true_higher", "registered_round": 1, "hypothesis_id": "h1"}
```

**The test set.** 11 cell lines were hidden from the agent for the whole project (the "held-out" lines). The
prediction "rule-true lines respond better" is checked on them.

```text
the 11 held-out lines, for one drug pair:   rule says TRUE  | rule says FALSE
                                            LOX-IMVI, UACC-257 | the other 9
question: are synergy values on the left higher than on the right?
AUROC = chance that a random left line beats a random right line  (0.5 = coin flip)
```

**Problem found before scoring (H82).** 99% of the agent's rules were lineage rules, and no lineage has more
than 2 of the 11 held-out lines. The original plan (design §9) needs at least 3 lines on each side, so almost
nothing could be tested pair by pair:

![Held-out lines per lineage, and the pooled test](figures/m8r_m7_heldout.png)

So, **before** reading any held-out result, we added a second test (decision D-23): pool all the pairs of one
hypothesis. Its statistic is the average AUROC over the pairs. Its p-value comes from an **exact permutation
test**: try every way of choosing the same number of "rule-true" lines out of the 11 (at most 462 ways), compute
the statistic for each, and ask how often a random choice does as well as the agent's rule. The code
(`src/combo_agent/eval/m7.py:243`):

```python
def score_pooled(data):
    n, k = len(data.lines), int(data.is_true.sum())       # e.g. 11 lines, 2 rule-true
    ...
    observed = data.stat(data.is_true[None, :])[0]          # mean within-pair AUROC of the real rule
    subsets = every way to pick k of the n lines            # C(11, 2) = 55 here
    null = data.stat(subsets)                               # the same statistic for each
    p = mean(null >= observed)                              # how often chance does as well
```

> **Analogy.** A student claims "skin-cancer patients respond better". You have 11 patients, 2 with skin cancer.
> If the 2 skin patients really do best, how often would 2 patients picked out of a hat do as well? If 1 hat-pick
> in 55 does, that is p ≈ 0.02.

**Two comparisons keep it honest** ("null rules"): (a) 200 random rules of the same size on the same pairs: does
the agent's rule beat a random one? (b) the best one-term rule code can find from the experiments the campaign
already revealed: does the agent beat simple data mining? Testing hundreds of hypotheses means some pass by
luck, so p-values are corrected with the **Benjamini-Hochberg** method at a 10% false discovery rate (FDR): at
most 1 in 10 "confirmed" ones may be flukes.

**Result:**

| | Count | Testable | Confirmed | Typical AUROC |
|:--|--:|--:|--:|--:|
| per-pair predictions (original plan) | 9,494 | 70 (0.7%) | **0** | 0.44 |
| pooled per hypothesis (added) | 2,385 | 361 (15%) | **0** | 0.48 |
| random rules, same pairs | — | — | — | 0.52 |

The agent's rules did no better than random rules (they sat at the 39th percentile of random rules, where 50th
= equal), and beat the mined rule in 123 of 236 cases, a coin flip. The few non-lineage rules
(`EGFR_expr == high`, `TP53_mut == 1`) were testable and still failed (AUROC 0.33 and 0.54).

> **Plain words.** The explanations sound plausible but carry no detectable information about which new cell
> lines respond. And because the agent almost always wrote "lineage == X", it rarely made a claim that the
> available data could test.

## 7. Cheating check: did the agent read the answers?

Every abstract shown to the agent was re-checked with a stricter filter (`scripts/audit_literature_leaks.py`,
`src/combo_agent/literature/leakage_strict.py`): brand names, "H460" without its prefix, Unicode hyphens.
**1,997 abstracts; 5 flagged**, all copies of 2 ordinary lab papers that name a pool drug pair together with a
pool cell line, in 3 `agent` campaigns. Neither reports the screen. And leakage could only have *helped* the agent,
which lost anyway, so it can't explain the result.

## 8. Cost and reliability

80 agent campaigns, **$62.52** in total (about $0.84 per campaign, about 2.3 million input tokens each). Zero
crashed rounds, zero provider errors, and a cached replay reproduced the picks exactly. The masked agent filled
only 39% (synergy) and 68% (killing) of its slots, so 16 of 20 masked campaigns fell below the 83% bar the plan
set. They are reported, flagged, not dropped (decision D-24).

## 9. What it means

1. **Efficiency (the main question): no.** With this model and this design, the LLM agent finds about 28% fewer
   strong combinations than Bayesian optimisation, and does worse than giving the same slots to random choices.
2. **Why:** the LLM's own experiment choices hit about half as often as the statistical model's, in famous and
   obscure pairs alike. Its literature knowledge is about which drugs are strong, not which pairs are synergistic.
3. **Explanations: not supported.** None of the agent's mechanisms predicted held-out cell lines, and they were no
   better than random rules.
4. **The infrastructure works:** leak-free (audited), reproducible, cheap, every number traced back to the raw
   files by an automatic check (`python -m combo_agent.eval.m8_report ... --check`: PASS).

**Limits.** One cheap model (`gemini-3.5-flash-lite`); 10 seeds (the effect is large and negative, so more seeds
would not reverse it, but a small *positive* effect would need about 20); the masked comparison is weakened by
its low slot use; the held-out test has only 11 lines.

**Sensible next experiments (each would be a new, pre-registered run):** a stronger model; give the LLM fewer
slots, or let it only re-order BO's top candidates rather than choose freely; let it write molecular rules
(mutation, expression) that the held-out lines can actually test.

## 10. Run it yourself

```bash
# from the code repo, after the grid has finished
scripts/m8_after_grid.sh                       # every step below, in order
python -m combo_agent.eval.metrics   runs/m8_agent_v3 --with runs/m4_gp_cap5
python -m combo_agent.eval.m7        runs/m8_agent_v3            # -> runs/m8_agent_v3/m7/report.md
python -m combo_agent.eval.m8_report runs/m8_agent_v3 --with runs/m4_gp_cap5 \
       --standins runs/endpoint_cap5/exp6_capped --figures       # -> report_m8.md, figures/
python -m combo_agent.eval.m8_report ... --check                 # every number traced: PASS
COMBO_OFFLINE=1 python scripts/audit_literature_leaks.py runs/m8_agent_v3
# this page's figures
MPLCONFIGDIR=$TMPDIR/mpl .venv/bin/python scripts/explainer_figures/make_m8_results_figures.py
```

| Code | What it does |
|:--|:--|
| `src/combo_agent/eval/metrics.py` | per-campaign scores (`pair_scores`, hits at 80/160/320, curves) |
| `src/combo_agent/eval/m8_report.py` | the confirmatory test, all arms, ablations, fame, costs, `--check` |
| `src/combo_agent/eval/m7.py` | held-out tests of the frozen predictions, nulls, Benjamini-Hochberg |
| `src/combo_agent/selectors/agent/` | the agent: rounds, memory, picks, prompts |
| `docs/project-notes/m6-decisions.md` | every decision, D-1 to D-25, including the pre-registration |
