# k0-hydrogen experiment: what to run (D-26)

Source: `docs/HANDOFF-m6.md` §9q (2026-12-01, night). Saved 2026-12-01.

## Time reference

Hydrogen's latency is unmeasured until step 2a, so the LLM steps are estimates. Sources: HANDOFF §9q (grid
2-3.5 h), §9 (20-round flash-lite check: about 15-20 min), the skeleton gate (4-13 min per `bo_ucb` campaign).
Update this table with the times 2a and 2c actually take.

| Step | What | Expected time | Basis |
|:--|:--|:--|:--|
| 0 | preflight + smoke test | under 1 min | one or two API calls |
| 2a | hydrogen calibration, 3 rounds | about 17-20 min | **measured 2026-12-01:** about 5.3-5.5 min per round, run one after another (started 22:06) |
| 2b | `standin_k0`, 20 campaigns, 4 workers (runs during 2a/2c) | about 20-60 min | 4-13 min per campaign, 5 waves of 4 |
| 2c | 2-campaign check, seeds 0-1 in parallel | about 20-40 min | flash-lite: 15-20 min for 20 rounds; hydrogen fills all 16 slots |
| — | `m6_pilot_check.py` after 2c | about 1 min | reads files only |
| 3 | full grid, 18 remaining campaigns at once | about 2-3.5 h | HANDOFF §9q |
| 4 | metrics + M8 report | a few minutes | no API calls |

**Total:** about 3-4.5 h, wall clock, if every step passes the first time (2b overlaps 2a and 2c).

## Fast path (skip 2a and 2c; 2b off the critical path)

A deviation from the D-26 plan: the 2-campaign check is replaced by watching the grid's first rounds. Record it in
`m6-decisions.md`. Keep step 0: a wrong model name or key would turn every round into a `bo_ucb` fallback.

```bash
# 0. preflight (under 1 min) -- do not skip
pgrep -fl combo_agent.eval.runner        # expect nothing
.venv/bin/python scripts/gemini_smoke.py --model gemini-4-hydrogen

# 3. the full grid, all 20 seeds at once (about 2-3.5 h)
caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid agent_k0 \
  --agent-config configs/agent_k0_hydrogen.yaml --seed-file runs/endpoint_cap5/seed_sets.json \
  --out runs/m8_k0_hydrogen --workers 20 > runs/m8_k0_hydrogen.console.log 2>&1 &
echo $! > runs/m8_k0_hydrogen.pid

# first 10-15 min: the live stand-in for 2a/2c
.venv/bin/python scripts/m8_status.py runs/m8_k0_hydrogen --every 60
grep -c "provider error" runs/m8_k0_hydrogen.console.log                    # 429s: stop, restart with COMBO_LLM_RPM=<n>
cat runs/m8_k0_hydrogen/runs/*.agent/fallbacks.jsonl 2>/dev/null | wc -l   # must stay 0
# stop at once if: any fallback, repeated 429s, or cost per round well over $0.50
kill -TERM -- -$(cat runs/m8_k0_hydrogen.pid)

# after the first rounds look clean: the check script on seeds 0-1 once they finish
.venv/bin/python scripts/m6_pilot_check.py runs/m8_k0_hydrogen --seeds 0 1 --expect 2

# 2b ($0, only needed for step 4): start once the grid is running cleanly, or after it ends
caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid main --selectors standin_k0 \
  --targets syn --seeds 0-19 --seed-file runs/endpoint_cap5/seed_sets.json \
  --out runs/standin_k0 --workers 2 > runs/standin_k0.console.log 2>&1 &
echo $! > runs/standin_k0.pid
```

**Time to results:** about 2-3.5 h for the grid, plus the report. Worst-case spend if something goes wrong unnoticed:
20 x $20 = $400 (the per-campaign cap), so watch the first 15 minutes.

## What to run, in order, from a normal terminal with nothing else running

```bash
# 0. preflight (< $0.05, under 1 min)
pgrep -fl combo_agent.eval.runner        # expect nothing
.venv/bin/python scripts/gemini_smoke.py --model gemini-4-hydrogen

# 2a. hydrogen calibration: 3 rounds, about $0.80, about 17-20 min (measured)
.venv/bin/python scripts/m6_plumbing.py --yes --variant agent --config configs/agent_k0_hydrogen.yaml \
  --usd-campaign 5 --out runs/m8_k0_hydrogen_plumbing

# 2b. in parallel, $0, about 20-60 min: no-skill reference (the one that failed to launch)
caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid main --selectors standin_k0 \
  --targets syn --seeds 0-19 --seed-file runs/endpoint_cap5/seed_sets.json \
  --out runs/standin_k0 --workers 4 > runs/standin_k0.console.log 2>&1 &
echo $! > runs/standin_k0.pid

# 2c. only after 2a passes: the 2-campaign check (seeds 0-1), about 20-40 min
caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid agent_k0 \
  --agent-config configs/agent_k0_hydrogen.yaml --seed-file runs/endpoint_cap5/seed_sets.json \
  --out runs/m8_k0_hydrogen --seeds 0-1 --workers 2 > runs/m8_k0_hydrogen.check.console.log 2>&1 &
echo $! > runs/m8_k0_hydrogen.pid
.venv/bin/python scripts/m6_pilot_check.py runs/m8_k0_hydrogen --seeds 0 1 --expect 2

# 3. only if 2c passes: the full grid (reuses seeds 0-1), about 2-3.5 h
caffeinate -i nohup .venv/bin/python -m combo_agent.eval.runner --grid agent_k0 \
  --agent-config configs/agent_k0_hydrogen.yaml --seed-file runs/endpoint_cap5/seed_sets.json \
  --out runs/m8_k0_hydrogen --workers 18 > runs/m8_k0_hydrogen.console.log 2>&1 &
echo $! > runs/m8_k0_hydrogen.pid
```

## Monitor / stop (from HANDOFF §9q)

```bash
.venv/bin/python scripts/m8_status.py runs/m8_k0_hydrogen --every 60
grep -c "provider error" runs/m8_k0_hydrogen.console.log        # 429s: stop, restart with COMBO_LLM_RPM=<n>
cat runs/m8_k0_hydrogen/runs/*.agent/fallbacks.jsonl 2>/dev/null | wc -l   # must stay 0
kill -TERM -- -$(cat runs/m8_k0_hydrogen.pid)
```

## 4. Report (from HANDOFF §9q; a few minutes)

```bash
.venv/bin/python -m combo_agent.eval.metrics runs/m8_k0_hydrogen --with runs/m4_gp_cap5 runs/endpoint_cap5/exp6_capped
.venv/bin/python -m combo_agent.eval.m8_report runs/m8_k0_hydrogen --with runs/m4_gp_cap5 \
  runs/endpoint_cap5/exp6_capped --standins runs/standin_k0 --standin standin_k0 --expected-seeds 20 --figures
```

## Pass bars (capacity and cost only, never hits)

- **2a:** no fallback, schemas and temperature 0 accepted, cost per round at most $0.50, identical replay.
- **2c:** 0 fallbacks, LLM share at least 83% of 16 slots, call cap never hit, about $10 or less per
  campaign, clean scans.
- On a failure: stop, keep the folder; a new attempt needs a new `--out`.

**Expected:** about $115-150 (hard ceiling 20 x $20), about 2-3.5 h of wall time.
