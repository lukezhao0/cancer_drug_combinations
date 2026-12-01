# M6 plumbing round (real provider)

agent_no_lit__syn__s0: 48 paid experiments (3 rounds of 16) after the seed set, at most 5 lines per pair; settings `configs/agent_pilot.yaml` with the campaign cap lowered to $1.0. Plumbing only: three rounds say nothing about the agent's quality.

## Verdict

**PASS**

| criterion | result | detail |
|:--|:--|:--|
| every round ran on the LLM (no fallback to bo_ucb) | pass | 3 of 3 rounds; fallbacks: none |
| calls were logged with tokens and cost | pass | 73 logged calls, $0.1273 |
| leak scan clean | pass | 0 flagged |
| replay made 0 live requests | pass | 0 |
| replay reproduced the paid batches | pass | identical |

## Paid run

- folder: `runs/m6_plumbing/runs/agent_no_lit__syn__s0.agent`
- provider: combo_agent.selectors.agent.llm.AgentLLM, model gemini-3.5-flash-lite, temperature 0.0, reasoning_effort None
- runner: `done agent_no_lit__syn__s0 in 218s: hits syn 14 (strict 14), inh 11`
- wall time: 218 s for 3 rounds (73 s per round, GP included)
- live provider requests: **76** (response_format: {'json_schema': 16, 'none': 60}; temperature sent: {'0.0': 76}; params: ['max_tokens', 'response_format', 'temperature'])
- fallbacks to bo_ucb: **0**

| round | calls | input tok (new) | input tok (provider-cached) | output tok | USD | unparsable answers | slots model / LLM / top-up | refused picks |
|--:|--:|--:|--:|--:|--:|--:|:--|--:|
| 1 | 25 | 111,319 | 8,043 | 3,574 | 0.0429 | 0 | 4 / 10 / 2 | 0 |
| 2 | 24 | 106,522 | 4,028 | 3,513 | 0.0410 | 0 | 4 / 0 / 12 | 12 |
| 3 | 24 | 114,075 | 4,012 | 3,539 | 0.0434 | 0 | 4 / 10 / 2 | 2 |

Mean per round: 24.3 calls, 116,000 input tokens (5,361 provider-cached), 3,542 output tokens, $0.0424. Caps per round: 40 calls, 600,000 input, 60,000 output tokens, $0.6.
A 20-round campaign at this rate: about **$0.85** (pilot cap $6.0; rounds 1-3 have few hypotheses and short histories, so later rounds may cost more).

| stage | calls | parsed | retries | input tok | output tok |
|:--|--:|--:|--:|--:|--:|
| explore | 3 | 3 | 0 | 43,097 | 1,775 |
| select | 3 | 3 | 0 | 5,939 | 312 |
| analysis | 57 | 57 | 0 | 225,882 | 4,081 |
| comparative | 3 | 3 | 0 | 4,325 | 1,104 |
| assemble | 3 | 3 | 0 | 56,864 | 2,468 |
| critic | 2 | 2 | 0 | 5,639 | 301 |
| exploit | 1 | 1 | 0 | 2,469 | 238 |
| analysis_recovery | 1 | 1 | 0 | 3,784 | 347 |

- events: {'register': 9, 'observation_refused': 15, 'critic': 2, 'exploit_set_aside': 1, 'exploit_keep': 3}
- hypothesis registrations: {'added': 9}
- observations refused: {'empty observation': 14, 'a database observation needs a successful call to a drug or cell-line tool (drug_targets_in_line, find_lines, gene_expression, get_cell, get_drug, shared_targets) in the same analysis': 1}
- picks refused, by reason: {'its drug pair is not in the scope of h8': 1, 'its drug pair is not in the scope of h5': 3, 'already in the batch': 4, 'its drug pair is not in the scope of h2': 6}
- empty stage answers: none
- tool calls (tool, ok): {('find_lines', True): 9, ('get_drug', True): 25, ('get_history', True): 2, ('query_model', True): 1, ('resolve', False): 4, ('resolve', True): 18}
- leak scan: **clean**

## Replay from the cache

- folder: `runs/m6_plumbing/replay/runs/agent_no_lit__syn__s0.agent`
- provider: combo_agent.selectors.agent.llm.AgentLLM, model gemini-3.5-flash-lite, temperature 0.0, reasoning_effort None
- runner: `done agent_no_lit__syn__s0 in 23s: hits syn 14 (strict 14), inh 11`
- wall time: 23 s for 3 rounds (8 s per round, GP included)
- fallbacks to bo_ucb: **0**

| round | calls | input tok (new) | input tok (provider-cached) | output tok | USD | unparsable answers | slots model / LLM / top-up | refused picks |
|--:|--:|--:|--:|--:|--:|--:|:--|--:|
| 1 | 25 | 111,319 | 8,043 | 3,574 | 0.0429 | 0 | 4 / 10 / 2 | 0 |
| 2 | 24 | 106,522 | 4,028 | 3,513 | 0.0410 | 0 | 4 / 0 / 12 | 12 |
| 3 | 24 | 114,075 | 4,012 | 3,539 | 0.0434 | 0 | 4 / 10 / 2 | 2 |

Mean per round: 24.3 calls, 116,000 input tokens (5,361 provider-cached), 3,542 output tokens, $0.0424. Caps per round: 40 calls, 600,000 input, 60,000 output tokens, $0.6.
A 20-round campaign at this rate: about **$0.85** (pilot cap $6.0; rounds 1-3 have few hypotheses and short histories, so later rounds may cost more).

| stage | calls | parsed | retries | input tok | output tok |
|:--|--:|--:|--:|--:|--:|
| explore | 3 | 3 | 0 | 43,097 | 1,775 |
| select | 3 | 3 | 0 | 5,939 | 312 |
| analysis | 57 | 57 | 0 | 225,882 | 4,081 |
| comparative | 3 | 3 | 0 | 4,325 | 1,104 |
| assemble | 3 | 3 | 0 | 56,864 | 2,468 |
| critic | 2 | 2 | 0 | 5,639 | 301 |
| exploit | 1 | 1 | 0 | 2,469 | 238 |
| analysis_recovery | 1 | 1 | 0 | 3,784 | 347 |

- events: {'register': 9, 'observation_refused': 15, 'critic': 2, 'exploit_set_aside': 1, 'exploit_keep': 3}
- hypothesis registrations: {'added': 9}
- observations refused: {'empty observation': 14, 'a database observation needs a successful call to a drug or cell-line tool (drug_targets_in_line, find_lines, gene_expression, get_cell, get_drug, shared_targets) in the same analysis': 1}
- picks refused, by reason: {'its drug pair is not in the scope of h8': 1, 'its drug pair is not in the scope of h5': 3, 'already in the batch': 4, 'its drug pair is not in the scope of h2': 6}
- empty stage answers: none
- tool calls (tool, ok): {('find_lines', True): 9, ('get_drug', True): 25, ('get_history', True): 2, ('query_model', True): 1, ('resolve', False): 4, ('resolve', True): 18}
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

