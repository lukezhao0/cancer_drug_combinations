# M6 plumbing round (real provider)

agent_no_lit__syn__s0: 48 paid experiments (3 rounds of 16) after the seed set, at most 5 lines per pair; settings `configs/agent_pilot.yaml` with the campaign cap lowered to $1.0. Plumbing only: three rounds say nothing about the agent's quality.

## Verdict

**PASS**

| criterion | result | detail |
|:--|:--|:--|
| every round ran on the LLM (no fallback to bo_ucb) | pass | 3 of 3 rounds; fallbacks: none |
| calls were logged with tokens and cost | pass | 38 logged calls, $0.0713 |
| leak scan clean | pass | 0 flagged |
| replay made 0 live requests | pass | 0 |
| replay reproduced the paid batches | pass | identical |

## Paid run

- folder: `runs/m6_plumbing_v3/runs/agent_no_lit__syn__s0.agent`
- provider: combo_agent.selectors.agent.llm.AgentLLM, model gemini-3.5-flash-lite, temperature 0.0, reasoning_effort None
- runner: `done agent_no_lit__syn__s0 in 114s: hits syn 15 (strict 14), inh 10`
- wall time: 114 s for 3 rounds (38 s per round, GP included)
- live provider requests: **39** (response_format: {'json_schema': 19, 'none': 20}; temperature sent: {'0.0': 39}; params: ['max_tokens', 'response_format', 'temperature'])
- fallbacks to bo_ucb: **0**

| round | calls | input tok (new) | input tok (provider-cached) | output tok | USD | unparsable answers | slots model / LLM / top-up | refused picks |
|--:|--:|--:|--:|--:|--:|--:|:--|--:|
| 1 | 7 | 37,455 | 0 | 1,185 | 0.0142 | 0 | 4 / 5 / 7 | 0 |
| 2 | 17 | 90,382 | 2,002 | 3,138 | 0.0351 | 0 | 4 / 9 / 3 | 5 |
| 3 | 14 | 62,766 | 0 | 1,270 | 0.0220 | 0 | 4 / 3 / 9 | 0 |

Mean per round: 12.7 calls, 64,202 input tokens (667 provider-cached), 1,864 output tokens, $0.0238. Caps per round: 40 calls, 600,000 input, 60,000 output tokens, $0.6.
A 20-round campaign at this rate: about **$0.48** (pilot cap $6.0; rounds 1-3 have few hypotheses and short histories, so later rounds may cost more).

| stage | calls | parsed | retries | input tok | output tok |
|:--|--:|--:|--:|--:|--:|
| explore | 3 | 3 | 0 | 40,863 | 1,000 |
| select | 3 | 3 | 0 | 3,297 | 337 |
| analysis | 20 | 20 | 0 | 75,330 | 1,557 |
| comparative | 3 | 3 | 0 | 3,450 | 738 |
| assemble | 3 | 3 | 0 | 44,232 | 1,323 |
| critic | 3 | 3 | 0 | 5,079 | 147 |
| exploit | 2 | 2 | 0 | 3,548 | 234 |
| assemble_repair | 1 | 1 | 0 | 16,806 | 257 |

- events: {'register': 5, 'critic': 3, 'exploit_set_aside': 3, 'repair': 1}
- hypothesis registrations: {'added': 5}
- observations refused: none
- picks refused, by reason: {'first try: its drug pair has no lines left under the per-pair rule': 2, 'h2 already has 6 picks this round': 3}
- empty stage answers: none
- tool calls (tool, ok): {('find_lines', True): 4, ('get_drug', True): 12, ('resolve', False): 1, ('resolve', True): 9}
- leak scan: **clean**

## Replay from the cache

- folder: `runs/m6_plumbing_v3/replay/runs/agent_no_lit__syn__s0.agent`
- provider: combo_agent.selectors.agent.llm.AgentLLM, model gemini-3.5-flash-lite, temperature 0.0, reasoning_effort None
- runner: `done agent_no_lit__syn__s0 in 25s: hits syn 15 (strict 14), inh 10`
- wall time: 25 s for 3 rounds (8 s per round, GP included)
- fallbacks to bo_ucb: **0**

| round | calls | input tok (new) | input tok (provider-cached) | output tok | USD | unparsable answers | slots model / LLM / top-up | refused picks |
|--:|--:|--:|--:|--:|--:|--:|:--|--:|
| 1 | 7 | 37,455 | 0 | 1,185 | 0.0142 | 0 | 4 / 5 / 7 | 0 |
| 2 | 17 | 90,382 | 2,002 | 3,138 | 0.0351 | 0 | 4 / 9 / 3 | 5 |
| 3 | 14 | 62,766 | 0 | 1,270 | 0.0220 | 0 | 4 / 3 / 9 | 0 |

Mean per round: 12.7 calls, 64,202 input tokens (667 provider-cached), 1,864 output tokens, $0.0238. Caps per round: 40 calls, 600,000 input, 60,000 output tokens, $0.6.
A 20-round campaign at this rate: about **$0.48** (pilot cap $6.0; rounds 1-3 have few hypotheses and short histories, so later rounds may cost more).

| stage | calls | parsed | retries | input tok | output tok |
|:--|--:|--:|--:|--:|--:|
| explore | 3 | 3 | 0 | 40,863 | 1,000 |
| select | 3 | 3 | 0 | 3,297 | 337 |
| analysis | 20 | 20 | 0 | 75,330 | 1,557 |
| comparative | 3 | 3 | 0 | 3,450 | 738 |
| assemble | 3 | 3 | 0 | 44,232 | 1,323 |
| critic | 3 | 3 | 0 | 5,079 | 147 |
| exploit | 2 | 2 | 0 | 3,548 | 234 |
| assemble_repair | 1 | 1 | 0 | 16,806 | 257 |

- events: {'register': 5, 'critic': 3, 'exploit_set_aside': 3, 'repair': 1}
- hypothesis registrations: {'added': 5}
- observations refused: none
- picks refused, by reason: {'first try: its drug pair has no lines left under the per-pair rule': 2, 'h2 already has 6 picks this round': 3}
- empty stage answers: none
- tool calls (tool, ok): {('find_lines', True): 4, ('get_drug', True): 12, ('resolve', False): 1, ('resolve', True): 9}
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

