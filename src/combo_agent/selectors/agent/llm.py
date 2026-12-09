"""The agent's LLM plumbing: our price table, the cost meter and the provider (M6 Steps 5-6;
m6-agent.md §5 and Step 6).

    PRICES      USD per million tokens (input, output) for the models we use. SHELDON's table has no
                Gemini entries and charges unknown models $2.50 / $15 (fact 2), so cost is
                recomputed here from tokens, never taken from `usage.cost_usd`
    CostMeter   two limits, checked before every call: the round's (calls, USD, input and output
                tokens; `CostCaps`) and the campaign's (USD). A round that hits its cap falls back to
                bo_ucb; once the campaign cap is hit, every remaining round does
    AgentLLM    SHELDON's `LLM` with three changes (Step 6):
                - `temperature` (0 for selection, E4) and an optional `reasoning_effort` are put into
                  every request, and so into the cache key: SHELDON's `_request` sets neither;
                - the cache key also carries a hash of the output schema's JSON (H13): SHELDON keys on
                  the schema's name only, so an edited schema that kept its name would replay stale
                  answers;
                - the key of every lookup is recorded (`RecordingCache.keys`), so `llm_calls.jsonl`
                  names the cache entry behind each call.
    AgentBackend SHELDON's OpenAI-compatible backend (Gemini is reached through its OpenAI endpoint)
                that sends `temperature` and `reasoning_effort` (SHELDON's `_params` drops both)
    build_llm   the provider-backed AgentLLM for `mode: llm`: credentials from `.env`, a model in our
                price table, and the cache in an explicit file outside every `*.agent/` folder (H13)

**Provider:** Google AI Studio's OpenAI-compatible endpoint, `OPENAI_BASE_URL` + `OPENAI_API_KEY`
(`.env`), on the paid tier. **No request pacing by default:** every request goes out at once, and the
SDK's own quick retries (SHELDON's default, 4) absorb a stray 429 or 5xx. The shared limiter of
`ratelimit.py` (H69, built for the free tier's 15 requests per minute) is opt-in: set `COMBO_LLM_RPM`
(and optionally `COMBO_LLM_TPM`) to turn it on; the SDK's retries are then off, since they would
resend past the shared budget. Neither is part of a campaign's settings.

The cache file: `$COMBO_AGENT_LLM_CACHE`, else `$SHELDON_CACHE`, else
`<data cache>/llm_cache/agent.db`. It is not part of the run's settings digest (where the cache lives
changes how fast a run is, never what it picks), but `llm.json` in the run folder records it.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from sheldon.core.cache import DiskCache
from sheldon.core.llm import LLM, LLMResult, OpenAIBackend
from sheldon.core.types import Usage

from combo_agent.selectors.agent.config import CostCaps

#: USD per million tokens: (input, output). Proposed 2026-11-29 (m6-agent.md §5); check against
#: billing after the pilot
PRICES: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-4-hydrogen": (1.50, 7.50),
}
#: an unknown model is priced high rather than free (SHELDON's rule)
UNKNOWN_PRICE = (2.50, 15.00)
#: cache reads cost this share of the input price (unverified for Gemini)
CACHE_READ_SHARE = 0.25


def cost_usd(model: str, usage: Usage) -> float:
    inp, out = PRICES.get(model, UNKNOWN_PRICE)
    return (usage.input_tokens * inp + usage.cache_read_tokens * inp * CACHE_READ_SHARE
            + usage.output_tokens * out) / 1_000_000


class CapReached(RuntimeError):
    """A spending cap stopped the round (`scope` is "round" or "campaign")."""

    def __init__(self, scope: str, why: str) -> None:
        super().__init__(f"{scope} cap: {why}")
        self.scope = scope
        self.why = why


@dataclass
class Spend:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    usd: float = 0.0

    def add(self, calls: int, inp: int, out: int, usd: float) -> None:
        self.calls += calls
        self.input_tokens += inp
        self.output_tokens += out
        self.usd += usd

    def to_dict(self) -> dict:
        return {"calls": self.calls, "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "usd": round(self.usd, 6)}


@dataclass
class CostMeter:
    caps: CostCaps
    model: str
    campaign: Spend = field(default_factory=Spend)
    round: Spend = field(default_factory=Spend)

    def start_round(self) -> None:
        self.round = Spend()

    def reason(self) -> CapReached | None:
        """Why another call can't be afforded, or None."""
        c, r = self.caps, self.round
        if self.campaign.usd >= c.usd_campaign:
            return CapReached("campaign", f"usd {self.campaign.usd:.2f} >= {c.usd_campaign}")
        if r.calls >= c.calls_round:
            return CapReached("round", f"calls {r.calls} >= {c.calls_round}")
        if r.usd >= c.usd_round:
            return CapReached("round", f"usd {r.usd:.3f} >= {c.usd_round}")
        if r.input_tokens >= c.input_tokens_round:
            return CapReached("round", f"input tokens {r.input_tokens} >= {c.input_tokens_round}")
        if r.output_tokens >= c.output_tokens_round:
            return CapReached("round", f"output tokens {r.output_tokens} >= {c.output_tokens_round}")
        return None

    def ok(self) -> bool:
        return self.reason() is None

    def require(self) -> None:
        why = self.reason()
        if why is not None:
            raise why

    def charge(self, usage: Usage) -> float:
        """Charge one or more calls' usage; returns its cost. Cached replays charge what the call
        cost when it was made (SHELDON's rule), so a replay stops where the live run stopped."""
        usd = cost_usd(self.model, usage)
        calls = max(int(usage.calls), 1)
        # the token cap counts every prompt token sent: the OpenAI-compatible backend reports the
        # provider-cached share apart from `input_tokens` (H46); cost prices the two separately
        inp = int(usage.input_tokens) + int(usage.cache_read_tokens)
        for s in (self.round, self.campaign):
            s.add(calls, inp, int(usage.output_tokens), usd)
        return usd

    @property
    def campaign_capped(self) -> bool:
        return self.campaign.usd >= self.caps.usd_campaign


# -- the provider (Step 6) -----------------------------------------------------------------------------

#: environment variable naming the agent's LLM cache file (checked before SHELDON_CACHE)
CACHE_ENV = "COMBO_AGENT_LLM_CACHE"


def schema_sha(schema: type[BaseModel] | None) -> str | None:
    """sha256 (16 hex) of a pydantic schema's JSON schema: changes whenever a field, type or
    description changes, which the schema's name alone does not (H13)."""
    if schema is None:
        return None
    text = json.dumps(schema.model_json_schema(), sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class RecordingCache(DiskCache):
    """SHELDON's DiskCache that remembers the key of every lookup (for `llm_calls.jsonl`)."""

    def __init__(self, path: str | Path | None = None, enabled: bool = True) -> None:
        super().__init__(path, enabled)
        self.keys: list[str] = []

    def get(self, key: str) -> dict[str, Any] | None:
        self.keys.append(key)
        return super().get(key)

    @property
    def last_key(self) -> str | None:
        return self.keys[-1] if self.keys else None


class AgentBackend(OpenAIBackend):
    """The OpenAI-compatible backend, sending the sampling settings the agent puts in the request.

    With a `limiter` (`ratelimit.SharedRateLimit`, opt-in: module docstring) every live request first
    waits for room in the budget shared by all worker processes, a 429 pauses every worker and lowers
    the shared rate, and the SDK's own retries are off (`max_retries=0`): they would resend a throttled
    request within seconds, past the shared budget. Without one (the default, paid tier) requests go out
    at once and the SDK keeps SHELDON's default retries for a stray 429 or 5xx. Either way SHELDON's
    outer ladder (`SHELDON_RETRY_ATTEMPTS`, raised to 8 by `build_llm`) retries what is left."""

    def __init__(self, base_url: str | None = None, api_key: str | None = None, limiter: Any = None) -> None:
        if limiter is not None:
            super().__init__(base_url, api_key, max_retries=0)
        else:
            super().__init__(base_url, api_key)
        self.limiter = limiter

    async def call(self, req: dict[str, Any], schema: type[BaseModel] | None) -> LLMResult:
        limiter = getattr(self, "limiter", None)
        if limiter is None:
            return await super().call(req, schema)
        from combo_agent.selectors.agent.ratelimit import estimate_tokens, status_of

        await limiter.acquire(estimate_tokens(req))
        try:
            return await super().call(req, schema)
        except Exception as e:
            if status_of(e) == 429:
                limiter.throttled(e)
            raise

    def _params(self, req: dict[str, Any], schema: type[BaseModel] | None) -> dict[str, Any]:
        params = super()._params(req, schema)
        if "temperature" in req:
            params["temperature"] = req["temperature"]
        if req.get("reasoning_effort"):
            params["reasoning_effort"] = req["reasoning_effort"]
        return params


class AgentLLM(LLM):
    """SHELDON's LLM with temperature (and reasoning effort) in the request and the cache key, the
    schema's content in the cache key, and a recorded key per lookup (module docstring).

    `backend` injects the provider (tests pass a scripted one); otherwise it is `AgentBackend`, built
    on first use from `OPENAI_BASE_URL` / `OPENAI_API_KEY`."""

    def __init__(self, model: str, *, temperature: float = 0.0, reasoning_effort: str | None = None,
                 backend: Any = None, **kw: Any) -> None:
        kw.setdefault("provider", "openai")
        super().__init__(model, **kw)
        self.temperature = float(temperature)
        self.reasoning_effort = reasoning_effort
        self._injected = backend

    def _backend(self) -> Any:
        if self._backend_impl is None:
            if self._injected is not None:
                self._backend_impl = self._injected
            else:
                from combo_agent.selectors.agent.ratelimit import SharedRateLimit

                self._backend_impl = AgentBackend(self.base_url, self.api_key,
                                                  limiter=SharedRateLimit.from_env(cache_path().parent))
        return self._backend_impl

    def _request(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        req = super()._request(*args, **kwargs)
        req["temperature"] = self.temperature
        if self.reasoning_effort:
            req["reasoning_effort"] = self.reasoning_effort
        return req

    async def _cached(self, req: dict[str, Any], schema: type[BaseModel] | None, tag: str) -> LLMResult:
        sha = schema_sha(schema)
        if sha is not None:
            req = {**req, "schema_sha256": sha}
        return await super()._cached(req, schema, tag)

    @property
    def last_key(self) -> str | None:
        return getattr(self.cache, "last_key", None)


def cache_path() -> Path:
    """The agent's LLM cache file (module docstring). Refused inside a `*.agent/` folder: those are
    outcome folders (`lab/outcomes.py`), and the cache must outlive any one run (H13)."""
    from combo_agent.data import paths

    raw = os.environ.get(CACHE_ENV) or os.environ.get("SHELDON_CACHE")
    path = Path(raw) if raw else paths.data_cache() / "llm_cache" / "agent.db"
    path = path.expanduser().resolve()
    if any(part.endswith(".agent") for part in path.parts):
        raise ValueError(f"the LLM cache {path} is inside a *.agent/ run folder; set {CACHE_ENV} elsewhere")
    return path


def build_llm(model: str, temperature: float, reasoning_effort: str | None = None,
              max_tokens: int = 16000, env_file: Path | None = None) -> AgentLLM:
    """The provider-backed LLM for `mode: llm` (scored and pilot runs).

    Refuses a model without an entry in `PRICES` (the caps would charge it SHELDON's guess) and a
    missing endpoint or key. Credentials come from `.env` in the working directory (SHELDON's
    `load_dotenv`: the file wins over the shell) and are never written anywhere."""
    from sheldon.core.io import load_dotenv

    if model not in PRICES:
        raise ValueError(f"model {model!r} has no entry in the agent's price table; add it to llm.PRICES first")
    load_dotenv(env_file or Path.cwd() / ".env")
    # SHELDON's outer retry ladder (20, 40, 80 ... s): 8 attempts (about 85 min in all) rather than 5,
    # so a long throttle costs time, not a bo_ucb round. Read at every call; an explicit setting wins
    os.environ.setdefault("SHELDON_RETRY_ATTEMPTS", "8")
    missing = [k for k in ("OPENAI_BASE_URL", "OPENAI_API_KEY") if not os.environ.get(k)]
    if missing:
        raise RuntimeError(f"mode: llm needs {', '.join(missing)} (see .env.example)")
    return AgentLLM(model, temperature=temperature, reasoning_effort=reasoning_effort, max_tokens=max_tokens,
                    cache=RecordingCache(cache_path()), provider="openai")
