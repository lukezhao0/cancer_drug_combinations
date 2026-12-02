"""Regenerate SHELDON final answers that were cut off by the output-token limit.

SHELDON's last step (`finalize`) is one model call that writes the answer from the finished
investigation. With gemini-4-hydrogen, hidden thinking tokens count against `max_tokens` (16k by
default), so some final calls stopped before the prediction table (`stop_reason: max_tokens`) and the
run recorded an empty answer. The rounds before it completed normally.

With `trace_prompts: true`, the trace stores that call's exact system prompt and messages. This
script resends them unchanged, through SHELDON's own OpenAI backend and its FinalOut answer schema,
with only `max_tokens` raised. Results go to a new folder `<run_dir>-recovered`. The original run is
not modified. Pairs whose final call finished normally are copied over unchanged.

    uv run python scripts/recover_finalize.py runs/<run_dir> [--max-tokens 48000]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
from pathlib import Path

from sheldon.core.io import load_dotenv
from sheldon.core.llm import OpenAIBackend
from sheldon.methods.sheldon.schemas import FinalOut

ROOT = Path(__file__).resolve().parents[1]


def final_call(trace: Path) -> dict | None:
    calls = [e for e in map(json.loads, trace.read_text().splitlines())
             if e.get("kind") == "llm" and e.get("tag") == "finalize"]
    return calls[-1] if calls else None


async def replay(backend: OpenAIBackend, call: dict, max_tokens: int):
    req = {"model": call["model"], "max_tokens": max_tokens, "messages": call["messages"], "system": call["system"]}
    return await backend.call(req, FinalOut)


async def main_async(args) -> int:
    load_dotenv(ROOT / ".env")
    src = args.run_dir.resolve()
    dst = src.with_name(src.name + "-recovered")
    dst.mkdir(exist_ok=True)
    shutil.copy(src / "config.json", dst / "config.json")
    backend = OpenAIBackend()
    sem = asyncio.Semaphore(args.jobs)
    rows = [json.loads(l) for l in (src / "predictions.jsonl").read_text().splitlines()]

    async def fix(rec: dict) -> dict:
        call = final_call(src / "traces" / f"{rec['task_id'].replace('+', '_')}.jsonl")
        if call is None or call.get("stop_reason") != "max_tokens":
            return rec | {"extra": {**(rec.get("extra") or {}), "finalize_replayed": False}}
        async with sem:
            res = await replay(backend, call, args.max_tokens)
        answer = (res.parsed.answer if res.parsed else "") or ""
        usage = dict(rec.get("usage") or {})
        for k in ("calls", "input_tokens", "output_tokens", "cache_read_tokens"):
            usage[k] = usage.get(k, 0) + getattr(res.usage, k, 0)
        usage["cost_usd"] = usage.get("cost_usd", 0) + res.usage.cost_usd
        print(f"{rec['task_id'][:40]:40s} stop={res.stop_reason} answer_chars={len(answer)}")
        return rec | {"answer": answer, "attempts": [answer], "usage": usage,
                      "extra": {**(rec.get("extra") or {}), "finalize_replayed": True,
                                "replay_max_tokens": args.max_tokens, "replay_stop_reason": res.stop_reason}}

    out = await asyncio.gather(*(fix(r) for r in rows))
    (dst / "predictions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in out))
    n = sum(r["extra"].get("finalize_replayed", False) for r in out)
    print(f"replayed {n} of {len(out)} final calls -> {dst}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--max-tokens", type=int, default=48000)
    ap.add_argument("--jobs", type=int, default=10)
    return asyncio.run(main_async(ap.parse_args(argv)))


if __name__ == "__main__":
    raise SystemExit(main())
