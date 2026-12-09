# M6 plumbing round (real provider)

agent_no_lit__syn__s0: 48 paid experiments (3 rounds of 16) after the seed set, at most 5 lines per pair; settings `configs/agent_pilot.yaml` with the campaign cap lowered to $1.0. Plumbing only: three rounds say nothing about the agent's quality.

## Verdict

**PASS**

| criterion | result | detail |
|:--|:--|:--|
| every round ran on the LLM (no fallback to bo_ucb) | pass | 3 of 3 rounds; fallbacks: none |
| calls were logged with tokens and cost | pass | 22 logged calls, $0.0402 |
| leak scan clean | pass | 0 flagged |
| replay made 0 live requests | pass | 0 |
| replay reproduced the paid batches | pass | identical |

## Paid run

- folder: `runs/m6_plumbing_low/runs/agent_no_lit__syn__s0.agent`
- provider: combo_agent.selectors.agent.llm.AgentLLM, model gemini-3.5-flash-lite, temperature 0.0, reasoning_effort low
- runner: `done agent_no_lit__syn__s0 in 86s: hits syn 15 (strict 15), inh 12`
- wall time: 86 s for 3 rounds (29 s per round, GP included)
- live provider requests: **23** (response_format: {'json_schema': 14, 'none': 9}; temperature sent: {'0.0': 23}; params: ['max_tokens', 'reasoning_effort', 'response_format', 'temperature'])
- fallbacks to bo_ucb: **0**

| round | calls | input tok (new) | input tok (provider-cached) | output tok | USD | unparsable answers | slots model / LLM / top-up | LLM capacity | refused picks |
|--:|--:|--:|--:|--:|--:|--:|:--|--:|--:|
| 1 | 7 | 36,954 | 0 | 589 | 0.0126 | 0 | 4 / 1 / 11 | 1 | 0 |
| 2 | 8 | 42,517 | 2,007 | 484 | 0.0141 | 0 | 4 / 0 / 12 | 0 | 0 |
| 3 | 7 | 41,313 | 2,002 | 396 | 0.0135 | 0 | 4 / 0 / 12 | 0 | 0 |

Mean per round: 7.3 calls, 41,598 input tokens (1,336 provider-cached), 490 output tokens, $0.0134. Caps per round: 40 calls, 600,000 input, 60,000 output tokens, $0.6.
A 20-round campaign at this rate: about **$0.27** (pilot cap $6.0; rounds 1-3 have few hypotheses and short histories, so later rounds may cost more).
LLM picks: 1 of 36 LLM slots (3%; H8 asks about 83%); the live hypotheses could supply 1 (H67).

| stage | calls | parsed | retries | input tok | output tok |
|:--|--:|--:|--:|--:|--:|
| explore | 3 | 3 | 0 | 40,865 | 261 |
| select | 3 | 3 | 0 | 3,014 | 208 |
| analysis | 8 | 8 | 0 | 34,532 | 780 |
| comparative | 3 | 3 | 0 | 2,972 | 18 |
| assemble | 3 | 3 | 0 | 41,093 | 104 |
| critic | 1 | 1 | 0 | 1,120 | 22 |
| exploit | 1 | 1 | 0 | 1,197 | 76 |

- events: {'register': 1, 'critic': 1, 'exploit_keep': 1, 'empty_answer': 4}
- hypothesis registrations: {'added': 1}
- observations refused: none
- picks refused, by reason: none
- empty stage answers: {'assemble': 2, 'explore': 2}
- tool calls (tool, ok): {('find_lines', True): 3, ('get_drug', True): 6}
- leak scan: **clean**

## Replay from the cache

- folder: `runs/m6_plumbing_low/replay/runs/agent_no_lit__syn__s0.agent`
- provider: combo_agent.selectors.agent.llm.AgentLLM, model gemini-3.5-flash-lite, temperature 0.0, reasoning_effort low
- runner: `done agent_no_lit__syn__s0 in 23s: hits syn 15 (strict 15), inh 12`
- wall time: 23 s for 3 rounds (8 s per round, GP included)
- fallbacks to bo_ucb: **0**

| round | calls | input tok (new) | input tok (provider-cached) | output tok | USD | unparsable answers | slots model / LLM / top-up | LLM capacity | refused picks |
|--:|--:|--:|--:|--:|--:|--:|:--|--:|--:|
| 1 | 7 | 36,954 | 0 | 589 | 0.0126 | 0 | 4 / 1 / 11 | 1 | 0 |
| 2 | 8 | 42,517 | 2,007 | 484 | 0.0141 | 0 | 4 / 0 / 12 | 0 | 0 |
| 3 | 7 | 41,313 | 2,002 | 396 | 0.0135 | 0 | 4 / 0 / 12 | 0 | 0 |

Mean per round: 7.3 calls, 41,598 input tokens (1,336 provider-cached), 490 output tokens, $0.0134. Caps per round: 40 calls, 600,000 input, 60,000 output tokens, $0.6.
A 20-round campaign at this rate: about **$0.27** (pilot cap $6.0; rounds 1-3 have few hypotheses and short histories, so later rounds may cost more).
LLM picks: 1 of 36 LLM slots (3%; H8 asks about 83%); the live hypotheses could supply 1 (H67).

| stage | calls | parsed | retries | input tok | output tok |
|:--|--:|--:|--:|--:|--:|
| explore | 3 | 3 | 0 | 40,865 | 261 |
| select | 3 | 3 | 0 | 3,014 | 208 |
| analysis | 8 | 8 | 0 | 34,532 | 780 |
| comparative | 3 | 3 | 0 | 2,972 | 18 |
| assemble | 3 | 3 | 0 | 41,093 | 104 |
| critic | 1 | 1 | 0 | 1,120 | 22 |
| exploit | 1 | 1 | 0 | 1,197 | 76 |

- events: {'register': 1, 'critic': 1, 'exploit_keep': 1, 'empty_answer': 4}
- hypothesis registrations: {'added': 1}
- observations refused: none
- picks refused, by reason: none
- empty stage answers: {'assemble': 2, 'explore': 2}
- tool calls (tool, ok): {('find_lines', True): 3, ('get_drug', True): 6}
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

