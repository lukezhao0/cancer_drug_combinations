"""One request budget for every process of a grid (2026-12-01: 4 and 6 workers hit Gemini's 429 together).

**Opt-in since 2026-12-01 (evening):** the key is now on AI Studio's paid tier, whose per-minute quota
is far above what our workers send (about 20 requests per minute each), so by default nothing is paced.
Set `COMBO_LLM_RPM` (or `COMBO_LLM_LIMIT=1`) to turn the limiter on, e.g. for a free-tier key.

Each worker of `eval.runner --workers N` is its own process with its own LLM client. Without a shared
limit they all send at full speed, hit the provider's per-minute quota at the same moment, back off on
the same schedule (SHELDON: 20, 40, 80 ... s) and collide again; after SHELDON's last attempt the round
falls back to `bo_ucb`, which spoils the campaign. This module makes the workers share one budget:

- **requests and input tokens per minute**, counted over the last 60 s across all processes, in a small
  JSON state file guarded by `fcntl.flock` (next to the LLM cache, so every worker of every grid on this
  machine shares it);
- **a shared pause:** a 429 sets `pause_until` for everyone, from the provider's retry hint (Gemini's
  `retryDelay`, or `Retry-After`), else 30 s, and never more than `MAX_PAUSE` (a daily-quota 429 asked
  for 41,879 s and froze every worker for 11.6 h; past the cap, SHELDON's retry ladder decides);
- **self-tuning:** each 429 lowers the shared request rate by 30% (not below `MIN_RPM`); every minute
  without one raises it by 10% of the configured maximum. So it settles just under the real quota
  even when that quota is unknown.

Only live provider requests pass through here (cache hits never reach the backend). The limiter
changes when a request is sent, never what is sent or answered, so it is not part of a campaign's
settings. Settings: `COMBO_LLM_RPM` (60 when only `COMBO_LLM_LIMIT=1` is set) and `COMBO_LLM_TPM`
(default 1,000,000) are the ceilings; unset (the default), or `COMBO_LLM_LIMIT=0`, the limiter is off. Every 429 is logged in full to
`rate_limit.log` next to the state file (the provider's message names the quota that was hit).
"""

from __future__ import annotations

import asyncio
import fcntl
import json
import os
import re
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

WINDOW = 60.0
MIN_RPM = 4.0
DEFAULT_RPM = 60.0
DEFAULT_TPM = 1_000_000.0
DEFAULT_PAUSE = 30.0
#: the longest shared pause one 429 can impose (seconds)
MAX_PAUSE = 300.0
DECREASE = 0.7
#: share of the ceiling regained per minute without a 429
INCREASE = 0.1


def estimate_tokens(req: dict[str, Any]) -> int:
    """Input tokens of a request, roughly (characters / 4 of everything sent)."""
    text = json.dumps([req.get("system"), req.get("messages"), req.get("tools")], default=str, ensure_ascii=False)
    return max(1, len(text) // 4)


def retry_hint(e: Exception) -> float | None:
    """Seconds the provider asks us to wait: `Retry-After`, else Gemini's `retryDelay` in the body."""
    resp = getattr(e, "response", None)
    headers = getattr(resp, "headers", None) or {}
    try:
        v = headers.get("retry-after")
        if v:
            return float(v)
    except (TypeError, ValueError):
        pass
    # Gemini: `"retryDelay": "33s"` in the body's details, or "Please retry in 12.3s." in the message
    m = re.search(r"(?:retry[_ ]?delay\W+|retry in\s+)(\d+(?:\.\d+)?)\s*s", str(getattr(e, "body", "") or "") + " "
                  + str(e), re.I)
    return float(m.group(1)) if m else None


def status_of(e: Exception) -> int | None:
    s = getattr(e, "status_code", None) or getattr(getattr(e, "response", None), "status_code", None)
    return s if isinstance(s, int) else None


class SharedRateLimit:
    def __init__(self, state_path: Path, rpm: float = DEFAULT_RPM, tpm: float = DEFAULT_TPM,
                 clock=time.time, sleep=asyncio.sleep) -> None:
        self.path = Path(state_path)
        self.lock_path = self.path.with_suffix(self.path.suffix + ".lock")
        self.log_path = self.path.parent / "rate_limit.log"
        self.max_rpm, self.tpm = float(rpm), float(tpm)
        self._clock, self._sleep = clock, sleep
        self.waited = 0.0
        self.throttles = 0

    @classmethod
    def from_env(cls, state_dir: Path) -> SharedRateLimit | None:
        """The limiter, or None (the default): on only with `COMBO_LLM_RPM` set or `COMBO_LLM_LIMIT=1`,
        and `COMBO_LLM_LIMIT=0` always wins."""
        flag = os.environ.get("COMBO_LLM_LIMIT", "").strip()
        if flag == "0" or (flag != "1" and not os.environ.get("COMBO_LLM_RPM", "").strip()):
            return None
        return cls(Path(state_dir) / "rate_limit.json", float(os.environ.get("COMBO_LLM_RPM", DEFAULT_RPM)),
                   float(os.environ.get("COMBO_LLM_TPM", DEFAULT_TPM)))

    @contextmanager
    def _state(self) -> Iterator[dict[str, Any]]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                try:
                    st = json.loads(self.path.read_text())
                except (FileNotFoundError, json.JSONDecodeError):
                    st = {}
                now = self._clock()
                st.setdefault("events", [])
                st.setdefault("pause_until", 0.0)
                st.setdefault("rpm", self.max_rpm)
                st.setdefault("adjusted", now)
                st["rpm"] = min(float(st["rpm"]), self.max_rpm)  # a lowered ceiling applies at once
                st["events"] = [e for e in st["events"] if now - e[0] < WINDOW]
                # recover: +10% of the ceiling per quiet minute
                quiet = now - float(st["adjusted"])
                if quiet >= WINDOW and st["rpm"] < self.max_rpm:
                    steps = int(quiet // WINDOW)
                    st["rpm"] = min(self.max_rpm, st["rpm"] + steps * INCREASE * self.max_rpm)
                    st["adjusted"] = float(st["adjusted"]) + steps * WINDOW
                yield st
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(st))
                tmp.replace(self.path)
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    def _try(self, tokens: int) -> float:
        """0 if the request may go now (and is recorded), else the seconds to wait before retrying."""
        with self._state() as st:
            now = self._clock()
            if now < st["pause_until"]:
                return st["pause_until"] - now
            ev = st["events"]
            n, used = len(ev), sum(e[1] for e in ev)
            rpm = max(MIN_RPM, float(st["rpm"]))
            # spread requests evenly: at most one per 60/rpm seconds, and at most rpm per window
            gap = WINDOW / rpm
            last = max((e[0] for e in ev), default=-1e18)
            if n >= rpm:
                return ev[0][0] + WINDOW - now + 0.01
            if now - last < gap:
                return gap - (now - last)
            if ev and used + tokens > self.tpm:
                return ev[0][0] + WINDOW - now + 0.01
            ev.append([now, int(tokens)])
            return 0.0

    async def acquire(self, tokens: int) -> float:
        """Wait until this request fits the shared budget; returns the seconds waited."""
        waited = 0.0
        while True:
            w = self._try(tokens)
            if w <= 0:
                self.waited += waited
                return waited
            w = min(max(w, 0.05), WINDOW)
            await self._sleep(w)
            waited += w

    def throttled(self, e: Exception) -> float:
        """A 429: pause everyone, lower the shared rate, log the provider's message. Returns the pause."""
        hint = retry_hint(e)
        pause = min(hint if hint is not None else DEFAULT_PAUSE, MAX_PAUSE)
        with self._state() as st:
            now = self._clock()
            st["pause_until"] = max(float(st["pause_until"]), now + pause)
            st["rpm"] = max(MIN_RPM, float(st["rpm"]) * DECREASE)
            st["adjusted"] = now
            rpm = st["rpm"]
        self.throttles += 1
        with self.log_path.open("a") as f:
            f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "pid": os.getpid(), "pause_s": pause,
                                "hint_s": hint,
                                "rpm_now": round(rpm, 1), "message": str(e)[:2000],
                                "body": str(getattr(e, "body", ""))[:2000]}) + "\n")
        return pause
