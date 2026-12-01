# Open parameters to settle empirically

> Filed 2026-11-23; status updated 2026-11-30. Three campaign constants are unjustified defaults.
> They are cheap to settle with baseline-only sweeps (no LLM, no agent).
>
> **Status (team, 2026-11-29): batch 16, budget 320 and seed set 32 are accepted "for now"** so M6
> can proceed. Every M6–M8 result is reported at these values, so any change must come from the
> baseline-only sweeps below, **never from agent results**. The runner CLI now exposes `--budget`
> and `--batch-size`. The endpoint experiments of 2026-11-30
> ([`endpoint-experiments.md`](endpoint-experiments.md)) settle a related question, the endpoint and
> the seed count, at these values.
>
> **Update (team, 2026-11-30; [`m6-decisions.md`](m6-decisions.md)):**
> - **New campaign constant: at most 5 cell lines per drug pair** (seed set included), for every
>   strategy. It was chosen from one tested value (`bo_ucb_cap5`); 3 or 10 were not tried (F-4).
> - **Seeds per selector and target stay at 10 for now**; 30–40 are flagged for later (F-1, H9).
>
> The rules below apply to both: change them only from baseline-only evidence.

## The numbers

| Parameter | Value | Where it lives | Standing |
|:--|--:|:--|:--|
| Batch size | 16 | `lab/oracle.py:41` `DEFAULT_BATCH_SIZE` | **Admitted guess** (`target_design.md:409`) |
| Budget | 320 | `lab/oracle.py:40` `DEFAULT_BUDGET` | **Admitted guess** (`target_design.md:409`) |
| Seed-set size | 32 | `lab/splits.py:69` `SEED_SET_SIZE` | Stated in design §5.2, never justified |
| Held-out lines | 11 | computed in `data/freeze_pool.py` | **Derived — no work needed** |
| Lines per drug pair (cap) | 5 | `lab/oracle.py:CAMPAIGN_MAX_LINES_PER_PAIR`; runner `--max-lines-per-pair` (0 = off) | **Team decision 2026-11-30**, from `bo_ucb_cap5` only |
| Seeds per comparison | 10 | `splits.json` (seeds 10–39 exist in `runs/endpoint_exp`) | **Accepted for now**; 30–40 flagged for reported comparisons |

`target_design.md:409`, under *Open decisions*:

> Budget and batch size: 320 × 16 is a guess; check against how many hits the pool holds.

The seed-set size is not even on that list, which looks like an oversight: it is the same kind of
free parameter and it interacts with the M3 calibration result.

The held-out count is the one that is actually derived: `round(0.2 × 57) = 11`, then
largest-remainder apportionment across the 11 lineages. It reproduces from code and is frozen in
`splits.json`. **No tuning needed.** Its one known limitation is recorded below.

---

## Why these matter

A hit is the top 5% by definition, so of 219,239 selectable experiments about 10,960 are hits, and
random selection collects 5% of whatever it runs:

| Budget | Hits random expects | What goes wrong |
|--:|--:|:--|
| 32 | 1.6 | nothing is distinguishable from noise |
| **320** | **16** | differences of 5–10 hits are detectable |
| 3,200 | 160 | every method looks good; the task stops being hard |

So 320 sits in a usable measuring range, and the design's *"experiments to 10 hits, censored at
320"* metric only makes sense because random lands near 16. That is an argument that 320 is not
crazy, not evidence that it is right. The sweeps below replace the argument with a measurement.

Batch size is a trade-off the design does not spell out: smaller batches mean more model refits and
better-informed picks but more LLM rounds and cost; larger batches mean the method commits to many
picks on stale information. One real constraint is that design §8 reserves `min_model_slots`
(default 4 of 16) for the response model, with the LLM filling the rest, so the batch has to be big
enough to divide meaningfully.

---

## The experiments that settle them

All three use existing M2–M4 code. No LLM, no agent, no new modelling.

### T1. Budget — where do the curves separate and flatten?

Run `random` and `bo_ucb`, both targets, 10 seeds, at budgets 80 / 160 / 320 / 640, batch 16.
Plot hits against experiments run.

- Curves already flat well before 320 → shrink the budget.
- No separation from random by 320 → grow it, or fix the model first.
- Separation opens and is still widening around 320 → keep 320 and record the evidence.

### T2. Batch size — does it matter at all?

At the budget T1 chose, rerun `random` and `bo_ucb` at batch 8 / 16 / 32, 10 seeds.
If results are flat across batch sizes, keep 16 and write down that it was checked. If smaller
batches win clearly, weigh that against the LLM cost of more rounds in M6.

### T3. Seed-set size — is 32 a fair starting line or a blind one?

Read it off the M3 low-data calibration curve (32 / 96 / 320 training rows). If the model's
uncertainty is uninformative at 32, the first rounds are effectively random for every method, which
compresses exactly the differences we are trying to measure. In that case raise the seed set, or
accept it and say plainly in the report that early rounds are uninformative.

Pair this with the calibration checks already planned: coverage of the 80% interval (target 70–90%),
rank correlation between predicted uncertainty and actual error, and a predict-the-average baseline.

---

## Code gap blocking T1 and T2 (closed)

`python -m combo_agent.eval.runner` takes `--budget` and `--batch-size` (default 320 and 16), so
the sweeps can run from the CLI. Use a fresh `--out` per setting.

---

## Rules for whatever the sweeps decide

1. **Choose from the sweeps, never from agent results.** Picking the budget that flatters the agent
   would invalidate the headline comparison. Settle these before scored agent runs.
2. **Every method uses the same values.** Agent and baselines share budget, batch size, seed sets
   and pool (design §1 hard rules).
3. **Write the outcome into `target_design.md` §13** and tick the open decision, with a pointer to
   the figures.

---

## Not tunable, but worth recording: the held-out split

11 lines, apportioned 20% per lineage. Three lineages receive a quota of zero:

| Lineage | Lines | 20% | Quota |
|:--|--:|--:|--:|
| Myeloid | 2 | 0.4 | **0** |
| Pleura | 1 | 0.2 | **0** |
| Prostate | 2 | 0.4 | **0** |

Any mechanism the agent proposes that is specific to those tissues **cannot be tested in M7**. The
design's risk table already flags the general form of this ("few held-out lines → many predictions
untestable"); this is the specific version. Report the testable fraction in M7 rather than quietly
dropping untestable rules, and consider leave-lineage-out folds if too many rules fall through.

Separately, 5 lines are ineligible to be held out (SR, SNB-19, NCI-H322M, HL-60(TB), U-251MG)
because some feature of theirs is imputed or borrowed from a parent line. They stay selectable;
they just cannot be exam questions. That is decision 19, and it is settled.
