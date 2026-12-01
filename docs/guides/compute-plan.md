# Compute plan: local vs remote

Written 2026-11-08. Tags: **[verified]** = checked; **[estimate]** = back-of-envelope with the
assumptions stated; **[recommendation]** = opinion.

## The machine [verified, `system_profiler`, `df`]

| | |
|:--|:--|
| Model | MacBook Air (MacBookAir10,1), **fanless** |
| Chip | Apple M1: 8 CPU cores (4 performance + 4 efficiency), 7-core GPU |
| RAM | 16 GB |
| Free disk | not a design constraint (lifted 2026-11-25) |

## What the plan actually needs

The short version: **nothing in `target_design.md` needs a GPU at this scale. The expensive part of
the project is waiting on LLM API calls, not computation.**

```
 work                         bottleneck             fits this laptop?
 ───────────────────────────  ─────────────────────  ─────────────────────────────────
 M1 data (download, map)      disk + RAM             yes, once disk is freed
 M2 oracle / splits           nothing                yes
 M3 model (5 MLPs, ≤352 rows) CPU, briefly           yes (seconds per refit)
 M4 baseline grid             CPU, hours             yes, overnight
 M5 PubMed retrieval          API rate limit         yes
 M6 agent pilot (3 seeds)     LLM API latency/cost   yes
 M8 full agent grid           LLM API, multi-day     better on an always-on remote box
```

### Model compute per round [estimate]

- **Training** happens on at most 32 + 320 = 352 revealed rows. Five 2×256 MLPs on that many rows
  take seconds on CPU.
- **Predicting** the whole selectable pool (about 240k triplets) is the costly step, and done
  naïvely it's also a **memory** problem:
  - The design's input is [A+B fingerprints (2048), A×B fingerprints (2048), ~1k genes plus
    mutations], about 5.1k features.
  - 240k × 5.1k float32 ≈ **4.9 GB** for the feature matrix alone. That's heavy on 16 GB.
  - Compute: 240k × 5 members × ~1.4M multiply-adds × 2 ≈ 3×10¹² FLOPs per round.
- **The fix is exact, not an approximation [recommendation]:**
  - The first MLP layer is linear, so `W·[pair_features, cell_features] = W_pair·pair_features +
    W_cell·cell_features`.
  - Compute `W_pair·x` once per **drug pair** (a few thousand) and `W_cell·x` once per **cell line**
    (~47 selectable). Then add them for every triplet.
  - That cuts first-layer cost and memory by roughly the number of lines per pair (tens of times),
    and it never builds the 4.9 GB matrix.
  - Unit test: the factorized and naïve forward passes agree on a toy pool.

### The grid [estimate, design §11]

- **Size:** 8 selectors × 2 targets × 10 seeds × 2 benchmarks = 320 campaigns. The masked-name
  ablation adds 40 agent campaigns. Each campaign is 20 rounds.
- **Numeric baselines:** 5 selectors give 200 campaigns, or 4,000 rounds.
  - At 1–10 s per round, that's about **1–11 h** in one process. It's much less with the
    factorized forward pass and 4–6 parallel processes.
  - That's an overnight run, with one caveat: a fanless Air throttles under sustained load, so
    expect the high end.
- **Agent family:** `agent`, `agent_no_lit`, `agent_single_hyp`, and the masked-name variant give
  about 160 campaigns, or about 3,200 rounds.
  - Assume 10–25 LLM calls per round. Design §8 has explore, select, ≤5 candidate analyses with ≤3
    tool iterations each, comparative analysis, assembly, and a critic.
  - That's **~30k–80k calls**.
  - Assume ~2–10 min per round (sequential stages, model latency). That's roughly **100–500 hours**
    of sequential wall-clock. Running 8 campaigns in parallel brings it to **~1–3 days**, if API
    rate limits allow.
  - Dollar cost depends on the model chosen (design §13 open decision). I haven't priced it.

## Recommendation

1. **Stay local for M1–M6**, including the full baseline grid (M4) and the 3-seed agent pilot.
   Iteration speed matters most there, and the laptop is enough.
2. **First, free about 20–30 GB of disk.** [estimate] What needs space:
   - the raw O'Neil pickle (1.6 GB [verified]);
   - its conversion (unpickling a 1.6 GB file can use several times that in RAM, and the parquet
     output goes on top);
   - DepMap tables;
   - PyTorch and the uv cache;
   - run folders.

   Keep the hashed raw files on Google Drive or another external drive if space stays tight; the
   design only needs them reproducible by hash.
3. **For the full M8 agent grid, use an always-on remote machine.** A **plain Linux CPU VM** is
   enough (for example, a small cloud VM, or a Stanford cluster if the course gives you access; I
   don't know whether it does). A GPU isn't needed.
   - It has to run for days without the laptop staying awake.
   - Linux also lets SHELDON's bubblewrap isolation work (it's Linux-only) if we ever use it.
4. **Don't use Google Colab as the main platform** [recommendation]:
   - Its sessions are time-limited and disconnect when idle, which is bad for multi-day,
     API-bound runs.
   - The runtime disk is wiped, so the LLM cache (SQLite) and run folders would need syncing to
     Drive.
   - It pushes toward notebooks, which the design rules out ("No notebook-only logic").
   - Colab is fine for a one-off GPU experiment (for example, trying the v2 GP on something big).
     Nothing in v1 needs that.
5. **Keep it portable:** one `uv sync`, config files, and `runs/` as plain folders. Then moving to a
   VM later is `git clone` + `uv sync` + copying `data_cache/` and `.cache/`.
