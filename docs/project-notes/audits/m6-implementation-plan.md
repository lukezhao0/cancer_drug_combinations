# M6 implementation plan: the full agent (Steps 1–8)

> **Decisions 2026-11-30 (user/team) override parts of this plan.** Code-repo record:
> `docs/project-notes/m6-decisions.md`.
> - Scores in order: `capped3` (primary), confirmed hit pairs (secondary), all hits (tertiary).
> - **At most 5 lines per drug pair for every strategy.** This adds Step 3b: the rule in the oracle
>   and all selectors, the new scores, and the capped baseline grid `runs/m4_gp_cap5`.
> - **10 seeds and `gemini-3.5-flash-lite` for full runs, for now.** No hydrogen calibration in
>   Step 8; raising both is flagged for later (F-1, F-2).
> - Kernel unchanged.
>
> **Status 2026-11-30 evening:** Step 3b code is built and gated (real seed 0 == `bo_ucb_cap5`), but
> not committed. Next: the team runs `runs/m4_gp_cap5`; Step 4 can start in parallel. The ordered
> next-steps table (who, cost, done-when) is in the code repo's `docs/HANDOFF-m6.md` §9.
>
> New plan issues H9–H17 (from [`m6-audit-2026-11-30.md`](m6-audit-2026-11-30.md), N1–N15) are in
> the code repo's `known-issues.md`.

> Approved 2026-11-29. A plan, not a description of built code: nothing below exists yet unless it
> cites `file:line` as "in the repo". Beginner walkthrough of the same road map:
> [`m6-agent-next-steps-explained.md`](m6-agent-next-steps-explained.md). This file supersedes that
> doc's §12 cost table and §14 decision table.

## Context

M1–M5 are built: the oracle, the GP surrogate, the baselines and runner, and leakage-filtered PubMed search. M6 is the agent. The GP scores candidates, the LLM reasons about mechanisms, and the LLM picks most of each batch of 16 from candidates the GP has scored. The LLM never outputs numbers. The aim is to beat `bo_ucb` on synergy hits at 320 (design §11).

The GP baseline grid is being re-run right now (`runs/m4_gp_main`, 51/100 campaigns done at planning time, about 500 s per GP campaign, started from `538e8a8` with uncommitted changes) because of the C4 and D1 fixes. Agent work starts in parallel.

**Decisions already made by the team (2026-11-29):**
- Batch 16, budget 320, seed set 32.
- Steps 1–8 in the order below.
- SHELDON is used as a library, not as the main loop.
- `gemini-3.5-flash-lite` for development, `gemini-4-hydrogen` for reported results; cost caps as proposed below.
- Held-out lines are hidden from the agent (A5).

Sources read: `docs/target_design.md` §8–12, `docs/HANDOFF-m2-m5.md`, `docs/project-notes/known-issues.md`, [`m6-agent-next-steps-explained.md`](m6-agent-next-steps-explained.md), and the code it cites.

### Facts found in the code that change the earlier sketch

1. **SHELDON drops the temperature.** `OpenAIBackend._params` (`sheldon/core/llm.py:364`) sends only model, messages, max_tokens, tools and response_format, and `LLM._request` (`:563`) never sets a temperature. Setting temperature 0 (E4) needs a subclass of both.
2. **SHELDON's price table has no Gemini entries** (`llm.py:73-89`). `estimate_cost` charges unknown models $2.50 / $15 per million tokens, so cost caps need our own price table.
3. **The leak scanner would flag `get_history`.** `LeakScanner` (`eval/leak_scan.py:72`) flags any experiment printed next to its measured value. It doesn't know what was already revealed, so every legitimate revealed result would be flagged. Small decimals on GP predictions would also match labels by chance.
4. **Every feature tool works through `store.cells.index`** (`tools/store.py:_gene_column` reindexes to it, and `rules.evaluate` uses it). So a `FeatureStore` view restricted to selectable lines hides the held-out lines from every tool at once (A5).
5. **`Result.y_syn_sd` is NaN when a result has one replicate**, so showing the SD gives away `n_reps`. LLM-facing output shows values only.
6. **`select()` is synchronous, but SHELDON's LLM is async.** Its `AsyncOpenAI` client is tied to one event loop, so the agent must reuse one `asyncio.Runner` for the whole campaign, not call `asyncio.run` each round.
7. **SHELDON's `State`** (`methods/sheldon/state.py`) already provides hypothesis and observation regions, pending/tested/shelved status, `eligible(round, cooldown)`, per-observation verdicts and `snapshot()`/`restore()`. Its relation labels are supports, refutes and neutral, with no "unresolved".

## Step 0 (before the first edit): pin the running grid's code

**Done 2026-11-29:** `runs/m4_gp_main/code.diff` (`git diff`), `code.status` (`git status --porcelain`) and `code.untracked` (the untracked files under `src/`, `tests/`, `artifacts/`) are written next to the grid's manifest. The manifest itself records only the commit and a dirty flag (D2).

- The running process has already imported its code, so later edits don't change campaigns in flight. Resuming that grid after agent edits would mix code versions, so don't resume it.
- Until the grid finishes, edits to shared files are additive only (`runner.py`, `baselines.py`, `store.py`, `omics.py`, `leak_scan.py`). Defaults stay unchanged, so the baseline code path stays byte-identical.

## Layout (follows design §3)

```
src/combo_agent/selectors/agent/
  __init__.py
  config.py      AgentConfig (pydantic): every knob, caps, model, variant flags, prompt_version
  selector.py    AgentSelector: the Selector interface, campaign state, fallback, close()
  shortlist.py   build_shortlist, render_shortlist (grouped by drug pair)
  surprises.py   flag_surprises, plus the batch predictions saved at selection time
  memory.py      AgentMemory: wraps sheldon State + domain specs + observation metadata
  records.py     HypothesisSpec, ObsMeta, Pick, stage output schemas (pydantic)
  llm.py         AgentLLM / AgentBackend (temperature, own pricing), CostMeter (SHELDON Budget)
  round.py       explore, select, candidate analysis, comparative, assemble, critic, exploit
  assemble.py    issued-ID registry, pick validation, safety-net slots, UCB top-up
  masking.py     NameMask: drug code <-> drug id, applied in the store view
  prompts/       *_v1.prompt (SHELDON [system]/[user] Jinja format, rendered with sheldon.methods.stage.split_source)
src/combo_agent/tools/campaign.py   RoundView + query_model / resolve / get_history (fn= for the registry specs)
configs/agent_dev.yaml, configs/agent_report.yaml
tests/test_agent_{skeleton,shortlist,tools,memory,round,safety,variants}.py
```

## Step 1: a skeleton agent that is secretly `bo_ucb`

> **Done 2026-11-29; gate passed** (see `progress-log.md`). One change from the plan: agent names live
> in `AGENT_SELECTORS`, not `SELECTORS`, so `make()` dispatches to them; the `test_m4.py` loop over
> `SELECTORS` stays baseline-only.

- `AgentSelector(config)` has `name` and `needs_model=True`. `select()` returns `UCBSelector().select(...)`.
- `selectors/baselines.py`:
  - `make(name, **kw)` passes keyword arguments through.
  - `SELECTORS` gets lazy factories for `agent`, `agent_no_lit`, `agent_single_hyp` and `agent_masked`, imported inside the lambda so the baselines don't import agent code.
- `eval/runner.py`, all changes additive:
  - `run_campaign(..., selector_kw=None, artifacts_dir=None)` and `CampaignSpec.selector_kw`.
  - The settings hash goes into the run id's settings record.
  - Call `selector.close()` if it exists.
  - `run_one` creates `<out>/runs/<run_id>.agent/`.
  - A CLI flag `--agent-config <yaml>`.
  - A grid preset `agent_pilot`: `agent` × syn, inh × seeds 0–2.
  - Pass `log_path` to the oracle for agent runs (C13).
- **Gate:**
  - Toy world (the `tests/test_m4.py::world` fixture): the agent campaign's reveals equal `bo_ucb`'s, row for row.
  - Real data: `agent__syn__s0` reveals equal `runs/m4_gp_main/runs/bo_ucb__syn__s0.reveals.parquet`. If they differ, rerun `bo_ucb` s0 under the same thread settings before calling it a wiring bug.

## Step 2: the shortlist and the surprise flags (no LLM)

> **Done 2026-11-29; gate passed** (see `progress-log.md`). One change from the plan: the ucb and std
> sections take at most 10 lines per drug pair (`shortlist_max_lines_per_pair`), because the uncapped
> top 200 by UCB covered only 7 pairs on real data. `IssuedIds` lives in `assemble.py`.

- `build_shortlist(ctx, target, rng)` returns positions into `ctx.candidates`:
  - the top 200 by UCB (β = 2);
  - the next 50 by std, not already taken;
  - 50 random wildcards from drug pairs with no revealed experiment.
  - Each row has a source tag. Sampling uses the selection rng, so it's deterministic.
- `render_shortlist` groups rows by drug pair: drug names, then lines with lineage, predicted mean ± std **as integers**, P(hit) as an integer percent (1 − Φ((thr − μ)/σ)) and the source tag. Integers keep the LLM away from false precision and keep the leak scan meaningful (fact 3).
- Each shown row gets a per-round issued ID (`C017`). The LLM picks by ID only.
- Surprises: at selection time, save (mean, std) for the 16 chosen rows. Next round, compute z = (y − μ)/σ for the results that round revealed (`Result.round`). If |z| > 2, the result becomes a `surprise` observation.
- **Gate:** the shortlist is 300 distinct, untested rows, and the wildcard pairs are untested; a planted 3σ miss is flagged and a 1σ miss is not; the output is identical under a fixed rng.

## Step 3: the three missing tools (no LLM)

> **Done 2026-11-29; gate passed** (see `progress-log.md`). Changes from the plan: `IssuedIds` and
> the number formatters live in `tools/campaign.py` (the tools issue IDs; `selectors/agent` re-exports
> them); the view takes no `mask` yet (Step 7 adds it); the held-out check is `--heldout`, opt-in on
> the CLI. Found and fixed: the tool schema's example line was the held-out A-549; the scanner missed
> `SR`/`M14` in tool output; a `[hit]; killing` format would have split values out of their window.

`tools/campaign.py`:
- `RoundView(ctx, store, issued)`: built from the `SelectionContext`, never from the Oracle (rule 3).
- `query_model(drug_a, drug_b, rule?)`: integer mean ± std and P(hit)% for both outcomes, over that pair's untested candidate lines. It only looks up `ctx.pred`; there is no refit.
- `resolve(drug_a, drug_b, rule?)`: the untested candidate experiments matching the pair and rule (via `rules.parse` and `evaluate` on the selectable store), each issued an ID.
- `get_history(drug?, rule?)`: revealed results only, values at 1 decimal and the round they came back in. No `n_reps`, no SDs (fact 5).
- Set `fn=` on the three declared `ToolSpec`s in `tools/registry.py`.

A5, hiding the held-out lines:
- `FeatureStore.view(selectable_only=True, mask=None)` returns a store whose `cells` holds only `split == "selectable"` rows (fact 4).
- The agent's tool specs leave out `find_lines.split`, and `get_cell` leaves out `split`.
- **Consequence for M7:** expression tertiles are then cut on the 46 selectable lines. M7 must apply those same cut-points to the held-out lines. Record this in `known-issues.md` and the CHANGELOG.

Leak scan, made reveal-aware:
- `ToolCallLog` records carry `round`.
- `leak_scan` takes `--reveals <run>.reveals.parquet` and skips experiments revealed before that call's round.
- It also gains a check that no held-out line name or accession appears anywhere.

**Gate:**
- unit tests per tool;
- 100 random tool calls on real data scan clean;
- a planted hidden value in an unrevealed row is still caught;
- no held-out line name appears in any tool output.

## Step 4: the agent's memory, hypotheses and observations (SHELDON as a library)

`AgentMemory` holds:
- a `sheldon.methods.sheldon.state.State`, which provides regions/axes, add, refine, shelve, revive, `eligible(round, 3)`, observations with verdicts, and snapshot;
- `specs: {hid: HypothesisSpec}`, with:
  - `pair_scope`: drug IDs or a drug class;
  - `context_rule`: validated by `tools/rules.parse`;
  - `mechanism`;
  - `level`: mechanistic, cross_cancer or statistical; mechanistic requires a rule;
  - `registered_round`;
- `obs_meta: {oid: kind (result / surprise / literature / database), provisional, triplets}`.

Status maps from SHELDON's: pending or tested = retained; shelved = set aside.

Rules enforced in code, not in the prompt:
- at most 20 live hypotheses;
- a 3-round cooldown before a set-aside hypothesis can return;
- "unresolved" means no verdict was recorded;
- a **provisional (literature) observation can't refute**: a refutes verdict from one is stored as neutral with a note.

Verdicts on our own results are computed by code, not the LLM. Each LLM pick states `expected ∈ {hit, above_median, below_median}`:
- the median is the median of the revealed history for the target, computed when the pick is made;
- support if the expectation is met;
- refute if it's missed by more than the point's GP noise std;
- neutral otherwise. The noise margin matters because Bliss replicates agree only at r ≈ 0.21.

`snapshot()` combines SHELDON's snapshot with the specs and metadata, and is written every round to `<run_id>.agent/state_rNN.json`. Add an `.agent/` path rule to `lab/outcomes.py` so no campaign can read another's state mid-selection.

**Gate:** the JSON round trip is identical; the cap, the cooldown and the provisional-can't-refute rule are enforced; an invalid rule is rejected.

## Step 5: the LLM round

`selector.select()` runs `self._runner.run(self._llm_round(...))` on a persistent `asyncio.Runner` (fact 6). `close()` shuts the runner and the LLM down.

| Stage | Call | Output schema |
|:--|:--|:--|
| Exploit (start of rounds ≥ 2) | `complete` | status per tested hypothesis, given the code-computed verdict tallies |
| Explore | `complete` | new hypotheses (+ regions), revivals (only `eligible`) |
| Select | `complete` | ≤ 5 hypothesis IDs |
| Candidate analysis | `converse`, `max_iterations=3` + `finish`, the 5 run concurrently (`asyncio.gather`; needs the E9 lock) | observations + verdicts (SHELDON `submit_*` pattern via `submit_tool`/`from_call`) |
| Comparative | `complete` | discriminating experiment requests: pair × lines that split H_i from H_j (uses `find_lines`/`resolve` results already gathered) |
| Assemble | `complete` | ≤ 12 `Pick{candidate_id, hypothesis_id, expected, reason}` |
| Critic | `complete` | flags (redundant, can't discriminate, low value) + one revised pick list. Code supplies the facts: max GP similarity per pick, picks per pair, line and hypothesis |

How the batch is assembled (`assemble.py`):
- The first `min_model_slots = 4` are exactly `bo_ucb`'s first 4 diverse picks.
- Then the valid LLM picks: the ID was issued this round, the candidate is untested and not a duplicate, the hypothesis cited is live, and no hypothesis has more than 6 picks.
- Then top up in `bo_ucb` order.
- The last round handles k < 16.

Fallback:
- A schema failure twice in a stage, any exception, or a cap reached means `bo_ucb` for that round.
- The reason is logged to `fallbacks.jsonl`.

Diagnostics logged each round:
- the expected hits (sum of P(hit)) of the agent's batch vs the `bo_ucb` batch under the same GP: what the agent gives up, measured before the reveal;
- the fraction of picks per source tag.

Inputs to the Explore prompt: the live hypotheses, last round's results with their verdicts, the surprises, campaign stats (hits so far, top pairs) and the grouped shortlist. Round 1 starts from the 32 seed results.

**Gate:**
- with `FakeLLM` (SHELDON `llm.py:955`, scripted per stage), a full toy campaign runs end to end;
- every non-safety-net pick cites a hypothesis that was live that round;
- a scripted broken answer causes exactly one fallback round;
- a replay is identical.

## Step 6: safety rules for scored runs

`llm.py`:
- `AgentBackend(OpenAIBackend)` adds `temperature` (and an optional `reasoning_effort`) to the request parameters.
- `AgentLLM(LLM)` puts `temperature: 0` into `_request`, so it's also part of the cache key.
- Our own price table:
  - flash-lite $0.30 / $2.50 per million tokens;
  - hydrogen $1.50 / $7.50;
  - cache reads priced at 0.25× input (**unverified for Gemini; check against billing after the pilot**).
- Cost is recomputed from tokens. We don't trust `usage.cost_usd`.

`CostMeter`:
- two SHELDON `Budget`s, one per campaign and one per round (`.fresh()`);
- checked before every call, and inside `converse` via `should_continue`/`on_usage`.

Per-call log, `llm_calls.jsonl`:
- the round, the stage, the template hash, the request cache key, tokens, cost and whether the answer came from cache.
- Prompts are saved in full. The leak scan also runs over the prompts, with the same reveal-aware exemption.

Rules for scored runs:
- no `run_python` (A2 stays open);
- every tool call is logged and scanned;
- selection runs inside `outcome_guard()`;
- the LLM sees only `candidate_frame()` columns;
- literature is off in masked runs (E7).

Close before the first scored run:
- E1–E3: leakage-filter spellings, pair-and-line gate positives, `test_leakage.py`;
- E4: done by `AgentLLM`;
- E7;
- E9: a lock on `LiteratureSearch`;
- C13;
- D2–D4: a source hash or diff in the manifest, a per-run settings hash with refusal to resume on a mismatch, and the agent YAML copied into the run folder.

E1–E3 are independent and can go to a teammate.

**Gate:** a rogue agent that opens `labels.parquet` is stopped by the guard; a planted leak is caught in the tool log and in a prompt; a cache replay of one round sends no calls and gives identical picks.

## Step 7: the ablation variants

Each is an `AgentConfig` flag; nothing else changes.

| Variant | What changes |
|:--|:--|
| `agent_no_lit` | the `"literature": None` backend (the registry drops the tool) |
| `agent_single_hyp` | `observation_space=False`: no observation regions or verdict matrix, no literature observations filed; result feedback reaches hypotheses only as per-hypothesis notes. Explore, select and comparative are kept |
| `agent_masked` | `NameMask`: drug names **and ChEMBL IDs** become `D001…`, since LLMs know ChEMBL IDs. Targets, mechanism and phase are kept; literature is off |

**Analysis note:** masked runs have no literature, so the memory contrast is `agent_masked` vs `agent_no_lit`, not vs `agent`. Rare targets plus clinical phase can still identify a drug, so masking is partial; say so in the report.

**Gate:** each variant runs a `FakeLLM` campaign; the tool log and prompts of the masked run contain no drug synonym from `TERMS_CSV` and no ChEMBL ID.

## Step 8: the M6 gate, a 3-seed pilot

The pilot runs on our NCI-ALMANAC pool. OncoPolyPharmacology was deferred in M1 (it has no Bliss or CSS); record the change in the design doc.

- Command: `--grid agent_pilot --agent-config configs/agent_dev.yaml --out runs/m6_pilot`, on flash-lite.
- That's 6 campaigns. Each takes about 8 min of GP time plus about 20–40 min of LLM time; they can run in parallel with `--workers`.
- Pass criteria:
  1. all 6 campaigns finish and none is capped; fallback rounds are counted;
  2. 100% of non-safety-net picks cite a hypothesis that was live that round;
  3. cost per campaign is under the cap;
  4. `leak_scan` is clean on the tool logs and the prompts, with no held-out line names;
  5. a rerun from cache reproduces the batches exactly.
- Descriptive only, not the endpoint: hits, distinct hit pairs and lines with hits vs `bo_ucb` on the same seeds from `m4_gp_main`, plus the expected-hits gap per round.
- Then run **one hydrogen calibration campaign** (seed 0, syn) to measure its real cost and confirm that it accepts temperature 0, before the cap for reported runs is set.

## Cost caps (proposed; the pilot replaces the estimates with measured numbers)

**Per-round budget, typical:**

| Calls | Tokens in | Tokens out |
|:--|--:|--:|
| Exploit, explore, select, comparative, assemble, critic: about 7 calls at about 8–15k each | about 70k | |
| Candidate analysis: 5 hypotheses × (3 tool turns + finish), transcript re-sent each turn | about 185k | |
| **Total per round** | **about 255k** | **about 20k** |

That's about 22 calls per round, with a structural maximum of 28. Over a campaign that comes to about 5 M tokens in and 0.4 M out, more if the model spends output tokens on hidden reasoning.

| | flash-lite (dev) | hydrogen (reported) |
|:--|--:|--:|
| Expected per campaign | about $2.50 (up to $3.50 with thinking) | about $10.50 (up to $13.50) |
| **Hard cap per campaign** | **$6** | **$25** |
| Hard cap per round | $0.60, 30 calls, 600k in / 60k out | $2.50, 30 calls, 600k in / 60k out |
| Grid cap | pilot: $40 | M8: about $900–1,100 expected for 4 variants × 2 targets × 10 seeds; cap $2,000 |

- When the round cap is hit, that round falls back to `bo_ucb`. When the campaign cap is hit, every remaining round is `bo_ucb` and the campaign is flagged `capped` and reported separately.
- The caps are a safety net, sized at about 2× the expected cost. The pilot requires that no campaign is capped.
- To cut the M8 cost to about $600, run the three ablations on synergy only, the primary endpoint. Decide this after the pilot.

## Verification

- `uv run pytest -q`: the existing 204 pass, plus the new `tests/test_agent_*.py`. These need no data and no key: toy world plus `FakeLLM`.
- `COMBO_INTEGRATION=1 COMBO_OFFLINE=1 uv run pytest -q tests/test_agent_*.py tests/test_label_access.py tests/test_outcome_guard.py`: real data, `FakeLLM`.
- Step 1 real-data equality: `agent__syn__s0` reveals == `m4_gp_main` `bo_ucb__syn__s0`.
- `python -m combo_agent.eval.leak_scan runs/m6_pilot/runs/*.agent/tool_calls.jsonl --reveals …` exits 0.
- Replay: delete the run outputs, keep the LLM cache, rerun the pilot. The batches are identical, and `llm_calls.jsonl` shows every call came from cache.
- `uv run python -m combo_agent.eval.metrics runs/m6_pilot` produces the report.

## Housekeeping

- Update `known-issues.md` (A5 decision and the tertile consequence, E4, E9, C13, D2–D4 as they close) and the CHANGELOG as each step lands.
