# Endpoint experiments: choosing the synergy endpoint from baseline data

> 2026-11-30. Five baseline-only experiments (no LLM, no API cost) run to settle the primary
> endpoint, the seed count and the per-pair cap **before any agent run**, as design §11 and
> [`open-parameters.md`](open-parameters.md) rule 1 require. Full run: 254 jobs, 0 failed, about
> 4.7 hours on 4 workers, 300 campaigns analysed. Generated report (every table below):
> [`../../artifacts/endpoint_exp/report.md`](../../artifacts/endpoint_exp/report.md). Code:
> `src/combo_agent/experiments/`.
>
> **Decided 2026-11-30** (team; [`m6-decisions.md`](m6-decisions.md)):
> - scores in order: `capped3` (primary), confirmed hit pairs (secondary), all hits (tertiary);
> - **at most 5 cell lines per drug pair** as a game rule for every strategy;
> - kernel unchanged;
> - **10 seeds for now**: the 30–40 seeds recommended in §4 are flagged for later, together with a
>   power re-analysis under the 5-line rule (known issue H9).

## 1. Why

On the 10-seed GP baseline grid (`runs/m4_gp_main`, 2026-11-29), synergy hits at 320 ranged from 34
to 238 for `bo_ucb` depending on the seed alone. About 92 drug pairs synergize in 20 or more of the
46 selectable lines; a campaign that finds one early tests it across many lines (**sweeping**) and
collects 20–40 hits from one discovery. So:

- raw hits are a lottery: two good methods differ by about ±65 hits from seed to seed;
- with 10 paired seeds, the agent would need about +45 hits (+40%) before a paired test could tell;
- raw hits reward sweeping, so an agent that explores more pairs could lose on hits while finding
  more combinations.

Killing is near its ceiling (`bo_ucb` 232 of 320 hits, sd about 12) and keeps its current score.

## 2. What runs

Same campaign as the baseline grid: seed set 32, batch 16, budget 320, the GP; synergy only.

| Exp | Question | Arms × seeds | Campaigns |
|:--|:--|:--|--:|
| 1 | Real seed-to-seed noise; how many seeds? | bo_ucb, greedy, bo_qei, random × new seeds 10–39 (0–9 reused from `runs/m4_gp_main`) | 120 |
| 2 | Does a score reward gaming? | `spreader`, `sweeper` (no model) × seeds 0–39 | 80 |
| 3A | Do new synergy kernel terms predict better? | 4 kernel variants through the calibration check | 4 jobs |
| 3B | Does the chosen variant find jackpots more reliably? | bo_ucb with the variant chosen by a fixed rule × seeds 0–9 | 10 |
| 4 | How noisy will agent vs bo_ucb be? | `standin_k4`, `standin_k8` (no-skill agent stand-ins) × seeds 0–9 | 20 |
| 5 | What does sweeping contribute? | `bo_ucb_cap5`, `greedy_cap5` (≤ 5 lines per pair) × seeds 0–9 | 20 |

- Seeds 10–39 are in the run folder's own `seed_sets.json`: seeds 0–9 copied from the published file
  plus 10–39 from the same generator (`lab/splits.py:seed_sets`). The build refuses to extend if the
  generator doesn't reproduce 0–9.
- The stand-ins keep `bo_ucb`'s first 4 or 8 picks and fill the rest at random from the M6
  shortlist: they bound the noise of an agent that keeps k of `bo_ucb`'s picks.
- The kernel variants are optional synergy main-effect terms in `models/gp.py`
  (`GPModel(extra_terms={"syn": ("pair", "drug")})`): a pair term and a per-drug term, neither with a
  cell factor. Off by default; the default path is unchanged (the preflight reproduces
  `runs/m4_gp_main`'s `bo_ucb` seed 0 exactly).
- The experimental selectors (`selectors/experimental.py`) are built by `make()` but kept out of
  `SELECTORS`, so the baseline grids are unchanged.

### Candidate scores (`experiments/endpoint_metrics.py`)

| Score | Meaning |
|:--|:--|
| `hits` | synergy hits among the 320 paid experiments (today's endpoint) |
| `log_hits` | log(1 + hits) |
| `capped3` | hits, but a drug pair stops counting after 3 hit lines |
| `distinct` | distinct drug pairs with at least one hit |
| `confirmed` | distinct pairs with at least 2 hit lines |
| `real_pairs` | pairs that synergize broadly in the pool that the campaign found |
| `recall_top100` | share of the pool's top-100 synergy pairs found |

## 3. Results

| Finding | Evidence (40 seeds unless stated) |
|:--|:--|
| **Seeds 0–9 were lucky** | `bo_ucb` averages 97 hits on seeds 10–39, 102.5 over 40, against 118 on 0–9. Pair scores barely moved (distinct 31.3 vs 31.8) |
| **Raw hits can't rank our baselines** | `bo_ucb` beats `greedy` on hits in 23 of 40 seeds (p = 0.54). On every pair-based score it wins in 30–38 of 40 (p from 1e-4 to 2e-7) |
| **Raw hits can be gamed** | the model-free `sweeper` (re-tests pairs that hit once) reaches 67% of `bo_ucb`'s hits and 93% of its log-hits, but only 26% of `capped3` and 29% of `confirmed`. `spreader` (one line per pair) reaches 27% of `capped3` and 51% of `distinct` |
| **Seeds needed** | to detect a true +20% gain with 80% power: about 30–40 seeds with `capped3` or `distinct`; 10 seeds give 30–60% whatever the score (report §3) |
| **An agent's noise is not much smaller** | stand-in vs `bo_ucb` paired sd: hits 34–51, `capped3` about 23, `distinct` about 13 (10 seeds) |
| **A 5-lines-per-pair cap helps a lot** | `bo_ucb_cap5` vs `bo_ucb` (10 seeds): distinct 46.1 vs 31.8, confirmed 23.7 vs 17.5, hits 99 vs 118 with half the seed-to-seed sd; better on distinct in 9 of 10 seeds |
| **The new kernel terms aren't worth adopting** | prediction r 0.185 vs 0.171 at n = 320 (inside the noise); in campaigns +30 hits but −4.8 distinct pairs: more sweeping, less discovery |

Arm means (synergy, 320 paid experiments, mean ± sd over seeds):

| Arm | Seeds | hits | capped3 | distinct | confirmed |
|:--|--:|--:|--:|--:|--:|
| bo_ucb | 40 | 102.5 ± 56.2 | 58.6 ± 21.5 | 31.4 ± 10.5 | 16.3 ± 6.9 |
| greedy | 40 | 106.4 ± 61.5 | 31.7 ± 16.3 | 13.7 ± 6.9 | 9.9 ± 5.4 |
| bo_qei | 40 | 97.5 ± 64.1 | 31.2 ± 12.3 | 14.0 ± 5.5 | 9.5 ± 4.0 |
| random | 40 | 15.6 ± 3.5 | 15.6 ± 3.5 | 15.5 ± 3.4 | 0.1 ± 0.2 |
| sweeper | 40 | 68.4 ± 26.5 | 15.0 ± 3.0 | 6.0 ± 1.2 | 4.8 ± 1.2 |
| spreader | 40 | 15.9 ± 3.8 | 15.9 ± 3.8 | 15.9 ± 3.8 | 0.0 ± 0.0 |
| bo_ucb_cap5 | 10 | 99.1 ± 37.2 | 85.7 ± 26.3 | 46.1 ± 8.3 | 23.7 ± 9.7 |
| standin_k4 | 10 | 83.0 ± 42.7 | 46.7 ± 15.9 | 27.1 ± 10.9 | 11.9 ± 4.7 |

## 4. Recommended pre-registration (as proposed; see the decision above)

These use only baseline data, so they respect the rule that the design is never tuned on agent
results.

1. **Primary: hits capped at 3 per pair (`capped3`).** It resists both gaming strategies (27%), ranks
   `bo_ucb` clearly above `greedy` and `bo_qei`, and reaches 80% power in every comparison at 40
   seeds (81–98%). Easy to explain: "hits, but a pair stops counting after 3".
2. **Main secondary: confirmed hit pairs.** The purest "found a combination that works" score;
   `random` scores 0.1. Report raw hits and distinct pairs as descriptive numbers only.
3. **Seeds: 40 synergy seeds** (30 at the least, about 70–90% power). Baseline seeds cost nothing;
   agent seeds cost up to $25 each at the report cap, so 40 seeds is up to $1,000 per agent variant
   (vs $250 for 10). Decide the budget before the pilot.
4. **Consider a 5-lines-per-pair cap as a campaign rule for every strategy.** If adopted, rerun the
   baseline grid with the cap (about 5 hours, $0) before any agent run, repeat this power analysis
   on it (the noise should be lower, so fewer seeds might do), and make the agent's batch assembly
   enforce the cap.
5. **Kernel: keep today's.** Revisit the pair+drug terms only if the cap is adopted, on capped
   campaigns.

Then write the decision into `target_design.md` §11/§13 and the CHANGELOG, before the M6 Step 5
prompts are written (known issue H1).

**What these experiments can't tell us:** experiments 3B, 4 and 5 used only 10 seeds (clear
directions, rough sizes); the stand-in is not the agent (an agent that departs more from `bo_ucb`
would be noisier, closer to the `greedy` rows); only synergy was studied; "+20%" is an assumption
about the agent's gain.

## 5. How to run, monitor and re-analyse

Run from the repo root in a normal terminal (some sandboxed shells block the worker processes):

```bash
caffeinate -i nohup .venv/bin/python -m combo_agent.experiments.endpoint run \
    --out runs/endpoint_exp --workers 4 > runs/endpoint_exp.console.log 2>&1 &
```

- It first runs a **preflight** on the real data (about 1 minute) and stops if anything is wrong: the
  seed generator reproduces seeds 0–9; the default GP reproduces `runs/m4_gp_main`'s `bo_ucb` seed 0;
  every new strategy runs one round; every kernel variant fits and passes the swap test; the metrics
  reproduce the known numbers (bo_ucb 118.1 hits, 31.8 distinct, 17.5 confirmed on seeds 0–9).
  **It needs `runs/m4_gp_main`** (seeds 0–9 of the baselines are reused from it).
- Options: `--workers N`, `--ext-seeds 10-29` (fewer new seeds), `--only exp2,exp4`, `--skip-preflight`.
- Order (a partial run is already useful): 3A → exp2 → exp1 seeds 10–19 → exp4 → exp5 → 3B → exp1
  seeds 20–39.

| What | Command |
|:--|:--|
| Progress table, ETA, failures | `.venv/bin/python -m combo_agent.experiments.endpoint status --out runs/endpoint_exp` |
| One line per finished job | `tail -f runs/endpoint_exp/run.log` |
| Report (works mid-run) | `.venv/bin/python -m combo_agent.experiments.endpoint analyze --out runs/endpoint_exp` → `runs/endpoint_exp/analysis/report.md` |
| Stop | `pkill -f combo_agent.experiments.endpoint` (finished campaigns are safe) |
| Resume / retry failures | run the same command again; finished campaigns are skipped |

A failed job doesn't stop the others; its traceback is in `runs/endpoint_exp/errors/<job>.txt`.

| Output | What |
|:--|:--|
| `runs/endpoint_exp/analysis/report.md` | every table (copy in `artifacts/endpoint_exp/report.md`) |
| `runs/endpoint_exp/analysis/per_run_metrics.parquet` | one row per campaign, every score |
| `runs/endpoint_exp/analysis/power.parquet` | the power simulation |
| `runs/endpoint_exp/exp3_calibration/*.json`, `chosen.json` | kernel checks and the chosen variant |

| Code | What |
|:--|:--|
| `src/combo_agent/experiments/endpoint.py` | CLI, seed file, job plan, scheduler, preflight, status |
| `src/combo_agent/experiments/endpoint_metrics.py` | scores, paired tests, power, report (reads only through allowlisted readers) |
| `src/combo_agent/experiments/kernel_variants.py` | kernel variants, calibration, selection rule |
| `src/combo_agent/selectors/experimental.py` | spreader, sweeper, stand-ins, capped bo_ucb / greedy |
| `tests/test_endpoint_experiments.py` | selectors, cap equivalence, kernel terms vs GPyTorch, metrics by hand, power, pipeline with resume and a planted failure |

## 6. Follow-up review (2026-11-30)

An independent recheck recomputed hits, `capped3`, distinct and confirmed for all 300 campaigns from
their reveals files: they match `per_run_metrics.parquet` exactly. Seeds are truly paired, and
reusing seeds 0–9 from `runs/m4_gp_main` is valid (`bo_ucb` seed 3 rerun on current code reproduces
all 352 reveals).

Two points the decision took into account:

- **`capped3` vs plain `bo_ucb` rewards not sweeping:** `bo_ucb_cap5` beats `bo_ucb` on `capped3`
  by +24.5 (61.2 → 85.7, 9 of 10 seeds). Hence the 5-line rule for every strategy.
- **The power numbers in §3 are optimistic:** a constant +20% added to every seed, and the
  agent-like noise estimated from 10 seeds (known issue H9).
- Smaller notes: the hits p-value is 0.52 with the code's zero handling (0.54 in §3); `capped3` was
  tested against two gaming strategies only.
