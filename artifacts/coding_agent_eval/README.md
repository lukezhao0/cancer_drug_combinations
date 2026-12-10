# Coding-agent results on the held-out task

GPT-6.1 Terra (`configs/coding-agent/cheap.yaml`) on the 30 frozen pairs in
`artifacts/heldout_eval/tasks.json`. Copied from the run folders under `runs/`, which are not committed.

| File | Contents |
|---|---|
| `scores.csv` | Summary: Spearman ρ and MAE for synergy and killing with bootstrap CIs, calls, cost and wall time per pair |
| `scores_per_task.csv` | Per-pair scores |
| `predictions.jsonl` | The prediction each submitted program produced, with usage per pair |
| `paired_vs_knn.json` | Paired comparison with the expression 5-NN baseline |
| `config.json` | Run settings and hashes of every task's input files |
| `provenance.json` | Which run folder each pair came from |
| `pairs/<drug_a>+<drug_b>/` | The agent's submitted `predictor.py` and `explanation.md` |

One pair (amifostine + ixabepilone) is the pilot, scored before the other 29 were run; the harness was
not changed afterwards. Full model traces (about 21 MB) are not committed.
