# M6 plumbing round (real provider)

agent_no_lit__syn__s0: 48 paid experiments (3 rounds of 16) after the seed set, at most 5 lines per pair; settings `configs/agent_pilot.yaml` with the campaign cap lowered to $1.0. Plumbing only: three rounds say nothing about the agent's quality.

## Verdict

**PASS**

| criterion | result | detail |
|:--|:--|:--|
| every round ran on the LLM (no fallback to bo_ucb) | pass | 3 of 3 rounds; fallbacks: none |
| calls were logged with tokens and cost | pass | 62 logged calls, $0.1090 |
| leak scan clean | pass | 0 flagged |
| replay made 0 live requests | pass | 0 |
| replay reproduced the paid batches | pass | identical |

## Paid run

- folder: `runs/m6_plumbing_v2/runs/agent_no_lit__syn__s0.agent`
- provider: combo_agent.selectors.agent.llm.AgentLLM, model gemini-3.5-flash-lite, temperature 0.0, reasoning_effort None
- runner: `done agent_no_lit__syn__s0 in 174s: hits syn 10 (strict 10), inh 11`
- wall time: 174 s for 3 rounds (58 s per round, GP included)
- live provider requests: **62** (response_format: {'none': 45, 'json_schema': 17}; temperature sent: {'0.0': 62}; params: ['max_tokens', 'response_format', 'temperature'])
- fallbacks to bo_ucb: **0**

| round | calls | input tok (new) | input tok (provider-cached) | output tok | USD | unparsable answers | slots model / LLM / top-up | refused picks |
|--:|--:|--:|--:|--:|--:|--:|:--|--:|
| 1 | 23 | 101,165 | 8,067 | 3,161 | 0.0389 | 0 | 4 / 9 / 3 | 0 |
| 2 | 17 | 90,813 | 3,998 | 3,084 | 0.0353 | 0 | 4 / 9 / 3 | 7 |
| 3 | 22 | 93,123 | 4,004 | 2,666 | 0.0349 | 0 | 4 / 11 / 1 | 0 |

Mean per round: 20.7 calls, 100,390 input tokens (5,356 provider-cached), 2,970 output tokens, $0.0363. Caps per round: 40 calls, 600,000 input, 60,000 output tokens, $0.6.
A 20-round campaign at this rate: about **$0.73** (pilot cap $6.0; rounds 1-3 have few hypotheses and short histories, so later rounds may cost more).

| stage | calls | parsed | retries | input tok | output tok |
|:--|--:|--:|--:|--:|--:|
| explore | 3 | 3 | 0 | 41,731 | 1,825 |
| select | 3 | 3 | 0 | 4,530 | 321 |
| analysis | 44 | 44 | 0 | 173,970 | 2,837 |
| comparative | 3 | 3 | 0 | 4,006 | 773 |
| assemble | 3 | 3 | 0 | 47,912 | 2,307 |
| critic | 3 | 3 | 0 | 7,042 | 196 |
| exploit | 2 | 2 | 0 | 4,244 | 325 |
| assemble_repair | 1 | 1 | 0 | 17,735 | 327 |

- events: {'register': 9, 'observation_blank': 13, 'critic': 3, 'exploit_keep': 2, 'exploit_set_aside': 3, 'repair': 1}
- hypothesis registrations: {'added': 7, 'invalid': 2}
- observations refused: none
- picks refused, by reason: {'first try: its drug pair has no lines left under the per-pair rule': 4, 'its drug pair has no lines left under the per-pair rule': 3}
- empty stage answers: none
- tool calls (tool, ok): {('find_lines', True): 6, ('gene_expression', True): 1, ('get_drug', True): 22, ('resolve', True): 16}
- leak scan: **clean**

## Replay from the cache

- folder: `runs/m6_plumbing_v2/replay/runs/agent_no_lit__syn__s0.agent`
- provider: combo_agent.selectors.agent.llm.AgentLLM, model gemini-3.5-flash-lite, temperature 0.0, reasoning_effort None
- runner: `done agent_no_lit__syn__s0 in 25s: hits syn 10 (strict 10), inh 11`
- wall time: 25 s for 3 rounds (8 s per round, GP included)
- fallbacks to bo_ucb: **0**

| round | calls | input tok (new) | input tok (provider-cached) | output tok | USD | unparsable answers | slots model / LLM / top-up | refused picks |
|--:|--:|--:|--:|--:|--:|--:|:--|--:|
| 1 | 23 | 101,165 | 8,067 | 3,161 | 0.0389 | 0 | 4 / 9 / 3 | 0 |
| 2 | 17 | 90,813 | 3,998 | 3,084 | 0.0353 | 0 | 4 / 9 / 3 | 7 |
| 3 | 22 | 93,123 | 4,004 | 2,666 | 0.0349 | 0 | 4 / 11 / 1 | 0 |

Mean per round: 20.7 calls, 100,390 input tokens (5,356 provider-cached), 2,970 output tokens, $0.0363. Caps per round: 40 calls, 600,000 input, 60,000 output tokens, $0.6.
A 20-round campaign at this rate: about **$0.73** (pilot cap $6.0; rounds 1-3 have few hypotheses and short histories, so later rounds may cost more).

| stage | calls | parsed | retries | input tok | output tok |
|:--|--:|--:|--:|--:|--:|
| explore | 3 | 3 | 0 | 41,731 | 1,825 |
| select | 3 | 3 | 0 | 4,530 | 321 |
| analysis | 44 | 44 | 0 | 173,970 | 2,837 |
| comparative | 3 | 3 | 0 | 4,006 | 773 |
| assemble | 3 | 3 | 0 | 47,912 | 2,307 |
| critic | 3 | 3 | 0 | 7,042 | 196 |
| exploit | 2 | 2 | 0 | 4,244 | 325 |
| assemble_repair | 1 | 1 | 0 | 17,735 | 327 |

- events: {'register': 9, 'observation_blank': 13, 'critic': 3, 'exploit_keep': 2, 'exploit_set_aside': 3, 'repair': 1}
- hypothesis registrations: {'added': 7, 'invalid': 2}
- observations refused: none
- picks refused, by reason: {'first try: its drug pair has no lines left under the per-pair rule': 4, 'its drug pair has no lines left under the per-pair rule': 3}
- empty stage answers: none
- tool calls (tool, ok): {('find_lines', True): 6, ('gene_expression', True): 1, ('get_drug', True): 22, ('resolve', True): 16}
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

