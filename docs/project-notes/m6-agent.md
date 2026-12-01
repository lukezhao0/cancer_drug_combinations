# M6: the agent (plan, status and the corrections to apply)

> Status 2026-11-30. Plan approved by the team on 2026-11-29 and reviewed twice.
> Updated 2026-12-01 (afternoon): pre-pilot decisions D-6 to D-13 taken ([`m6-decisions.md`](m6-decisions.md));
> O-13 built (evidence kind must match a tool used); H44–H46 fixed; the first paid calls (the plumbing
> round, `scripts/m6_plumbing.py`) made. Pre-pilot audit: [`audits/m6-audit-2026-12-01c.md`](audits/m6-audit-2026-12-01c.md).
> Updated 2026-12-01 (night, audit 2): an independent review of Steps 5–7 fixed H38–H43 and opened
> H44–H47; options for O-6, H30 and O-10 are built; runner changes H14/H26/H36 are a staged patch
> ([`../HANDOFF-m6.md`](../HANDOFF-m6.md) §9f). Updated 2026-12-01. **Steps 0–4 are built; Step 5 (the LLM round) is built and gated on FakeLLM;
> Steps 6 (safety) and 7 (variants) are built and gated on a scripted provider and FakeLLM** (no
> real call has been made). **Step 8 (the pilot) is a plan**, blocked on the decisions and checks in
> [`../HANDOFF-m6.md`](../HANDOFF-m6.md) §9c. In `mode: ucb`
> the agent still picks exactly what `bo_ucb` picks. **The endpoint is decided (2026-11-30):**
> `capped3`, then confirmed hit pairs, then all hits; at most 5 lines per drug pair for every
> strategy; 10 seeds and flash-lite for now. That adds Step 3b (build the rule, rerun the baselines)
> before Step 5. Decisions, deferred items and open questions: [`m6-decisions.md`](m6-decisions.md). Handoff and next steps:
> [`../HANDOFF-m6.md`](../HANDOFF-m6.md). Issue IDs (A1, E4, H3, …) refer to
> [`known-issues.md`](known-issues.md).

## 1. What the agent is

The agent is one more `Selector` (`selectors/base.py`). Each round, the GP scores the candidates,
the LLM reasons about mechanisms, and the LLM picks most of the batch of 16 from candidates the GP
has scored. **The LLM never outputs numbers**; it picks by issued ID. The aim is to beat `bo_ucb` (under the
same 5-lines-per-pair rule) on synergy `capped3` at 320 (design §11).

**Decisions already made (team, 2026-11-29):**
- batch 16, budget 320, seed set 32 (accepted for now; see [`open-parameters.md`](open-parameters.md));
- Steps 1–8 in the order below;
- SHELDON is used as a library (State, LLM, FakeLLM, Budget, prompt format); our runner is the loop;
- ~~`gemini-4-hydrogen` for reported results~~ → **`gemini-3.5-flash-lite` for development and full runs, for now** (2026-11-30; a stronger model is flagged for later, [`m6-decisions.md`](m6-decisions.md) F-2); cost caps as in §5;
- held-out lines are hidden from the agent (A5);
- the M6 gate pilot runs on our NCI-ALMANAC pool, not on OncoPolyPharmacology (deferred in M1; it
  has no Bliss or CSS); recorded in design §12.

**Decisions of 2026-11-30** (details in [`m6-decisions.md`](m6-decisions.md)):
- scores in order: `capped3` (primary), confirmed hit pairs, all hits;
- game rule: at most 5 cell lines per drug pair for every strategy, seed set included;
- 10 seeds for now (30–40 flagged for later, H9);
- kernel unchanged.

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
  assemble.py    IssuedIds re-export; pick validation (incl. scope, H25), the
                 bo_ucb top-up continued from the picks made (H7)                   in the repo (Step 5)
  schemas.py     stage-output schemas (`...V1`, H13), the submit_analysis tool       in the repo (Step 5)
  memory.py      AgentMemory: SHELDON State + domain specs + observation metadata   in the repo (Step 4)
  records.py     HypothesisDraft/Spec, Prediction, Pick, Verdict, ObsMeta           in the repo (Step 4;
                 stage output schemas                                               planned, Step 5)
  verdicts.py    code verdicts: absolute (seed-set median, H2) and residual (H11)   in the repo (Step 4)
  llm.py         own price table, CostMeter                                         in the repo (Step 5)
                 AgentLLM / AgentBackend (temperature 0, schema hash in cache key),
                 build_llm, cache_path                                              in the repo (Step 6)
  round.py       exploit, explore, select, candidate analysis, comparative,
                 assemble, critic                                                   in the repo (Step 5)
  masking.py     NameMask, MaskedView (codes at the source), masked_probes           in the repo (Step 7)
  prompts/       system_v1.txt + 7 *_v1.prompt ([system]/[user] Jinja format)       in the repo (Step 5)
src/combo_agent/tools/campaign.py   RoundView, query_model, resolve, get_history, IssuedIds   in the repo
configs/agent_dev.yaml, configs/agent_report.yaml                                       in the repo
tests/test_agent_{skeleton,shortlist,tools,memory}.py                                   in the repo
tests/test_agent_round.py                                                               in the repo (Step 5)
tests/test_agent_{safety,variants}.py                                                   in the repo (Steps 6-7)
src/combo_agent/eval/agent_scan.py  leak scan of an agent run folder: tools + prompts,
                                    mask-aware, unmasked-name check                      in the repo (Steps 6-7)
configs/agent_pilot.yaml            mode: llm for the pilot (do not run before §9c)       in the repo (Step 6)
scripts/verdict_replay.py   the H2/H11 verdict replay on baseline reveals (Step 4 gate)  in the repo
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
| — | **Fix the endpoint** (team decision) | ✅ decided 2026-11-30 ([`m6-decisions.md`](m6-decisions.md)) |
| 3b | The 5-line rule in the lab and every selector; new scores in `eval/metrics.py`; capped baseline grid | 🟨 code built and tested 2026-11-30; the capped grid `runs/m4_gp_cap5` and the skeleton gate against it are to run |
| 4 | Memory: hypotheses and observations on SHELDON's `State` | 🟨 built and unit-gated 2026-11-30; verdict margin and basis provisional until the replay is reviewed (O-6) |
| 5 | The LLM round | 🟨 built and gated on FakeLLM 2026-12-01; prompts provisional until O-6, O-7, O-8 |
| 6 | Safety rules for scored runs | 🟨 built and gated on a scripted provider 2026-12-01; real-provider and real-data checks wait (HANDOFF §9c) |
| 7 | Ablation variants | 🟨 built and gated on FakeLLM 2026-12-01; real-data masked campaign waits for the grid |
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
  `configs/agent_report.yaml` (since 2026-11-30 flash-lite, $6 / $0.60, like the dev file). Caps are proposals until the pilot measures cost.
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

### Step 3b: the 5-line rule, the new scores and the capped baseline grid (code built)

The endpoint is decided (H1; [`m6-decisions.md`](m6-decisions.md)). What was built on 2026-11-30
is listed in [`m6-decisions.md`](m6-decisions.md) §6, in short:

- the oracle enforces at most `max_lines_per_pair` lines per drug pair (seed set included) and leaves
  pairs at the limit out of the candidates;
- every selector keeps each pair within its remaining allowance in a batch;
- the runner's grids and CLI default to 5 (`--max-lines-per-pair`, 0 = off) and refuse to mix rules
  in one folder;
- `eval/metrics.py` reports `capped3`, confirmed pairs and hits, each paired against `bo_ucb`;
- the agent's shortlist and tools respect and state the rule;
- one shared hit rule (`>=`).

**Gates:**
- synthetic (`tests/test_pair_rule.py`): every selector, the agent and the experimental selectors
  stay within the rule; `bo_ucb` and `greedy` under the rule equal the endpoint experiments'
  `bo_ucb_cap5`/`greedy_cap5`.
- real data: `bo_ucb` and `greedy` under the rule reproduce `runs/endpoint_exp/exp5_cap` seed 0
  (see the CHANGELOG for the result).

**Still to run (no API cost):**
1. The capped baseline grid `runs/m4_gp_cap5` (5 selectors × 2 targets × seeds 0–9; about 3 h on 4
   workers). It replaces `runs/m4_gp_main` as the comparator.
2. Then `scripts/m6_gate.sh runs/m6_gate_cap5`: the skeleton agent must equal capped `bo_ucb`.

Commands and monitoring: [`../HANDOFF-m6.md`](../HANDOFF-m6.md) §6.

Steps 4 and 3b touch different files, so Step 4 can start now. Step 5's prompts must state the
scores and the rule, and its assembly must reject picks past a pair's allowance. Its top-up must use
the capped diversity-penalized `bo_ucb` pick (H7).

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

- **H11, residual verdicts.** Also compute each verdict on the residual against the prediction
  saved at pick time (z = (y − μ)/σ, as in `surprises.py`). Otherwise a pick the GP already rated
  likely "supports" any hypothesis that cites it. Log both verdicts.
- `State.add` returns `None` for a statement it already holds: handle it as "already live", not as
  an error.

`snapshot()` (SHELDON's snapshot + specs + metadata) is written every round to
`<run_id>.agent/state_rNN.json`.

**Gate:** JSON round trip identical; cap, cooldown and provisional-can't-refute enforced; invalid
rule rejected; neutral-rate check on `bo_ucb` reveals reported.

**Built 2026-11-30** (`selectors/agent/{records,verdicts,memory}.py`, `tests/test_agent_memory.py`,
`scripts/verdict_replay.py`):

- `HypothesisDraft` (what the LLM proposes) → `AgentMemory.register` → `HypothesisSpec` (frozen).
  Each side of the pair scope is a list of drugs (ID or name) or classes written `target:GENE` (every
  pool drug whose ChEMBL targets include GENE; for a non-protein target its ChEMBL name, so
  `target:DNA` covers the alkylators and platinums; 7 of 122 drugs have no class key and can only be
  named). The sides are expanded to the pool's drug pairs (untested candidates ∪ revealed, so
  pairs at the 5-line limit count) and frozen; more than 30 pairs, or none, is refused.
- A rule is parsed and evaluated on the agent's store view (46 selectable lines); a rule true for
  none or all of the measured lines is refused (it can't separate lines). Mechanistic needs a rule.
- **H6:** every hypothesis with a rule writes one design §9 `Prediction` per pair at registration;
  they are kept in the memory, written in every `state_rNN.json`, and never changed.
- **H2/H11:** `verdicts.verdict` computes both bases for each result of a pick (absolute: hit
  threshold or the **seed-set median**, margin = the GP's noise std; residual: z against the
  prediction saved at pick time, margin `verdict_z`). One relation per (observation, hypothesis)
  fits in SHELDON's `State`, so `verdict_basis` chooses which is filed (default `residual`; `agree`
  = only when both bases give it). Both are kept in `ObsMeta.verdicts`. LLM-facing text shows model
  predictions as integers.
- **H5:** `eligible(round, cooldown, stagnating=False)` only; no `ranked()`. Cap of 20 live
  (registering or reviving past it is refused); 3-round cooldown; a literature verdict of refutes is
  filed as neutral with a note; the LLM may file only literature and database observations; verdicts
  naming unknown hypotheses or relations are dropped with a note (SHELDON drops them silently).
- `State.add` returning `None` → `duplicate` with the existing id and status. Result observations
  carry the round and triplet in their text, since SHELDON folds observations with the same text.
- `single_hyp` (`observation_space=False`): results go to the cited hypothesis' notes only.
- The skeleton agent now builds the memory at round 1, files each surprise as an observation and
  writes `state_rNN.json` every round; picks are unchanged (Step 1 equality tests pass).
- `records.py` and `verdicts.py` are hashed into the agent settings digest.
- New config fields: `max_live_hypotheses`, `cooldown_rounds`, `max_pairs_per_hypothesis`,
  `verdict_z` (1.0), `verdict_basis` (`residual`).

**Left for the Step 4 gate:** review the verdict replay ([`../../artifacts/m6/`](../../artifacts/m6/))
and fix `verdict_z` and `verdict_basis` (O-6) before the Step 5 prompts are frozen; rerun it on
`runs/m4_gp_cap5` when the capped grid has finished; run the skeleton gate under the rule, which also
exercises the memory on real data. Step 5 may start before the grid ends, under the conditions in
[`../HANDOFF-m6.md`](../HANDOFF-m6.md) §9b.

### Step 5: the LLM round

`select()` runs `self._runner.run(self._llm_round(...))` on a persistent `asyncio.Runner` (fact 6);
`close()` shuts the runner and the LLM down.

| Stage | Call | Output schema |
|:--|:--|:--|
| Exploit (rounds ≥ 2) | `complete` | status per tested hypothesis, given the code-computed verdict tallies |
| Explore | `complete` | new hypotheses (+ regions), revivals (only `eligible`) |
| Select | `complete` | ≤ 5 hypothesis IDs |
| Candidate analysis | `converse`, 3 tool calls + the submit turn, the ≤ 5 analyses **one after another** (H3; built so) | observations + verdicts (SHELDON `submit_*` pattern) |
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

- **H12, candidate analysis output.** The `finish` turn carries no tools, so a conversation can end
  without its submit call. Reuse SHELDON's recovery call (`session.py:145-157`) and count it in the
  call budget.
- **H14, `mode: llm`.** Add the mode, and make the pilot refuse `mode: ucb`.
- **The 5-line rule (Step 3b):** prompts state the scores and the rule; assembly rejects picks past
  a pair's remaining capacity.

**Gate:** with `FakeLLM` (SHELDON `llm.py:955`, scripted per stage) a full toy campaign runs end to
end; every non-safety-net pick cites a hypothesis live that round; a scripted broken answer causes
exactly one fallback round; a replay is identical.

**Built 2026-12-01** (`selectors/agent/{round,assemble,schemas,llm}.py`, `prompts/`,
`tests/test_agent_round.py`; see the CHANGELOG):

- `AgentConfig.mode: llm`. Each round: surprises and last round's LLM-pick results filed (both
  verdict bases, with the saved mean, std **and noise std**, P4), the memory written, the shortlist
  built and rendered (IDs issued first, H3), bo_ucb's batch computed; then the stages in the table
  above, the analyses one after another. Comparative requests are resolved to IDs by code (and
  logged as `resolve` calls).
- Assembly: bo_ucb's first `min_model_slots` picks (its greedy pick is sequential, so they are its
  pick of 4), the valid LLM picks, `ucb_topup` (H7). **Added rule (H25):** a pick's drug pair must be
  in the cited hypothesis' frozen scope.
- Failures: one retry per single-call stage, then `StageFailed`; `CapReached` from `CostMeter`; any
  exception. Each → that round is bo_ucb (`fallbacks.jsonl`) and the memory is restored. The LLM and
  the store are resolved outside that net, so a missing provider stops the campaign. An analysis with
  no submit call gets one recovery call with its tool results; no `finish` turn (H12). A failed
  recovery drops that analysis only (H28).
- Logged: `rounds.jsonl` (slots by source, refusals with reasons, expected hits of the batch vs
  bo_ucb's batch under the same GP, LLM-pick sources, spend, events, tools offered),
  `llm_calls.jsonl`, `prompts.jsonl` (full text, for the Step 6 prompt scan), `tool_calls.jsonl`.
- **Gate passed on FakeLLM** (synthetic world, toy store): a toy campaign runs end to end and every
  LLM pick cites a hypothesis live at assembly whose scope covers it; one scripted broken answer →
  exactly one fallback round; a replay is identical (reveals, picks, prompts, tool log); a campaign
  capped every round equals the bo_ucb campaign; the per-pair rule holds.
- **Not built (Step 6 and after the grid):** the provider subclass with temperature 0, `SHELDON_CACHE`,
  the prompt leak scan, the literature backend (H29), the pilot's refusal of `mode: ucb` (H14),
  rounds-left in the prompts (H26). Prompts count as provisional until O-6 (H24, H30), O-7 (H25)
  and O-8 (H28) are decided.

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

- **H13:** hash the prompt templates and the stage schemas into the settings digest; set
  `SHELDON_CACHE` explicitly (outside any `*.agent/` folder).

**Gate:** a rogue agent that opens `labels.parquet` is stopped by the guard; a planted leak is caught
in the tool log and in a prompt; a cache replay of one round sends no calls and gives identical picks.

**Built 2026-12-01** (`selectors/agent/{llm,selector,round}.py`, `eval/agent_scan.py`,
`configs/agent_pilot.yaml`, `tests/test_agent_safety.py`; only agent, tools, eval-scan, config, test
and doc files changed, none a baseline worker imports):

- **Provider** (`llm.py`): `AgentLLM(LLM)` overrides `_request` to put `temperature` (and an optional
  `reasoning_effort`) into every request, so into every cache key (E4); `_cached` adds a hash of the
  schema's JSON to the key (H13); `RecordingCache` records the key of every lookup.
  `AgentBackend(OpenAIBackend)` sends both settings (SHELDON's `_params` drops them). `build_llm`
  refuses a model outside our price table and missing credentials (from `.env`, never written
  anywhere). The cache file: `$COMBO_AGENT_LLM_CACHE`, else `$SHELDON_CACHE`, else
  `<data cache>/llm_cache/agent.db`; refused inside any `*.agent/` folder; recorded in `llm.json`.
  `selector.build_llm` now builds it (the Step 5 refusal is lifted; tests must inject the LLM, rule 10).
- **Call log:** each `llm_calls.jsonl` line now also has the cache key, the template and its hash,
  the model and the temperature.
- **Prompt leak scan** (`eval/agent_scan.py`, new): scans `tool_calls.jsonl` **and** `prompts.jsonl`
  with the reveal-aware exemption and the held-out check; exit 1 if anything is flagged. Run:
  `python -m combo_agent.eval.agent_scan runs/<out>/runs/*.agent`.
- **Label access stops the campaign (H31, found in this step):** an `OutcomeAccessError` inside a
  tool ends the analysis at once and is re-raised by the round and the selector, never turned into a
  bo_ucb round (before, SHELDON's tool loop showed it to the model as tool text and the selector
  would have fallen back).
- **Literature (H29):** variants with literature build `LiteratureSearch.default` (audit log
  `literature_audit.jsonl` in the run folder) outside the fallback net. E1–E3 are still open.
- **Gate passed** (`tests/test_agent_safety.py`, 7): temperature in request, API parameters and cache
  key; an edited schema with the same name misses the cache; the cache path rules; **a cache replay
  of a whole toy campaign sends 0 calls and gives identical reveals, picks, cache keys and spend**;
  **a literature backend that opens `labels.parquet` is refused and stops the campaign** with no
  later stage called; **a value planted in a prompt or a tool output is caught**, a clean run scans
  clean (and its prompts do quote revealed values, so the exemption is doing work); a held-out line
  in a prompt is flagged.
- **Not done (needs the grid to finish, a real call, or the runner):** C13 (oracle refusals logged),
  D2–D4 (runner), the pilot's refusal of `mode: ucb` (H14) and rounds-left (H26), `LeakScanner.add_terms`
  (H36), the literature backend built on real data under the guard, E1–E3, and one real calibration
  call (temperature accepted, schema mode, cost per call).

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

**H15:** the tool schemas' drug example names a real drug (`tools/registry.py:48`); use a neutral
example in masked runs and scan the schemas too.

**Gate:** each variant runs a `FakeLLM` campaign; masked tool logs and prompts contain no synonym
from the drug terms table and no ChEMBL ID; **a value planted in masked output is caught**.

**Built 2026-12-01** (`selectors/agent/masking.py`, `tools/{store,omics,campaign}.py`,
`selectors/agent/{memory,round,selector}.py`, prompts, `tests/test_agent_variants.py`):

- **Masking at the source (H33, rule 11).** `NameMask` gives every drug a code `D001`…, in a fixed
  hash order of the drug IDs (not ChEMBL ID order), written to `mask.json`. `MaskedView` (the
  selectable view with codes) returns the code from `drug_name` and the new `public_drug_id`, resolves
  codes only, does not echo a refused name, and blanks names, source labels, parent IDs, SMILES and
  InChIKeys in its drugs table. The tools now print `store.public_drug_id(...)` / `view.public_pair(...)`
  instead of raw IDs (identity on the normal store, so nothing changes outside masked runs).
  **A first version rewrote names into codes in tool outputs and prompts; it was dropped**, because it
  would also rewrite a name the LLM guessed and so confirm the guess.
- Masked tool schemas use a neutral drug example (H15); the tool definitions offered are written to
  `tools.json`. Prompts say drugs are codes (system and explore templates, `masked`); a refused
  comparative request doesn't quote the typed names.
- **Mask-aware scan (H4):** `eval/agent_scan.py` adds the codes to the scanner's drug terms and
  checks every LLM-facing text (tool outputs, `tools.json`, prompts) for any real name, synonym or
  ChEMBL ID.
- **`agent_single_hyp` fix (H32, found in this step):** it got no feedback (notes never shown, tally
  always 0, exploit never ran). Now its notes are read back, tallied and shown, and exploit reviews them.
- **`agent_no_lit`:** no literature tool offered, and no backend built (tested).
- **Gate passed** (`tests/test_agent_variants.py`, 8): a FakeLLM campaign per variant without a
  fallback; the masked campaign's prompts, tool log and `tools.json` show no real name or ChEMBL ID,
  real names the LLM typed are refused as unknown, and the scan is clean; **a value planted in masked
  output is caught, and the plain scanner misses it**; a real name slipped into a masked prompt is
  flagged.
- **Left:** a masked FakeLLM campaign on the real data (122 drugs, real synonyms) and its scan, after
  the grid; O-10 (literature observations without a retrieved paper, H34) matters for `agent_no_lit`.

### Step 8: the M6 gate, a 3-seed pilot

- Before it starts: confirm the hit definition (H10) and the M7 scoring set (H17), because the
  pilot already registers predictions.
- Command: `--grid agent_pilot --agent-config configs/agent_pilot.yaml --out runs/m6_pilot` on
  (corrected 2026-12-01: `agent_dev.yaml` is `mode: ucb`, which the runner refuses for this grid, H14)
  flash-lite: 6 campaigns, each about 8 min of GP time plus 20–40 min of LLM time.
- Pass criteria:
  1. all 6 finish and none is capped;
  2. 100% of non-safety-net picks cite a hypothesis live that round;
  3. cost per campaign under the cap;
  4. `leak_scan` clean on tool logs and prompts, no held-out line names;
  5. a rerun from cache reproduces the batches exactly;
  6. **(H8, added by the review)** at most 2 of 20 rounds fall back per campaign, and on average at
     least 10 of the 12 LLM slots (at least 83% of the LLM slots if O-12 changes `min_model_slots`) are valid LLM picks in non-fallback rounds; the top-up count is
     reported per round. Without this, criterion 2 holds for an agent that hardly uses the LLM.
- Descriptive only (not the endpoint): the pre-registered score, distinct hit pairs and lines with
  hits vs `bo_ucb` on the same seeds, plus the expected-hits gap per round.
- ~~Then one hydrogen calibration campaign~~ **Dropped 2026-11-30:** full runs use flash-lite for
  now, so the pilot's measured cost sets the caps in `configs/agent_report.yaml`. The calibration
  campaign returns when a stronger model is adopted ([`m6-decisions.md`](m6-decisions.md) F-2).

## 4. Verification commands

```bash
uv run pytest -q                                   # unit: 375 passed, 37 skipped before Step 5 (+18 in test_agent_round.py)
COMBO_INTEGRATION=1 COMBO_OFFLINE=1 uv run pytest -q tests/test_agent_*.py \
  tests/test_label_access.py tests/test_outcome_guard.py        # real data, no key needed
scripts/m6_gate.sh runs/m6_gate                    # skeleton == bo_ucb on real seed 0 (4-13 min)
# once the agent calls tools (Step 5 on): scan its tool log
uv run python -m combo_agent.eval.leak_scan runs/<out>/runs/*.agent/tool_calls.jsonl --reveals-auto --heldout
```

Later (Steps 5–8): a replay check (delete run outputs, keep the LLM cache, rerun: identical batches,
every call from cache) and `uv run python -m combo_agent.eval.metrics runs/m6_pilot`.

## 5. Cost caps (proposed; the pilot replaces the estimates with measured cost)

**Full runs use flash-lite for now (2026-11-30)**, so the hydrogen column is kept for when F-2 is
taken up. At 10 seeds, M8 with 4 agent variants × 2 targets is 80 campaigns: about $200–280
expected, at most $480 at the $6 cap.

Per round, typical: about 7 single calls at 8–15k tokens (about 70k in) plus candidate analysis,
5 hypotheses × (3 tool turns + finish) with the transcript re-sent (about 185k in): **about 255k in
and 20k out per round**, about 22 calls (structural maximum 28). Over a campaign: about 5 M in and
0.4 M out, more if the model spends output tokens on hidden reasoning.

| | flash-lite (dev) | hydrogen (reported) |
|:--|--:|--:|
| Expected per campaign | about $2.50 (up to $3.50 with thinking) | about $10.50 (up to $13.50) |
| **Hard cap per campaign** | **$6** | **$25** |
| Hard cap per round | $0.60, 40 calls (H12), 600k in / 60k out | $2.50, 40 calls, 600k in / 60k out |
| Grid cap | pilot: $40 | M8 at 10 seeds: about $900–1,100 expected for 4 variants × 2 targets; cap $2,000 |

- Round cap hit → that round falls back to `bo_ucb`. Campaign cap hit → every remaining round is
  `bo_ucb`, and the campaign is flagged `capped` and reported separately.
- **Seeds: 10 for now (decided 2026-11-30).** The endpoint experiments suggest 30–40 synergy seeds
  for reported comparisons; that is flagged for later (H9, [`m6-decisions.md`](m6-decisions.md)
  F-1). On flash-lite, 40 seeds × 4 variants × synergy is about $400–560 expected.
- The round's call count can exceed 30 once SHELDON's recovery calls are counted (H12): set
  `calls_round` from the structural maximum.
