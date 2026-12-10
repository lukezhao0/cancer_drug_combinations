"""Build the report's held-out tables, figures and paired statistics from saved per-task scores.

Reads only scored per-task files (no hidden answers):
  artifacts/heldout_eval/scores_per_task.csv       SHELDON runs + baselines
  artifacts/coding_agent_eval/scores_per_task.csv  coding agent
  artifacts/coding_agent_eval/scores.csv           calls / wall time per task

Writes tables (LaTeX + CSV) and figures (PDF) to artifacts/report/ (or the directory given with --out).

Summary means and bootstrap CIs re-implement scripts/score_heldout.py (`summarize`, `paired`) exactly
(same seed, resample count and order), and the script asserts that it reproduces the saved scores.csv.

    uv run --no-project --with pandas --with scipy --with matplotlib python scripts/report/make_report_assets.py [--out DIR]
"""

from __future__ import annotations

import ast
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

EVAL = Path(__file__).resolve().parents[2]  # repository root
HERE = EVAL / "artifacts" / "report"  # output directory; --out overrides
N_BOOT = 2000

RUNS = {
    "shuffled": "shuffled",
    "pair_mean": "pair_mean",
    "lineage_mean": "lineage_mean",
    "knn_expr": "knn_expr",
    "sheldon": "combo-heldout__sheldon__eval__heldout-reference__d4358bd8ef",
    "no_lit": "combo-heldout__sheldon__eval__heldout-no-literature__9ca3f21d31",
    "no_py": "combo-heldout__sheldon__eval__heldout-no-python__e8dbcb8c55",
    "direct_tools": "combo-heldout__direct__eval__heldout-direct-tools__f9b8512a8a",
    "direct_none": "combo-heldout__direct__eval__heldout-direct-none__d5bfbc9ca4",
    "hydrogen": "combo-heldout__sheldon__eval__heldout-strong-model-full__4ee113a0d0-recovered",
    "coding": "coding-agent-terra-30-v1",
}

LABEL = {
    "sheldon": "SHELDON (Flash-Lite)",
    "no_lit": r"\quad $-$ literature",
    "no_py": r"\quad $-$ Python \& outcome data",
    "direct_tools": "Single tool-loop call (Flash-Lite)",
    "direct_none": "Single call, no tools or data (Flash-Lite)",
    "hydrogen": r"SHELDON (Hydrogen)$^\dagger$",
    "coding": "Coding agent (Terra)",
    "knn_expr": "Expression 5-NN",
    "lineage_mean": "Same-lineage mean",
    "pair_mean": "Pair mean",
    "shuffled": "Shuffled (chance)",
}
PLAIN = {k: v.replace(r"\quad $-$ ", "– ").replace(r"\&", "&").replace(r"$^\dagger$", "†") for k, v in LABEL.items()}

#: Real $ per drug pair, from the poster cost table (results_table.tex; tokens x list prices) and the
#: coding agent's recorded usage. Hydrogen uses the recovered run ($130.38 / 30).
COST = {"sheldon": 6.24 / 30, "no_lit": 6.99 / 30, "no_py": 4.95 / 30 + 1e-9, "direct_tools": 0.26 / 30,
        "direct_none": 0.09 / 30, "hydrogen": 130.38 / 30, "coding": 2.2444 / 30}
CALLS = {"sheldon": 118.7, "no_lit": 133.0, "no_py": 132.5, "direct_tools": 6.0, "direct_none": 1.0,
         "hydrogen": 174.6, "coding": 13.5}
WALL = {"sheldon": 202.0, "no_lit": 177.9, "no_py": 96.8, "direct_tools": 7.7, "direct_none": 3.2,
        "hydrogen": 7363.1, "coding": 180.0}


def load() -> pd.DataFrame:
    a = pd.read_csv(EVAL / "artifacts/heldout_eval/scores_per_task.csv")
    b = pd.read_csv(EVAL / "artifacts/coding_agent_eval/scores_per_task.csv")
    b = b[b.condition == RUNS["coding"]]
    df = pd.concat([a, b], ignore_index=True)
    inv = {v: k for k, v in RUNS.items()}
    df = df[df.condition.isin(inv)].copy()
    df["cond"] = df.condition.map(inv)
    return df


def summarize(rows: pd.DataFrame, seed: int = 0) -> dict:
    """Identical to score_heldout.summarize."""
    rng = np.random.default_rng(seed)
    out = {"n_tasks": len(rows), "n_failed": int((rows.coverage < 1).sum())}
    for col in [c for c in rows if c.startswith(("rho_", "mae_"))]:
        v = rows[col].dropna().to_numpy()
        boots = [rng.choice(v, len(v)).mean() for _ in range(N_BOOT)]
        out[col] = float(v.mean())
        out[col + "_lo"] = float(np.percentile(boots, 2.5))
        out[col + "_hi"] = float(np.percentile(boots, 97.5))
    return out


def paired(ref: pd.DataFrame, other: pd.DataFrame, seed: int = 0) -> dict:
    """Identical to score_heldout.paired: mean per-task (other - ref) Spearman, bootstrap CI."""
    m = ref.merge(other, on="task_id", suffixes=("_ref", ""))
    rng = np.random.default_rng(seed)
    out = {}
    for k in ("synergy", "killing"):
        d = (m[f"rho_{k}"] - m[f"rho_{k}_ref"]).to_numpy()
        boots = [rng.choice(d, len(d)).mean() for _ in range(N_BOOT)]
        out[f"d_{k}"] = float(d.mean())
        out[f"d_{k}_lo"] = float(np.percentile(boots, 2.5))
        out[f"d_{k}_hi"] = float(np.percentile(boots, 97.5))
        out[f"wins_{k}"] = int((d > 0).sum())
        out[f"ties_{k}"] = int((d == 0).sum())
    out["n"] = len(m)
    return out


COLS = ["task_id", "coverage", "rho_synergy", "mae_synergy", "rho_killing", "mae_killing"]


def check_against_saved(summ: dict[str, dict]) -> None:
    saved = pd.concat([pd.read_csv(EVAL / "artifacts/heldout_eval/scores.csv"),
                       pd.read_csv(EVAL / "artifacts/coding_agent_eval/scores.csv")])
    inv = {v: k for k, v in RUNS.items()}
    for _, r in saved.iterrows():
        k = inv.get(r.condition)
        if k is None:
            continue
        for col in ("rho_synergy", "mae_synergy", "rho_killing", "mae_killing"):
            assert abs(round(summ[k][col], 3) - r[col]) < 1e-9, (k, col, summ[k][col], r[col])
            lo, hi = ast.literal_eval(r[col + "_ci"])
            assert abs(round(summ[k][col + "_lo"], 3) - lo) < 1e-9 and abs(round(summ[k][col + "_hi"], 3) - hi) < 1e-9, (k, col)
        assert summ[k]["n_failed"] == r.n_failed, k


def f(x: float, nd: int = 2, sign: bool = False) -> str:
    s = f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"
    return s.replace("-", "$-$") if s.startswith("-") else s


def ci(lo: float, hi: float, nd: int = 2) -> str:
    return f"[{f(lo, nd)}, {f(hi, nd)}]"


def main() -> None:
    df = load()
    by = {k: g[COLS].reset_index(drop=True) for k, g in df.groupby("cond")}
    summ = {k: summarize(g) for k, g in by.items()}
    check_against_saved(summ)

    refs = {"knn_expr": "Expression 5-NN", "sheldon": "SHELDON (Flash-Lite)", "hydrogen": "SHELDON (Hydrogen)"}
    rows = []
    for ref in refs:
        for k in by:
            if k == ref:
                continue
            p = paired(by[ref], by[k])
            rows.append({"ref": ref, "cond": k, **p})
    pair = pd.DataFrame(rows)
    pair.round(4).to_csv(HERE / "tables/paired_differences.csv", index=False)
    pd.DataFrame(summ).T.round(4).to_csv(HERE / "tables/summary.csv")

    def P(ref: str, k: str) -> pd.Series:
        return pair[(pair.ref == ref) & (pair.cond == k)].iloc[0]

    # ---- Table: held-out results -------------------------------------------------------------
    order_llm = ["sheldon", "no_lit", "no_py", "direct_tools", "direct_none", "hydrogen", "coding"]
    order_base = ["knn_expr", "lineage_mean", "pair_mean", "shuffled"]
    lines = [r"\begin{tabular}{@{}l c c c c c c r@{}}", r"\toprule",
             r" & \multicolumn{2}{c}{Synergy (Bliss)} & \multicolumn{2}{c}{Killing (CSS)} & No & Calls & Cost \\",
             r"\cmidrule(lr){2-3}\cmidrule(lr){4-5}",
             r"Condition & $\rho\uparrow$ & MAE$\downarrow$ & $\rho\uparrow$ & MAE$\downarrow$ & answer & /pair & /pair \\",
             r"\midrule", r"\multicolumn{8}{@{}l}{\emph{LLM systems}} \\"]
    best = {c: max if c.startswith("rho") else min for c in ("rho_synergy", "mae_synergy", "rho_killing", "mae_killing")}
    allk = order_llm + order_base
    bestv = {c: best[c](summ[k][c] for k in allk if not (c.startswith("rho") and k == "pair_mean")) for c in best}

    def cell(k, c, nd):
        s = f(summ[k][c], nd)
        return rf"\textbf{{{s}}}" if abs(summ[k][c] - bestv[c]) < 1e-12 else s

    for k in order_llm:
        cost = COST[k]
        cs = f"\\${cost:.3f}" if cost < 0.1 else f"\\${cost:.2f}"
        lines.append(f"{LABEL[k]} & {cell(k,'rho_synergy',3)} & {cell(k,'mae_synergy',2)} & {cell(k,'rho_killing',3)} & "
                     f"{cell(k,'mae_killing',2)} & {summ[k]['n_failed']} & {CALLS[k]:g} & {cs} \\\\")
        if k == "hydrogen":
            lines.append(r"\midrule")
    lines += [r"\midrule", r"\multicolumn{8}{@{}l}{\emph{Statistical baselines (no LLM)}} \\"]
    for k in order_base:
        lines.append(f"{LABEL[k]} & {cell(k,'rho_synergy',3)} & {cell(k,'mae_synergy',2)} & {cell(k,'rho_killing',3)} & "
                     f"{cell(k,'mae_killing',2)} & 0 & -- & \\$0 \\\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    (HERE / "tables/heldout.tex").write_text("\n".join(lines) + "\n")

    # ---- Table: paired differences ---------------------------------------------------------------
    plines = [r"\begin{tabular}{@{}l l c c@{}}", r"\toprule",
              r"System & Reference & $\Delta\rho$ synergy [95\% CI] & $\Delta\rho$ killing [95\% CI] \\", r"\midrule"]
    spec = [("sheldon", "knn_expr"), ("hydrogen", "knn_expr"), ("coding", "knn_expr"), None,
            ("direct_none", "sheldon"), ("hydrogen", "sheldon"), ("coding", "sheldon"), None,
            ("coding", "hydrogen")]
    for s in spec:
        if s is None:
            plines.append(r"\midrule")
            continue
        k, ref = s
        p = P(ref, k)
        cells = []
        for o in ("synergy", "killing"):
            txt = f"{f(p[f'd_{o}'], 3, True)} {ci(p[f'd_{o}_lo'], p[f'd_{o}_hi'], 3)}"
            excl = p[f"d_{o}_lo"] > 0 or p[f"d_{o}_hi"] < 0
            cells.append(rf"\textbf{{{txt}}}" if excl else txt)
        lab = LABEL[k].replace(r"\quad $-$ ", "")
        plines.append(f"{lab} & {refs[ref]} & {cells[0]} & {cells[1]} \\\\")
    plines += [r"\bottomrule", r"\end{tabular}"]
    (HERE / "tables/paired.tex").write_text("\n".join(plines) + "\n")

    # ---- Figure: forest plot ------------------------------------------------------------------------
    plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.spines.top": False, "axes.spines.right": False})
    order = ["coding", "hydrogen", "sheldon", "no_lit", "no_py", "direct_tools", "direct_none",
             "knn_expr", "lineage_mean", "shuffled"]
    color = {k: ("#c0392b" if k == "coding" else "#2e6fd8" if k in COST else "#7f7f7f") for k in order}
    fig, axes = plt.subplots(1, 3, figsize=(7.0, 2.9), sharey=True, gridspec_kw={"width_ratios": [1.2, 1.2, 1]})
    y = np.arange(len(order))[::-1]
    for ax, col, title in zip(axes, ["rho_killing", "rho_synergy", "mae_killing"],
                              ["Killing (CSS)\nSpearman ρ ↑", "Synergy (Bliss)\nSpearman ρ ↑", "Killing (CSS)\nMAE ↓"]):
        for yi, k in zip(y, order):
            s = summ[k]
            ax.errorbar(s[col], yi, xerr=[[s[col] - s[col + "_lo"]], [s[col + "_hi"] - s[col]]], fmt="o",
                        color=color[k], ms=4, capsize=2, lw=1)
        if col.startswith("rho"):
            ax.axvline(0, color="#999", lw=0.6)
        ax.axvline(summ["knn_expr"][col], color="#7f7f7f", lw=0.6, ls="--")
        ax.set_title(title, fontsize=8)
        ax.grid(axis="x", color="#eee", lw=0.5)
    axes[0].set_yticks(y)
    axes[0].set_yticklabels([PLAIN[k] + (f"  ({summ[k]['n_failed']} unanswered)" if summ[k]["n_failed"] else "") for k in order])
    fig.tight_layout()
    fig.savefig(HERE / "figures/heldout_forest.pdf")
    plt.close(fig)

    # ---- Figure: accuracy vs cost -------------------------------------------------------------------
    short = {"sheldon": ("SHELDON", (-36, -3)), "no_lit": ("− literature", (6, -9)), "no_py": ("− Python & data", (6, 2)),
             "direct_tools": ("1 call + tools", (5, -3)), "direct_none": ("1 call, memory only", (5, -3)),
             "hydrogen": ("SHELDON\n(Hydrogen)", (-46, -16)), "coding": ("Coding agent\n(Terra)", (5, -14))}
    fig, ax = plt.subplots(figsize=(3.3, 2.5))
    for k, x in COST.items():
        s = summ[k]
        ax.errorbar(x, s["rho_killing"], yerr=[[s["rho_killing"] - s["rho_killing_lo"]],
                                               [s["rho_killing_hi"] - s["rho_killing"]]],
                    fmt="o", color=color.get(k, "#2e6fd8"), ms=4, capsize=2, lw=0.8, alpha=0.9)
        lab, off = short[k]
        ax.annotate(lab, (x, s["rho_killing"]), xytext=off, textcoords="offset points", fontsize=6.5)
    ax.axhline(summ["knn_expr"]["rho_killing"], color="#7f7f7f", lw=0.8, ls="--")
    ax.text(0.0024, summ["knn_expr"]["rho_killing"] + 0.012, "Expression 5-NN (no LLM)", fontsize=6.5, color="#555")
    ax.set_xscale("log")
    ax.set_xlim(0.002, 10)
    ax.set_xlabel("Real API cost per drug pair (USD, log scale)")
    ax.set_ylabel("Killing ρ (mean over 30 pairs)")
    ax.grid(color="#eee", lw=0.5)
    fig.tight_layout()
    fig.savefig(HERE / "figures/accuracy_vs_cost.pdf")
    plt.close(fig)

    # ---- Per-pair table (appendix) --------------------------------------------------------------
    wide = df.pivot_table(index="task_id", columns="cond", values="rho_killing")
    cols = ["sheldon", "hydrogen", "coding", "knn_expr", "lineage_mean"]
    pl = [r"\begin{tabular}{@{}l r r r r r@{}}", r"\toprule",
          r"Drug pair & SHELDON & Hydrogen & Coding agent & 5-NN & Lineage \\", r"\midrule"]
    failed = df[df.coverage < 1].groupby("cond").task_id.apply(set).to_dict()
    for t, r in wide[cols].iterrows():
        vals = [("--" if t in failed.get(c, set()) else f(r[c], 2)) for c in cols]
        pl.append(t.replace("+", " + ").replace("_", r"\_") + " & " + " & ".join(vals) + r" \\")
    pl += [r"\bottomrule", r"\end{tabular}"]
    (HERE / "tables/per_pair_killing.tex").write_text("\n".join(pl) + "\n")

    # ---- Key numbers for the text -------------------------------------------------------------------
    keys = {f"{k}.{c}": round(v, 3) for k, s in summ.items() for c, v in s.items()}
    for _, r in pair.iterrows():
        for c in ("d_synergy", "d_synergy_lo", "d_synergy_hi", "d_killing", "d_killing_lo", "d_killing_hi",
                  "wins_killing", "ties_killing", "wins_synergy"):
            keys[f"{r.cond}-{r.ref}.{c}"] = round(float(r[c]), 3)
    answered = by["sheldon"][by["sheldon"].coverage >= 1].task_id
    for k in ("coding", "knn_expr"):
        sub = paired(by["sheldon"][by["sheldon"].task_id.isin(answered)], by[k][by[k].task_id.isin(answered)])
        for c in ("d_synergy", "d_synergy_lo", "d_synergy_hi", "d_killing", "d_killing_lo", "d_killing_hi", "n"):
            keys[f"{k}-sheldon.answered22.{c}"] = round(float(sub[c]), 3)
    keys["coding.thioguanine.rho_killing"] = round(float(wide.loc["thioguanine+floxuridine", "coding"]), 3)
    keys["sheldon.thioguanine.rho_killing"] = round(float(wide.loc["thioguanine+floxuridine", "sheldon"]), 3)
    pd.Series(keys).to_csv(HERE / "tables/key_numbers.csv", header=["value"])
    print("ok: reproduced saved scores; wrote tables/ and figures/")
    for k in ["coding-knn_expr", "coding-sheldon", "coding-hydrogen", "sheldon-knn_expr", "direct_none-sheldon",
              "hydrogen-sheldon", "hydrogen-knn_expr"]:
        print(k, {c.split(".")[1]: v for c, v in keys.items() if c.startswith(k + ".")})
    print("thioguanine coding/sheldon", keys["coding.thioguanine.rho_killing"], keys["sheldon.thioguanine.rho_killing"])


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=HERE, help="output directory (default: artifacts/report)")
    HERE = ap.parse_args().out.resolve()
    (HERE / "tables").mkdir(parents=True, exist_ok=True)
    (HERE / "figures").mkdir(parents=True, exist_ok=True)
    main()
