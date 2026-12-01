# What the agent experiments will cost on the Gemini API: a step-by-step walkthrough

> Beginner walkthrough, 2026-11-30. It explains from zero where the money goes when the M6 agent
> runs, estimates the total cost of the full run section by section for each Gemini model we could
> use, and shows what fits in the **$50 of API credit** we actually have. Prices come from the
> Gemini Developer API pricing page as pasted on 2026-11-30 (paid tier, standard rates). **No agent
> has called an LLM yet** (the LLM round, M6 Step 5, isn't built), so every dollar figure here is an
> estimate built from the plan's token counts plus one real measurement (the shortlist size, §4).
> Code paths are relative to the code repo `~/projects/cancer_drug_combinations/`. "In the repo"
> means code that exists (with `file:line`); "PROPOSED" means a sketch that does not exist yet.
> Related: [`m6-implementation-plan.md`](m6-implementation-plan.md) (cost caps section),
> [`synergy-endpoint-explained.md`](synergy-endpoint-explained.md) (why 40 seeds),
> [`sheldon-reference.md`](sheldon-reference.md).
> HTML version: [`api-cost-estimate-explained.html`](api-cost-estimate-explained.html).

## 0. The one-page version

- **Only the agent costs money.** The baselines (`bo_ucb`, `greedy`, `random`, …) run on the
  laptop for free. Every dollar goes to the LLM calls the agent makes while choosing experiments.
- **One campaign is about 440 LLM calls**: about 22 calls in each of 20 rounds. In total it sends
  about **5.1 million tokens in** and gets **0.4–1.0 million tokens out**.
- **Per campaign that costs** $0.67–0.91 on `gemini-2.5-flash-lite`, $2.53–4.03 on
  `gemini-3.5-flash-lite` (our dev model) and **$10.65–15.15 on `gemini-4-hydrogen`** (our
  planned reported model).
- **The full run as decided** (development + pilot on flash-lite, then 80 hydrogen campaigns for
  M8) costs **about $885–1,263**. With the 40 seeds the endpoint experiments say we need, it is
  **$459–657** for the agent alone and **$1,737–2,475** with the three ablations.
- **We have $50.** On the paid tier, hydrogen buys 3–8 campaigns. A 40-seed comparison is
  impossible on hydrogen, even with every saving in this doc.
- **What fits in $50:** shrink each round to about 100k input tokens ("lean", §7), run the
  experiments on `gemini-2.5-flash-lite` (about $0.35 per campaign), and spend the rest on 1–2
  hydrogen campaigns as a showcase. Total about **$43**. Or use the **free tier**, where
  hydrogen and the flash-lite models cost $0. Its rate limits decide whether that's practical.
- **First action:** measure. One 3-round flash-lite run costs about $0.50 and replaces every
  estimate here with real numbers.

## 1. Words you need

| Word | Meaning here |
|:--|:--|
| **LLM** (large language model) | A text model such as Gemini. Our agent sends it text (a *prompt*) and gets text back. |
| **API** (application programming interface) | The paid web service our code calls to use the LLM. Google bills the API per token. |
| **Token** | The unit the LLM reads and writes. About 4 characters of English, or ¾ of a word. Numbers and IDs tokenize worse, about 3–3.5 characters per token. |
| **Input tokens** | Everything we send: instructions, the shortlist, past results, the conversation so far. |
| **Output tokens** | Everything the LLM writes back, **including hidden "thinking" tokens**: reasoning the model does before answering, billed as output even though we never see it. |
| **Per 1M** | Prices are quoted per million tokens. $1.50 per 1M input means 1,000 input tokens cost $0.0015. |
| **Cache (implicit caching)** | If a prompt starts with the same text as a recent prompt, Gemini can reuse its work on that text and bill those tokens at a much lower rate (5–10% of the input price). "Implicit" means Google decides; we can't force a cache hit. |
| **Campaign** | One full simulated discovery run: one strategy, one target, one seed, 320 paid experiments. |
| **Round** | One step of a campaign: the strategy picks 16 experiments, the simulated lab reveals them. 320 ÷ 16 = 20 rounds. |
| **Seed** | Which random set of 32 free starting results a campaign begins from. Same seed = same start for every strategy. |
| **Target** | What counts as success: `syn` (synergy, the drugs help each other) or `inh` (killing, growth inhibition). |
| **GP** (Gaussian process) | Our statistical model. It predicts every untested experiment's outcome with an uncertainty. It runs on the laptop, free. |
| **`bo_ucb`** | The main baseline: always picks the experiments whose optimistic prediction (mean + 2 × uncertainty) is highest. No LLM. |
| **Agent variant / ablation** | A version of the agent with one piece switched off (`agent_no_lit`: no literature search; `agent_single_hyp`: no separate observation memory; `agent_masked`: drug names hidden), to measure what each piece contributes. |
| **Pilot** | The M6 gate: 6 small agent campaigns on the cheap model to prove everything works before spending real money. |
| **M8** | The final milestone: the full grid of campaigns whose numbers go into the report. |
| **Free tier / paid tier** | The same API under two plans. On the free tier some models cost nothing but have tight rate limits, and Google may use the prompts to improve its products. The paid tier bills every token. |
| **Rate limit** | The maximum number of requests per minute (RPM) or per day (RPD) the API accepts. |

## 2. Where the money goes

A campaign repeats the same loop 20 times. Only one box in it calls the LLM.

```diagram: where-money
 seed set (32 free) ──► [ refit GP ] ──► [ AGENT picks 16 ] ──► [ oracle reveals 16 ] ──┐
                         laptop, $0       LLM calls, $$$          laptop, $0            │
                             ▲                                                          │
                             └──────────────────── repeat 20 rounds ────────────────────┘
```

The loop is in the repo: `src/combo_agent/eval/runner.py:187-203`.

```python
# src/combo_agent/eval/runner.py:187-203 (abridged)
model = make_surrogate(surrogate, features, ...).fit(oracle.history())   # GP refit: free
pred = model.predict(cand)                                               # GP predictions: free
ctx = SelectionContext(candidates=cand, history=oracle.history(), model=model, pred=pred, ...)
batch = selector.select(ctx, min(spec.batch_size, oracle.budget_left()), spec.target, rng)  # <- the agent: LLM calls
oracle.run(batch)                                                        # simulated lab: free
```

Today `AgentSelector.select()` doesn't call an LLM yet. It builds the shortlist, logs it, and
returns exactly what `bo_ucb` would pick (`src/combo_agent/selectors/agent/selector.py:63-75`).
Step 5 of the M6 plan replaces that last line with the LLM round. **Every cost below is the cost of
that future LLM round, times 20 rounds, times the number of campaigns.**

> **In plain words.** The baselines are a calculator; the agent is a consultant billed by the word.
> To estimate the bill we count (1) words per meeting, (2) meetings per project, (3) projects, and
> multiply by (4) the consultant's rate. §3–§5 count the words, §6 lists the rates, §8–§9 count the
> projects.

## 3. How one LLM call is billed

Every call reports how many tokens went in, how many came out, and how many inputs were cache hits.
The bill is:

```
cost of one call = (input tokens not cached × input price)
                 + (input tokens from cache × cache price)
                 + (output tokens, thinking included × output price)
                   ÷ 1,000,000
```

SHELDON, the library we borrow the agent's memory and LLM client from, has this formula. It's in the
repo's installed copy:

```python
# .venv/lib/python3.13/site-packages/sheldon/core/llm.py:107-116
def estimate_cost(model: str, usage: Usage) -> float:
    # An unknown model prices at the full-model rate rather than free: ...
    inp, out = PRICING.get(model, (2.50, 15.00))
    return (
        usage.input_tokens * inp
        + usage.cache_read_tokens * inp * 0.1
        + usage.cache_write_tokens * inp * 1.25
        + usage.output_tokens * out
    ) / 1_000_000
```

Two things in it matter for us:

1. **SHELDON's price table (`llm.py:74`) has no Gemini models.** Any Gemini name falls back to
   $2.50 / $15.00 per million, **8× too high for flash-lite**. Our cost caps would fire 8× too
   early. The plan already says we need our own price table (M6 Step 6).
2. **SHELDON bills cache reads at 0.1× input.** Gemini's real ratios are 0.1× for flash-lite
   ($0.03 vs $0.30) and **0.05× for hydrogen** ($0.075 vs $1.50). The M6 plan assumed 0.25×. That
   errs on the safe side, but our table should use the real ratios.

> **Analogy.** Input tokens are the pages you hand the consultant to read; output tokens are the pages
> they write back, including their scratch paper. Writing costs 5–8× more per page than reading.
> A cache hit is handing over a stack they read an hour ago: they only skim it, so it's billed at a
> twentieth of the price.

## 4. Counting tokens in one round

The M6 plan (Step 5) splits a round into stages. Each is one LLM call, except candidate analysis,
which is a short conversation where the LLM may call tools.

| Stage | What the LLM does | Calls | Input tokens (plan) |
|:--|:--|--:|--:|
| Exploit | Updates the status of each tested hypothesis from last round's results | 1 | |
| Explore | Proposes new hypotheses (mechanistic ideas) from results, surprises and the shortlist | 1 | |
| Select | Picks at most 5 hypotheses to work on this round | 1 | |
| Comparative | Proposes experiments that would tell two hypotheses apart | 1 | |
| Assemble | Picks at most 12 experiments by ID from the shortlist | 1 | |
| Critic | Flags redundant or weak picks and revises the list | 1 | |
| *(6–7 single calls, about 8–15k tokens each)* | | **~7** | **~70k** |
| Candidate analysis | For each of 5 hypotheses: up to 3 tool turns (`query_model`, `resolve`, `get_history`, literature) + a finish call | 5 × 4 = **~20** (in parallel) | **~185k** |
| **Total per round** | | **~22–27** | **~255k in, ~20k out** |

### One real measurement: the shortlist is about 6k tokens

The biggest fixed block in the prompts is the **shortlist**: the 300 untested experiments the LLM
chooses from, grouped by drug pair. It exists in the repo
(`src/combo_agent/selectors/agent/shortlist.py:137`), and the Step 2 gate logged it for all 20 rounds
of a real campaign (`runs/m6_step2_gate/runs/agent__syn__s0.agent/shortlist.jsonl`). Rendered the way
`render_shortlist` writes it, one row looks like this:

```
Pair 3: Bortezomib + Vemurafenib
  C017  NCI-H460 (lung): predicted 8 ± 9, P(hit) 45%, ucb
```

Rendering all 20 logged rounds gives **about 22,000 characters per round, about 5.5–6.5k tokens**
(77–123 drug pairs per round). Every prompt that includes the shortlist pays for those 6k tokens.
That matches the plan's "8–15k per call": shortlist + instructions + hypotheses + recent results.

### Why candidate analysis is 73% of the input

In a conversation with tools, **every turn re-sends the whole conversation so far**. The model has no
memory between calls; the transcript *is* its memory.

```diagram: transcript
 turn 1: [instructions + hypothesis + data]                                    ~6k in
 turn 2: [instructions + hypothesis + data][tool result 1]                     ~8k in
 turn 3: [instructions + hypothesis + data][tool result 1][tool result 2]      ~10k in
 finish: [instructions + hypothesis + data][tool result 1][tool result 2][3]   ~13k in
                                                                   one hypothesis ≈ 37k
                                                          × 5 hypotheses ≈ 185k per round
```

So the cost grows faster than the number of turns: 4 turns cost about 37k, not 4 × 6k = 24k. This
is the single biggest lever on the bill (§7).

## 5. From one round to one campaign

```
per round:     255k in,  20k out  (before thinking)
× 20 rounds:   5.1M in,  0.4M out
```

Two things move that number, and we don't know either yet:

- **Thinking tokens.** Models that reason before answering bill that reasoning as output. The plan's
  20k output per round is the visible answers only. We assume thinking can add up to 1.5× more
  (0.4M → 1.0M output per campaign). That's a guess; the pilot will measure it.
- **Cache hits.** If prompts are built so that the long, unchanging part comes first (instructions,
  then the shortlist), later calls in the same round can hit the cache. We assume 0% (pessimistic)
  in the plan scenarios and 50% in the lean scenario.

This gives three scenarios per campaign, used everywhere below:

| Scenario | Input per campaign | Output per campaign | Cache hits | What it represents |
|:--|--:|--:|--:|:--|
| **low** | 5.1M | 0.4M | 0% | The plan exactly as written, no hidden reasoning |
| **high** | 5.1M | 1.0M | 0% | The plan with thinking tokens |
| **lean** | 2.0M | 0.6M | 50% | The cost-cut round of §7 (about 100k input per round), with thinking, prompts ordered for caching |

## 6. The price list

Prices per million tokens, paid tier, standard (not batch), from the pasted pricing page.

| Model | Input | Output (incl. thinking) | Cache read | Free tier? | Notes |
|:--|--:|--:|--:|:--|:--|
| `gemini-2.5-flash-lite` | $0.10 | $0.40 | $0.01 | yes | Oldest and weakest, cheapest by far |
| `gemini-3.1-flash-lite` | $0.25 | $1.50 | $0.025 | yes | |
| `gemini-3.5-flash-lite` | $0.30 | $2.50 | $0.03 | yes | **Our dev model** (`configs/agent_dev.yaml`) |
| `gemini-3-flash-preview` | $0.50 | $3.00 | $0.05 | yes | "Legacy" |
| `gemini-3.8-flash` | $0.75 | $3.75 | $0.075 | yes | **Doubles on Jan 1, 2027** |
| `gemini-4-hydrogen` | $1.50 | $7.50 | $0.075 | **yes** | **Our planned reported model** (`configs/agent_report.yaml`) |
| `gemini-3.1-pro-preview` | $2.00 | $12.00 | $0.20 | no | |
| `gemini-4-neon` | $3.00 | $15.00 | $0.15 | no | |
| `gemini-4-argon`, `gemini-4-carbon` | $4.00 | $20.00 | $0.20 | no | **$2 / $10 until today; doubled from Dec 1, 2026** |

Price traps to avoid:

- Requests to `gemini-2.5-flash` are rerouted to `gemini-3.5-flash-lite` from Dec 1, 2026, and
  billed at its rates.
- **Grounding with Google Search** costs $14 per 1,000 requests after 5,000 free a month. Keep it
  off. Our literature tool searches PubMed directly, which is free.
- The **Batch API** halves the price, but it answers within hours, and each of our rounds needs the
  previous round's answers. With about 7 sequential steps × 20 rounds, a campaign would take weeks.
  The page also has a **Flex** tab whose prices weren't in the paste; worth checking.

## 7. Cost per campaign, per model

Per-campaign cost = tokens (§5) × prices (§6):

```diagram: per-campaign
 2.5 flash-lite   ▏0.67–0.91   (lean 0.35)
 3.1 flash-lite   ▎1.88–2.77   (lean 1.17)
 3.5 flash-lite   ▍2.53–4.03   (lean 1.83)
 3 flash preview  ▌3.75–5.55   (lean 2.35)
 3.8 flash        ▊5.32–7.57   (lean 3.08)
 4 hydrogen       █ 10.65–15.15 (lean 6.08)
 3.1 pro preview  ██ 15.00–22.20 (lean 9.40)
 4 neon           ███ 21.30–30.30 (lean 12.15)
 4 argon / carbon ████ 28.40–40.40 (lean 16.20)
```

| Model | low | high | lean | Campaigns per $50 (low / high / lean) |
|:--|--:|--:|--:|--:|
| `gemini-2.5-flash-lite` | $0.67 | $0.91 | $0.35 | 74 / 54 / 142 |
| `gemini-3.1-flash-lite` | $1.88 | $2.77 | $1.17 | 26 / 18 / 42 |
| `gemini-3.5-flash-lite` | $2.53 | $4.03 | $1.83 | 19 / 12 / 27 |
| `gemini-3-flash-preview` | $3.75 | $5.55 | $2.35 | 13 / 9 / 21 |
| `gemini-3.8-flash` | $5.32 | $7.57 | $3.08 | 9 / 6 / 16 |
| `gemini-4-hydrogen` | $10.65 | $15.15 | $6.08 | 4 / 3 / 8 |
| `gemini-3.1-pro-preview` | $15.00 | $22.20 | $9.40 | 3 / 2 / 5 |
| `gemini-4-neon` | $21.30 | $30.30 | $12.15 | 2 / 1 / 4 |
| `gemini-4-argon` / `carbon` | $28.40 | $40.40 | $16.20 | 1 / 1 / 3 |

The plan's own estimates ($2.50 flash-lite, $10.50 hydrogen) match the **low** column.

### What "lean" means: cutting a round from 255k to about 100k input tokens

All PROPOSED; none of it is built, because the LLM round isn't built. Each cut keeps the design's
stages:

| Cut | Saves (input per round) | Why it's reasonable |
|:--|--:|:--|
| Candidate analysis on **3** hypotheses, not 5 | ~75k | SHELDON's own experiments keep k = 5 but run far fewer rounds than our 20 |
| **2** tool turns + finish, not 3 + finish | ~30k | Each extra turn re-sends the whole transcript (§4) |
| Shortlist (6k) only in Explore and Assemble, not every stage | ~25k | Select, Critic and Exploit need the hypotheses, not 300 rows |
| Summarize tool results before re-sending them | ~25k | Keeps the transcript from growing |
| Fixed text first in every prompt (instructions, then shortlist) | none, but enables 50% cache hits | Gemini caches the *start* of a prompt |
| A thinking budget (cap hidden reasoning per call) | output 1.0M → 0.6M | Output costs 5–8× input |

A further lever, if the team wants it (a design change, so a team decision): run the full hypothesis
loop **every 4th round** and only a light Assemble call (about 25k tokens) in between. That cuts
the lean cost about another 2× (hydrogen about $2.70 per campaign). SHELDON itself runs its loop 4–8
times per task (§11); we run it 20 times.

## 8. What the "full run" is made of

Four sections. Sections A and B use the dev model; C and D use the reported model.

```diagram: sections
 A. Development      ~3 campaign-equivalents   prompt debugging, partial runs        dev model
 B. Pilot (Step 8)    6 campaigns              agent × {syn, inh} × seeds 0–2         dev model
 C. Calibration       1 campaign               agent × syn × seed 0                   reported model
 D. Main grid (M8)   40–160 campaigns          see options D1–D4                       reported model
```

- **A** is an assumption: debugging prompts usually costs a few campaigns' worth of calls (about 60
  rounds). The SHELDON SQLite cache makes repeated identical calls free, so reruns of unchanged
  rounds cost nothing.
- **B** is in the repo as the grid preset `agent_pilot` (code below).
- **C** is one hydrogen campaign to measure its real cost and check it accepts temperature 0 (M6
  plan, Step 8).
- **D** has four options, because two team decisions are still open (the handoff, §8: seed count and
  ablations). See the table after the code.

```python
# src/combo_agent/eval/runner.py:92
"agent_pilot": {"selectors": ("agent",), "targets": TARGETS, "seeds": (0, 1, 2), "mode": "full"},
```

| Option | Campaigns | What it is |
|:--|--:|:--|
| **D1** M8 as designed | 80 | 4 agent variants × 2 targets × 10 seeds (`target_design.md` §11) |
| **D2** 40 seeds, agent only | 40 | `agent` × synergy × 40 seeds |
| **D3** 40 seeds, agent + no-literature | 80 | the smallest grid with one ablation |
| **D4** 40 seeds, all ablations | 160 | 4 variants × synergy × 40 seeds |

```diagram: grid
 D1:  [agent][no_lit][single_hyp][masked] × [syn][inh] × 10 seeds   =  80
 D2:  [agent]                             × [syn]      × 40 seeds   =  40
 D3:  [agent][no_lit]                     × [syn]      × 40 seeds   =  80
 D4:  [agent][no_lit][single_hyp][masked] × [syn]      × 40 seeds   = 160
```

> **In plain words: why 40 seeds and not 10?** Synergy results swing hugely from seed to seed (`bo_ucb`
> scored anywhere from 34 to 238 hits depending only on the starting seed). With 10 seeds, a truly
> 20% better agent would be detected only 30–60% of the time. With 30–40 seeds, about 80%
> (`docs/project-notes/endpoint-experiments.md` §3). So the number of campaigns is fixed by
> statistics before money enters the picture. That's why model price matters so much: the grid
> can't shrink to fit the budget without making the result meaningless.

## 9. Total cost, section by section

### 9.1 Sections A–C on each model

| Model | A. Development (3) | B. Pilot (6) | C. Calibration (1) |
|:--|--:|--:|--:|
| `gemini-2.5-flash-lite` | $2.0–2.7 (lean $1.0) | $4.0–5.5 (lean $2.1) | $0.7–0.9 (lean $0.3) |
| `gemini-3.1-flash-lite` | $5.6–8.3 (lean $3.5) | $11.2–16.6 (lean $7.0) | $1.9–2.8 (lean $1.2) |
| `gemini-3.5-flash-lite` | $7.6–12.1 (lean $5.5) | $15.2–24.2 (lean $11.0) | $2.5–4.0 (lean $1.8) |
| `gemini-4-hydrogen` | $31.9–45.4 (lean $18.2) | $63.9–90.9 (lean $36.5) | $10.6–15.1 (lean $6.1) |

### 9.2 Section D (main grid) on each model

Ranges are low–high (the plan's token counts); the number after "lean" is the cost-cut round.

| Model | D1 (80) | D2 (40) | D3 (80) | D4 (160) |
|:--|--:|--:|--:|--:|
| `gemini-2.5-flash-lite` | $54–73 · lean $28 | $27–36 · lean $14 | $54–73 · lean $28 | $107–146 · lean $56 |
| `gemini-3.1-flash-lite` | $150–222 · lean $94 | $75–111 · lean $47 | $150–222 · lean $94 | $300–444 · lean $188 |
| `gemini-3.5-flash-lite` | $202–322 · lean $146 | $101–161 · lean $73 | $202–322 · lean $146 | $405–645 · lean $293 |
| `gemini-3-flash-preview` | $300–444 · lean $188 | $150–222 · lean $94 | $300–444 · lean $188 | $600–888 · lean $376 |
| `gemini-3.8-flash` | $426–606 · lean $246 | $213–303 · lean $123 | $426–606 · lean $246 | $852–1,212 · lean $492 |
| `gemini-4-hydrogen` | $852–1,212 · lean $486 | $426–606 · lean $243 | $852–1,212 · lean $486 | $1,704–2,424 · lean $972 |
| `gemini-3.1-pro-preview` | $1,200–1,776 · lean $752 | $600–888 · lean $376 | $1,200–1,776 · lean $752 | $2,400–3,552 · lean $1,504 |
| `gemini-4-neon` | $1,704–2,424 · lean $972 | $852–1,212 · lean $486 | $1,704–2,424 · lean $972 | $3,408–4,848 · lean $1,944 |
| `gemini-4-argon` / `carbon` | $2,272–3,232 · lean $1,296 | $1,136–1,616 · lean $648 | $2,272–3,232 · lean $1,296 | $4,544–6,464 · lean $2,592 |

### 9.3 Whole plans, A + B + C + D

| Plan | Sections | Plan tokens (low–high) | Lean | Fits $50? |
|:--|:--|--:|--:|:--|
| **P1 As decided (2026-11-29)** | A+B 3.5 flash-lite; C + D1 hydrogen | **$885–1,263** | $509 | no (18–25×) |
| P2 40 seeds, agent only, hydrogen | A+B 3.5 flash-lite; C + D2 hydrogen | $459–657 | $266 | no |
| P3 40 seeds, all ablations, hydrogen | A+B 3.5 flash-lite; C + D4 hydrogen | $1,737–2,475 | $995 | no |
| P4 Everything on 3.5 flash-lite, D3 | A+B+D3 | $225–359 | $163 | no |
| P5 Everything on 3.1 flash-lite, D2 | A+B+D2 | $92–136 | $58 | no, close |
| **P6 2.5 flash-lite, D3, + 2 hydrogen showcase** | A+B+D3 on 2.5 flash-lite; 2 hydrogen campaigns | $81–111 | **$43** | **yes, lean only** |
| P7 Everything on 2.5 flash-lite, D4 | A+B+D4 | $113–154 | $59 | no, close |
| **P8 Free tier** (hydrogen or flash-lite) | anything | $0 | $0 | yes, if rate limits allow |

```diagram: fit
 campaigns $50 buys (lean)  vs  campaigns needed
 2.5 flash-lite  142 ████████████████████████████
 3.1 flash-lite   42 ████████
 3.5 flash-lite   27 █████
 3.8 flash        16 ███
 4 hydrogen        8 █▌
 needed: 40 (D2) · 80 (D3) · 160 (D4), plus 9–10 for A–C
```

## 10. What we can do with $50

Here's the reasoning, step by step:

1. **The grid size is fixed by statistics** (§8): at least 40 synergy campaigns, ideally 80 for one
   ablation.
2. **So the price per campaign must be at most $50 ÷ ~90 ≈ $0.55.** Only `gemini-2.5-flash-lite`
   with lean rounds ($0.35) gets there. Hydrogen, even lean and with the full loop every 4th round
   (about $2.70), would need about $110 for D2 alone.
3. **So on the paid tier, the reported comparison runs on a cheap model.** That's a legitimate design:
   the research question is "does an LLM reasoning layer on top of the GP find more synergy than
   the GP alone?", and the comparison against `bo_ucb` is just as valid with a small model. Report the
   model choice as a budget-driven limitation.
4. **Hydrogen becomes a showcase, not the endpoint:** 1–2 campaigns, reported as descriptive ("here
   is what a stronger model does on seeds 0–1"), never as a statistical claim.
5. **Unless the free tier works.** Hydrogen and every flash-lite are listed as free of charge on the
   free tier. A campaign is about 440 requests (lean: about 300). If the free daily request limit
   allows even 3–5 campaigns a day, the whole hydrogen plan (P2) could run in 2–3 weeks for $0, with
   the $50 as a reserve. Check the limits in AI Studio; they aren't on the pricing page.

```diagram: decision
 Free-tier rate limits allow ≥ 3 campaigns/day?
   ├─ yes ─► run P2/P3 on hydrogen, free tier ($0); keep the $50 for overflow
   └─ no  ─► P6: lean rounds, 2.5 flash-lite for A, B, D3 (~$31) + 2 hydrogen showcase (~$12) ≈ $43
```

Free-tier trade-offs, in plain words:

- **Data use.** Google may use free-tier prompts to improve its products. Our prompts contain only
  public NCI-ALMANAC and DepMap data and drug names, nothing private. Still, check the course's
  rules.
- **A separate project.** Turning on billing moves a whole Google Cloud project to the paid tier. Keep
  one project (and API key) with billing off for free runs, and one with billing on for paid runs.
- **Throughput.** Rate limits cap how fast campaigns run, not how good they are. A campaign that's
  throttled just takes longer; the SHELDON retry settings (`SHELDON_RETRY_ATTEMPTS`,
  `SHELDON_RETRY_BASE`) already handle "too many requests" errors.

### The recommended $50 budget (P6, lean)

| Line | Model | Campaigns | Estimate |
|:--|:--|--:|--:|
| 0. Measurement run (3 rounds) | 3.5 flash-lite | 0.15 | $0.40–0.60 |
| A. Development | 2.5 flash-lite | ~3 | $1.0 |
| B. Pilot | 2.5 flash-lite | 6 | $2.1 |
| D3. agent + agent_no_lit × syn × 40 seeds | 2.5 flash-lite | 80 | $28 |
| Showcase | hydrogen | 2 | $12.2 |
| **Total** | | | **≈ $44** |
| Reserve | | | ≈ $6 (≈ 14%) |

If the measured cost comes back higher than lean, drop the showcase first, then the ablation (D3 →
D2 saves $14).

## 11. What SHELDON did

SHELDON is the hypothesis-and-observation reasoning method our agent's memory is borrowed from
(arXiv:2610.18025, Stanford OVAL; the pinned code is described in
[`sheldon-reference.md`](sheldon-reference.md)).

| | SHELDON paper | Our plan |
|:--|:--|:--|
| Model | GPT-5.6-terra at high reasoning effort for every method; GPT-5.6-luna (cheaper) for writing code | flash-lite (dev), hydrogen (reported) |
| Budget per task | $2.50 (ARC-AGI-2), $10 (DiagnosisArena), $15 (systems tasks), **$40 (molecule optimization with up to 1,000 docking calls, our closest analog)** | $6 (dev) / $25 (reported) cap per campaign |
| Loop length | at most 8 rounds; library defaults 4 rounds, 40 calls, $1 per task (`sheldon/core/budget.py:21-27`) | **20 rounds, ~440 calls** per campaign |
| Number of tasks | a handful per benchmark | 40–160 campaigns |
| Small vs large model | **not studied**: no evidence about whether its gains hold on a small model | |
| Cost-efficiency | costs more than ReAct or Codex to reach its best answer (e.g. $9.84 vs $0.30), but reaches better answers; on some tasks it gets near its final score within $1–1.30 | |

Two lessons for us:

- **Our per-campaign spend on hydrogen (about $11) is normal by SHELDON's standards.** The problem
  is how many campaigns we need, not the price of one.
- **Running on flash-lite is new territory**, not a replication. If the agent still beats `bo_ucb`
  with a small model, that's a finding; if it doesn't, the hydrogen showcase shows whether model
  size was the reason.

SHELDON's `Budget` object is what our cost caps will reuse, one budget per campaign and a fresh one
per round (in the repo's installed copy):

```python
# .venv/lib/python3.13/site-packages/sheldon/core/budget.py:21-27, 58-59, 102
class Budget:
    max_rounds: int | None = 4
    max_calls: int | None = 40
    max_output_tokens: int | None = None
    max_usd: float | None = 1.0
    ...
        if self.max_usd is not None and self.spent.cost_usd >= self.max_usd:
            return f"max_usd={self.max_usd}"
    ...
    def fresh(self) -> Budget:   # a copy with spending reset: one per round
```

## 12. The cost guards in our code, and what must change

Today's caps are in the repo, recorded but not yet enforced (no LLM calls exist):

```python
# src/combo_agent/selectors/agent/config.py:41-51
class CostCaps(BaseModel):
    """Spending limits. When a round cap is reached, that round falls back to `bo_ucb`; when the
    campaign cap is reached, every remaining round does (the campaign is then flagged `capped`)."""
    usd_campaign: float = Field(6.0, gt=0)
    usd_round: float = Field(0.60, gt=0)
    calls_round: int = Field(30, ge=1)
    input_tokens_round: int = Field(600_000, ge=1)
    output_tokens_round: int = Field(60_000, ge=1)
```

`configs/agent_report.yaml` raises `usd_campaign` to $25. Under a $50 total, both are wrong:

- **The pilot cap ($40) is 80% of all our money.** One run can spend most of the credit before
  anyone looks.
- **Caps are per campaign, never per project.** Nothing stops 10 campaigns from each spending
  "only" $6.
- **The fallback hides overspending.** When a cap hits, the round silently becomes `bo_ucb`. That
  protects the money, but a capped agent campaign isn't an agent result; it must be counted and
  reported (the plan already flags `capped`).

PROPOSED: a persistent ledger shared by every run, checked before every call.

```python
# PROPOSED: src/combo_agent/selectors/agent/llm.py (Step 6)
PRICES = {  # $ per 1M tokens: input, output, cache read  (pricing page, 2026-11-30)
    "gemini-2.5-flash-lite": (0.10, 0.40, 0.01),
    "gemini-3.5-flash-lite": (0.30, 2.50, 0.03),
    "gemini-4-hydrogen":     (1.50, 7.50, 0.075),
}

def call_cost(model, usage) -> float:
    inp, out, cached = PRICES[model]          # unknown model -> KeyError, never a silent guess
    fresh_in = usage.input_tokens - usage.cache_read_tokens
    return (fresh_in * inp + usage.cache_read_tokens * cached + usage.output_tokens * out) / 1e6

class Ledger:
    """Total spend across ALL runs, in one append-only file (e.g. ~/.combo_agent/spend.jsonl)."""
    def __init__(self, path, hard_stop_usd=45.0): ...
    def check(self):                          # before every call
        if self.total() >= self.hard_stop_usd:
            raise BudgetExceeded(f"project spend {self.total():.2f} >= {self.hard_stop_usd}")
    def record(self, run_id, round_, stage, model, usage): ...   # after every call
```

And caps sized from the budget, not from the plan's estimates: for P6, about $1 per campaign on
2.5 flash-lite (3× lean), $10 for a hydrogen showcase campaign, and a $45 project hard stop.

## 13. Replace these estimates with one measurement

Every number above rests on the plan's 255k tokens per round. A short real run settles it. PROPOSED,
once Step 5 exists:

```bash
# 3 rounds of ONE campaign (syn, seed 0) on the dev model: ~66 calls, about $0.40-0.60
uv run python -m combo_agent.eval.runner --grid agent_pilot --agent-config configs/agent_dev.yaml \
    --targets syn --seeds 0 --out runs/cost_probe --budget 48     # 48 = 3 rounds × 16
# then sum tokens and cost by stage from llm_calls.jsonl (Step 6 writes it)
```

What to read off it, per stage: input tokens, output tokens (and how much was thinking), cache-hit
share, calls. Multiply by 20 rounds and you have the real per-campaign cost for every model in §6,
because token counts barely depend on which Gemini model reads them (thinking tokens are the
exception: re-measure on hydrogen with the calibration campaign).

## 14. Caveats

- **All dollar figures are estimates**: the plan's token counts × list prices. Only the shortlist
  size (§4) is measured. Thinking tokens and cache hit rates are guesses.
- **The "development = 3 campaigns" line is an assumption.** Prompt debugging can cost more. The
  SHELDON cache makes identical reruns free, but every prompt edit makes fresh calls.
- **Prices change.** Argon/Carbon doubled today; 3.8 Flash doubles on Jan 1, 2027. Hydrogen and
  3.5 flash-lite have no announced change. Re-check before a large run.
- **Free-tier rate limits aren't on the pricing page**, and Google can change them.
- **Model quality isn't priced in.** A cheaper model may reason worse. The fallback (`bo_ucb` fills
  the batch when the LLM fails) protects the campaign, but a weak model may simply match `bo_ucb`.
  That's a result, not a failure, but it's a different headline.
- The SHELDON paper details come from its HTML version; its cost appendix wasn't readable, so the
  paper may report cost figures not shown here.
