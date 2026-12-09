"""Figures for docs/explainers/m8-results-explained.{md,html}: the agent grid's results (read-only on runs/).

Run from the code repo root:
    MPLCONFIGDIR=$TMPDIR/mpl .venv/bin/python scripts/explainer_figures/make_m8_results_figures.py

Inputs: runs/m8_agent_v3/{per_run_m8,results}.parquet, runs/m8_agent_v3/runs/*.agent/picks.jsonl and the
campaigns' reveals, runs/m8_agent_v3/m7/*.parquet, data_cache/processed/{cells,m2/pair_fame}.parquet.
Writes PNGs and m8r_numbers.json to docs/explainers/figures/ (prefix m8r_).
"""

from __future__ import annotations

import glob
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

GRID = Path("runs/m8_agent_v3")
OUT = Path("docs/explainers/figures")
OUT.mkdir(parents=True, exist_ok=True)
INK, INK2, MUTED, GRIDC, AXIS, SURFACE = "#17232b", "#5a6b75", "#93a4ae", "#e3e9ec", "#c8d2d7", "#ffffff"
C = {"bo_ucb": "#0f7c84", "standin_k8": "#93a4ae", "agent": "#c2410c", "agent_no_lit": "#b7791f",
     "agent_single_hyp": "#7c5cbf", "agent_masked": "#2f7d4a", "greedy": "#5a6b75", "bo_qei": "#3b82c4",
     "random": "#c8d2d7"}
LABEL = {"bo_ucb": "BO (bo_ucb)", "standin_k8": "no-skill stand-in", "agent": "agent",
         "agent_no_lit": "agent, no literature", "agent_single_hyp": "agent, one hypothesis",
         "agent_masked": "agent, names hidden", "greedy": "greedy", "bo_qei": "bo_qei", "random": "random"}
ARMS = ["bo_ucb", "standin_k8", "agent_masked", "agent_single_hyp", "agent", "agent_no_lit"]
plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "text.color": INK, "font.size": 10.5, "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRIDC, "grid.linewidth": 0.7, "axes.axisbelow": True,
    "lines.linewidth": 2.2, "savefig.dpi": 170})
rng = np.random.default_rng(0)
numbers: dict = {}


def save(fig, name):
    fig.savefig(OUT / name, bbox_inches="tight")
    plt.close(fig)
    print("wrote", OUT / name)


per = pd.read_parquet(GRID / "per_run_m8.parquet")
res = pd.read_parquet(GRID / "results.parquet")

# 1. the primary score per seed, every arm, synergy and killing
fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
for ax, tgt, title in [(axes[0], "syn", "Synergy: capped3 (primary score)"), (axes[1], "inh", "Killing: capped3")]:
    arms = [a for a in ARMS if a in set(per[per.target == tgt].selector)]
    ucb = per[(per.selector == "bo_ucb") & (per.target == tgt)]["capped3_at_320"].mean()
    for i, arm in enumerate(arms):
        v = per[(per.selector == arm) & (per.target == tgt)].sort_values("seed")["capped3_at_320"].to_numpy()
        ax.scatter(v, i + rng.uniform(-0.15, 0.15, len(v)), s=26, color=C[arm], alpha=0.75, edgecolor="white", lw=0.6, zorder=3)
        ax.plot([v.mean()] * 2, [i - 0.32, i + 0.32], color=INK, lw=2.5, zorder=4)
        ax.annotate(f"{v.mean():.1f}", (v.mean(), i + 0.36), ha="center", fontsize=9, color=INK)
        numbers.setdefault("capped3", {}).setdefault(tgt, {})[arm] = round(float(v.mean()), 1)
    ax.axvline(ucb, color=C["bo_ucb"], lw=1, ls="--")
    ax.set_yticks(range(len(arms)), [LABEL[a] for a in arms])
    ax.set_xlabel("capped3 hits in 320 experiments (dots: 10 seeds; bar: mean)")
    ax.set_title(title)
save(fig, "m8r_capped3_by_arm.png")

# 2. paired difference from bo_ucb, synergy
fig, ax = plt.subplots(figsize=(8, 3.8))
base = per[(per.selector == "bo_ucb") & (per.target == "syn")].set_index("seed")["capped3_at_320"]
arms = [a for a in ARMS if a != "bo_ucb"]
for i, arm in enumerate(arms):
    g = per[(per.selector == arm) & (per.target == "syn")].set_index("seed")["capped3_at_320"]
    d = (g - base).dropna().to_numpy()
    ax.scatter(d, i + rng.uniform(-0.12, 0.12, len(d)), color=C[arm], s=28, alpha=0.8, edgecolor="white", lw=0.6, zorder=3)
    means = d[rng.integers(0, len(d), (4000, len(d)))].mean(1)
    lo, hi = np.quantile(means, [0.025, 0.975])
    ax.plot([lo, hi], [i, i], color=INK, lw=1.5, zorder=4)
    ax.plot([d.mean()], [i], "o", color=INK, ms=6, zorder=5)
    ax.annotate(f"{d.mean():+.1f}  ({int((d > 0).sum())}/10 seeds ahead)", (38, i), va="center", fontsize=9, color=INK2)
ax.axvline(0, color=C["bo_ucb"], lw=1.2)
ax.set_yticks(range(len(arms)), [LABEL[a] for a in arms])
ax.set_xlabel("synergy capped3 minus BO's, same seed (dots: seeds; black: mean and 95% interval)")
ax.set_title("Same starting data, same budget: how much worse than BO?")
ax.set_xlim(-95, 75)
save(fig, "m8r_paired_vs_bo.png")

# 3. discovery curves
fig, axes = plt.subplots(1, 2, figsize=(12, 4.4))
for ax, tgt, title in [(axes[0], "syn", "Synergy hits over time"), (axes[1], "inh", "Killing hits over time")]:
    for arm in ["bo_ucb", "agent_masked", "agent_single_hyp", "agent", "agent_no_lit", "random"]:
        g = res[(res.selector == arm) & (res.target == tgt)]
        if not len(g):
            continue
        wide = g.pivot_table(index="seed", columns="n_charged", values=f"hits_{tgt}")
        x, v = wide.columns.to_numpy(), wide.to_numpy()
        m = v[rng.integers(0, len(v), (2000, len(v)))].mean(1)
        ax.fill_between(x, *np.quantile(m, [0.025, 0.975], axis=0), color=C[arm], alpha=0.12, lw=0)
        ax.plot(x, v.mean(0), color=C[arm], label=LABEL[arm])
    ax.set_xlabel("experiments run (the free 32 starting results excluded)")
    ax.set_ylabel("hits found so far")
    ax.set_title(title)
axes[0].legend(frameon=False, fontsize=9, loc="upper left")
save(fig, "m8r_discovery_curves.png")

# 4. hit rate of the LLM's own picks vs the BO slots in the same campaigns, and where the picks go
fame = pd.read_parquet("data_cache/processed/m2/pair_fame.parquet")[["drug_a", "drug_b", "fame"]]
rows = []
for d in glob.glob(str(GRID / "runs" / "*.agent")):
    run = Path(d).name[:-6]
    sel, tgt, _ = run.split("__")
    p = pd.DataFrame([json.loads(x) for x in open(Path(d) / "picks.jsonl")])
    rv = pd.read_parquet(GRID / "runs" / f"{run}.reveals.parquet")
    j = p.merge(rv, on=["drug_a", "drug_b", "cellosaurus_ac"]).merge(fame, on=["drug_a", "drug_b"], how="left")
    j["hit"] = j[f"hit_{tgt}"].astype(bool)
    j["sel"], j["tgt"] = sel, tgt
    rows.append(j[["sel", "tgt", "source", "hit", "fame"]])
picks = pd.concat(rows)
picks["who"] = picks["source"].map({"llm": "LLM picks", "model": "BO slots", "topup": "BO top-up"})
rate = picks[picks.source != "topup"].groupby(["tgt", "sel", "who"]).hit.mean().unstack()
numbers["pick_hit_rate"] = {t: {s: {k: round(float(v), 3) for k, v in r.items()} for s, r in rate.loc[t].iterrows()}
                            for t in ("syn", "inh")}
fig, axes = plt.subplots(1, 2, figsize=(13.5, 4.2), gridspec_kw={"wspace": 0.45})
order = ["agent_masked", "agent_single_hyp", "agent", "agent_no_lit"]
for ax, tgt, title in [(axes[0], "syn", "Synergy: how often a pick is a hit"), (axes[1], "inh", "Killing: how often a pick is a hit")]:
    r = rate.loc[tgt].reindex(order)
    y = np.arange(len(order))
    ax.barh(y + 0.19, 100 * r["BO slots"], 0.36, color=C["bo_ucb"], label="BO's slots (same campaigns)")
    ax.barh(y - 0.19, 100 * r["LLM picks"], 0.36, color=C["agent"], label="the LLM's own picks")
    for yy, v in zip(y, r["LLM picks"]):
        ax.annotate(f"{100 * v:.0f}%", (100 * v + 0.8, yy - 0.19), va="center", fontsize=9)
    for yy, v in zip(y, r["BO slots"]):
        ax.annotate(f"{100 * v:.0f}%", (100 * v + 0.8, yy + 0.19), va="center", fontsize=9)
    ax.axvline(5, color=MUTED, ls=":", lw=1)
    ax.set_ylim(-1.0, len(order) - 0.5)
    ax.text(5.6, -0.8, "random pick: 5%", fontsize=8.5, color=INK2, va="center")
    ax.set_yticks(y, [LABEL[a] for a in order])
    ax.set_xlabel("hit rate per pick (%)")
    ax.set_title(title)
fig.legend(*axes[0].get_legend_handles_labels(), frameon=False, fontsize=9.5, ncol=2, loc="lower center", bbox_to_anchor=(0.5, -0.1))
save(fig, "m8r_pick_hit_rate.png")

# 5. fame: where the picks go, and how often each group hits (synergy)
s = picks[(picks.tgt == "syn") & (picks.source != "topup")]
share = s.groupby(["who", "fame"]).size().unstack().apply(lambda r: r / r.sum(), axis=1)
hr = s.groupby(["who", "fame"]).hit.mean().unstack()
numbers["fame_share_syn"] = share.round(3).to_dict(orient="index")
numbers["fame_hit_syn"] = hr.round(3).to_dict(orient="index")
fig, axes = plt.subplots(1, 2, figsize=(12, 3.8))
groups = ["famous", "middle", "obscure"]
fc = {"famous": "#c2410c", "middle": "#e0a74a", "obscure": "#0f7c84"}
ax = axes[0]
for i, who in enumerate(["LLM picks", "BO slots"]):
    left = 0
    for g in groups:
        v = 100 * share.loc[who, g]
        ax.barh(i, v, left=left, color=fc[g], edgecolor="white", lw=2, label=g if i == 0 else None)
        ax.text(left + v / 2, i, f"{v:.0f}%", ha="center", va="center", color="white", fontsize=9.5, fontweight="bold")
        left += v
ax.set_yticks([0, 1], ["LLM's own picks", "BO's slots"])
ax.set_xlabel("share of synergy picks (%)")
ax.set_title("Where the picks go: famous vs obscure pairs")
ax.legend(frameon=False, ncol=3, fontsize=9, loc="lower center", bbox_to_anchor=(0.5, -0.45))
ax = axes[1]
x = np.arange(3)
ax.bar(x - 0.19, 100 * hr.loc["LLM picks", groups], 0.36, color=C["agent"], label="LLM picks")
ax.bar(x + 0.19, 100 * hr.loc["BO slots", groups], 0.36, color=C["bo_ucb"], label="BO slots")
ax.set_xticks(x, groups)
ax.set_ylabel("synergy hit rate (%)")
ax.set_title("How often each group hits")
ax.legend(frameon=False, fontsize=9)
save(fig, "m8r_fame.png")

# 6. dose-response: LLM share vs capped3, per synergy campaign
fig, ax = plt.subplots(figsize=(7.5, 4.2))
ag = per[(per.target == "syn") & per.selector.isin(order)]
for arm in order:
    g = ag[ag.selector == arm]
    ax.scatter(100 * g.llm_share, g.capped3_at_320, color=C[arm], s=34, label=LABEL[arm], alpha=0.85, edgecolor="white")
ucb = per[(per.selector == "bo_ucb") & (per.target == "syn")]["capped3_at_320"].mean()
ax.axhline(ucb, color=C["bo_ucb"], ls="--", lw=1)
ax.text(2, ucb + 2, f"BO average {ucb:.1f}", color=C["bo_ucb"], fontsize=9)
slope, icpt = np.polyfit(100 * ag.llm_share, ag.capped3_at_320, 1)
xx = np.linspace(0, 100, 50)
ax.plot(xx, icpt + slope * xx, color=INK2, lw=1, ls=":")
numbers["share_slope_per_10pct"] = round(float(slope * 10), 2)
numbers["share_corr"] = round(float(np.corrcoef(ag.llm_share, ag.capped3_at_320)[0, 1]), 2)
ax.set_xlim(0, 102)
ax.set_xlabel("share of the LLM's 8 slots it actually filled (%)")
ax.set_ylabel("synergy capped3")
ax.set_title(f"LLM share vs score: a weak link across campaigns (r = {numbers['share_corr']:.2f})")
ax.legend(frameon=False, fontsize=8.5, loc="lower left")
save(fig, "m8r_share_vs_score.png")

# 7. M7: why predictions were untestable (held-out lines per lineage) and the AUROC of testable ones
cells = pd.read_parquet("data_cache/processed/cells.parquet", columns=["lineage", "split"])
H = pd.read_parquet(GRID / "m7" / "hypotheses.parquet")
P = pd.read_parquet(GRID / "m7" / "predictions.parquet")
fig, axes = plt.subplots(1, 2, figsize=(12, 4.0))
ax = axes[0]
ct = pd.crosstab(cells.lineage, cells.split).reindex(columns=["selectable", "heldout"]).fillna(0)
ct = ct.sort_values("heldout")
y = np.arange(len(ct))
ax.barh(y, ct["heldout"], color=C["agent"], label="held-out lines (hidden test set)")
ax.axvline(3, color=INK, ls="--", lw=1)
ax.text(3.05, len(ct) - 0.6, "needed: at least 3\non each side", fontsize=8.5, color=INK2, va="top")
ax.set_yticks(y, ct.index)
ax.set_xlim(0, 4)
ax.set_xlabel("held-out cell lines in this lineage")
ax.set_title("Why lineage rules can't be tested one pair at a time")
ax = axes[1]
t = H[H.testable.astype(bool)]
bins = np.linspace(0, 1, 21)
ax.hist(t["auroc"], bins=bins, color=C["agent"], alpha=0.8, label=f"agent's hypotheses (n={len(t)})")
ax.hist(t["null_a_mean"], bins=bins, color=MUTED, alpha=0.6, label="random rules, same pairs (average)")
ax.axvline(0.5, color=INK, lw=1)
ax.text(0.51, ax.get_ylim()[1] * 0.55, "0.5 = coin flip", fontsize=9)
ax.set_xlabel("AUROC on held-out lines (1 = perfect, 0.5 = no signal)")
ax.set_ylabel("hypotheses")
ax.set_title("Pooled held-out test: no better than random rules")
ax.legend(frameon=False, fontsize=8.5, loc="upper right", bbox_to_anchor=(1.0, 1.0))
save(fig, "m8r_m7_heldout.png")
numbers["m7"] = {
    "predictions": int(len(P)), "pred_testable": int(P.testable.astype(bool).sum()),
    "pred_confirmed": int(P.confirmed.fillna(False).astype(bool).sum()),
    "hypotheses": int(len(H)), "hyp_testable": int(len(t)),
    "hyp_confirmed": int(t.confirmed.fillna(False).astype(bool).sum()),
    "hyp_auroc_median": round(float(t.auroc.median()), 3),
    "null_a_median": round(float(t.null_a_mean.median()), 3),
    "lineage_rule_share": round(float(P.rule.str.lower().str.startswith("lineage").mean()), 3)}
(OUT / "m8r_numbers.json").write_text(json.dumps(numbers, indent=2))
print(json.dumps(numbers, indent=1)[:2500])
