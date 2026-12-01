# Endpoint experiments: how to run, monitor and read them

> 2026-11-30. Companion to [`synergy-endpoint-explained.md`](synergy-endpoint-explained.md), which
> explains *why* these experiments exist. Results of the full run (2026-11-30):
> [`endpoint-experiments-results-explained.md`](endpoint-experiments-results-explained.md). Commands run from the code repo root,
> `~/projects/cancer_drug_combinations/`. Code: `src/combo_agent/experiments/`.

## 1. What runs

Five baseline-only experiments (no LLM, no API cost), all on synergy, with the same campaign as the
baseline grid: seed set 32, batch 16, budget 320, the Gaussian process (GP).

| Exp | Question | Arms × seeds | Campaigns |
|:--|:--|:--|--:|
| 1 | What is the real seed-to-seed noise; how many seeds do we need? | bo_ucb, greedy, bo_qei, random × new seeds 10–39 | 90 model + 30 random |
| 2 | Does a metric reward gaming? | spreader, sweeper × seeds 0–39 | 80 (seconds each) |
| 3A | Do new synergy kernel terms predict better? | 4 kernel variants through the calibration check | 4 jobs, ~5 min each |
| 3B | Does the best variant find jackpots more reliably? | bo_ucb with the chosen variant × seeds 0–9 | 10 |
| 4 | How noisy will agent vs bo_ucb be? | standin_k4, standin_k8 × seeds 0–9 | 20 |
| 5 | What does sweeping contribute? Should we cap? | bo_ucb_cap5, greedy_cap5 × seeds 0–9 | 20 |

Seeds 0–9 of the baselines are reused from `runs/m4_gp_main`, so experiment 1 gives 40 paired seeds.

**Expected time: about 5 hours with 4 workers** (140 GP campaigns × ~8.4 min / 4). Jobs run in this
order, so a partial run is already useful: 3A → exp2 → exp1 seeds 10–19 → exp4 → exp5 → 3B →
exp1 seeds 20–39. After about 2.5 hours, everything except exp1 seeds 20–39 is done.

## 2. Start it (one command)

Run this in **your own terminal**, not from a sandboxed shell: the sandbox there blocks the worker
processes.

```
cd ~/projects/cancer_drug_combinations
caffeinate -i nohup .venv/bin/python -m combo_agent.experiments.endpoint run \
    --out runs/endpoint_exp --workers 4 > runs/endpoint_exp.console.log 2>&1 &
```

- `caffeinate -i` keeps the Mac awake while it runs; `nohup … &` lets you close the terminal.
- It first runs a **preflight** on the real data (about 1 minute) and stops if anything is wrong:
  1. the seed generator reproduces the published seeds 0–9;
  2. the default GP reproduces `runs/m4_gp_main`'s `bo_ucb` seed 0 exactly (proves nothing changed);
  3. every new strategy runs one round on real data;
  4. every kernel variant fits and passes the swap test;
  5. the metrics reproduce the known numbers (bo_ucb: 118.1 hits, 31.8 distinct, 17.5 confirmed).
- Options: `--workers N`, `--ext-seeds 10-29` (fewer new seeds, about 1.5 hours less),
  `--only exp2,exp4` (a subset), `--skip-preflight`.

## 3. Monitor it

| What | Command |
|:--|:--|
| Progress table, ETA, running and failed jobs | `.venv/bin/python -m combo_agent.experiments.endpoint status --out runs/endpoint_exp` |
| One line per finished job, live | `tail -f runs/endpoint_exp/run.log` |
| Crashes of the whole process | `tail runs/endpoint_exp.console.log` |
| Results so far (works mid-run) | `.venv/bin/python -m combo_agent.experiments.endpoint analyze --out runs/endpoint_exp` then open `runs/endpoint_exp/analysis/report.md` |
| Is it still running? | `pgrep -fl combo_agent.experiments.endpoint` |

`status` looks like this:

```
| Experiment | Done | Running | Failed | Pending | Total |
| exp1       |   40 |       4 |      0 |      76 |   120 |
...
Model campaigns left: 86 (mean 8.4 min each measured); ETA about 3.0 h.
Running: exp1__bo_ucb__s14 (6 min), ...
```

## 4. Stop, resume, fix a failure

- **Stop:** `pkill -f combo_agent.experiments.endpoint`. Up to 4 unfinished campaigns are lost;
  finished ones are safe on disk.
- **Resume:** run the same command again. Finished campaigns and calibrations are skipped (a
  campaign counts as finished once its rounds file exists, written last and atomically).
- **A failed job** doesn't stop the others. It shows up in `status` and `run.log`, with the full
  traceback in `runs/endpoint_exp/errors/<job>.txt`. Rerunning the command retries only what failed
  or never ran. The run's exit code is 1 if anything failed.

## 5. Read the report

`runs/endpoint_exp/analysis/report.md` (also `per_run_metrics.parquet` and `power.parquet`):

1. **Every arm, every metric:** mean ± sd over seeds.
2. **Validity:** does each metric rank bo_ucb clearly above random and above both gaming strategies?
   The "% of bo_ucb" column shows how close the best cheat gets.
3. **Noise and power:** the sd of each paired difference and the chance of detecting a true +20%
   gain at 10, 20 and 40 seeds, plus the seeds needed for 80%. **The `standin` rows are the ones
   to plan the agent comparison on.** "Gain 0" should read about 5% (a check of the method).
4. **Kernel variants:** the 3A calibration table, the variant chosen by the fixed rule, and its
   campaigns against today's bo_ucb (including seeds with no jackpot found).
5. **Per-pair cap:** what capping does to hits, distinct and confirmed pairs.

The decision these feed: pre-register the primary endpoint and the seed count, decide the per-pair
cap, and decide whether to change the synergy kernel. **Make it from this report only (baseline
data), before any agent run.**

## 6. What a real-data smoke run already showed (exp2 only, seeds 0–10)

From a 1-minute smoke run of experiment 2 against the existing 10-seed baseline grid:

| Metric | bo_ucb | sweeper (no model) | spreader (no model) | Best cheat as % of bo_ucb |
|:--|--:|--:|--:|--:|
| hits | 118.1 | 78.4 | 16.5 | 66% |
| distinct hit pairs | 31.8 | 5.8 | 16.5 | 52% |
| confirmed hit pairs | 17.5 | 5.1 | 0.0 | 29% |
| hits capped at 3 per pair | 61.2 | 15.3 | 16.5 | 27% |

A strategy with **no model at all**, which just re-tests every pair that has already hit once,
scores two-thirds of `bo_ucb`'s raw hits. Raw hits reward sweeping. Confirmed pairs and capped hits
are much harder to game. The full run adds 30 more seeds and the power numbers.

## 7. Where things are

| Path | What |
|:--|:--|
| `src/combo_agent/experiments/endpoint.py` | the CLI, seed file, job plan, scheduler, preflight, status |
| `src/combo_agent/experiments/endpoint_metrics.py` | the candidate metrics, power simulation, report |
| `src/combo_agent/experiments/kernel_variants.py` | kernel variants, calibration, the selection rule |
| `src/combo_agent/selectors/experimental.py` | spreader, sweeper, stand-ins, capped bo_ucb / greedy |
| `src/combo_agent/models/gp.py` | the optional `extra_terms` (off by default) |
| `tests/test_endpoint_experiments.py` | the tests |
| `runs/endpoint_exp/` | outputs: `seed_sets.json`, `exp*/`, `analysis/`, `run.log`, `status.json`, `errors/` |
