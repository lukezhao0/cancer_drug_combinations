# M6: the agent (plan, status and the corrections to apply)

> Status 2026-11-30. Plan approved by the team on 2026-11-29 and reviewed the same evening.
> **Steps 0–3 are built and gated** (the agent still picks exactly what `bo_ucb` picks). **Steps 4–8
> are a plan**: nothing in them exists in the code yet. Before Step 5, the team must fix the primary
> endpoint ([`endpoint-experiments.md`](endpoint-experiments.md)). Handoff and next steps:
> [`../HANDOFF-m6.md`](../HANDOFF-m6.md). Issue IDs (A1, E4, H3, …) refer to
> [`known-issues.md`](known-issues.md).

## 1. What the agent is

The agent is one more `Selector` (`selectors/base.py`). Each round, the GP scores the candidates,
the LLM reasons about mechanisms, and the LLM picks most of the batch of 16 from candidates the GP
has scored. **The LLM never outputs numbers**; it picks by issued ID. The aim is to beat `bo_ucb`
on the pre-registered synergy endpoint at 320 (design §11).

**Decisions already made (team, 2026-11-29):**
- batch 16, budget 320, seed set 32 (accepted for now; see [`open-parameters.md`](open-parameters.md));
- Steps 1–8 in the order below;
- SHELDON is used as a library (State, LLM, FakeLLM, Budget, prompt format); our runner is the loop;
- `gemini-3.5-flash-lite` for development, `gemini-4-hydrogen` for reported results; cost caps as in §5;
- held-out lines are hidden from the agent (A5);
- the M6 gate pilot runs on our NCI-ALMANAC pool, not on OncoPolyPharmacology (deferred in M1; it
  has no Bliss or CSS). This is a deviation from design §12 to record there.

### 1.1 Facts in the code that shaped the plan

1. **SHELDON drops the temperature.** `OpenAIBackend._params` (`sheldon/core/llm.py:364`) sends only
   model, messages, max_tokens, tools and response_format, and `LLM._request` (`:563`) never sets a
   temperature. Temperature 0 (E4) needs a subclass of both.
2. **SHELDON's price table has no Gemini entries** (`llm.py:73-89`); `estimate_cost` charges unknown
   models $2.50 / $15 per million tokens. Cost caps need our own price table.
3. **A plain leak scan would flag `get_history`**, since it prints revealed experiments next to their
   values. The scan is therefore reveal-aware (built in Step 3), and LLM-facing predictions are
   integers so they can't match labels by chance.
4. **Every feature tool works through `store.cells.index`**, so a selectable-only `FeatureStore` view
   hides the held-out lines from every tool at once (A5, built in Step 3).
5. **`Result.y_syn_sd` is NaN for a one-replicate result**, so showing the SD would give away
   `n_reps`. LLM-facing output shows values only.
6. **`select()` is synchronous, SHELDON's LLM is async**, and its `AsyncOpenAI` client is tied to one
   event loop. The agent must reuse one `asyncio.Runner` for the whole campaign.
7. **SHELDON's `State`** (`methods/sheldon/state.py`) provides hypothesis and observation regions,
   pending/tested/shelved status, `eligible(round, cooldown, stagnating)`, per-observation verdicts
   and `snapshot()`/`restore()`. Its relation labels are supports, refutes and neutral (no
   "unresolved").

## 2. Layout

Built so far (**in the repo**) and planned (*planned*):

```
src/combo_agent/selectors/agent/
  __init__.py    make_agent(name, artifacts_dir=..., **overrides)                in the repo
  config.py      AgentConfig (pydantic): variants, model, temperature, caps, YAML  in the repo
  selector.py    AgentSelector: the Selector interface, per-round logs, close()    in the repo
  shortlist.py   build_shortlist, render_shortlist (grouped by drug pair)          in the repo
  surprises.py   flag_surprises; batch predictions saved at selection time         in the repo
  assemble.py    IssuedIds re-export (in the repo); pick validation, safety-net
                 slots, the bo_ucb top-up                                           planned (Step 5)
  memory.py      AgentMemory: SHELDON State + domain specs + observation metadata   planned (Step 4)
  records.py     HypothesisSpec, ObsMeta, Pick, Prediction, stage output schemas    planned (Step 4)
  llm.py         AgentLLM / AgentBackend (temperature, own prices), CostMeter       planned (Step 6)
  round.py       exploit, explore, select, candidate analysis, comparative, ...     planned (Step 5)
  masking.py     NameMask: drug code <-> drug id, applied in the store view         planned (Step 7)
  prompts/       *_v1.prompt (SHELDON [system]/[user] Jinja format)                 planned (Step 5)
src/combo_agent/tools/campaign.py   RoundView, query_model, resolve, get_history, IssuedIds   in the repo
configs/agent_dev.yaml, configs/agent_report.yaml                                       in the repo
tests/test_agent_{skeleton,shortlist,tools}.py                                          in the repo
tests/test_agent_{memory,round,safety,variants}.py                                      planned
```

Run artifacts of an agent campaign go to `<out>/runs/<run_id>.agent/` (config,
`picks.jsonl`, `shortlist.jsonl`, `surprises.jsonl`, the oracle's reveal log; later `state_rNN.json`,
`tool_calls.jsonl`, `llm_calls.jsonl`, `fallbacks.jsonl`). Files under any `*.agent/` folder count
as outcome files (`lab/outcomes.py`), so no campaign can read another's mid-selection.

## 3. The steps

| Step | What | Status |
|:--|:--|:--|
| 0 | Pin the code of the running baseline grid | ✅ done 2026-11-29 |
| 1 | Skeleton `AgentSelector` that is secretly `bo_ucb` | ✅ done, gate passed |
| 2 | Shortlist and surprise flags (no LLM) | ✅ done, gate passed |
| 3 | `query_model`, `resolve`, `get_history`; held-out lines hidden; reveal-aware leak scan | ✅ done, gate passed |
| — | **Fix the endpoint** (team decision) | ⏳ blocks Step 5 |
| 4 | Memory: hypotheses and observations on SHELDON's `State` | ⬜ next |
| 5 | The LLM round | ⬜ |
| 6 | Safety rules for scored runs | ⬜ |
| 7 | Ablation variants | ⬜ |
| 8 | M6 gate: a 3-seed pilot | ⬜ |

### Step 0: pin the running grid's code (done)

`runs/m4_gp_main/code.diff`, `code.status` and `code.untracked` record the exact code the GP
baseline grid started from (the manifest records only the commit and a dirty flag, D2). The grid
finished (100/100); don't resume it with newer code.

### Step 1: a skeleton agent that is secretly `bo_ucb` (done)

- `AgentSelector(config)`, `needs_model=True`; in `mode: ucb` its `select()` returns
  `UCBSelector().select(...)`.
- `selectors/baselines.py`: `make(name, /, **settings)`; agent names live in `AGENT_SELECTORS`
  (`agent`, `agent_no_lit`, `agent_single_hyp`, `agent_masked`), **not in `SELECTORS`**, because
  `tests/test_m4.py` loops over `SELECTORS` and the LLM agent can't run there. Agent code is imported
  on first use. The selector name alone sets the ablation flags; config files can't override them.
- `eval/runner.py` (additive; baseline campaigns unchanged): `--agent-config <yaml>` (copied into
  `--out`); per agent campaign a `<run_id>.settings.json` with a digest and a refusal to resume on a
  mismatch (D3, agent runs only); the `.agent/` folder with the oracle's reveal log (C13, agent runs
  only); `close()` called at the end; grid preset `agent_pilot` (agent × 2 targets × seeds 0–2).
- Configs: `configs/agent_dev.yaml` (flash-lite; $6 per campaign, $0.60 per round) and
  `configs/agent_report.yaml` (hydrogen; $25 / $2.50). Caps are proposals until the pilot measures cost.
- **Gate passed:** on the synthetic world the agent equals `bo_ucb` row for row (GP and ensemble,
  both targets; `tests/test_agent_skeleton.py`). On real data, `agent__syn__s0` reproduces
  `runs/m4_gp_main`'s `bo_ucb__syn__s0` on all 352 reveals and every rounds-file count (238 synergy
  hits, 31 distinct hit pairs, 42 lines with hits). Rerun it with `scripts/m6_gate.sh`.

### Step 2: the shortlist and the surprise flags (done)

- `build_shortlist(ctx, target, rng)`: 300 untested experiments = the top 200 by UCB (β = 2), the
  next 50 by predictive std, and 50 wildcard drug pairs with no revealed experiment (drawn with the
  selection rng; each pair's highest-UCB line). Each row has a source tag.
  - **Change from the plan:** the ucb and std sections take at most 10 lines per drug pair
    (`shortlist_max_lines_per_pair`, 0 = off). Right after the real seed set, the uncapped top 200
    covered only 7 pairs with near-identical "6 ± 9" predictions; capped, 22 pairs, at a small cost
    in mean P(hit) (24.7% → 23.8%).
- `render_shortlist` groups rows by drug pair: names, then lines with lineage, predicted mean ± std
  **as integers**, P(hit) as an integer percent (`1 − Φ((thr − μ)/σ)`) and the source tag. About 5k
  tokens for 300 rows.
- Per-round issued IDs (`C017`): the LLM picks by ID only; an ID not issued this round is invalid.
- Surprises: the GP's mean and std for each pick are saved when it is picked; the next round, a
  result with |y − μ| > 2σ becomes a `surprise` observation.
- **Gate passed:** 300 distinct untested rows every round (median 122 pairs on real data); a planted
  3σ miss is flagged, a 1σ miss is not; identical output under a fixed rng; picks still equal
  `bo_ucb`. On real seed 0, 28 of 304 results were surprises (14 above, 14 below), against about 5%
  if the std were exactly calibrated: the GP is mildly overconfident on the rows it picks (one seed;
  not a general claim).

### Step 3: the three campaign tools, hidden held-out lines, reveal-aware leak scan (done)

`tools/campaign.py`, built from the `SelectionContext` and the agent's store view, never the oracle:
- `query_model(drug_a, drug_b, rule?)`: integer mean ± std and P(hit)% for both outcomes over the
  pair's untested lines, best first. A lookup of this round's predictions; no refit.
- `resolve(drug_a, drug_b, rule?)`: the untested experiments matching the pair and rule (via
  `rules.parse`/`evaluate` on the selectable store), each issued an ID.
- `get_history(drug?, rule?)`: revealed results only, one decimal, with their round and a hit mark.
  No `n_reps`, no SDs (fact 5). Above 60 results it lists one line per pair.

Held-out lines (A5): `FeatureStore.view()` keeps the 46 selectable lines and drops `split`;
`registry.offered(..., hide_args=AGENT_HIDDEN_ARGS)` drops `find_lines.split`. **Consequence for M7:**
expression tertiles in the agent's tools are cut over the selectable lines; M7 must apply those
cut-points to the held-out lines.

Leak scan (`eval/leak_scan.py`, A4): `ToolCallLog(round=)` stamps calls; `--reveals FILE` /
`--reveals-auto` exempt experiments revealed before the call's round; `--heldout` flags held-out
line names in tool outputs.

Three problems found while building the gate, all fixed: the tools' example line was the held-out
A-549 (now MCF-7); the scanner matched `SR` and `M14` only before "cells", so "SR (Lymphoid): …"
escaped; and a first `get_history` format put the killing value in a window of its own.

**Gate passed:** 100 random real-data calls across the 9 agent tools (after two `bo_ucb` rounds of
seed 0, inside the outcome guard) scan clean with the exemption and name no held-out line; without
the exemption the scan flags `get_history`, so it sees values; a planted unrevealed value is caught;
`leak_scan --reveals-auto --heldout` exits 0.

### Before Step 5: fix the endpoint (team decision, H1)

Synergy hits at 320 can't separate good methods and reward sweeping one "jackpot" pair across many
lines. The baseline-only endpoint experiments measured this; the recommendation is in
[`endpoint-experiments.md`](endpoint-experiments.md) §4. The decision has to be written into
`target_design.md` §11/§13 before the Step 5 prompts are written, because the prompts tell the LLM
what it is optimizing. **If a per-pair cap is adopted as a campaign rule, Step 5's assembly must
enforce it too**, and the baselines must be rerun under it.

### Step 4: memory, hypotheses and observations (next)

`AgentMemory` holds:
- a SHELDON `State` (regions/axes, add, refine, shelve, revive, `eligible`, observations with
  verdicts, snapshot);
- `specs: {hid: HypothesisSpec}`: `pair_scope` (drug IDs or a drug class), `context_rule` (validated
  by `tools/rules.parse`), `mechanism`, `level` (mechanistic, cross_cancer or statistical;
  mechanistic requires a rule), `registered_round`;
- `obs_meta: {oid: kind (result / surprise / literature / database), provisional, triplets}`.

Status maps from SHELDON's: pending or tested = retained; shelved = set aside.

Rules enforced in code, not in the prompt: at most 20 live hypotheses; a 3-round cooldown before a
set-aside hypothesis returns; "unresolved" = no verdict recorded; a provisional (literature)
observation can't refute (a refutes verdict from one is stored as neutral with a note).

Verdicts on our own results are computed by code, not the LLM. Each LLM pick states
`expected ∈ {hit, above_median, below_median}`: support if met; refute if missed by more than the
point's GP noise std; neutral otherwise (Bliss replicates agree only at r ≈ 0.21).

**Corrections from the review (apply while building):**
- **H2, fixed reference median.** Don't use the median of the revealed history: it fills with the
  method's own high picks (seed 0 `bo_ucb`: −0.4 at round 0, 15.5 at round 10, above the 9.30 hit
  threshold). Use the **seed-set median** (32 random experiments, known at round 0). Before freezing
  the noise margin, replay the verdict rule on `bo_ucb` reveals and report the share of neutral
  verdicts; if nearly all are neutral, the verdicts carry no signal.
- **H5, SHELDON API details.** Call `State.eligible(round, 3, stagnating=False)`: with
  `stagnating=True` any shelved hypothesis returns with no cooldown, which breaks the 3-round rule.
  Don't use `State.ranked()`/`lineage_best()` (they sort by a score our domain doesn't define) unless
  a score is defined (e.g. hits among the picks that cite the hypothesis).
- **H6, freeze predictions per pair now.** At registration, write the concrete design §9
  `Prediction` records (one per pair in scope, with outcome, rule, direction, registered round) into
  the round's state file. Expanding class-level hypotheses to pairs only in M7 would happen after
  the held-out lines are visible.

`snapshot()` (SHELDON's snapshot + specs + metadata) is written every round to
`<run_id>.agent/state_rNN.json`.

**Gate:** JSON round trip identical; cap, cooldown and provisional-can't-refute enforced; invalid
rule rejected; neutral-rate check on `bo_ucb` reveals reported.

### Step 5: the LLM round

`select()` runs `self._runner.run(self._llm_round(...))` on a persistent `asyncio.Runner` (fact 6);
`close()` shuts the runner and the LLM down.

| Stage | Call | Output schema |
|:--|:--|:--|
| Exploit (rounds ≥ 2) | `complete` | status per tested hypothesis, given the code-computed verdict tallies |
| Explore | `complete` | new hypotheses (+ regions), revivals (only `eligible`) |
| Select | `complete` | ≤ 5 hypothesis IDs |
| Candidate analysis | `converse`, `max_iterations=3` + `finish`, the 5 concurrently (needs the E9 lock) | observations + verdicts (SHELDON `submit_*` pattern) |
| Comparative | `complete` | discriminating requests: pair × lines that split H_i from H_j |
| Assemble | `complete` | ≤ 12 `Pick{candidate_id, hypothesis_id, expected, reason}` |
| Critic | `complete` | flags (redundant, can't discriminate, low value) + one revised pick list; code supplies max GP similarity per pick and picks per pair, line and hypothesis |

Batch assembly (`assemble.py`): the first `min_model_slots = 4` are `bo_ucb`'s first 4 diverse
picks; then valid LLM picks (ID issued this round, untested, not a duplicate, cited hypothesis live,
≤ 6 picks per hypothesis); then a top-up; the last round handles k < 16. Fallback to `bo_ucb` for the
round on a schema failure twice in a stage, any exception, or a cap; the reason goes to
`fallbacks.jsonl`. Logged per round: expected hits (sum of P(hit)) of the agent's batch vs the
`bo_ucb` batch under the same GP, and the fraction of picks per source tag. Explore sees the live
hypotheses, last round's results with verdicts, the surprises, campaign stats and the grouped
shortlist; round 1 starts from the 32 seed results.

**Corrections from the review:**
- **H3, reproducible IDs under concurrency.** `IssuedIds.issue` numbers experiments in issue order
  (`tools/campaign.py`), and concurrent `resolve` calls would make the numbering depend on which API
  reply arrives first. The IDs reach later prompts, and SHELDON's cache key is the request payload,
  so a replay would miss the cache. Cheapest fix: issue all shortlist IDs before the concurrent
  stage and give each analysis its own prefix (`H2-C004`). Write the tool log in a fixed order (per
  hypothesis, not as replies arrive).
- **H7, top-up diversity.** Rerun `bo_ucb`'s diversity-penalized greedy pick given the picks already
  made, rather than appending in `bo_ucb` order, or top-ups can duplicate the LLM's pairs and lines.
- **H7, one hit function.** `Oracle.is_hit` and the runner use `>=`; `tools/campaign.py` (hit mark
  and `hit_probability`) uses `>`, and the prompt text says "above". Use one shared function before
  code-computed verdicts count hits.
- **H7, prompt text in the settings digest.** `AgentConfig`'s digest hashes `prompt_version`, not the
  prompt files: an edited prompt without a version bump would resume silently with mixed prompts.
  Hash the template files into the digest.

**Gate:** with `FakeLLM` (SHELDON `llm.py:955`, scripted per stage) a full toy campaign runs end to
end; every non-safety-net pick cites a hypothesis live that round; a scripted broken answer causes
exactly one fallback round; a replay is identical.

### Step 6: safety rules for scored runs

- `AgentBackend(OpenAIBackend)` adds `temperature` (and optional `reasoning_effort`) to the request;
  `AgentLLM(LLM)` puts `temperature: 0` into `_request`, so it's part of the cache key (E4).
- Own price table: flash-lite $0.30 / $2.50 per million tokens; hydrogen $1.50 / $7.50; cache reads
  0.25× input (**unverified for Gemini; check against billing after the pilot**). Cost is recomputed
  from tokens, not taken from `usage.cost_usd`.
- `CostMeter`: two SHELDON `Budget`s (campaign, and round via `.fresh()`), checked before every call
  and inside `converse` via `should_continue`/`on_usage`.
- `llm_calls.jsonl`: round, stage, template hash, request cache key, tokens, cost, cache hit. Prompts
  saved in full; the leak scan also runs over the prompts with the same reveal-aware exemption.
- Scored runs: no `run_python` (A2 stays open); every tool call logged and scanned; selection inside
  `outcome_guard()`; the LLM sees only `candidate_frame()` columns; literature off in masked runs (E7).
- Close before the first scored run: E1–E3 (leakage-filter spellings, pair-and-line gate positives,
  `test_leakage.py`; independent, can go to anyone), E4, E7, E9 (a lock on `LiteratureSearch`), C13,
  D2–D4 (source hash or diff in the manifest; settings digest for every run; config copied).

**Gate:** a rogue agent that opens `labels.parquet` is stopped by the guard; a planted leak is caught
in the tool log and in a prompt; a cache replay of one round sends no calls and gives identical picks.

### Step 7: the ablation variants

| Variant | What changes |
|:--|:--|
| `agent_no_lit` | the `"literature": None` backend (the registry drops the tool) |
| `agent_single_hyp` | `observation_space=False`: no observation regions or verdict matrix, no literature observations filed; result feedback reaches hypotheses only as notes. Explore, select and comparative kept |
| `agent_masked` | `NameMask`: drug names **and ChEMBL IDs** become `D001…` (LLMs know ChEMBL IDs). Targets, mechanism and phase kept; literature off |

Masked runs have no literature, so the memory contrast is `agent_masked` vs `agent_no_lit`. Rare
targets plus phase can still identify a drug, so masking is partial; say so in the report.

**Correction from the review (H4):** `LeakScanner` recognizes drugs by real names and synonyms, so in
a masked run (`D001 + D017`) every window has fewer than 2 recognized drugs and is skipped: the scan
passes whatever the tools print. Give the scanner the mask map (code → drug_id) as extra drug terms.

**Gate:** each variant runs a `FakeLLM` campaign; masked tool logs and prompts contain no synonym
from the drug terms table and no ChEMBL ID; **a value planted in masked output is caught**.

### Step 8: the M6 gate, a 3-seed pilot

- Command: `--grid agent_pilot --agent-config configs/agent_dev.yaml --out runs/m6_pilot` on
  flash-lite: 6 campaigns, each about 8 min of GP time plus 20–40 min of LLM time.
- Pass criteria:
  1. all 6 finish and none is capped;
  2. 100% of non-safety-net picks cite a hypothesis live that round;
  3. cost per campaign under the cap;
  4. `leak_scan` clean on tool logs and prompts, no held-out line names;
  5. a rerun from cache reproduces the batches exactly;
  6. **(H8, added by the review)** at most 2 of 20 rounds fall back per campaign, and on average at
     least 10 of the 12 LLM slots are valid LLM picks in non-fallback rounds; the top-up count is
     reported per round. Without this, criterion 2 holds for an agent that hardly uses the LLM.
- Descriptive only (not the endpoint): the pre-registered score, distinct hit pairs and lines with
  hits vs `bo_ucb` on the same seeds, plus the expected-hits gap per round.
- Then **one hydrogen calibration campaign** (seed 0, syn) to measure real cost and confirm it
  accepts temperature 0, before the cap for reported runs is set.

## 4. Verification commands

```bash
uv run pytest -q                                   # unit: 301 passed, 36 skipped (2026-11-30)
COMBO_INTEGRATION=1 COMBO_OFFLINE=1 uv run pytest -q tests/test_agent_*.py \
  tests/test_label_access.py tests/test_outcome_guard.py        # real data, no key needed
scripts/m6_gate.sh runs/m6_gate                    # skeleton == bo_ucb on real seed 0 (4-13 min)
# once the agent calls tools (Step 5 on): scan its tool log
uv run python -m combo_agent.eval.leak_scan runs/<out>/runs/*.agent/tool_calls.jsonl --reveals-auto --heldout
```

Later (Steps 5–8): a replay check (delete run outputs, keep the LLM cache, rerun: identical batches,
every call from cache) and `uv run python -m combo_agent.eval.metrics runs/m6_pilot`.

## 5. Cost caps (proposed; the pilot replaces the estimates with measured cost)

Per round, typical: about 7 single calls at 8–15k tokens (about 70k in) plus candidate analysis,
5 hypotheses × (3 tool turns + finish) with the transcript re-sent (about 185k in): **about 255k in
and 20k out per round**, about 22 calls (structural maximum 28). Over a campaign: about 5 M in and
0.4 M out, more if the model spends output tokens on hidden reasoning.

| | flash-lite (dev) | hydrogen (reported) |
|:--|--:|--:|
| Expected per campaign | about $2.50 (up to $3.50 with thinking) | about $10.50 (up to $13.50) |
| **Hard cap per campaign** | **$6** | **$25** |
| Hard cap per round | $0.60, 30 calls, 600k in / 60k out | $2.50, 30 calls, 600k in / 60k out |
| Grid cap | pilot: $40 | M8 at 10 seeds: about $900–1,100 expected for 4 variants × 2 targets; cap $2,000 |

- Round cap hit → that round falls back to `bo_ucb`. Campaign cap hit → every remaining round is
  `bo_ucb`, and the campaign is flagged `capped` and reported separately.
- **The endpoint experiments suggest 30–40 synergy seeds, not 10** (see
  [`endpoint-experiments.md`](endpoint-experiments.md)). At the $25 cap that is up to $1,000 per agent
  variant on synergy alone. Decide the seed count and the M8 budget before the pilot; running the
  ablations on synergy only is the main lever.
