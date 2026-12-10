"""A single conversation with command execution and artifact submission; no prescribed stages."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import yaml

from combo_agent.coding_agent.runtime.taskkit import check
from combo_agent.coding_agent.workspace import prepare, write_json
from combo_agent.heldout import TASKS_FILE

ACTION_FORMAT = {"type": "json_schema", "json_schema": {"name": "agent_action", "strict": True,
    "schema": {"type": "object", "properties": {
        "action": {"type": "string", "enum": ["run_command", "submit", "finish"]},
        "argument": {"type": "string"}, "message": {"type": "string"}},
        "required": ["action", "argument", "message"], "additionalProperties": False}}}

ACTION_HELP = """Return a JSON action with keys action, argument, and message (a brief optional status).
Available actions:
- run_command: argument is a shell command to execute in /work. Files persist; no network access.
- submit: argument is the absolute path to your predictor. Executes it and checks output format;
  returns no accuracy feedback. You can repair and resubmit before finishing.
- finish: argument is empty. Ends the session with the last valid submission.
Execution results arrive in the next user message. These messages are tool feedback, not human advice.
"""


class Container:
    def __init__(self, folder: Path, image: str):
        self.folder, self.image = folder.resolve(), image
        self.name = "combo-agent-" + uuid.uuid4().hex

    def __enter__(self):
        subprocess.run([
            "docker", "run", "--detach", "--name", self.name, "--network", "none",
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", "2g", "--cpus", "2", "--pids-limit", "128",
            "--tmpfs", "/tmp:rw,nosuid,size=256m",
            "--mount", f"type=bind,src={self.folder / 'task'},dst=/task,readonly",
            "--mount", f"type=bind,src={self.folder / 'work'},dst=/work",
            self.image,
        ], check=True, capture_output=True, text=True, timeout=30)
        return self

    def exec(self, command: list[str], seconds: float) -> tuple[int, str]:
        # timeout runs INSIDE the container, so killing the docker client cannot leave a job running.
        import tempfile

        seconds = max(1, min(int(seconds), 600))
        with tempfile.TemporaryFile() as out:
            try:
                result = subprocess.run(["docker", "exec", self.name, "timeout", "--signal=KILL",
                                         str(seconds), *command], stdout=out, stderr=subprocess.STDOUT,
                                        timeout=seconds + 10)
            except subprocess.TimeoutExpired:
                # Also stop background descendants and an unresponsive exec transport.
                subprocess.run(["docker", "kill", self.name], capture_output=True, timeout=15)
                return 124, "Execution timed out; container stopped."
            size = out.tell()
            out.seek(max(0, size - 24000))
            text = out.read().decode(errors="replace")
            return result.returncode, ("[output truncated to last 24000 bytes]\n" if size > 24000 else "") + text

    def __exit__(self, *_):
        subprocess.run(["docker", "rm", "--force", self.name], capture_output=True, timeout=30)


def event(path: Path, **data) -> None:
    with path.open("a") as handle:
        handle.write(json.dumps({"unix_time": time.time(), **data}, allow_nan=False) + "\n")


def validate_config(config: dict) -> None:
    for name in ("model", "image"):
        if not isinstance(config.get(name), str) or not config[name]:
            raise ValueError(f"config requires {name}")
    for name in ("max_calls", "max_output_tokens", "max_seconds", "command_seconds", "max_usd",
                 "input_usd_per_million", "output_usd_per_million"):
        value = config.get(name)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"set a positive {name}; model prices must be verified before a paid run")
    for name in ("max_calls", "max_output_tokens"):
        if not isinstance(config[name], int):
            raise ValueError(f"{name} must be an integer")
    if "cached_input_usd_per_million" in config:
        value = config["cached_input_usd_per_million"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError("cached_input_usd_per_million must be finite and nonnegative")
    concurrency = config.get("concurrency", 1)
    if isinstance(concurrency, bool) or not isinstance(concurrency, int) or concurrency < 1:
        raise ValueError("concurrency must be a positive integer")


def run_task(folder: Path, config: dict, client, container_factory=Container) -> dict:
    spec = json.loads((folder / "task/input/task.json").read_text())
    trace = folder / "trace.jsonl"
    limits = {k: config[k] for k in ("max_calls", "max_output_tokens", "max_seconds", "command_seconds", "max_usd")}
    messages = [{"role": "system", "content": "You are solving a prediction task in an isolated coding environment. "
                 "Choose your own approach. Follow the task's input and submission contract.\n" + ACTION_HELP},
                {"role": "user", "content": (folder / "task/TASK.md").read_text() +
                 "\nResource limits: " + json.dumps(limits) +
                 "\nRead /task/DATA_DICTIONARY.md for the data and validation interface."}]
    usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "cost_usd": 0.0}
    write_json(folder / "usage.json", usage)
    start = time.monotonic()
    prediction = None
    stop = "max_calls"
    with container_factory(folder, config["image"]) as sandbox:
        for _ in range(config["max_calls"]):
            remaining = config["max_seconds"] - (time.monotonic() - start)
            if remaining <= 0:
                stop = "max_seconds"
                break
            # Reserve a conservative request allowance; actual provider usage is recorded below.
            # Byte count is an estimate, not a provider-enforced billing limit.
            reserve = (len(json.dumps([messages, ACTION_FORMAT]).encode()) * config["input_usd_per_million"] +
                       config["max_output_tokens"] * config["output_usd_per_million"]) / 1e6
            if usage["cost_usd"] + reserve > config["max_usd"]:
                stop = "cost_reserve"
                break
            request = {"model": config["model"], "messages": messages, "response_format": ACTION_FORMAT,
                       "max_completion_tokens": config["max_output_tokens"]}
            if config.get("reasoning_effort"):
                request["reasoning_effort"] = config["reasoning_effort"]
            event(trace, kind="request", request=request)
            usage["calls"] += 1
            write_json(folder / "usage.json", {**usage, "cost_usd": usage["cost_usd"] + reserve})
            try:
                response = client.chat.completions.create(**request, timeout=min(remaining, 180))
            except Exception as exc:
                # Do not retry a possibly billed request, or log credentials/SDK exception bodies.
                usage["cost_usd"] += reserve
                write_json(folder / "usage.json", usage)
                event(trace, kind="api_error", error_type=type(exc).__name__, reserved_usd=reserve)
                stop = "api_error"
                break
            event(trace, kind="response", response=response.model_dump(mode="json"))
            u = response.usage
            if u is None:
                usage["cost_usd"] += reserve
                write_json(folder / "usage.json", usage)
                stop = "missing_usage"
                break
            cached = getattr(getattr(u, "prompt_tokens_details", None), "cached_tokens", 0) or 0
            usage["input_tokens"] += u.prompt_tokens - cached
            usage["cache_read_tokens"] += cached
            usage["output_tokens"] += u.completion_tokens
            usage["cost_usd"] += ((u.prompt_tokens - cached) * config["input_usd_per_million"] +
                                  cached * config.get("cached_input_usd_per_million", config["input_usd_per_million"]) +
                                  u.completion_tokens * config["output_usd_per_million"]) / 1e6
            write_json(folder / "usage.json", usage)
            message = response.choices[0].message
            messages.append({"role": "assistant", "content": message.content or ""})
            try:
                action = json.loads(message.content or "")
                if action.get("action") not in ("run_command", "submit", "finish") or not isinstance(action.get("argument"), str):
                    raise ValueError("invalid action")
            except (ValueError, AttributeError):
                messages.append({"role": "user", "content": "Invalid action JSON. " + ACTION_HELP})
                continue
            if action["action"] == "finish":
                if prediction is not None:
                    stop = "submitted"
                    break
                messages.append({"role": "user", "content":
                                 "No valid submission is recorded. Use submit to execute your predictor and check its output."})
                continue
            remaining = config["max_seconds"] - (time.monotonic() - start)
            try:
                if remaining <= 0 or usage["cost_usd"] >= config["max_usd"]:
                    raise ValueError("task resource limit reached")
                if action["action"] == "run_command":
                    code, output = sandbox.exec(["bash", "-lc", action["argument"]],
                                                min(remaining, config["command_seconds"]))
                    result = {"exit_code": code, "output": output}
                else:
                    # Invalidate the previous submission before attempting a replacement.
                    prediction = None
                    code, output = sandbox.exec(["python", "/task/taskkit.py", "submit", action["argument"]],
                                                min(remaining, config["command_seconds"]))
                    if code:
                        raise ValueError(output)
                    # Read via the isolated process, never follow agent-created host symlinks.
                    remaining = config["max_seconds"] - (time.monotonic() - start)
                    code, output = sandbox.exec(["cat", "/work/predictions.json"], min(10, max(1, remaining)))
                    if code:
                        raise ValueError(output)
                    prediction = check(json.loads(output), [t["cellosaurus_ac"] for t in spec["targets"]])
                    result = {"valid": True, "n_targets": len(prediction), "accuracy_feedback": None}
            except (KeyError, ValueError, TypeError) as exc:
                result = {"error": str(exc)}
            except Exception as exc:
                result = {"error": f"execution infrastructure error: {type(exc).__name__}"}
            # Opt in: the original scored pilot did not include resource feedback in tool messages.
            if config.get("resource_feedback", False):
                result["resources"] = {"calls_used": usage["calls"], "max_calls": config["max_calls"],
                                       "cost_usd": usage["cost_usd"], "max_usd": config["max_usd"],
                                       "seconds_left": max(0, round(config["max_seconds"] - (time.monotonic() - start), 1))}
            event(trace, kind="tool", name=action["action"], argument=action["argument"], result=result)
            messages.append({"role": "user", "content": "Execution result: " + json.dumps(result)})
    record = {"task_id": spec["id"], "answer": json.dumps(prediction) if prediction is not None else "",
              "usage": usage, "wall_s": time.monotonic() - start,
              "extra": {"stop": stop, "submitted": prediction is not None}}
    write_json(folder / "result.json", record)
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--limit", type=int, help="prepare a subset for development only")
    args = parser.parse_args()
    if args.action == "prepare":
        specs = json.loads(TASKS_FILE.read_text())["tasks"]
        ids = [t["id"] for t in specs[:args.limit]] if args.limit is not None else None
        prepare(args.root, ids)
        print(f"Prepared {len(ids) if ids is not None else len(specs)} tasks in {args.root}")
        return
    if not args.config:
        parser.error("run requires --config")
    config = yaml.safe_load(args.config.read_text())
    validate_config(config)
    # A separate ignored env file avoids reusing the existing Gemini credentials.
    from sheldon.core.io import load_dotenv
    from openai import OpenAI

    load_dotenv(Path.cwd() / "coding-agent.env")
    load_dotenv(Path.cwd() / ".env")  # use only CODING_AGENT_*; never reuse OPENAI_* Gemini credentials
    key = os.environ.get("CODING_AGENT_API_KEY")
    base = os.environ.get("CODING_AGENT_BASE_URL") or config.get("base_url", "https://api.openai.com/v1")
    if not key:
        parser.error("set CODING_AGENT_API_KEY in coding-agent.env or the process environment")
    manifest = json.loads((args.root / "manifest.json").read_text())
    if manifest["tasks_sha256"] != hashlib.sha256(TASKS_FILE.read_bytes()).hexdigest():
        raise ValueError("frozen task list changed")
    for entry in manifest["tasks"]:
        for name, expected in entry["input_sha256"].items():
            path = args.root / entry["folder"] / "task" / name
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError(f"input changed: {entry['id']}: {name}")
    predictions = args.root / "predictions.jsonl"
    if predictions.exists() or (args.root / "config.json").exists():
        raise ValueError("run directory already started; prepare a fresh root")
    image = subprocess.run(["docker", "image", "inspect", config["image"]], check=True,
                           capture_output=True, text=True, timeout=30)
    # Pin execution to the inspected image ID even if the tag is moved during a run.
    config = {**config, "image": json.loads(image.stdout)[0]["Id"], "base_url": base}
    source_hashes = {str(p.relative_to(Path(__file__).parent)): hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in sorted(Path(__file__).parent.rglob("*"))
                     if p.is_file() and (p.suffix == ".py" or p.name == "Dockerfile")}
    for name in source_hashes:
        destination = args.root / "harness-source" / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(__file__).parent / name, destination)
    write_json(args.root / "config.json", {"config": config, "task_manifest": manifest,
                                           "harness_sha256": source_hashes})
    client = OpenAI(api_key=key, base_url=base, max_retries=0)

    def run_entry(entry):
        folder = args.root / entry["folder"]
        try:
            record = run_task(folder, config, client)
        except Exception as exc:
            # Infrastructure failures still occupy their scheduled row in the evaluation.
            partial = folder / "usage.json"
            record = {"task_id": entry["id"], "answer": "",
                      "usage": json.loads(partial.read_text()) if partial.exists() else {},
                      "extra": {"stop": "infrastructure_error", "error_type": type(exc).__name__}}
            write_json(folder / "result.json", record)
        return record

    # Conversations, containers, and data are independent. Only this thread writes the run index.
    try:
        with ThreadPoolExecutor(max_workers=config.get("concurrency", 1)) as pool:
            futures = [pool.submit(run_entry, entry) for entry in manifest["tasks"]]
            for future in as_completed(futures):
                record = future.result()
                event(predictions, **record)
                print(record["task_id"], record["extra"], flush=True)
    finally:
        client.close()


if __name__ == "__main__":
    main()
