# M6 plumbing round (real provider)

agent__syn__s0: 48 paid experiments (3 rounds of 16) after the seed set, at most 5 lines per pair; settings `configs/agent_k0_hydrogen.yaml` with the campaign cap lowered to $5.0. Plumbing only: three rounds say nothing about the agent's quality.

## Verdict

**FAIL**

| criterion | result | detail |
|:--|:--|:--|
| every round ran on the LLM (no fallback to bo_ucb) | pass | 3 of 3 rounds; fallbacks: none |
| calls were logged with tokens and cost | pass | 61 logged calls, $0.7409 |
| leak scan clean | pass | 0 flagged |
| the LLM filled its slots (H8: at least 83%) | FAIL | 33 of 48 LLM slots (69%) |
| replay made 0 live requests | pass | 0 |
| replay reproduced the paid batches | pass | identical |

## Paid run

- folder: `runs/m8_k0_hydrogen_plumbing/runs/agent__syn__s0.agent`
- provider: combo_agent.selectors.agent.llm.AgentLLM, model gemini-4-hydrogen, temperature 0.0, reasoning_effort None
- runner: `done agent__syn__s0 in 1010s: hits syn 7 (strict 7), inh 9`
- wall time: 1010 s for 3 rounds (337 s per round, GP included)
- live provider requests: **61** (response_format: {'json_schema': 17, 'none': 44}; temperature sent: {'0.0': 61}; params: ['max_tokens', 'response_format', 'temperature'])
- fallbacks to bo_ucb: **0**

| round | calls | input tok (new) | input tok (provider-cached) | output tok | USD | unparsable answers | slots model / LLM / top-up | LLM capacity | refused picks |
|--:|--:|--:|--:|--:|--:|--:|:--|--:|--:|
| 1 | 19 | 103,608 | 47,272 | 7,208 | 0.2272 | 0 | 0 / 13 / 3 | 16 | 0 |
| 2 | 20 | 112,671 | 49,946 | 7,908 | 0.2470 | 0 | 0 / 10 / 6 | 16 | 0 |
| 3 | 22 | 129,192 | 62,311 | 6,602 | 0.2667 | 0 | 0 / 10 / 6 | 16 | 0 |

Mean per round: 20.3 calls, 168,333 input tokens (53,176 provider-cached), 7,239 output tokens, $0.2470. Caps per round: 42 calls, 1,000,000 input, 150,000 output tokens, $2.0.
A 20-round campaign at this rate: about **$4.94** (pilot cap $20.0; rounds 1-3 have few hypotheses and short histories, so later rounds may cost more).
LLM picks: 33 of 48 LLM slots (69%; H8 asks at least 83%); the live hypotheses could supply 48 (H67).

| stage | calls | parsed | retries | input tok | output tok |
|:--|--:|--:|--:|--:|--:|
| explore | 3 | 3 | 0 | 45,573 | 3,789 |
| select | 3 | 3 | 0 | 9,425 | 529 |
| analysis | 44 | 44 | 0 | 317,398 | 9,099 |
| comparative | 3 | 3 | 0 | 8,884 | 1,376 |
| assemble | 3 | 3 | 0 | 102,987 | 3,273 |
| critic | 3 | 3 | 0 | 14,345 | 3,024 |
| exploit | 2 | 2 | 0 | 6,388 | 628 |

- events: {'register': 15, 'critic': 3, 'exploit_keep': 6, 'exploit_set_aside': 1}
- hypothesis registrations: {'added': 13, 'invalid': 2}
- observations refused: none
- picks refused, by reason: none
- empty stage answers: none
- tool calls (tool, ok): {('drug_targets_in_line', True): 3, ('find_lines', True): 3, ('gene_expression', True): 1, ('get_drug', True): 2, ('get_history', True): 9, ('query_model', True): 1, ('resolve', True): 24, ('search_literature', True): 14, ('shared_targets', True): 6}
- leak scan: **clean**

## Replay from the cache

- folder: `runs/m8_k0_hydrogen_plumbing/replay/runs/agent__syn__s0.agent`
- provider: combo_agent.selectors.agent.llm.AgentLLM, model gemini-4-hydrogen, temperature 0.0, reasoning_effort None
- runner: `done agent__syn__s0 in 40s: hits syn 7 (strict 7), inh 9`
- wall time: 40 s for 3 rounds (13 s per round, GP included)
- fallbacks to bo_ucb: **0**

| round | calls | input tok (new) | input tok (provider-cached) | output tok | USD | unparsable answers | slots model / LLM / top-up | LLM capacity | refused picks |
|--:|--:|--:|--:|--:|--:|--:|:--|--:|--:|
| 1 | 19 | 103,608 | 47,272 | 7,208 | 0.2272 | 0 | 0 / 13 / 3 | 16 | 0 |
| 2 | 20 | 112,671 | 49,946 | 7,908 | 0.2470 | 0 | 0 / 10 / 6 | 16 | 0 |
| 3 | 22 | 129,192 | 62,311 | 6,602 | 0.2667 | 0 | 0 / 10 / 6 | 16 | 0 |

Mean per round: 20.3 calls, 168,333 input tokens (53,176 provider-cached), 7,239 output tokens, $0.2470. Caps per round: 42 calls, 1,000,000 input, 150,000 output tokens, $2.0.
A 20-round campaign at this rate: about **$4.94** (pilot cap $20.0; rounds 1-3 have few hypotheses and short histories, so later rounds may cost more).
LLM picks: 33 of 48 LLM slots (69%; H8 asks at least 83%); the live hypotheses could supply 48 (H67).

| stage | calls | parsed | retries | input tok | output tok |
|:--|--:|--:|--:|--:|--:|
| explore | 3 | 3 | 0 | 45,573 | 3,789 |
| select | 3 | 3 | 0 | 9,425 | 529 |
| analysis | 44 | 44 | 0 | 317,398 | 9,099 |
| comparative | 3 | 3 | 0 | 8,884 | 1,376 |
| assemble | 3 | 3 | 0 | 102,987 | 3,273 |
| critic | 3 | 3 | 0 | 14,345 | 3,024 |
| exploit | 2 | 2 | 0 | 6,388 | 628 |

- events: {'register': 15, 'critic': 3, 'exploit_keep': 6, 'exploit_set_aside': 1}
- hypothesis registrations: {'added': 13, 'invalid': 2}
- observations refused: none
- picks refused, by reason: none
- empty stage answers: none
- tool calls (tool, ok): {('drug_targets_in_line', True): 3, ('find_lines', True): 3, ('gene_expression', True): 1, ('get_drug', True): 2, ('get_history', True): 9, ('query_model', True): 1, ('resolve', True): 24, ('search_literature', True): 14, ('shared_targets', True): 6}
- leak scan: **clean**

## Replay check (pilot criterion 5)

- live requests during the replay: **0** (must be 0)
- revealed experiments identical to the paid run: **yes**
- replay fallbacks: 0

```
agent__syn__s0.reveals.parquet vs agent__syn__s0.reveals.parquet: IDENTICAL (80 vs 80 reveals)
   rounds file: IDENTICAL on 18 columns (timings ignored)
ALL IDENTICAL
```

## Provider messages

- json_schema rejections / retries logged: 0

Not measured here: whether the provider bills hidden reasoning tokens beyond the reported output tokens. Compare the run's USD with the billing console before setting the pilot caps.

