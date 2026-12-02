"""The shared provider budget (`selectors/agent/ratelimit.py`): workers share one state file."""

from __future__ import annotations

import asyncio
import json

import pytest

from combo_agent.selectors.agent import ratelimit as RL


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t

    async def sleep(self, s: float) -> None:
        self.t += s


class Throttled(Exception):
    status_code = 429

    def __init__(self, msg="Resource exhausted. Please retry in 12s", headers=None, body=None):
        super().__init__(msg)
        self.body = body
        self.response = type("R", (), {"status_code": 429, "headers": headers or {}})()


def pair(tmp_path, clock, rpm=6, tpm=1e9):
    """Two limiters on one state file: two worker processes."""
    path = tmp_path / "rate_limit.json"
    return [RL.SharedRateLimit(path, rpm, tpm, clock=clock, sleep=clock.sleep) for _ in range(2)]


def test_two_workers_share_one_request_budget(tmp_path):
    clock = Clock()
    a, b = pair(tmp_path, clock, rpm=6)
    sent = []
    for i in range(12):
        w = a if i % 2 else b
        asyncio.run(w.acquire(10))
        sent.append(clock.t)
    # 6 per minute between them, evenly spaced: 12 requests take 11 gaps of 10 s
    assert sent[-1] - sent[0] == pytest.approx(110, abs=0.5)
    assert all(t2 - t1 >= 10 - 1e-6 for t1, t2 in zip(sent, sent[1:]))


def test_tokens_per_minute_are_shared_too(tmp_path):
    clock = Clock()
    a, b = pair(tmp_path, clock, rpm=1000, tpm=100)
    asyncio.run(a.acquire(80))
    t0 = clock.t
    asyncio.run(b.acquire(80))  # would exceed 100 tokens in the window: waits for the first to age out
    assert clock.t - t0 >= 59.9


def test_a_429_pauses_every_worker_and_lowers_the_rate_then_it_recovers(tmp_path):
    clock = Clock()
    a, b = pair(tmp_path, clock, rpm=60)
    assert a.throttled(Throttled()) == 12  # Gemini's "retry in 12s"
    t0 = clock.t
    asyncio.run(b.acquire(1))  # the other worker waits out the pause
    assert clock.t - t0 >= 12
    st = json.loads((tmp_path / "rate_limit.json").read_text())
    assert st["rpm"] == pytest.approx(42)
    log = [json.loads(x) for x in (tmp_path / "rate_limit.log").read_text().splitlines()]
    assert log[0]["pause_s"] == 12 and "retry in 12s" in log[0]["message"]
    for _ in range(3):
        a.throttled(Throttled(headers={"retry-after": "5"}))
    assert json.loads((tmp_path / "rate_limit.json").read_text())["rpm"] >= RL.MIN_RPM
    clock.t += 10 * 60  # ten quiet minutes: back to the ceiling
    asyncio.run(a.acquire(1))
    assert json.loads((tmp_path / "rate_limit.json").read_text())["rpm"] == pytest.approx(60)


def test_retry_hints():
    assert RL.retry_hint(Throttled(headers={"retry-after": "7"})) == 7
    assert RL.retry_hint(Throttled(msg="429", body={"details": [{"retryDelay": "33s"}]})) == 33
    assert RL.retry_hint(Throttled(msg="429 quota exceeded")) is None


def test_the_backend_waits_for_the_budget_and_reports_a_429(tmp_path, monkeypatch):
    from combo_agent.selectors.agent import llm

    clock = Clock()
    lim = RL.SharedRateLimit(tmp_path / "rate_limit.json", 60, 1e9, clock=clock, sleep=clock.sleep)
    backend = llm.AgentBackend("http://localhost:1/v1", "k", limiter=lim)
    assert backend.client.max_retries == 0  # the SDK must not resend past the shared budget
    calls = []

    async def fake_call(self, req, schema):
        calls.append(req)
        raise Throttled()

    monkeypatch.setattr(llm.OpenAIBackend, "call", fake_call)
    with pytest.raises(Throttled):
        asyncio.run(backend.call({"messages": [{"role": "user", "content": "hi"}]}, None))
    assert len(calls) == 1 and lim.throttles == 1
    assert json.loads((tmp_path / "rate_limit.json").read_text())["pause_until"] >= clock.t + 12


def test_the_limiter_is_opt_in(tmp_path, monkeypatch):
    """Paid tier (2026-12-01): nothing is paced unless COMBO_LLM_RPM or COMBO_LLM_LIMIT=1 is set."""
    for k in ("COMBO_LLM_LIMIT", "COMBO_LLM_RPM", "COMBO_LLM_TPM"):
        monkeypatch.delenv(k, raising=False)
    assert RL.SharedRateLimit.from_env(tmp_path) is None
    monkeypatch.setenv("COMBO_LLM_LIMIT", "1")
    lim = RL.SharedRateLimit.from_env(tmp_path)
    assert lim.max_rpm == RL.DEFAULT_RPM and lim.path.parent == tmp_path
    monkeypatch.delenv("COMBO_LLM_LIMIT")
    monkeypatch.setenv("COMBO_LLM_RPM", "30")
    assert RL.SharedRateLimit.from_env(tmp_path).max_rpm == 30
    monkeypatch.setenv("COMBO_LLM_LIMIT", "0")  # off wins over a ceiling
    assert RL.SharedRateLimit.from_env(tmp_path) is None


def test_without_the_limiter_requests_go_straight_out_with_sdk_retries(tmp_path, monkeypatch):
    from sheldon.core.llm import OpenAIBackend

    from combo_agent.selectors.agent import llm

    for k in ("COMBO_LLM_LIMIT", "COMBO_LLM_RPM"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("COMBO_AGENT_LLM_CACHE", str(tmp_path / "agent.db"))
    m = llm.AgentLLM("gemini-3.5-flash-lite", provider="openai", base_url="http://localhost:1/v1", api_key="k")
    backend = m._backend()
    assert backend.limiter is None
    default = OpenAIBackend.__init__.__defaults__[-1]
    assert backend.client.max_retries == default > 0  # SHELDON's default quick retries kept
    calls = []

    async def fake_call(self, req, schema):
        calls.append(req)
        return "answer"

    monkeypatch.setattr(llm.OpenAIBackend, "call", fake_call)
    assert asyncio.run(backend.call({"messages": []}, None)) == "answer" and len(calls) == 1
    assert not (tmp_path / "rate_limit.json").exists()  # no shared state touched


def test_a_daily_quota_hint_is_capped(tmp_path):
    clock = Clock()
    (a,) = pair(tmp_path, clock)[:1]
    assert a.throttled(Throttled(msg="429", body={"details": [{"retryDelay": "41879s"}]})) == RL.MAX_PAUSE
    log = json.loads((tmp_path / "rate_limit.log").read_text().splitlines()[0])
    assert log["pause_s"] == RL.MAX_PAUSE and log["hint_s"] == 41879
