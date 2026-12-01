# Codebase overview — `~/projects/cancer_drug_combinations`

> **Update (2026-11-23, `main` = `ac79169`).** M1 is committed. New since then:
> `src/combo_agent/tools/` (`store`, `rules`, `omics`, `registry`, `probes`) and
> `src/combo_agent/mechanism.py`. `benchmark.py` was rewritten as a tool smoke harness. Also new:
> `configs/{mechanism,sandbox_smoke}.yaml` and `tests/test_tools.py`; `scipy` was added. See
> [team-progress-since-m1.md](team-progress-since-m1.md).

> **Update (2026-11-08, end of day).** The description below is of commit `78f71b5`. Since then,
> M1 has added these files, all uncommitted:
> - `src/combo_agent/data/`: the 1a–1g pipeline. Its modules are `paths`, `ingest_tdc`,
>   `_tdc_pickle_convert`, `api_cache`, `chembl`, `structure`, `harmonize_drugs`, `cellosaurus`,
>   `harmonize_lines`, `build_experiments`, `ingest_cellminer`, `_cellminer_convert`,
>   `build_features` and `freeze_pool`. Reviewed tables are in `curated/`.
> - `tests/`: 6 test files.
> - Changes to `pyproject.toml`, `uv.lock` and `.gitignore`.
> - Handoff docs being prepared in the code repo: `docs/HANDOFF.md`, and project notes under
>   `docs/project-notes/`.
>
> Status and decisions: [m1-freeze-and-splits.md](m1-freeze-and-splits.md).

Verified by reading every tracked file at commit `78f71b5` (2026-11-07, branch `main`, clean tree).
The repo is small: 12 tracked files, about 1.3k lines, and most of that is `uv.lock`.

## Git history

| Commit | What |
|:--|:--|
| `3f559c7` | Initial commit (README stub) |
| `15fdebc` | Added project docs: `AGENTS.md`, `docs/assignment.md`, `docs/project-proposal.md`, `notes/10-23-26.md` |
| `768dbfb` | "Set up combo_agent package over SHELDON harness": `pyproject.toml`, `uv.lock`, `src/combo_agent/*`, `.env.example`, README |
| `78f71b5` | Merge PR #2 from `isaac/sheldon-setup` |

- Remote: `git@github.com:lukezhao0/cancer_drug_combinations.git`.
- Remote branches `isaac/brainstorm` and `isaac/sheldon-setup` have no commits that aren't already
  on `main`.

## File map

```
.env.example            OPENAI_BASE_URL (Gemini OpenAI-compat), OPENAI_API_KEY (blank), SHELDON_DATA=./data
.gitignore              .venv/ __pycache__/ data/ workshop/ .DS_Store *.env
AGENTS.md               points agents at docs/assignment.md and docs/project-proposal.md
README.md               setup (uv), API key, CLI usage, how to bump SHELDON
pyproject.toml          package "combo-agent" 0.1.0; deps pandas>=3.1.0, sheldon (git, pinned rev);
                        script combo-agent = combo_agent.run:main; build backend uv_build
uv.lock                 resolved lock (requires-python >=3.11; pandas 3.1.0; sheldon @ 7fbf027)
docs/assignment.md      CS 224V project-ideas doc (AOS components: SHELDON, DataSTORM, VERDICT, ...)
docs/project-proposal.md  the Cancer-Combo-Agent proposal (question, data, sim lab, eval)
notes/10-23-26.md       mentor meeting notes (Luke; mentors Minseung, Janina)
src/combo_agent/__init__.py   docstring + __version__ = "0.1.0"
src/combo_agent/run.py        CLI entry point
src/combo_agent/benchmark.py  stub benchmark "combo-mechanism"
```

These don't exist yet: tests, data, configs, scripts, a model, baselines, or CI.

## `src/combo_agent/run.py` — the `combo-agent` CLI

```python
def main():
    load_dotenv(Path.cwd() / ".env")      # sheldon.core.io.load_dotenv, override=True by default
    import combo_agent.benchmark          # side effect: @benchmarks.register("combo-mechanism")
    from sheldon.cli import main as sheldon_main
    return sheldon_main()                 # parses sys.argv as the sheldon CLI
```

What this does, step by step:

1. It loads `.env` from the **current working directory**. Values in `.env` override variables
   already exported in the shell (`override=True`, `sheldon/core/io.py:93-122`).
2. Importing `combo_agent.benchmark` also imports `sheldon.benchmarks`, whose `__init__` imports and
   registers every built-in benchmark. Then our class registers under `combo-mechanism`.
3. `sheldon.cli.main()` calls `load_dotenv()` again, this time with SHELDON's own default path,
   `REPO_ROOT/.env` (`sheldon/cli.py:525-529`). When SHELDON is installed from git, `REPO_ROOT` is
   site-packages, so that file normally doesn't exist and the call does nothing.
4. Every `sheldon` subcommand works through `combo-agent`:
   `ls | check | smoke | run | report | show | ui | log | failures`.

## `src/combo_agent/benchmark.py` — stub `combo-mechanism`

```python
@benchmarks.register("combo-mechanism")
class ComboMechanism(Benchmark):
    name = "combo-mechanism"
    splits = ("train", "eval")  # split by drug pair
    blurb = "predict which cell lines a drug pair is synergistic in, with a mechanism (stub)"
    def load(...) -> list[Task]: return []        # TODO: one Task per DrugComb ONEIL pair; answer = hidden per-line synergy
    async def score(...) -> Score: raise NotImplementedError  # TODO: AUROC of line_scores against per-line synergy
```

The TODO comments record the intended design:

- **Task unit:** one DrugComb **O'Neil** drug pair.
- **Hidden answer:** that pair's synergy in each cell line.
- **Prediction:** per-line scores (`line_scores`).
- **Metric:** **AUROC** of those scores against the measured per-line synergy.
- **Splits:** `train` / `eval`, split by drug pair.

Everything else is inherited from SHELDON's `Benchmark` defaults:

- The only probe is a Python sandbox.
- There is no verifier.
- `check()` reports a missing `data/combo-mechanism` directory. As a result, `ls` shows
  `combo-mechanism` with status `[data directory not found: ...]` until that directory exists.

The benchmark docstring frames the task as "predict which cell lines a drug pair is synergistic in,
with a mechanism." That's the **explanations / mechanism-prediction** half of the proposal. The
**discovery-efficiency / active-learning** half (choosing experiments one round at a time under a
budget) has no code yet. See [implementation-roadmap.md](implementation-roadmap.md).

## Environment and config

- `.env.example` defaults to Gemini's OpenAI-compatible endpoint
  (`https://generativelanguage.googleapis.com/v1beta/openai/`).
- Because `OPENAI_BASE_URL` is set, SHELDON's `provider: auto` picks `openai`
  (`sheldon/core/llm.py:489`).
- `SHELDON_DATA=./data` is relative, so it resolves against the directory you run the command from.
- `.gitignore` excludes `data/` and `workshop/`. It does **not** exclude `runs/` or `.cache/`. That
  matters if you point `SHELDON_RUNS` / `SHELDON_CACHE` into the repo; see
  [gotchas.md](gotchas.md).

## Project intent (from the code repo's docs — summarized, not invented)

- **Proposal** (`docs/project-proposal.md`):
  - **Data:** TDC + DrugComb, cancer cell lines, a fixed candidate pool of pairs.
  - **Simulated lab:** results stay hidden until the agent "runs" an experiment; work proceeds in
    rounds of small batches.
  - **Agent:** a numerical response model with uncertainty proposes candidates. The LLM (SHELDON)
    retrieves mechanism evidence, proposes and critiques hypotheses, and picks the next batch.
    *Statistical tools, not the LLM, estimate responses.*
  - **Explanations:** each one is labeled mechanistic, cross-cancer, or statistical. A mechanistic
    explanation must state a testable prediction about which cell lines respond.
  - **Leakage control:** keep hidden measurements out of the agent's evidence, and also any paper
    that reports those exact screen results. Report famous and obscure combos separately.
  - **Evaluation:**
    - Discovery efficiency at a fixed budget, against random selection, uncertainty sampling, and
      Bayesian optimization.
    - Report both synergy and growth inhibition.
    - Test whether mechanism-implied predictions hold on held-out lines.
  - **Quarter goal:** a working agent, efficiency curves against the 3 baselines for both outcomes,
    and an analysis of mechanism predictions.
- **Mentor notes** (`notes/10-23-26.md`):
  - Janina suggests the deliverable be "given any drug pair, predict multiple evaluation columns."
    Wet-lab validation data from the mentors' company (lung-cancer cell lines) may come later.
  - Minseung says to use public datasets for the class, and that a mechanistic model with biological
    understanding would be valuable.
  - Luke is concerned that a purely literature-based agent is just "deep research." He wants agents
    to run in-silico experiments too (a venv, perturbation models).
