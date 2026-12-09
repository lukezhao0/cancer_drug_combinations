# M6 pilot check (Step 8)

`runs/m8_agent_v3`: 4 of 4 campaigns (seeds [3], variants ['agent', 'agent_no_lit']); 4 finished.

## Verdict

**PASS**

| campaign | 1 finished, not capped | 2 LLM picks cite a hypothesis | 3 spend under the cap | 4 leak scan clean | 6 H8: <= 2 fallbacks, >= 83% of LLM slots | 5 replay identical, 0 live |
|:--|:-:|:-:|:-:|:-:|:-:|:-:|
| agent__inh__s3 | pass | pass | pass | pass | pass | pass |
| agent__syn__s3 | pass | pass | pass | pass | pass | pass |
| agent_no_lit__inh__s3 | pass | pass | pass | pass | pass | pass |
| agent_no_lit__syn__s3 | pass | pass | pass | pass | pass | pass |

## Per campaign

| campaign | rounds | fallbacks (kinds) | LLM picks / slots | capacity | top-up | registered | set aside (refused early) | code set-aside (exhausted / stale) | empty answers | USD (cap) | E[hits] LLM rounds vs bo_ucb |
|:--|--:|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| agent__inh__s3 | 20 | 0  | 150 / 160 (94%) | 158 | 10 | 31 | 0 (0) | 3 / 19 | 9 | 0.85 (6.0) | 198.5 vs 213.2 |
| agent__syn__s3 | 20 | 0  | 146 / 160 (91%) | 160 | 14 | 62 | 0 (0) | 28 / 19 | 3 | 0.90 (6.0) | 129.8 vs 130.9 |
| agent_no_lit__inh__s3 | 20 | 0  | 153 / 160 (96%) | 156 | 7 | 33 | 0 (0) | 0 / 13 | 7 | 0.82 (6.0) | 196.3 vs 202.5 |
| agent_no_lit__syn__s3 | 20 | 0  | 138 / 160 (86%) | 150 | 22 | 53 | 0 (0) | 12 / 32 | 3 | 0.91 (6.0) | 119.5 vs 122.6 |

Cost: mean $0.87, max $0.91 per campaign; total $3.47. Set `caps` in `configs/agent_report.yaml` from these (about 2x the max), and compare the total with the billing console (hidden reasoning tokens).

## Leak scans

- runs/m8_agent_v3/runs/agent__inh__s3.agent: 344 tool calls, 221 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__syn__s3.agent: 349 tool calls, 235 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__inh__s3.agent: 297 tool calls, 211 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__syn__s3.agent: 312 tool calls, 218 prompts: 0 value(s), 0 held-out line mention(s)

## Replay (criterion 5)

| campaign | identical | live requests | replay fallbacks |
|:--|:-:|--:|--:|
| agent__inh__s3 | yes | 0 | 0 |
| agent__syn__s3 | yes | 0 | 0 |
| agent_no_lit__inh__s3 | yes | 0 | 0 |
| agent_no_lit__syn__s3 | yes | 0 | 0 |

## Scores (descriptive only: 3 seeds say nothing about skill; never tune from them)

| campaign | capped3_at_320 (agent / bo_ucb) | confirmed_at_320 (agent / bo_ucb) | hits_at_320 (agent / bo_ucb) |
|:--|--:|--:|--:|
| agent__inh__s3 | 193 / 240 | 61 / 52 | 204 / 250 |
| agent__syn__s3 | 103 / 124 | 32 / 39 | 124 / 148 |
| agent_no_lit__inh__s3 | 188 / 240 | 56 / 52 | 198 / 250 |
| agent_no_lit__syn__s3 | 107 / 124 | 35 / 39 | 122 / 148 |
