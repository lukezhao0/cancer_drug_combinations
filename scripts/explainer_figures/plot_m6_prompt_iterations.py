"""Figures for the M6 prompt-iterations walkthrough (the five paid plumbing rounds).

Reads the plumbing runs in the code repo and the LLM answer cache, and writes
`docs/explainers/figures/m6pi_*.png` plus `docs/explainers/figures/m6pi_numbers.json`.

    cd ~/projects/cancer_drug_combinations
    MPLCONFIGDIR=$TMPDIR .venv/bin/python scripts/explainer_figures/plot_m6_prompt_iterations.py

Runs (each `runs/<name>/runs/agent_no_lit__syn__s0.agent/`): m6_plumbing (v1), m6_plumbing_v2,
m6_plumbing_v3, m6_plumbing_v4, m6_plumbing_low. Every number is read from the run's logs
(`rounds.jsonl`, `llm_calls.jsonl`, `prompts.jsonl`, `state_final.json`) or from the raw answers in
`data_cache/llm_cache/agent.db`; nothing is typed in by hand.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt

CODE = Path.cwd()
OUT = Path(__file__).resolve().parents[2] / "docs" / "explainers" / "figures"
RUNS = [("v1", "m6_plumbing"), ("v2", "m6_plumbing_v2"), ("v3", "m6_plumbing_v3"), ("v4", "m6_plumbing_v4"),
        ("low", "m6_plumbing_low")]
H8 = 10 / 12

# reference palette (dataviz skill), validated light: slots 1-4; contrast WARN -> direct labels + table
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
TEXT, TEXT2, GRID, PALE = "#191919", "#666666", "#e6e6e6", "#cfe2f8"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID,
                     "axes.labelcolor": TEXT2, "xtick.color": TEXT2, "ytick.color": TEXT2,
                     "text.color": TEXT, "savefig.dpi": 200})


def jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def walk_submit(x):
    if isinstance(x, dict):
        if x.get("name") == "submit_analysis" and isinstance(x.get("input"), dict):
            yield x["input"]
        for y in x.values():
            yield from walk_submit(y)
    elif isinstance(x, list):
        for y in x:
            yield from walk_submit(y)


def capacity_from_prompt(user: str) -> int | None:
    """Rebuild the capacity (H67) from an assemble prompt's scope index, for runs made before
    `llm_capacity` was logged (v2, v3)."""
    if "## Which IDs" not in user:
        return None
    blk = user.split("## Which IDs", 1)[1].split("\n## ", 1)[0]
    per: dict[str, int] = {}
    cur = None
    for line in blk.splitlines():
        m = re.match(r"^- (h\d+)", line)
        if m:
            cur = m.group(1)
            per[cur] = 0
            continue
        m = re.search(r"(\d+) line\(s\) left", line)
        if m and cur:
            ids = len(re.findall(r"C\d{3,}", line.split(":", 1)[1]))
            more = re.search(r"\+(\d+) more", line)
            per[cur] += min(int(m.group(1)), ids + (int(more.group(1)) if more else 0))
    return min(sum(min(6, v) for v in per.values()), 12)


def refusal_kind(reason: str) -> str:
    if "not in the scope" in reason:
        return "outside the hypothesis' scope"
    if "no lines left" in reason:
        return "pair already full (5-line rule)"
    if "picks this round" in reason:
        return "hypothesis already has 6 picks"
    if "already in the batch" in reason:
        return "slot already taken"
    return "other"


def load(tag: str, name: str, db: sqlite3.Connection) -> dict:
    d = CODE / "runs" / name / "runs" / "agent_no_lit__syn__s0.agent"
    rounds = jsonl(d / "rounds.jsonl")
    calls = jsonl(d / "llm_calls.jsonl")
    prompts = jsonl(d / "prompts.jsonl")
    state = json.loads((d / "state_final.json").read_text())
    cap = []
    for r in rounds:
        if "llm_capacity" in r:
            cap.append(r["llm_capacity"])
        else:
            p = [x for x in prompts if x["stage"] == "assemble" and x["round"] == r["round"]]
            cap.append(capacity_from_prompt(p[0]["user"]) if p else None)
    proposed = with_content = 0
    for c in calls:
        if c["stage"] not in ("analysis", "analysis_recovery"):
            continue
        v = db.execute("select v from kv where k=?", (c["cache_key"],)).fetchone()
        if not v:
            continue
        raw = json.loads(v[0])
        if c["stage"] == "analysis_recovery":  # a structured answer, not a submit_analysis call
            try:
                found = [json.loads(raw.get("text") or "{}")]
            except json.JSONDecodeError:
                found = []
        else:
            found = list(walk_submit(raw))
        for inp in found:
            for ob in inp.get("observations", []):
                proposed += 1
                with_content += isinstance(ob, dict) and bool(str(ob.get("content") or "").strip())
    kinds = Counter(m.get("kind") for m in state["obs_meta"].values())
    reg = [e for r in rounds for e in r["events"] if e.get("op") == "register"]
    hyps = []  # (round, n_pairs) per valid registration
    for e in reg:
        m = re.search(r"(\d+) drug pairs", e.get("message", ""))
        if e.get("status") == "added" and m:
            hyps.append((e["round"], int(m.group(1))))
    stages = {}
    for c in calls:
        s = stages.setdefault(c["stage"], {"calls": 0, "in": 0, "out": 0})
        s["calls"] += 1
        s["in"] += c.get("input_tokens", 0) + c.get("cache_read_tokens", 0)
        s["out"] += c.get("output_tokens", 0)
    usd_round = Counter()
    for c in calls:
        usd_round[c["round"]] += c.get("usd", 0.0)
    return {
        "tag": tag, "rounds": len(rounds),
        "llm": [r["n_llm"] for r in rounds], "slots": [r["llm_slots"] for r in rounds], "capacity": cap,
        "refusals": Counter(refusal_kind(x["reason"]) for r in rounds for x in r.get("refusals", [])),
        "obs_proposed": proposed, "obs_with_content": with_content,
        "obs_saved": kinds.get("database", 0) + kinds.get("literature", 0),
        "hyp_valid": hyps, "hyp_invalid": sum(e.get("status") == "invalid" for e in reg),
        "stages": stages, "calls": len(calls), "usd": round(sum(c.get("usd", 0.0) for c in calls), 4),
        "usd_per_round": round(sum(usd_round.values()) / max(len(rounds), 1), 4),
        "out_per_round": round(sum(c.get("output_tokens", 0) for c in calls) / max(len(rounds), 1)),
    }


def clean(ax, grid="y"):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis=grid, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def title(fig, t, sub):
    fig.text(0.01, 0.985, t, fontsize=12.5, fontweight="bold", va="top", ha="left")
    fig.text(0.01, 0.93, sub, fontsize=9.5, color=TEXT2, va="top", ha="left")


def save(fig, name):
    fig.savefig(OUT / f"{name}.png", facecolor="white", bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def fig_share(R):
    labels = {"v1": "v1\nfirst run", "v2": "v2\nscope list,\nrepair", "v3": "v3\nrequired fields,\n'no or' warning",
              "v4": "v4\nneutral wording,\nbucket rule", "low": "low\nv4 prompts,\nthink less"}
    fig, ax = plt.subplots(figsize=(8.6, 4.2))
    xs = range(len(R))
    for i, r in enumerate(R):
        share = 100 * sum(r["llm"]) / sum(r["slots"])
        caps = [c for c in r["capacity"] if c is not None]
        top = share
        if len(caps) == r["rounds"]:
            cshare = 100 * sum(caps) / sum(r["slots"])
            ax.bar(i, cshare, width=0.62, color="white", edgecolor=BLUE, lw=1.4, ls=(0, (3, 2)), zorder=2)
            top = max(top, cshare)
        ax.bar(i, share, width=0.62, color=BLUE if share >= 100 * H8 else PALE, edgecolor=BLUE, lw=1.2, zorder=3)
        ax.text(i, top + 2, f"{share:.0f}%", ha="center", va="bottom", fontsize=11, fontweight="bold")
    ax.axhline(100 * H8, color=TEXT, lw=1.2, ls=(0, (5, 3)), zorder=4)
    ax.text(len(R) - 0.55, 100 * H8 + 1.5, "pilot rule H8: 83%", ha="right", va="bottom", fontsize=9.5)
    ax.set_xticks(list(xs), [labels[r["tag"]] for r in R], fontsize=9)
    ax.set_ylim(0, 110)
    ax.set_ylabel("share of the model's 36 slots it filled")
    ax.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    clean(ax)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(facecolor=BLUE, edgecolor=BLUE, label="picks the model made (dark: meets H8)"),
                       Patch(facecolor="white", edgecolor=BLUE, ls=(0, (3, 2)), label="picks its hypotheses could supply")],
              loc="lower left", frameon=False, fontsize=9, bbox_to_anchor=(0, 1.0), ncol=2)
    title(fig, "The model's share of the batch, run by run",
          "Each run is 3 rounds × 12 model slots. Dashed outline: room the live hypotheses offered (not logged in v1).")
    fig.subplots_adjust(top=0.76)
    save(fig, "m6pi_share")


def fig_capacity(R):
    rows = [(r["tag"], k + 1, c, p) for r in R if r["tag"] != "v1"
            for k, (c, p) in enumerate(zip(r["capacity"], r["llm"]))]
    fig, ax = plt.subplots(figsize=(8.6, 3.8))
    x = 0.0
    ticks, tl, sep = [], [], []
    prev = None
    for tag, k, c, p in rows:
        if prev is not None and tag != prev:
            x += 0.7
            sep.append(x - 0.85)
        ax.bar(x - 0.19, c, width=0.36, color="white", edgecolor=BLUE, lw=1.3, ls=(0, (3, 2)), zorder=2)
        ax.bar(x + 0.19, p, width=0.36, color=BLUE, zorder=3)
        ax.text(x + 0.19, p + 0.25, str(p), ha="center", fontsize=8.5)
        ticks.append(x)
        tl.append(f"r{k}")
        if k == 2:
            ax.text(x, -2.6, tag, ha="center", fontsize=10.5, fontweight="bold")
        prev = tag
        x += 1
    ax.set_xticks(ticks, tl, fontsize=8.5)
    ax.set_ylim(0, 13.5)
    ax.set_yticks([0, 4, 8, 12])
    ax.set_ylabel("picks, of 12 model slots")
    clean(ax)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(facecolor="white", edgecolor=BLUE, ls=(0, (3, 2)), label="room: picks the live hypotheses could supply"),
                       Patch(facecolor=BLUE, label="picks the model made")], loc="upper left", frameon=False, fontsize=9,
              ncol=2, bbox_to_anchor=(0, 1.08))
    title(fig, "Room vs picks, round by round",
          "Blue level with the outline: the model used all the room it had. In v3 and low the room itself was small (too few hypotheses).")
    fig.subplots_adjust(top=0.78, bottom=0.18)
    save(fig, "m6pi_capacity")


def fig_refusals(R):
    kinds = ["outside the hypothesis' scope", "slot already taken", "pair already full (5-line rule)",
             "hypothesis already has 6 picks"]
    colors = [BLUE, ORANGE, AQUA, YELLOW]
    fig, ax = plt.subplots(figsize=(8.6, 3.6))
    for i, r in enumerate(R):
        bottom = 0
        for k, col in zip(kinds, colors):
            n = r["refusals"].get(k, 0)
            if n:
                ax.bar(i, n, bottom=bottom, width=0.55, color=col, edgecolor="white", lw=2, zorder=3)
                if n >= 2:
                    ax.text(i, bottom + n / 2, str(n), ha="center", va="center", fontsize=9, color="white" if col == BLUE else TEXT)
                bottom += n
        ax.text(i, bottom + 0.3, f"{bottom}", ha="center", va="bottom", fontsize=11, fontweight="bold")
    ax.set_xticks(range(len(R)), [r["tag"] for r in R], fontsize=10.5)
    ax.set_ylabel("picks refused by code (3 rounds)")
    ax.set_ylim(0, 16.5)
    clean(ax)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(facecolor=c, label=k) for k, c in zip(kinds, colors)], loc="upper right", frameon=False, fontsize=9)
    title(fig, "Why picks were refused, run by run",
          "Each fix removed one kind of refusal. What is left are genuine rule hits; the repair try can refill those slots.")
    fig.subplots_adjust(top=0.8)
    save(fig, "m6pi_refusals")


def fig_observations(R):
    fig, ax = plt.subplots(figsize=(8.6, 3.6))
    for i, r in enumerate(R):
        w, n = r["obs_with_content"], r["obs_proposed"]
        ax.bar(i, w, width=0.55, color=BLUE, edgecolor="white", lw=2, zorder=3)
        ax.bar(i, n - w, bottom=w, width=0.55, color=ORANGE, edgecolor="white", lw=2, zorder=3)
        ax.text(i, n + 0.4, f"saved {r['obs_saved']}", ha="center", va="bottom", fontsize=10, fontweight="bold")
    ax.set_xticks(range(len(R)), [r["tag"] for r in R], fontsize=10.5)
    ax.set_ylabel("findings the model proposed")
    ax.set_ylim(0, max(r["obs_proposed"] for r in R) + 4)
    clean(ax)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(facecolor=BLUE, label="with a 'content' field"), Patch(facecolor=ORANGE, label="'content' field missing")],
              loc="upper right", frameon=False, fontsize=9)
    title(fig, "Findings (observations): proposed, and whether they could be saved",
          "Before v3 the form required nothing, so the model often left out the one field that holds the finding.")
    fig.subplots_adjust(top=0.8)
    save(fig, "m6pi_observations")


def fig_hypotheses(R):
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.6), gridspec_kw={"width_ratios": [1.25, 1]})
    ax = axes[0]
    w = 0.26
    for j, k in enumerate([1, 2, 3]):
        vals = [sum(1 for rr, _ in r["hyp_valid"] if rr == k) for r in R]
        col = [BLUE, ORANGE, AQUA][j]
        ax.bar([i + (j - 1) * w for i in range(len(R))], vals, width=w - 0.03, color=col, zorder=3, label=f"round {k}")
        for i, v in enumerate(vals):
            ax.text(i + (j - 1) * w, v + 0.1, str(v), ha="center", va="bottom", fontsize=8)
    ax.set_xticks(range(len(R)), [r["tag"] for r in R])
    ax.set_ylabel("new valid hypotheses")
    ax.set_ylim(0, 7)
    clean(ax)
    ax.legend(frameon=False, fontsize=8.5, loc="upper right", ncol=3)
    ax.set_title("How many new hypotheses each round", loc="left", fontsize=10, color=TEXT2)
    ax = axes[1]
    for i, r in enumerate(R):
        counts = Counter(p for _, p in r["hyp_valid"])
        for p, n in counts.items():  # equal values side by side, centred on the run
            for k in range(n):
                ax.plot(i + (k - (n - 1) / 2) * 0.15, p, "o", ms=7, color=BLUE, mec="white", mew=1.5, zorder=3)
    ax.axhline(1, color=TEXT2, lw=1, ls=(0, (3, 3)))
    ax.text(len(R) - 0.5, 1.4, "1 pair: full after 5 lines", ha="right", fontsize=8, color=TEXT2)
    ax.set_xticks(range(len(R)), [r["tag"] for r in R])
    ax.set_ylabel("drug pairs in its scope")
    ax.set_yscale("log")
    ax.set_yticks([1, 2, 5, 10, 30], ["1", "2", "5", "10", "30"])
    clean(ax)
    ax.set_title("How broad each hypothesis is", loc="left", fontsize=10, color=TEXT2)
    title(fig, "The hypothesis pool: how many, and how broad",
          "Few or single-pair hypotheses leave the model little room to pick (the 'buckets' of §6).")
    fig.subplots_adjust(top=0.74, wspace=0.32)
    save(fig, "m6pi_hypotheses")


def fig_tokens(R):
    by = {r["tag"]: r for r in R}
    stages = ["explore", "analysis", "assemble", "select", "comparative", "critic", "exploit"]
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.8), gridspec_kw={"width_ratios": [1.5, 1]})
    ax = axes[0]
    w = 0.38
    for j, (tag, col) in enumerate([("v4", BLUE), ("low", ORANGE)]):
        st = by[tag]["stages"]
        vals = [st[s]["out"] / st[s]["calls"] if s in st and st[s]["calls"] else 0 for s in stages]
        ax.barh([i + (j - 0.5) * w for i in range(len(stages))], vals, height=w - 0.04, color=col, zorder=3,
                label={"v4": "v4, default reasoning", "low": "low reasoning"}[tag])
        for i, v in enumerate(vals):
            ax.text(v + 6, i + (j - 0.5) * w, f"{v:.0f}", va="center", fontsize=8)
    ax.set_yticks(range(len(stages)), stages)
    ax.invert_yaxis()
    ax.set_xlabel("output tokens per call (a token is about ¾ of a word)")
    clean(ax, grid="x")
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")
    ax.set_title("What the model wrote, per call", loc="left", fontsize=10, color=TEXT2)
    ax = axes[1]
    vals = [100 * r["usd_per_round"] for r in R]
    ax.bar(range(len(R)), vals, width=0.55, color=[BLUE if r["tag"] != "low" else ORANGE for r in R], zorder=3)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.08, f"{v:.1f}¢", ha="center", va="bottom", fontsize=9)
    ax.set_xticks(range(len(R)), [r["tag"] for r in R])
    ax.set_ylabel("logged cost per round (US cents)")
    ax.set_ylim(0, max(vals) * 1.25)
    clean(ax)
    ax.set_title("Cost per round", loc="left", fontsize=10, color=TEXT2)
    title(fig, "Thinking less made the model say almost nothing",
          "Same prompts; only reasoning_effort changed. It was cheaper only because the answers were empty.")
    fig.subplots_adjust(top=0.74, wspace=0.42)
    save(fig, "m6pi_tokens")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(CODE / "data_cache" / "llm_cache" / "agent.db")
    R = [load(t, n, db) for t, n in RUNS]
    fig_share(R)
    fig_capacity(R)
    fig_refusals(R)
    fig_observations(R)
    fig_hypotheses(R)
    fig_tokens(R)
    nums = {r["tag"]: {k: (dict(v) if isinstance(v, Counter) else v) for k, v in r.items()} for r in R}
    (OUT / "m6pi_numbers.json").write_text(json.dumps(nums, indent=1, default=str) + "\n")
    for r in R:
        print(r["tag"], "llm", r["llm"], "cap", r["capacity"], "refused", dict(r["refusals"]),
              "obs", r["obs_proposed"], r["obs_with_content"], r["obs_saved"], "hyp", r["hyp_valid"], r["hyp_invalid"],
              "usd/round", r["usd_per_round"], "out/round", r["out_per_round"])


if __name__ == "__main__":
    main()
