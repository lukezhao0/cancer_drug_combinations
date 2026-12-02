# M6 plumbing round (real provider)

agent_no_lit__syn__s0: 48 paid experiments (3 rounds of 16) after the seed set, at most 5 lines per pair; settings `configs/agent_pilot.yaml` with the campaign cap lowered to $1.0. Plumbing only: three rounds say nothing about the agent's quality.

## Verdict

**PASS**

| criterion | result | detail |
|:--|:--|:--|
| every round ran on the LLM (no fallback to bo_ucb) | pass | 3 of 3 rounds; fallbacks: none |
| calls were logged with tokens and cost | pass | 46 logged calls, $0.0849 |
| leak scan clean | pass | 0 flagged |
| replay made 0 live requests | pass | 0 |
| replay reproduced the paid batches | pass | identical |

## Paid run

- folder: `runs/m6_plumbing_v4/runs/agent_no_lit__syn__s0.agent`
- provider: combo_agent.selectors.agent.llm.AgentLLM, model gemini-3.5-flash-lite, temperature 0.0, reasoning_effort None
- runner: `done agent_no_lit__syn__s0 in 141s: hits syn 15 (strict 15), inh 9`
- wall time: 141 s for 3 rounds (47 s per round, GP included)
- live provider requests: **48** (response_format: {'json_schema': 18, 'none': 30}; temperature sent: {'0.0': 48}; params: ['max_tokens', 'response_format', 'temperature'])
- fallbacks to bo_ucb: **0**

| round | calls | input tok (new) | input tok (provider-cached) | output tok | USD | unparsable answers | slots model / LLM / top-up | LLM capacity | refused picks |
|--:|--:|--:|--:|--:|--:|--:|:--|--:|--:|
| 1 | 13 | 64,255 | 0 | 2,105 | 0.0245 | 0 | 4 / 10 / 2 | 10 | 0 |
| 2 | 14 | 65,271 | 6,036 | 2,167 | 0.0255 | 0 | 4 / 10 / 2 | 12 | 0 |
| 3 | 19 | 93,912 | 8,027 | 2,450 | 0.0349 | 0 | 4 / 12 / 0 | 12 | 1 |

Mean per round: 15.3 calls, 79,167 input tokens (4,688 provider-cached), 2,241 output tokens, $0.0283. Caps per round: 40 calls, 600,000 input, 60,000 output tokens, $0.6.
A 20-round campaign at this rate: about **$0.57** (pilot cap $6.0; rounds 1-3 have few hypotheses and short histories, so later rounds may cost more).
LLM picks: 32 of 36 LLM slots (89%; H8 asks about 83%); the live hypotheses could supply 34 (H67).

| stage | calls | parsed | retries | input tok | output tok |
|:--|--:|--:|--:|--:|--:|
| explore | 3 | 3 | 0 | 40,729 | 1,256 |
| select | 3 | 3 | 0 | 3,558 | 299 |
| analysis | 28 | 28 | 0 | 117,854 | 1,730 |
| comparative | 3 | 3 | 0 | 3,707 | 724 |
| assemble | 3 | 3 | 0 | 45,308 | 2,268 |
| critic | 3 | 3 | 0 | 6,440 | 45 |
| exploit | 2 | 2 | 0 | 4,223 | 321 |
| assemble_repair | 1 | 1 | 0 | 15,682 | 79 |

- events: {'register': 6, 'critic': 3, 'exploit_set_aside': 3, 'exploit_keep': 1, 'repair': 1}
- hypothesis registrations: {'added': 6}
- observations refused: none
- picks refused, by reason: {'first try: h3 already has 6 picks this round': 1}
- empty stage answers: none
- tool calls (tool, ok): {('find_lines', True): 4, ('get_drug', True): 13, ('get_history', True): 1, ('resolve', True): 12}
- leak scan: **clean**

## Replay from the cache

- folder: `runs/m6_plumbing_v4/replay/runs/agent_no_lit__syn__s0.agent`
- provider: combo_agent.selectors.agent.llm.AgentLLM, model gemini-3.5-flash-lite, temperature 0.0, reasoning_effort None
- runner: `done agent_no_lit__syn__s0 in 25s: hits syn 15 (strict 15), inh 9`
- wall time: 25 s for 3 rounds (8 s per round, GP included)
- fallbacks to bo_ucb: **0**

| round | calls | input tok (new) | input tok (provider-cached) | output tok | USD | unparsable answers | slots model / LLM / top-up | LLM capacity | refused picks |
|--:|--:|--:|--:|--:|--:|--:|:--|--:|--:|
| 1 | 13 | 64,255 | 0 | 2,105 | 0.0245 | 0 | 4 / 10 / 2 | 10 | 0 |
| 2 | 14 | 65,271 | 6,036 | 2,167 | 0.0255 | 0 | 4 / 10 / 2 | 12 | 0 |
| 3 | 19 | 93,912 | 8,027 | 2,450 | 0.0349 | 0 | 4 / 12 / 0 | 12 | 1 |

Mean per round: 15.3 calls, 79,167 input tokens (4,688 provider-cached), 2,241 output tokens, $0.0283. Caps per round: 40 calls, 600,000 input, 60,000 output tokens, $0.6.
A 20-round campaign at this rate: about **$0.57** (pilot cap $6.0; rounds 1-3 have few hypotheses and short histories, so later rounds may cost more).
LLM picks: 32 of 36 LLM slots (89%; H8 asks about 83%); the live hypotheses could supply 34 (H67).

| stage | calls | parsed | retries | input tok | output tok |
|:--|--:|--:|--:|--:|--:|
| explore | 3 | 3 | 0 | 40,729 | 1,256 |
| select | 3 | 3 | 0 | 3,558 | 299 |
| analysis | 28 | 28 | 0 | 117,854 | 1,730 |
| comparative | 3 | 3 | 0 | 3,707 | 724 |
| assemble | 3 | 3 | 0 | 45,308 | 2,268 |
| critic | 3 | 3 | 0 | 6,440 | 45 |
| exploit | 2 | 2 | 0 | 4,223 | 321 |
| assemble_repair | 1 | 1 | 0 | 15,682 | 79 |

- events: {'register': 6, 'critic': 3, 'exploit_set_aside': 3, 'exploit_keep': 1, 'repair': 1}
- hypothesis registrations: {'added': 6}
- observations refused: none
- picks refused, by reason: {'first try: h3 already has 6 picks this round': 1}
- empty stage answers: none
- tool calls (tool, ok): {('find_lines', True): 4, ('get_drug', True): 13, ('get_history', True): 1, ('resolve', True): 12}
- leak scan: **clean**

## Replay check (pilot criterion 5)

- live requests during the replay: **0** (must be 0)
- revealed experiments identical to the paid run: **yes**
- replay fallbacks: 0

```
agent_no_lit__syn__s0.reveals.parquet vs agent_no_lit__syn__s0.reveals.parquet: IDENTICAL (80 vs 80 reveals)
   rounds file: IDENTICAL on 18 columns (timings ignored)
ALL IDENTICAL
```

## Provider messages

- json_schema rejections / retries logged: 0

Not measured here: whether the provider bills hidden reasoning tokens beyond the reported output tokens. Compare the run's USD with the billing console before setting the pilot caps.

