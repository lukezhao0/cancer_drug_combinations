# Cheap coding-agent comparison

The initial configuration uses `gpt-6.1-terra` at the default OpenAI Chat Completions
endpoint with medium reasoning effort. It runs the existing 30 combo-heldout tasks independently.
The agent sees no previous results, baseline implementations, or prescribed modeling
stages. No paid run is launched by preparing workspaces or building the image.

## Environment and task

`combo_agent.coding_agent.workspace` exports the frozen task identities, permitted
visible outcomes, full-precision processed cell features and provenance columns,
and drug identities/targets/mechanisms. The original task list is unchanged.
Each task gets its own input and work directories. An input manifest records hashes.

The agent has two tools: `run_command` and `submit`. Commands execute in a persistent
Docker container with no network, no API credentials, a read-only root and task
directory, and a writable work directory. Hidden labels, the repository, Docker's
socket, previous results, and other task workspaces are not mounted. The container
has CPU, memory, process, and command-time limits; it is removed after the session.
The model API runs in the trusted host process, outside this container.

Transport uses Chat Completions with a strict JSON action schema: `run_command`,
`submit`, or `finish`. Each action's execution result returns as a user-role message.
This avoids native Chat Completions tool calls: the
[Terra model documentation](https://developers.openai.com/api/docs/models/gpt-6.1-terra)
states that tool calling requires Responses. The schema defines the action interface;
it does not prescribe analysis or modeling stages.

The program interface is `python predictor.py INPUT_DIRECTORY OUTPUT_JSON`.
Submission runs the program and validates exact target coverage and finite numbers.
It returns format feedback only. The recorded predictions are the submitted artifact,
not a numerical table rewritten by the model in its closing message.

The helper `/task/taskkit.py evaluate /work/predictor.py` uses five fixed, seeded
folds over visible training lines. It removes validation lines from all three outcome
tables and reports mean per-fold Spearman and MAE for both outcomes. Molecular
features remain outcome-free. This is ordinary development cross-validation, not
a sealed validation server: the full original training set is visible to the agent.
Folds are small and not a guarantee of transfer to the frozen target lines.

For this initial comparison there is no literature retrieval: the isolated agent
has the supplied data and local execution only. Keep this toolbox difference explicit
when comparing with the earlier SHELDON runs that offered literature tools.

## Prepare and run

From the repository root:

```sh
docker build -t combo-coding-agent:v1 src/combo_agent/coding_agent/runtime
.venv/bin/python -m combo_agent.coding_agent.runner prepare --root runs/coding-agent-terra-v1
```

Preparation defaults to all 30 tasks; `--limit 1` prepares a development subset in a
different root. Existing task workspaces are never overwritten. Do not reuse a
development workspace for the reported run.

Set `CODING_AGENT_API_KEY` locally in the process environment or the ignored
`coding-agent.env` file (the dedicated variable may also be added to `.env`).
`CODING_AGENT_BASE_URL` optionally overrides the configured
`https://api.openai.com/v1` endpoint. These variables are deliberately
separate from the existing Gemini environment variables. Credentials are never
placed in the agent container or recorded in config files. Set verified input/output
prices in `configs/coding-agent/cheap.yaml` if using another endpoint/model.
The default standard prices were verified on 2026-12-02: $1 input, $5 output,
and $0.05 cached input per million tokens, from the
[official pricing page](https://developers.openai.com/api/docs/pricing).
Unknown prices block a paid run. Account-specific model access still needs a live check.

```sh
.venv/bin/python -m combo_agent.coding_agent.runner run \
  --root runs/coding-agent-terra-v1 --config configs/coding-agent/cheap.yaml
.venv/bin/python scripts/score_heldout.py runs/coding-agent-terra-v1 \
  --baselines --out runs/coding-agent-terra-v1/scores.csv
```

The runner executes up to three independent task sessions concurrently, records all scheduled tasks including
infrastructure failures, and refuses to rerun a started root. Each task records
the full conversation, commands, validation output, submission feedback, usage,
and elapsed time. The run config records the exact Docker image ID and harness
source hashes, with a source snapshot saved outside the agent's mounts.
Calls are not automatically retried. Request cost is reserved from
an estimate before dispatch and reconciled against reported usage afterward; this
is a local spending guard, not a provider-enforced hard billing cap. Requests with
unknown usage are charged conservatively and stop the task.

## Evaluation and interpretation

`scripts/score_heldout.py` still computes the same per-task Spearman and MAE,
bootstrap summaries, and paired comparisons; hidden outcomes are read only after
the agent run. Explicitly priced coding-agent runs use their recorded cost and
also report mean elapsed time. The original saved score tables are not overwritten.

Legacy failure semantics are preserved: missing answers get correlation zero;
MAE excludes missing predictions. Therefore report completion rate next to every
MAE comparison. This first experiment changes model, harness, and execution tools;
it tests end-to-end performance and efficiency, not an isolated causal effect of
removing SHELDON orchestration. Further tuning from the 30 tasks' final scores
makes them development evidence.

## Checks

```sh
.venv/bin/python -m pytest tests/test_coding_agent.py tests/test_heldout.py -q
COMBO_CODING_DOCKER=1 .venv/bin/python -m pytest tests/test_coding_agent.py -q
```

The real-data check exports all 30 tasks and reproduces the existing expression
5-NN predictions from the exported features. The opt-in Docker check uses a
deterministic transport fixture, verifies isolation and persistence, and exercises
validation and submission. These checks are not evidence of model performance.
