# SHELDON reference (pinned commit only)

This covers **`stanford-oval/sheldon@7fbf027d1fb414443612d4ad2661b396c8352cd3`** (2026-10-14), the
revision pinned in `pyproject.toml`. Everything here comes from reading that commit's source. Paths
are relative to the SHELDON repo root.

- On 2026-11-07, a read-only copy was fetched into a temporary scratch folder; it may no longer be
  there. To get it again:
  `git init s && cd s && git remote add origin https://github.com/stanford-oval/sheldon && git fetch --depth 1 origin 7fbf027d && git checkout FETCH_HEAD`
- After `uv sync`, the installed copy is under `.venv/lib/python3.*/site-packages/sheldon/`.
- Paper: arXiv:2610.18025 ("SHELDON: Reasoning through Dual Search over Hypothesis and Observation
  Spaces", Joshi, Shethia, Lam).

## Architecture in one screen

```
sheldon/
  core/types.py      Task, Prediction, Score, Usage, Falsification, Verifier, RunContext
  core/registry.py   benchmarks / methods / engines registries (decorator registration)
  core/config.py     Config dataclass, YAML `extends:`, config_hash -> run_id
  core/io.py         REPO_ROOT, data_root(), runs_root(), load_dotenv(), jsonl helpers
  core/llm.py        provider abstraction (anthropic | openai-compatible), PRICING, retries
  core/cache.py      SQLite LLM-call cache (SHELDON_CACHE)
  core/probes.py     Probe base + WebSearch/WebFetch (server-side), Python, Shell, Sql, DocSearch, Callable
  benchmarks/base.py the Benchmark contract
  benchmarks/{arc_agi,dockstring,med_dx,orca_bench,skydiscover}.py   built-in examples
  methods/           direct, best-of-n (alias bon), sheldon (the hypothesis loop)
  engines/           toolloop (default; alias tools), simple, react, codex, rlm
  runner.py          async execution, blinding, workspaces, resume, artifacts
  cli.py             ls / check / smoke / run / report / show / ui / log / failures
```

Three things are kept separate:

- the **benchmark** decides the tasks, tools, and scoring;
- the **method** decides the strategy;
- the **engine** decides how one "ask the model, let it act" step runs.

## The Benchmark contract (`sheldon/benchmarks/base.py`)

Required:

- `load(split, limit, seed) -> list[Task]`. Use `Benchmark.subsample(tasks, limit, seed)` so every
  method sees the same tasks.
- `async score(task, pred, ctx) -> Score`. `ctx.llm` is available here if you want judge-based
  scoring.

Optional hooks, with their defaults:

| Hook | Default | Relevance to us |
|:--|:--|:--|
| `parse_answer(text)` | `text.strip()` | Parse per-line scores and the explanation from the model's text |
| `verifier(task)` | `None` | A label-free falsifier. It must never read `Task.answer` |
| `python_context(task)` | `{}` | Public data preloaded into the Python sandbox. **Never the gold answer** |
| `situation(task)` / `deliverable(task)` | question / `answer_format` | Separates the problem statement from the output spec |
| `probes(task)` | `[PythonProbe]` (off if `opts.sandbox` is false) | **Where domain tools go** (lab oracle, literature search, response model). Call `super().probes(task)` to keep the sandbox |
| `workspace(task, path)` | no-op | Seeds files into the per-task shell working directory |
| `sandbox(task)` | `None` | Restricts what agent commands can see |
| `oracle_probes(task)` | verifier as a probe, only if `opts.oracle` | Ablation hook |
| `probe_state` / `restore_probe_state` / `objective_exhausted` | none / no-op / False | **Budget persistence across resume.** Needed for a rationed experiment budget |
| `realize(task, candidate)` | `None` | Turns an executable candidate into an answer |
| `check()` | error if `self.root` is missing | Reports missing data |

Class attributes: `name`, `splits`, `n_attempts`, `answer_kind`, `answer_format`,
`executable_candidates`, `candidate_contract`, `objective_probe`, `objective_key`, `probes_essential`,
`blurb`.

- `__init__(root=None, **opts)` sets `self.root = data_root()/name`.
- `opts` is `params.benchmark_opts`.

**Label-leak rule** (`base.py` module docstring):

- The runner blinds tasks (`Task.blind()` sets `answer=None`) before a method sees them.
- Probes and verifiers must not read `Task.answer`, by convention.
- The docstring mentions a `tests/test_no_label_leak.py` check, but **the `tests/` directory isn't in
  this commit**.

## Core types (`sheldon/core/types.py`)

- `Task(id, benchmark, question, payload={}, answer=None, meta={})`. It is frozen. `payload` reaches
  methods; `answer` does not.
- `Prediction(task_id, answer, attempts, belief, rounds, usage, wall_s, error, extra)`.
  - If `answer` is unset, it defaults to `attempts[0]`.
- `Score(task_id, score: float, metrics: dict[str, float], detail: dict)`.
  - `score` is the headline number.
  - Put secondary numbers in `metrics`. For us, that means synergy versus growth inhibition, the
    famous-versus-obscure split, and per-round discovery counts.
- `RunContext` fields: `llm`, `budget`, `trace`, `benchmark`, `tools` (ProbeSet), `engine`,
  `sandbox`, `checkpoint_dir`, `params`, `scratch`.

## Probes (`sheldon/core/probes.py`)

- `Probe` base class:
  - Class vars: `name`, `description`, `decisive`, `max_strength`, `server_side`, `transient`.
  - Override `input_schema` and `async run(**kw) -> ProbeResult`.
- `CallableProbe(name, description, fn, input_schema=None, decisive=False, max_strength=0.7)` wraps
  any async function. `fn` can return a `ProbeResult`, a dict, or a str. This is the easiest way to
  expose a "run experiment" oracle or a PubMed search.
- Client-side probes: `PythonProbe`, `ShellProbe`, `SqlProbe` (sqlite, `max_strength` 0.9),
  `DocSearchProbe`, `VerifierProbe` (decisive, 0.98), `RecallProbe`.
- Server-side probes (`WebSearchProbe`, `WebFetchProbe`) run on **Anthropic's** side. The tool types
  are `web_search_20260209` and `web_fetch_20260209`. `web_search` accepts `allowed_domains` **or**
  `blocked_domains` (not both) and `max_uses`.
- The generic probes for every run come from `params.probes`, default
  `[web_search, web_fetch, run_shell]`, built by `build_probes`. The `{name: {kwargs}}` form is
  supported.

## Rationed-oracle pattern (`sheldon/benchmarks/dockstring.py`) — the closest analog to our simulated lab

DOCKSTRING is an *optimization* benchmark. Its docking oracle is an ordinary probe that every method
gets equally. What's scarce is the number of calls to it.

- `max_docking_calls` comes from `benchmark_opts` (default 40; 0 is the no-oracle control).
- Class attributes `objective_probe = "dock_molecule"` and `objective_key = "objective"`.
- A per-task dict `self._measured[task.id]` serves as the budget and also records every measurement.
- `objective_exhausted`, `probe_state`, and `restore_probe_state` keep the budget correct across
  resume. Restore modifies the dict **in place**, because the probes hold a reference to it.
- To stop concurrent attacks from overspending, a slot is reserved synchronously *before* the first
  `await` (a `pending` dict). It was observed spending 41 of 40 before that fix.
- A repeated query within a task is free.
- `score()` grades the **best measured** result by default (`score_on: submitted` is the stricter
  option). Both numbers are recorded.

## Config and CLI (`sheldon/core/config.py`, `sheldon/cli.py`)

- `Config` field defaults:
  - `benchmark=arc-agi-1`, `method=sheldon`, `split=eval`, `limit=None`, `seed=0`
  - `engine=toolloop`, `provider=auto`, `model=gpt-5.6-terra`, `effort=high`, `max_tokens=16000`,
    `thinking=True`
  - `max_rounds=4`, `max_calls=40`, `max_usd=1.0`, `max_seconds=None`
  - `params={}`, `concurrency=8`, `cache=True`, `resume=True`
- YAML `extends:` resolves relative to the config file. `params` deep-merges.
- `run_id = <benchmark>__<method>__<split>[__<tag>]__<config_hash>`.
  - The hash leaves out execution-only fields (concurrency, cache, resume, tag, notes, base_url,
    trace_prompts).
  - So changing a semantic setting creates a new run directory, and resume picks up within an
    unchanged config.
- `sheldon run` flags: `-c -b -m -s -n --task -j --call-jobs --sequential --seed --model --effort -e
  --provider --rounds --max-usd --max-calls --max-seconds -p K=V --tag --no-cache --no-resume --echo
  --dry-run`.
  - `-p` values are parsed as JSON.
  - Dotted keys nest, for example `-p benchmark_opts.max_experiments=40`.
- `-b` and `-m` take comma-separated lists, so one command can run several (benchmark, method)
  cells.

## Methods and their params

- `direct` makes a single call.
- `best-of-n` (alias `bon`) takes `n` independent samples and a majority vote; it takes `n` and
  `test_rule`.
- `sheldon` (`methods/sheldon/loop.py:99`) works like this:
  1. Plan once.
  2. Each round: explore hypotheses, select up to `select_k`, run a local build-and-evaluate loop per
     hypothesis (candidate analysis), a global comparative test, then revise (keep, repair, refine,
     or shelve).
  3. Finalize.
- Main `sheldon` params:
  - `mode` (`staged` or `session`; `session` needs a native tool-loop engine)
  - `rounds`, `n_initial`, `n_explore`, `select_k`, `max_regions`
  - `stage_probes`, `<stage>_probe_calls`, `probes`, `benchmark_opts`
  - `candidate_analysis_*`
  - The full table is in the SHELDON README "Hyperparameters" section.

## Run artifacts

- Each run is written to `runs_root()/<run_id>/` and contains:
  - `config.json`, `summary.json`, `predictions.jsonl`, `scores.jsonl`
  - per-task traces, `workspace/<task>/`, `checkpoints/<task>/`
- Commands for reading runs:
  - `report [--csv] [--refresh]`
  - `failures <run_id>`
  - `show <run_id> [task]`
  - `ui --open | --serve` (default output `runs/ui.html`, relative to the current directory)
  - `log --serve`

## Environment variables read by SHELDON

| Variable | What it does |
|:--|:--|
| `OPENAI_BASE_URL`, `OPENAI_API_KEY` | OpenAI-compatible provider. Setting the base URL is what makes `auto` pick `openai` |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN` | Anthropic provider |
| `SHELDON_DATA` | Data root (default `REPO_ROOT/data`) |
| `SHELDON_RUNS` | Runs root (default `REPO_ROOT/runs`) |
| `SHELDON_CACHE` | LLM cache sqlite path (default `REPO_ROOT/.cache/llm.db`) |
| `SHELDON_CONNECT_TIMEOUT` (30) / `SHELDON_REQUEST_TIMEOUT` (900) | Network timeouts, in seconds |
| `SHELDON_RETRY_BASE` (20) / `SHELDON_RETRY_ATTEMPTS` (5) | Retry behavior |
| `SHELDON_WORKSPACE`, `SHELDON_RETRIEVALS` | Set by SHELDON for shell probes, not by users |

`REPO_ROOT = Path(sheldon/core/io.py).parents[2]`. That's only the SHELDON checkout when SHELDON is
installed editable; see [gotchas.md](gotchas.md).
