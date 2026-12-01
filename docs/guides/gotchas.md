# Gotchas (each verified against source, 2026-11-07)

Each item cites the code that causes it. SHELDON paths refer to the pinned commit `7fbf027`.
"Unverified" marks anything that would need a live run to confirm.

## 1. `web_search` / `web_fetch` do not work on the default Gemini endpoint

- `.env.example` points to Gemini's OpenAI-compatible URL, so `provider: auto` picks `openai`
  (`sheldon/core/llm.py:489`).
- In the OpenAI-compatible path, SHELDON keeps only tools that have an `input_schema`. It **drops the
  server-side tools** (`web_search`, `web_fetch`) and logs one warning: *"dropping server-side tool
  … it has no OpenAI-compatible equivalent. Any probe relying on it will not run."*
  (`sheldon/core/llm.py:340-361`).
- **Consequence:** under the default params (`probes: [web_search, web_fetch, run_shell]`), a run on
  Gemini gets **no literature access**, and it still finishes.
- **Fix options:**
  - (a) Have `ComboMechanism.probes()` provide a client-side literature probe, such as
    `CallableProbe` or `DocSearchProbe` over PubMed/Europe PMC or a curated local corpus. This also
    makes leakage control enforceable, because we filter what comes back.
  - (b) Use the Anthropic provider (`ANTHROPIC_API_KEY`, with `OPENAI_BASE_URL` unset).
- Option (a) is the better fit for the project's leakage requirement either way.

## 2. Runs and the LLM cache land inside `.venv` by default

- `REPO_ROOT = Path(__file__).resolve().parents[2]` (`sheldon/core/io.py:12`).
- `uv` installs SHELDON from git as a normal (non-editable) package. So `REPO_ROOT` is
  `.venv/lib/python3.X/site-packages`, and the defaults resolve to:
  - `runs_root()` → `site-packages/runs` (`io.py:20-21`)
  - LLM cache → `site-packages/.cache/llm.db` (`core/cache.py:32`)
  - `data_root()` → `site-packages/data`, but `.env.example` overrides this with
    `SHELDON_DATA=./data`
- **Consequence:** `uv sync --reinstall` or deleting `.venv` can wipe results and cache. Also, `ui`
  and `log` write their HTML to `runs/ui.html` / `runs/log.html` **relative to the current
  directory** (`cli.py:498, 509`), which may not be where the runs are.
- **Fix (needs a user-approved change):** add `SHELDON_RUNS=./runs` and
  `SHELDON_CACHE=./.cache/llm.db` to `.env`, and add `runs/` and `.cache/` to `.gitignore`. Today the
  `.gitignore` covers only `data/` and `workshop/`.
- **Unverified:** whether anyone has run this setup yet. No `.venv` existed on 2026-11-07.

## 3. `uv run sheldon …` ignores our `.env` and our benchmark

- SHELDON's own `main()` calls `load_dotenv()` with its default path `REPO_ROOT/.env`, which is in
  site-packages (`cli.py:527`, `io.py:106`). It also never imports `combo_agent`.
- So `uv run sheldon run -b combo-mechanism` fails with an unknown-benchmark error, and the API key
  isn't loaded.
- `uv run sheldon smoke` is fine; it's offline.
- Use `uv run combo-agent …` for everything else. It loads `$PWD/.env` (`src/combo_agent/run.py:5`),
  so **run it from the repo root**.

## 4. The default model will not exist on Gemini

- The `Config.model` default is `gpt-5.6-terra` (`core/config.py`), and SHELDON's
  `configs/default.yaml` isn't shipped in the installed package. Setuptools packages only
  `sheldon*`; see SHELDON's `pyproject.toml`.
- Without our own config, pass `--model <name your endpoint serves>`. For example, a Gemini model id.
  Check the current Gemini model names; that's an exact string this doc doesn't assume.
- Also, `-c configs/...` paths from the SHELDON README don't exist in this repo. We'd need our own
  `configs/` (proposed in the roadmap).

## 5. `max_usd` budgets are miscalibrated for Gemini

- `estimate_cost` charges unknown models at **$2.50 in / $15.00 out per M tokens**
  (`core/llm.py:107-115`). The `PRICING` table lists only GPT-5.x and Anthropic models (`llm.py:74-90`).
- The OpenAI path does use `response_cost` when the response carries one (a LiteLLM proxy does).
  Unverified whether Gemini's endpoint sends it; it probably doesn't.
- **Consequence:** `max_usd` and the reported `$` don't reflect real Gemini prices. Budget with
  `max_calls` / `max_rounds`, or treat the dollar figures as relative only.

## 6. `.env` overrides your shell

- `load_dotenv(override=True)` is deliberate (`io.py:93-122`): values in the file override
  `export`ed variables.
- `combo-agent check` reports when `.env` replaced a different value.
- An empty value in `.env` (`KEY=`) is **skipped**, not set to empty. So a blank `OPENAI_API_KEY=` in
  `.env` lets a shell export through.

## 7. `combo-mechanism` looks "broken" in `ls` until data exists

- `Benchmark.check()` returns `data directory not found: <SHELDON_DATA>/combo-mechanism` until that
  directory exists (`benchmarks/base.py`, `check`).
- `ls` shows that status. `check` exits with code 1.
- Even with the directory present, `run` currently produces 0 tasks (`load()` returns `[]`). If tasks
  existed, it would raise in `score()`.

## 8. Run identity and resume

- Changing any semantic config field changes `config_hash`, which creates a new run directory.
  Changing **code** does not.
- If you change benchmark or scoring behavior without changing the config, the same command resumes
  into the old directory and mixes old results with new.
- SHELDON handles this for methods through `Method.version`. For our benchmark, put a version in
  `benchmark_opts` or the `tag`, or use `--no-resume`.
- `report --refresh` recomputes `summary.json` from the jsonl files at no cost.

## 9. Concurrency can overspend a rationed oracle

- If we build a per-task experiment budget as a probe, reserve the slot **synchronously before the
  first `await`**.
- DOCKSTRING spent 41 of 40 calls before it did this (`benchmarks/dockstring.py:879-905`).
- Implement `probe_state` / `restore_probe_state` too, or a resumed task starts with a fresh budget.

## 10. No SHELDON tests at the pinned commit

- SHELDON's `pyproject.toml` declares `testpaths = ["tests"]`, and `base.py` mentions
  `tests/test_no_label_leak.py`, but `tests/` **isn't present** at `7fbf027`.
- Don't rely on an upstream leakage test. Write our own.

## 11. Python version

- Our `requires-python` is `>=3.11` (and so is SHELDON's). SHELDON's README badge and `make setup`
  use Python 3.12.
- `pandas>=3.1.0` is locked at 3.1.0. Unverified whether pandas 3.1 supports 3.11; `uv sync` resolves
  this.

## 12. SHELDON executes model-written code

- The Python sandbox and shell run in subprocesses with timeouts. SHELDON's README says this is
  "isolation, not a security boundary."
- `benchmark_opts.isolate: true` (bubblewrap, Linux) applies only where a benchmark supports it.
  Ours doesn't yet.
