# LLM provider and API: state after 2026-12-01 and what to come back to

> First written 2026-12-01 (afternoon), when the full grid (`--grid agent_main`) hit the AI Studio free
> tier. **Rewritten 2026-12-01 (night) after D-20: AI Studio on a paid plan with a new key; Vertex AI
> removed.** Everything here is about **how the agent reaches the model** (quota, retries, credentials),
> never about what the agent does: none of it is part of a campaign's settings hash. Issue IDs:
> [`known-issues.md`](known-issues.md).

## 1. Current setup

| Item | State |
|:--|:--|
| Provider | Google AI Studio's OpenAI-compatible endpoint, `OPENAI_BASE_URL` + `OPENAI_API_KEY` in `.env` (the previous free-tier key is kept as `OPENAI_API_KEY_OLD`, unused) |
| Plan | **Paid.** Checked 2026-12-01: `gemini-3.5-flash-lite` is listed; 30 parallel requests all answered in 1.1 s (the free tier allows 15 a minute, 500 a day) |
| Request pacing | **None by default.** `ratelimit.SharedRateLimit` (H69) is opt-in: `COMBO_LLM_RPM=<n>` (optionally `COMBO_LLM_TPM`), or `COMBO_LLM_LIMIT=1` for the 60-per-minute default. `COMBO_LLM_LIMIT=0` always turns it off |
| Retries | Limiter off: the OpenAI SDK's own quick retries (SHELDON's default 4, backoff of seconds, honours `Retry-After`) for a stray 429 / 5xx, then SHELDON's outer ladder (8 attempts: 20, 40 ... 1,280 s; `SHELDON_RETRY_ATTEMPTS` overrides). Limiter on: SDK retries off, the shared pause and the outer ladder only. One 429's shared pause is capped at 300 s |
| Vertex AI | **Removed** (D-20): it was built as a workaround for the free tier and never run |

## 2. What changed (2026-12-01, night)

| # | Change | Where |
|:-:|:--|:--|
| 1 | Vertex AI removed: `COMBO_LLM_PROVIDER`, `vertex_base_url`, `VertexToken`, the `google/` model prefix, the Vertex pre-flight branch, `tests/test_agent_vertex.py`, the `google-auth` dependency, and the `provider` / `base_url` keys in `llm.json` (so the `llm.json` test passes again) | `selectors/agent/llm.py`, `selectors/agent/selector.py`, `scripts/m6_plumbing.py`, `pyproject.toml` |
| 2 | Limiter opt-in; without it the backend sends at once and keeps the SDK's retries | `selectors/agent/ratelimit.py` (`from_env`), `selectors/agent/llm.py` (`AgentBackend`) |
| 3 | Shared pause capped at `MAX_PAUSE` = 300 s; `rate_limit.log` records the provider's hint (`hint_s`) beside the pause used | `selectors/agent/ratelimit.py` |
| 4 | The stale `data_cache/llm_cache/rate_limit.json` deleted: a daily-quota 429 (`retryDelay` 41,879 s) had paused every worker until 11.6 h later. `rate_limit.log` (3 free-tier 429s) kept as evidence | `data_cache/llm_cache/` |
| — | Kept from the afternoon: the pre-flight treats 401/403 as unreachable; SHELDON's ladder at 8 attempts | `scripts/m6_plumbing.py`, `llm.build_llm` |

Tests: `tests/test_agent_ratelimit.py` (opt-in, no-limiter path, the pause cap) and the full unit suite
(491 passed, 37 skipped).

## 3. To come back to

1. **Done 2026-12-01, 13:17 PST:** the free-tier run was moved to `runs/m8_agent_freetier` and the grid restarted in a fresh `runs/m8_agent` on the paid key. Was: **`runs/m8_agent` is spoiled, so don't resume it.** All 6 campaigns it started (seed 0) fell back to
   `bo_ucb` on rate limits (7–15 fallback rounds each, 60 in all). Restart the grid on a fresh `--out`
   (e.g. `runs/m8_agent_paid`) and move or delete the old folder. The LLM cache (`agent.db`) can stay:
   same model and endpoint, and failed calls were never cached.
2. **Workers:** with no quota ceiling in the way, the limit is the machine. One worker sends about 20
   requests a minute (calls within a round run one after another), so wall time drops close to
   linearly with `--workers` up to about the number of CPU cores. Watch the first minutes of the grid
   for 429 warnings in the log (`provider error (RateLimitError)`); if they appear, set `COMBO_LLM_RPM`.
3. **Billing check (now possible):** compare the console's charge for the first campaigns with the USD
   logged in `llm_calls.jsonl` (`llm.PRICES`: $0.30 / $2.50 per million tokens). A gap means hidden
   reasoning tokens or a price change; fix `llm.PRICES` before the caps are trusted.
4. **Paid-tier quota:** look up the key's tier limits for `gemini-3.5-flash-lite` (AI Studio → rate
   limits) and note them here; then the opt-in limiter's ceilings, if ever needed, come from them.
5. A round that fails after the last retry is a `bo_ucb` fallback of kind `exception` and is not
   replayable (H47). After the grid: `cat runs/<out>/runs/*.agent/fallbacks.jsonl | grep -c RateLimit`
   should be 0; rerun any campaign where it is not.
6. `.venv` still has `google-auth` installed from the Vertex work (harmless; `uv sync` removes it).
   `pyproject.toml` and `uv.lock` are back to their committed state.
