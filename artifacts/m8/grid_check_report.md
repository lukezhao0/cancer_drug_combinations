# M6 pilot check (Step 8)

`runs/m8_agent_v3`: 80 of 80 campaigns.

## Verdict

**FAIL** (criterion 5 not checked: rerun with `--replay`)

| campaign | 1 finished, not capped | 2 LLM picks cite a hypothesis | 3 spend under the cap | 4 leak scan clean | 6 H8: <= 2 fallbacks, >= 83% of LLM slots |
|:--|:-:|:-:|:-:|:-:|:-:|
| agent__inh__s0 | pass | pass | pass | pass | pass |
| agent__inh__s1 | pass | pass | pass | pass | pass |
| agent__inh__s2 | pass | pass | pass | pass | pass |
| agent__inh__s3 | pass | pass | pass | pass | pass |
| agent__inh__s4 | pass | pass | pass | pass | pass |
| agent__inh__s5 | pass | pass | pass | pass | pass |
| agent__inh__s6 | pass | pass | pass | pass | pass |
| agent__inh__s7 | pass | pass | pass | pass | pass |
| agent__inh__s8 | pass | pass | pass | pass | pass |
| agent__inh__s9 | pass | pass | pass | pass | pass |
| agent__syn__s0 | pass | pass | pass | pass | pass |
| agent__syn__s1 | pass | pass | pass | pass | pass |
| agent__syn__s2 | pass | pass | pass | pass | pass |
| agent__syn__s3 | pass | pass | pass | pass | pass |
| agent__syn__s4 | pass | pass | pass | pass | pass |
| agent__syn__s5 | pass | pass | pass | pass | pass |
| agent__syn__s6 | pass | pass | pass | pass | pass |
| agent__syn__s7 | pass | pass | pass | pass | pass |
| agent__syn__s8 | pass | pass | pass | pass | pass |
| agent__syn__s9 | pass | pass | pass | **FAIL** | pass |
| agent_masked__inh__s0 | pass | pass | pass | pass | **FAIL** |
| agent_masked__inh__s1 | pass | pass | pass | pass | pass |
| agent_masked__inh__s2 | pass | pass | pass | pass | pass |
| agent_masked__inh__s3 | pass | pass | pass | pass | pass |
| agent_masked__inh__s4 | pass | pass | pass | pass | **FAIL** |
| agent_masked__inh__s5 | pass | pass | pass | pass | pass |
| agent_masked__inh__s6 | pass | pass | pass | pass | **FAIL** |
| agent_masked__inh__s7 | pass | pass | pass | pass | **FAIL** |
| agent_masked__inh__s8 | pass | pass | pass | pass | **FAIL** |
| agent_masked__inh__s9 | pass | pass | pass | pass | **FAIL** |
| agent_masked__syn__s0 | pass | pass | pass | pass | **FAIL** |
| agent_masked__syn__s1 | pass | pass | pass | pass | **FAIL** |
| agent_masked__syn__s2 | pass | pass | pass | pass | **FAIL** |
| agent_masked__syn__s3 | pass | pass | pass | pass | **FAIL** |
| agent_masked__syn__s4 | pass | pass | pass | pass | **FAIL** |
| agent_masked__syn__s5 | pass | pass | pass | pass | **FAIL** |
| agent_masked__syn__s6 | pass | pass | pass | pass | **FAIL** |
| agent_masked__syn__s7 | pass | pass | pass | pass | **FAIL** |
| agent_masked__syn__s8 | pass | pass | pass | pass | **FAIL** |
| agent_masked__syn__s9 | pass | pass | pass | pass | **FAIL** |
| agent_no_lit__inh__s0 | pass | pass | pass | pass | pass |
| agent_no_lit__inh__s1 | pass | pass | pass | pass | pass |
| agent_no_lit__inh__s2 | pass | pass | pass | pass | pass |
| agent_no_lit__inh__s3 | pass | pass | pass | pass | pass |
| agent_no_lit__inh__s4 | pass | pass | pass | pass | pass |
| agent_no_lit__inh__s5 | pass | pass | pass | pass | pass |
| agent_no_lit__inh__s6 | pass | pass | pass | pass | pass |
| agent_no_lit__inh__s7 | pass | pass | pass | pass | pass |
| agent_no_lit__inh__s8 | pass | pass | pass | pass | pass |
| agent_no_lit__inh__s9 | pass | pass | pass | pass | pass |
| agent_no_lit__syn__s0 | pass | pass | pass | pass | pass |
| agent_no_lit__syn__s1 | pass | pass | pass | pass | pass |
| agent_no_lit__syn__s2 | pass | pass | pass | pass | pass |
| agent_no_lit__syn__s3 | pass | pass | pass | pass | pass |
| agent_no_lit__syn__s4 | pass | pass | pass | pass | pass |
| agent_no_lit__syn__s5 | pass | pass | pass | pass | pass |
| agent_no_lit__syn__s6 | pass | pass | pass | pass | pass |
| agent_no_lit__syn__s7 | pass | pass | pass | pass | pass |
| agent_no_lit__syn__s8 | pass | pass | pass | pass | pass |
| agent_no_lit__syn__s9 | pass | pass | pass | pass | pass |
| agent_single_hyp__inh__s0 | pass | pass | pass | pass | pass |
| agent_single_hyp__inh__s1 | pass | pass | pass | pass | pass |
| agent_single_hyp__inh__s2 | pass | pass | pass | pass | pass |
| agent_single_hyp__inh__s3 | pass | pass | pass | pass | pass |
| agent_single_hyp__inh__s4 | pass | pass | pass | pass | pass |
| agent_single_hyp__inh__s5 | pass | pass | pass | pass | pass |
| agent_single_hyp__inh__s6 | pass | pass | pass | pass | pass |
| agent_single_hyp__inh__s7 | pass | pass | pass | pass | pass |
| agent_single_hyp__inh__s8 | pass | pass | pass | pass | pass |
| agent_single_hyp__inh__s9 | pass | pass | pass | pass | pass |
| agent_single_hyp__syn__s0 | pass | pass | pass | pass | pass |
| agent_single_hyp__syn__s1 | pass | pass | pass | pass | pass |
| agent_single_hyp__syn__s2 | pass | pass | pass | pass | pass |
| agent_single_hyp__syn__s3 | pass | pass | pass | pass | **FAIL** |
| agent_single_hyp__syn__s4 | pass | pass | pass | pass | **FAIL** |
| agent_single_hyp__syn__s5 | pass | pass | pass | pass | pass |
| agent_single_hyp__syn__s6 | pass | pass | pass | pass | pass |
| agent_single_hyp__syn__s7 | pass | pass | pass | pass | pass |
| agent_single_hyp__syn__s8 | pass | pass | pass | pass | pass |
| agent_single_hyp__syn__s9 | pass | pass | pass | pass | pass |

## Per campaign

| campaign | rounds | fallbacks (kinds) | LLM picks / slots | capacity | top-up | registered | set aside (refused early) | code set-aside (exhausted / stale) | empty answers | USD (cap) | E[hits] LLM rounds vs bo_ucb |
|:--|--:|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| agent__inh__s0 | 20 | 0  | 152 / 160 (95%) | 158 | 8 | 38 | 0 (0) | 0 / 23 | 6 | 0.84 (6.0) | 206.0 vs 228.0 |
| agent__inh__s1 | 20 | 0  | 144 / 160 (90%) | 158 | 16 | 51 | 0 (2) | 0 / 33 | 3 | 0.85 (6.0) | 241.5 vs 239.2 |
| agent__inh__s2 | 20 | 0  | 155 / 160 (97%) | 160 | 5 | 26 | 0 (0) | 2 / 19 | 7 | 0.80 (6.0) | 226.1 vs 227.4 |
| agent__inh__s3 | 20 | 0  | 150 / 160 (94%) | 158 | 10 | 31 | 0 (0) | 3 / 19 | 9 | 0.85 (6.0) | 198.5 vs 213.2 |
| agent__inh__s4 | 20 | 0  | 156 / 160 (98%) | 160 | 4 | 33 | 0 (0) | 1 / 20 | 7 | 0.89 (6.0) | 154.1 vs 181.7 |
| agent__inh__s5 | 20 | 0  | 153 / 160 (96%) | 160 | 7 | 49 | 0 (0) | 0 / 36 | 5 | 0.88 (6.0) | 239.7 vs 255.8 |
| agent__inh__s6 | 20 | 0  | 140 / 160 (88%) | 158 | 20 | 50 | 0 (0) | 2 / 32 | 3 | 0.87 (6.0) | 218.2 vs 224.6 |
| agent__inh__s7 | 20 | 0  | 146 / 160 (91%) | 160 | 14 | 40 | 0 (2) | 7 / 21 | 6 | 0.87 (6.0) | 150.0 vs 176.6 |
| agent__inh__s8 | 20 | 0  | 151 / 160 (94%) | 160 | 9 | 39 | 0 (0) | 0 / 19 | 5 | 0.88 (6.0) | 166.5 vs 185.9 |
| agent__inh__s9 | 20 | 0  | 145 / 160 (91%) | 152 | 15 | 42 | 0 (0) | 2 / 22 | 4 | 0.86 (6.0) | 161.6 vs 193.6 |
| agent__syn__s0 | 20 | 0  | 156 / 160 (98%) | 160 | 4 | 56 | 0 (0) | 2 / 40 | 3 | 0.94 (6.0) | 169.5 vs 191.8 |
| agent__syn__s1 | 20 | 0  | 147 / 160 (92%) | 152 | 13 | 23 | 0 (1) | 3 / 11 | 9 | 0.75 (6.0) | 31.2 vs 34.7 |
| agent__syn__s2 | 20 | 0  | 149 / 160 (93%) | 151 | 11 | 42 | 0 (1) | 22 / 13 | 4 | 0.83 (6.0) | 56.8 vs 56.2 |
| agent__syn__s3 | 20 | 0  | 146 / 160 (91%) | 160 | 14 | 62 | 0 (0) | 28 / 19 | 3 | 0.90 (6.0) | 129.8 vs 130.9 |
| agent__syn__s4 | 20 | 0  | 152 / 160 (95%) | 160 | 8 | 19 | 0 (0) | 1 / 11 | 11 | 0.85 (6.0) | 42.8 vs 49.0 |
| agent__syn__s5 | 20 | 0  | 150 / 160 (94%) | 158 | 10 | 33 | 0 (0) | 2 / 9 | 6 | 0.78 (6.0) | 77.9 vs 85.5 |
| agent__syn__s6 | 20 | 0  | 153 / 160 (96%) | 160 | 7 | 46 | 0 (2) | 9 / 21 | 4 | 0.85 (6.0) | 104.4 vs 116.8 |
| agent__syn__s7 | 20 | 0  | 146 / 160 (91%) | 160 | 14 | 23 | 0 (0) | 8 / 11 | 9 | 0.72 (6.0) | 49.9 vs 49.4 |
| agent__syn__s8 | 20 | 0  | 143 / 160 (89%) | 152 | 17 | 24 | 0 (0) | 3 / 14 | 11 | 0.82 (6.0) | 24.2 vs 25.3 |
| agent__syn__s9 | 20 | 0  | 150 / 160 (94%) | 160 | 10 | 36 | 1 (0) | 2 / 28 | 7 | 0.92 (6.0) | 82.3 vs 91.1 |
| agent_masked__inh__s0 | 20 | 0  | 30 / 160 (19%) | 32 | 130 | 11 | 0 (0) | 7 / 0 | 10 | 0.25 (6.0) | 224.3 vs 229.6 |
| agent_masked__inh__s1 | 20 | 0  | 136 / 160 (85%) | 137 | 24 | 66 | 0 (0) | 17 / 22 | 4 | 0.78 (6.0) | 208.0 vs 229.0 |
| agent_masked__inh__s2 | 20 | 0  | 136 / 160 (85%) | 142 | 24 | 37 | 0 (0) | 10 / 12 | 7 | 0.76 (6.0) | 243.0 vs 234.5 |
| agent_masked__inh__s3 | 20 | 0  | 147 / 160 (92%) | 158 | 13 | 56 | 0 (0) | 26 / 18 | 5 | 0.83 (6.0) | 173.0 vs 193.7 |
| agent_masked__inh__s4 | 20 | 0  | 30 / 160 (19%) | 34 | 130 | 17 | 0 (0) | 12 / 0 | 12 | 0.28 (6.0) | 150.1 vs 151.9 |
| agent_masked__inh__s5 | 20 | 0  | 134 / 160 (84%) | 148 | 26 | 67 | 0 (0) | 21 / 20 | 3 | 0.78 (6.0) | 231.9 vs 244.3 |
| agent_masked__inh__s6 | 20 | 0  | 130 / 160 (81%) | 139 | 30 | 29 | 0 (0) | 14 / 7 | 8 | 0.70 (6.0) | 208.7 vs 218.8 |
| agent_masked__inh__s7 | 20 | 0  | 110 / 160 (69%) | 112 | 50 | 52 | 0 (0) | 19 / 0 | 4 | 0.63 (6.0) | 166.0 vs 182.0 |
| agent_masked__inh__s8 | 20 | 0  | 124 / 160 (78%) | 137 | 36 | 53 | 0 (0) | 22 / 12 | 4 | 0.75 (6.0) | 189.6 vs 198.6 |
| agent_masked__inh__s9 | 20 | 0  | 115 / 160 (72%) | 131 | 45 | 28 | 0 (0) | 15 / 1 | 4 | 0.61 (6.0) | 177.4 vs 196.3 |
| agent_masked__syn__s0 | 20 | 0  | 54 / 160 (34%) | 57 | 106 | 27 | 0 (1) | 21 / 0 | 9 | 0.36 (6.0) | 191.5 vs 183.8 |
| agent_masked__syn__s1 | 20 | 0  | 62 / 160 (39%) | 78 | 98 | 24 | 0 (0) | 21 / 0 | 11 | 0.43 (6.0) | 41.9 vs 41.5 |
| agent_masked__syn__s2 | 20 | 0  | 38 / 160 (24%) | 42 | 122 | 16 | 0 (0) | 10 / 0 | 12 | 0.27 (6.0) | 67.8 vs 69.3 |
| agent_masked__syn__s3 | 20 | 0  | 64 / 160 (40%) | 66 | 96 | 32 | 0 (0) | 28 / 0 | 6 | 0.45 (6.0) | 144.9 vs 142.0 |
| agent_masked__syn__s4 | 20 | 0  | 25 / 160 (16%) | 36 | 135 | 11 | 0 (0) | 6 / 0 | 12 | 0.23 (6.0) | 58.4 vs 58.3 |
| agent_masked__syn__s5 | 20 | 0  | 126 / 160 (79%) | 151 | 34 | 38 | 0 (0) | 22 / 2 | 5 | 0.73 (6.0) | 88.5 vs 91.0 |
| agent_masked__syn__s6 | 20 | 0  | 69 / 160 (43%) | 75 | 91 | 32 | 0 (0) | 22 / 1 | 9 | 0.45 (6.0) | 65.3 vs 61.8 |
| agent_masked__syn__s7 | 20 | 0  | 67 / 160 (42%) | 82 | 93 | 17 | 0 (0) | 8 / 0 | 9 | 0.37 (6.0) | 63.9 vs 66.2 |
| agent_masked__syn__s8 | 20 | 0  | 27 / 160 (17%) | 35 | 133 | 7 | 0 (0) | 2 / 0 | 14 | 0.19 (6.0) | 49.5 vs 50.1 |
| agent_masked__syn__s9 | 20 | 0  | 89 / 160 (56%) | 96 | 71 | 36 | 0 (0) | 26 / 0 | 6 | 0.49 (6.0) | 114.7 vs 107.4 |
| agent_no_lit__inh__s0 | 20 | 0  | 159 / 160 (99%) | 160 | 1 | 41 | 0 (0) | 0 / 29 | 3 | 0.87 (6.0) | 213.6 vs 233.9 |
| agent_no_lit__inh__s1 | 20 | 0  | 153 / 160 (96%) | 160 | 7 | 52 | 0 (0) | 5 / 31 | 2 | 0.91 (6.0) | 211.6 vs 220.9 |
| agent_no_lit__inh__s2 | 20 | 0  | 160 / 160 (100%) | 160 | 0 | 45 | 0 (0) | 0 / 20 | 6 | 0.89 (6.0) | 226.3 vs 230.0 |
| agent_no_lit__inh__s3 | 20 | 0  | 153 / 160 (96%) | 156 | 7 | 33 | 0 (0) | 0 / 13 | 7 | 0.82 (6.0) | 196.3 vs 202.5 |
| agent_no_lit__inh__s4 | 20 | 0  | 159 / 160 (99%) | 160 | 1 | 39 | 0 (0) | 8 / 15 | 8 | 0.90 (6.0) | 150.0 vs 183.8 |
| agent_no_lit__inh__s5 | 20 | 0  | 156 / 160 (98%) | 160 | 4 | 59 | 0 (0) | 0 / 38 | 3 | 0.98 (6.0) | 248.3 vs 254.8 |
| agent_no_lit__inh__s6 | 20 | 0  | 157 / 160 (98%) | 160 | 3 | 53 | 0 (0) | 0 / 41 | 4 | 0.94 (6.0) | 173.6 vs 191.6 |
| agent_no_lit__inh__s7 | 20 | 0  | 153 / 160 (96%) | 160 | 7 | 28 | 1 (0) | 11 / 4 | 8 | 0.83 (6.0) | 137.0 vs 195.2 |
| agent_no_lit__inh__s8 | 20 | 0  | 154 / 160 (96%) | 160 | 6 | 32 | 0 (0) | 1 / 24 | 6 | 0.90 (6.0) | 159.9 vs 191.9 |
| agent_no_lit__inh__s9 | 20 | 0  | 147 / 160 (92%) | 153 | 13 | 40 | 1 (0) | 5 / 18 | 3 | 0.81 (6.0) | 188.3 vs 190.3 |
| agent_no_lit__syn__s0 | 20 | 0  | 157 / 160 (98%) | 159 | 3 | 45 | 0 (0) | 23 / 9 | 5 | 0.88 (6.0) | 158.7 vs 167.9 |
| agent_no_lit__syn__s1 | 20 | 0  | 143 / 160 (89%) | 152 | 17 | 34 | 1 (1) | 10 / 7 | 4 | 0.77 (6.0) | 27.6 vs 30.2 |
| agent_no_lit__syn__s2 | 20 | 0  | 152 / 160 (95%) | 158 | 8 | 21 | 0 (0) | 1 / 10 | 8 | 0.79 (6.0) | 53.7 vs 59.2 |
| agent_no_lit__syn__s3 | 20 | 0  | 138 / 160 (86%) | 150 | 22 | 53 | 0 (0) | 12 / 32 | 3 | 0.91 (6.0) | 119.5 vs 122.6 |
| agent_no_lit__syn__s4 | 20 | 0  | 156 / 160 (98%) | 160 | 4 | 28 | 0 (0) | 1 / 26 | 9 | 0.92 (6.0) | 50.4 vs 57.0 |
| agent_no_lit__syn__s5 | 20 | 0  | 151 / 160 (94%) | 158 | 9 | 48 | 0 (0) | 7 / 32 | 5 | 0.90 (6.0) | 86.8 vs 88.8 |
| agent_no_lit__syn__s6 | 20 | 0  | 159 / 160 (99%) | 160 | 1 | 41 | 0 (0) | 9 / 26 | 5 | 0.92 (6.0) | 31.8 vs 34.9 |
| agent_no_lit__syn__s7 | 20 | 0  | 157 / 160 (98%) | 160 | 3 | 44 | 0 (0) | 0 / 24 | 6 | 0.90 (6.0) | 65.1 vs 73.5 |
| agent_no_lit__syn__s8 | 20 | 0  | 143 / 160 (89%) | 152 | 17 | 32 | 0 (0) | 7 / 19 | 7 | 0.88 (6.0) | 21.7 vs 22.8 |
| agent_no_lit__syn__s9 | 20 | 0  | 135 / 160 (84%) | 150 | 25 | 24 | 0 (0) | 12 / 4 | 5 | 0.79 (6.0) | 74.3 vs 74.8 |
| agent_single_hyp__inh__s0 | 20 | 0  | 155 / 160 (97%) | 160 | 5 | 67 | 0 (0) | 1 / 45 | 3 | 1.04 (6.0) | 206.0 vs 243.3 |
| agent_single_hyp__inh__s1 | 20 | 0  | 155 / 160 (97%) | 160 | 5 | 39 | 0 (0) | 6 / 22 | 5 | 0.92 (6.0) | 201.4 vs 224.8 |
| agent_single_hyp__inh__s2 | 20 | 0  | 144 / 160 (90%) | 160 | 16 | 31 | 0 (1) | 5 / 11 | 7 | 0.86 (6.0) | 209.0 vs 231.6 |
| agent_single_hyp__inh__s3 | 20 | 0  | 153 / 160 (96%) | 160 | 7 | 26 | 0 (0) | 0 / 15 | 10 | 0.98 (6.0) | 199.7 vs 214.9 |
| agent_single_hyp__inh__s4 | 20 | 0  | 149 / 160 (93%) | 152 | 11 | 40 | 0 (1) | 9 / 21 | 4 | 0.91 (6.0) | 145.2 vs 158.1 |
| agent_single_hyp__inh__s5 | 20 | 0  | 155 / 160 (97%) | 160 | 5 | 46 | 0 (0) | 0 / 31 | 4 | 0.96 (6.0) | 224.9 vs 237.5 |
| agent_single_hyp__inh__s6 | 20 | 0  | 139 / 160 (87%) | 156 | 21 | 44 | 0 (1) | 0 / 30 | 4 | 0.95 (6.0) | 173.8 vs 211.8 |
| agent_single_hyp__inh__s7 | 20 | 0  | 140 / 160 (88%) | 144 | 20 | 45 | 0 (1) | 1 / 32 | 6 | 0.87 (6.0) | 125.4 vs 143.4 |
| agent_single_hyp__inh__s8 | 20 | 0  | 145 / 160 (91%) | 150 | 15 | 35 | 0 (1) | 0 / 30 | 6 | 0.90 (6.0) | 161.4 vs 173.0 |
| agent_single_hyp__inh__s9 | 20 | 0  | 156 / 160 (98%) | 160 | 4 | 54 | 0 (0) | 2 / 36 | 5 | 1.01 (6.0) | 159.5 vs 192.9 |
| agent_single_hyp__syn__s0 | 20 | 0  | 137 / 160 (86%) | 156 | 23 | 30 | 0 (0) | 6 / 18 | 7 | 0.85 (6.0) | 173.0 vs 181.6 |
| agent_single_hyp__syn__s1 | 20 | 0  | 134 / 160 (84%) | 152 | 26 | 17 | 0 (0) | 5 / 9 | 8 | 0.77 (6.0) | 43.6 vs 50.4 |
| agent_single_hyp__syn__s2 | 20 | 0  | 143 / 160 (89%) | 156 | 17 | 39 | 0 (0) | 3 / 24 | 5 | 0.89 (6.0) | 52.3 vs 59.8 |
| agent_single_hyp__syn__s3 | 20 | 0  | 131 / 160 (82%) | 137 | 29 | 35 | 0 (1) | 31 / 1 | 4 | 0.69 (6.0) | 125.7 vs 121.9 |
| agent_single_hyp__syn__s4 | 20 | 0  | 122 / 160 (76%) | 146 | 38 | 28 | 0 (0) | 11 / 9 | 4 | 0.76 (6.0) | 70.9 vs 75.4 |
| agent_single_hyp__syn__s5 | 20 | 0  | 141 / 160 (88%) | 158 | 19 | 30 | 0 (0) | 9 / 14 | 6 | 0.85 (6.0) | 106.3 vs 100.7 |
| agent_single_hyp__syn__s6 | 20 | 0  | 157 / 160 (98%) | 160 | 3 | 47 | 0 (0) | 1 / 33 | 4 | 0.95 (6.0) | 64.3 vs 69.7 |
| agent_single_hyp__syn__s7 | 20 | 0  | 147 / 160 (92%) | 160 | 13 | 48 | 0 (1) | 8 / 27 | 4 | 0.93 (6.0) | 66.2 vs 76.7 |
| agent_single_hyp__syn__s8 | 20 | 0  | 146 / 160 (91%) | 152 | 14 | 36 | 0 (0) | 4 / 16 | 5 | 0.76 (6.0) | 24.4 vs 27.1 |
| agent_single_hyp__syn__s9 | 20 | 0  | 148 / 160 (92%) | 160 | 12 | 28 | 3 (1) | 7 / 3 | 6 | 0.86 (6.0) | 86.5 vs 97.3 |

Cost: mean $0.78, max $1.04 per campaign; total $62.52. Set `caps` in `configs/agent_report.yaml` from these (about 2x the max), and compare the total with the billing console (hidden reasoning tokens).

## Leak scans

- runs/m8_agent_v3/runs/agent__inh__s0.agent: 311 tool calls, 216 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__inh__s1.agent: 316 tool calls, 222 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__inh__s2.agent: 322 tool calls, 221 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__inh__s3.agent: 344 tool calls, 221 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__inh__s4.agent: 336 tool calls, 228 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__inh__s5.agent: 339 tool calls, 228 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__inh__s6.agent: 323 tool calls, 220 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__inh__s7.agent: 344 tool calls, 223 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__inh__s8.agent: 347 tool calls, 228 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__inh__s9.agent: 339 tool calls, 215 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__syn__s0.agent: 366 tool calls, 232 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__syn__s1.agent: 312 tool calls, 210 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__syn__s2.agent: 338 tool calls, 213 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__syn__s3.agent: 349 tool calls, 235 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__syn__s4.agent: 342 tool calls, 230 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__syn__s5.agent: 319 tool calls, 221 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__syn__s6.agent: 344 tool calls, 229 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__syn__s7.agent: 276 tool calls, 213 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__syn__s8.agent: 335 tool calls, 223 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent__syn__s9.agent: 363 tool calls, 230 prompts: 0 value(s), 1 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_masked__inh__s0.agent: 52 tool calls, 79 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__inh__s1.agent: 287 tool calls, 200 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__inh__s2.agent: 279 tool calls, 200 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__inh__s3.agent: 299 tool calls, 218 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__inh__s4.agent: 74 tool calls, 74 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__inh__s5.agent: 290 tool calls, 211 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__inh__s6.agent: 276 tool calls, 195 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__inh__s7.agent: 230 tool calls, 166 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__inh__s8.agent: 258 tool calls, 208 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__inh__s9.agent: 210 tool calls, 183 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__syn__s0.agent: 121 tool calls, 97 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__syn__s1.agent: 139 tool calls, 121 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__syn__s2.agent: 75 tool calls, 77 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__syn__s3.agent: 161 tool calls, 124 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__syn__s4.agent: 39 tool calls, 67 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__syn__s5.agent: 283 tool calls, 203 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__syn__s6.agent: 152 tool calls, 121 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__syn__s7.agent: 85 tool calls, 118 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__syn__s8.agent: 25 tool calls, 64 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_masked__syn__s9.agent: 181 tool calls, 145 prompts (masked): 0 value(s), 0 held-out line mention(s), 0 unmasked drug name(s)
- runs/m8_agent_v3/runs/agent_no_lit__inh__s0.agent: 316 tool calls, 216 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__inh__s1.agent: 325 tool calls, 220 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__inh__s2.agent: 331 tool calls, 222 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__inh__s3.agent: 297 tool calls, 211 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__inh__s4.agent: 346 tool calls, 222 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__inh__s5.agent: 350 tool calls, 228 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__inh__s6.agent: 331 tool calls, 222 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__inh__s7.agent: 293 tool calls, 216 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__inh__s8.agent: 324 tool calls, 220 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__inh__s9.agent: 289 tool calls, 210 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__syn__s0.agent: 329 tool calls, 228 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__syn__s1.agent: 276 tool calls, 209 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__syn__s2.agent: 305 tool calls, 215 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__syn__s3.agent: 312 tool calls, 218 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__syn__s4.agent: 358 tool calls, 229 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__syn__s5.agent: 343 tool calls, 226 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__syn__s6.agent: 324 tool calls, 230 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__syn__s7.agent: 321 tool calls, 227 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__syn__s8.agent: 334 tool calls, 220 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_no_lit__syn__s9.agent: 312 tool calls, 211 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__inh__s0.agent: 385 tool calls, 221 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__inh__s1.agent: 330 tool calls, 215 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__inh__s2.agent: 311 tool calls, 216 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__inh__s3.agent: 389 tool calls, 227 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__inh__s4.agent: 354 tool calls, 214 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__inh__s5.agent: 380 tool calls, 222 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__inh__s6.agent: 335 tool calls, 219 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__inh__s7.agent: 341 tool calls, 195 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__inh__s8.agent: 335 tool calls, 206 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__inh__s9.agent: 384 tool calls, 224 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__syn__s0.agent: 335 tool calls, 218 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__syn__s1.agent: 290 tool calls, 204 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__syn__s2.agent: 350 tool calls, 218 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__syn__s3.agent: 273 tool calls, 190 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__syn__s4.agent: 265 tool calls, 197 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__syn__s5.agent: 309 tool calls, 214 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__syn__s6.agent: 372 tool calls, 229 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__syn__s7.agent: 365 tool calls, 222 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__syn__s8.agent: 293 tool calls, 199 prompts: 0 value(s), 0 held-out line mention(s)
- runs/m8_agent_v3/runs/agent_single_hyp__syn__s9.agent: 325 tool calls, 218 prompts: 0 value(s), 0 held-out line mention(s)

## Scores (descriptive only: 3 seeds say nothing about skill; never tune from them)

| campaign | capped3_at_320 (agent / bo_ucb) | confirmed_at_320 (agent / bo_ucb) | hits_at_320 (agent / bo_ucb) |
|:--|--:|--:|--:|
| agent__inh__s0 | 213 / 219 | 56 / 53 | 220 / 234 |
| agent__inh__s1 | 226 / 252 | 72 / 63 | 234 / 253 |
| agent__inh__s2 | 196 / 232 | 55 / 54 | 210 / 240 |
| agent__inh__s3 | 193 / 240 | 61 / 52 | 204 / 250 |
| agent__inh__s4 | 160 / 151 | 35 / 40 | 161 / 163 |
| agent__inh__s5 | 230 / 238 | 67 / 61 | 236 / 247 |
| agent__inh__s6 | 207 / 218 | 59 / 56 | 215 / 228 |
| agent__inh__s7 | 136 / 206 | 33 / 50 | 147 / 216 |
| agent__inh__s8 | 188 / 219 | 58 / 61 | 195 / 223 |
| agent__inh__s9 | 135 / 146 | 39 / 40 | 150 / 160 |
| agent__syn__s0 | 106 / 110 | 30 / 32 | 127 / 143 |
| agent__syn__s1 | 25 / 55 | 5 / 12 | 25 / 58 |
| agent__syn__s2 | 44 / 54 | 11 / 9 | 46 / 54 |
| agent__syn__s3 | 103 / 124 | 32 / 39 | 124 / 148 |
| agent__syn__s4 | 34 / 63 | 9 / 17 | 36 / 65 |
| agent__syn__s5 | 76 / 107 | 22 / 27 | 88 / 133 |
| agent__syn__s6 | 86 / 57 | 26 / 17 | 105 / 60 |
| agent__syn__s7 | 49 / 87 | 15 / 24 | 51 / 99 |
| agent__syn__s8 | 15 / 98 | 1 / 28 | 16 / 120 |
| agent__syn__s9 | 82 / 102 | 20 / 32 | 89 / 111 |
| agent_masked__inh__s0 | 218 / 219 | 60 / 53 | 226 / 234 |
| agent_masked__inh__s1 | 190 / 252 | 53 / 63 | 204 / 253 |
| agent_masked__inh__s2 | 223 / 232 | 63 / 54 | 237 / 240 |
| agent_masked__inh__s3 | 171 / 240 | 52 / 52 | 187 / 250 |
| agent_masked__inh__s4 | 157 / 151 | 35 / 40 | 162 / 163 |
| agent_masked__inh__s5 | 194 / 238 | 57 / 61 | 210 / 247 |
| agent_masked__inh__s6 | 188 / 218 | 52 / 56 | 210 / 228 |
| agent_masked__inh__s7 | 172 / 206 | 46 / 50 | 181 / 216 |
| agent_masked__inh__s8 | 180 / 219 | 54 / 61 | 195 / 223 |
| agent_masked__inh__s9 | 167 / 146 | 52 / 40 | 188 / 160 |
| agent_masked__syn__s0 | 125 / 110 | 39 / 32 | 160 / 143 |
| agent_masked__syn__s1 | 52 / 55 | 12 / 12 | 56 / 58 |
| agent_masked__syn__s2 | 56 / 54 | 13 / 9 | 63 / 54 |
| agent_masked__syn__s3 | 111 / 124 | 34 / 39 | 133 / 148 |
| agent_masked__syn__s4 | 54 / 63 | 13 / 17 | 56 / 65 |
| agent_masked__syn__s5 | 79 / 107 | 20 / 27 | 91 / 133 |
| agent_masked__syn__s6 | 76 / 57 | 21 / 17 | 86 / 60 |
| agent_masked__syn__s7 | 53 / 87 | 17 / 24 | 55 / 99 |
| agent_masked__syn__s8 | 30 / 98 | 4 / 28 | 31 / 120 |
| agent_masked__syn__s9 | 105 / 102 | 31 / 32 | 124 / 111 |
| agent_no_lit__inh__s0 | 226 / 219 | 60 / 53 | 229 / 234 |
| agent_no_lit__inh__s1 | 198 / 252 | 51 / 63 | 207 / 253 |
| agent_no_lit__inh__s2 | 201 / 232 | 62 / 54 | 213 / 240 |
| agent_no_lit__inh__s3 | 188 / 240 | 56 / 52 | 198 / 250 |
| agent_no_lit__inh__s4 | 157 / 151 | 49 / 40 | 164 / 163 |
| agent_no_lit__inh__s5 | 227 / 238 | 66 / 61 | 237 / 247 |
| agent_no_lit__inh__s6 | 183 / 218 | 36 / 56 | 189 / 228 |
| agent_no_lit__inh__s7 | 145 / 206 | 34 / 50 | 151 / 216 |
| agent_no_lit__inh__s8 | 180 / 219 | 53 / 61 | 183 / 223 |
| agent_no_lit__inh__s9 | 161 / 146 | 47 / 40 | 176 / 160 |
| agent_no_lit__syn__s0 | 99 / 110 | 30 / 32 | 119 / 143 |
| agent_no_lit__syn__s1 | 32 / 55 | 6 / 12 | 33 / 58 |
| agent_no_lit__syn__s2 | 53 / 54 | 15 / 9 | 58 / 54 |
| agent_no_lit__syn__s3 | 107 / 124 | 35 / 39 | 122 / 148 |
| agent_no_lit__syn__s4 | 38 / 63 | 8 / 17 | 38 / 65 |
| agent_no_lit__syn__s5 | 71 / 107 | 20 / 27 | 89 / 133 |
| agent_no_lit__syn__s6 | 32 / 57 | 7 / 17 | 33 / 60 |
| agent_no_lit__syn__s7 | 54 / 87 | 13 / 24 | 59 / 99 |
| agent_no_lit__syn__s8 | 12 / 98 | 1 / 28 | 12 / 120 |
| agent_no_lit__syn__s9 | 77 / 102 | 21 / 32 | 83 / 111 |
| agent_single_hyp__inh__s0 | 215 / 219 | 60 / 53 | 221 / 234 |
| agent_single_hyp__inh__s1 | 191 / 252 | 47 / 63 | 196 / 253 |
| agent_single_hyp__inh__s2 | 192 / 232 | 54 / 54 | 202 / 240 |
| agent_single_hyp__inh__s3 | 199 / 240 | 52 / 52 | 203 / 250 |
| agent_single_hyp__inh__s4 | 149 / 151 | 45 / 40 | 159 / 163 |
| agent_single_hyp__inh__s5 | 211 / 238 | 57 / 61 | 224 / 247 |
| agent_single_hyp__inh__s6 | 177 / 218 | 35 / 56 | 181 / 228 |
| agent_single_hyp__inh__s7 | 140 / 206 | 37 / 50 | 143 / 216 |
| agent_single_hyp__inh__s8 | 169 / 219 | 49 / 61 | 177 / 223 |
| agent_single_hyp__inh__s9 | 149 / 146 | 43 / 40 | 158 / 160 |
| agent_single_hyp__syn__s0 | 115 / 110 | 34 / 32 | 147 / 143 |
| agent_single_hyp__syn__s1 | 52 / 55 | 13 / 12 | 55 / 58 |
| agent_single_hyp__syn__s2 | 51 / 54 | 11 / 9 | 56 / 54 |
| agent_single_hyp__syn__s3 | 103 / 124 | 35 / 39 | 117 / 148 |
| agent_single_hyp__syn__s4 | 61 / 63 | 18 / 17 | 68 / 65 |
| agent_single_hyp__syn__s5 | 84 / 107 | 26 / 27 | 105 / 133 |
| agent_single_hyp__syn__s6 | 64 / 57 | 18 / 17 | 67 / 60 |
| agent_single_hyp__syn__s7 | 67 / 87 | 20 / 24 | 76 / 99 |
| agent_single_hyp__syn__s8 | 13 / 98 | 2 / 28 | 13 / 120 |
| agent_single_hyp__syn__s9 | 86 / 102 | 26 / 32 | 91 / 111 |
