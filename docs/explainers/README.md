# Beginner explainers

Plain-language walkthroughs of each milestone and of the main results, written for a reader new to
the project (no machine-learning background assumed). Each `.md` has a self-contained `.html` twin
(figures embedded) that opens in any browser. They are snapshots: the date in each title is when it
was written, and the authoritative state is [`../HANDOFF-m6.md`](../HANDOFF-m6.md) and
[`../project-notes/`](../project-notes/).

| Read this | When you want to understand |
|:--|:--|
| [`m2-explained.md`](m2-explained.md) | the simulated lab: budget, batches, seed set, held-out lines |
| [`m3-m4-explained.md`](m3-m4-explained.md) | the response model and the baseline selectors |
| [`gp-surrogate-explained.md`](gp-surrogate-explained.md) | why the Gaussian-process surrogate replaced the ensemble |
| [`m4-gp-baseline-results-explained.md`](m4-gp-baseline-results-explained.md) | the baseline results after the pre-M6 fixes |
| [`m5-explained.md`](m5-explained.md) | the literature tools and the leakage controls |
| [`critical-issues-explained.md`](critical-issues-explained.md) | what had to be fixed before building the agent |
| [`synergy-endpoint-explained.md`](synergy-endpoint-explained.md) | why raw synergy hits are a noisy score |
| [`endpoint-experiments-results-explained.md`](endpoint-experiments-results-explained.md) | the experiments behind `capped3` and the 5-line rule |
| [`balancing-discovery-and-models.md`](balancing-discovery-and-models.md) | the trade-off between discovery and model quality |
| [`sheldon-flow-explained.md`](sheldon-flow-explained.md) | how the agent's reasoning loop (SHELDON) works |
| [`m6-agent-next-steps-explained.md`](m6-agent-next-steps-explained.md) | the M6 build plan, step by step |
| [`api-cost-estimate-explained.md`](api-cost-estimate-explained.md) | what the LLM runs should cost |
| [`m6-status-explained-2026-12-01.md`](m6-status-explained-2026-12-01.md) | where the agent stood on 2026-12-01 |
| [`m6-plumbing-v2-explained-2026-12-01.md`](m6-plumbing-v2-explained-2026-12-01.md) | the second paid test round of the agent's pipes and the fixes it led to (H63-H65) |
| [`m6-prompt-iterations-explained-2026-12-02.md`](m6-prompt-iterations-explained-2026-12-02.md) | the five paid plumbing rounds: how the prompts and settings were iterated, and why |
| [`m8-pre-grid-audit-explained-2026-12-01.md`](m8-pre-grid-audit-explained-2026-12-01.md) | the audit before the full agent grid, and the whole project explained from the beginning |
| [`m8-results-explained.md`](m8-results-explained.md) | **the M7/M8 results of the v3 agent grid:** how it was scored, and why the agent did not beat `bo_ucb` |
| `m6-steps-6-7-walkthrough.html`, `progress-through-m5.html` | (HTML only) the safety rules and variants; progress through M5 |

A few links in `gp-surrogate-explained.md` and `m4-gp-baseline-results-explained.md` point to analysis
scripts and result tables that were kept in a local working-notes folder and are not in the repo;
the figures they produced are in [`figures/`](figures/). The figures of the M6 prompt-iterations and M8
results pages are rebuilt from the run folders by `scripts/explainer_figures/` (see each script's
docstring; they need the runs named there, which are not in git).
