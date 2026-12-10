"""Check that numbers quoted in the paper's prose match the computed values in key_numbers.csv.

Each entry maps a computed key to the exact string the paper uses; the check fails if the rounded value
differs or the string does not occur in the paper source.

    python3 scripts/report/check_numbers.py PAPER.tex [--keys artifacts/report/tables/key_numbers.csv]

Run scripts/report/make_report_assets.py first to produce key_numbers.csv.
"""
import argparse
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument("paper", type=Path, help="LaTeX source of the paper")
ap.add_argument("--keys", type=Path, default=ROOT / "artifacts/report/tables/key_numbers.csv")
args = ap.parse_args()
k = {r[0]: float(r[1]) for r in list(csv.reader(open(args.keys)))[1:]}
tex = args.paper.read_text()
# key -> (value as printed, snippet that must appear in the paper)
CHECKS = {
    "sheldon.rho_killing": ("0.105", "$\\rho = 0.105$"),
    "knn_expr.rho_killing": ("0.307", "versus 0.307"),
    "sheldon-knn_expr.d_killing": ("-0.20", "$-0.20 \\pm 0.11$ for killing"),
    "sheldon-knn_expr.d_synergy": ("-0.13", "$-0.13 \\pm 0.12$ for synergy"),
    "no_lit.rho_killing": ("0.091", "unchanged (0.091)"),
    "no_py.rho_killing": ("0.141", "lower $\\rho$ (0.141)"),
    "direct_tools.rho_killing": ("0.124", "$\\rho = 0.124$"),
    "direct_tools-sheldon.d_killing": ("0.019", "$+0.019 \\pm 0.114$"),
    "direct_none.rho_killing": ("0.254", "$\\rho = 0.254$"),
    "direct_none-sheldon.d_killing": ("0.149", "$+0.149 \\pm 0.134$"),
    "hydrogen.rho_killing": ("0.249", "$\\rho = 0.249$"),
    "hydrogen-sheldon.d_killing": ("0.144", "$+0.144 \\pm 0.117$"),
    "hydrogen-knn_expr.d_killing": ("-0.058", "$-0.058 \\pm 0.115$"),
    "coding.rho_killing": ("0.277", "$\\rho = 0.277 \\pm 0.116$"),
    "coding.mae_killing": ("8.79", "MAE 8.79"),
    "coding-knn_expr.d_killing": ("-0.030", "$-0.030 \\pm 0.106$"),
    "coding-knn_expr.wins_killing": ("14", "winning on 14 of 30"),
    "coding.rho_synergy": ("0.098", "synergy $\\rho = 0.098$"),
    "coding-hydrogen.d_synergy": ("0.094", "$+0.094$"),
    "coding-hydrogen.d_killing": ("0.028", "$+0.028$"),
    "coding-sheldon.d_synergy": ("0.151", "$+0.151$"),
    "coding-sheldon.d_killing": ("0.172", "$+0.172$"),
    "coding-sheldon.answered22.d_killing": ("0.112", "$+0.112 \\pm 0.131$"),
    "knn_expr-sheldon.answered22.d_killing": ("0.169", "$+0.169 \\pm 0.134$"),
    "coding-sheldon.answered22.n": ("22", "the 22 pairs"),
    "pair_mean.mae_synergy": ("3.31", "synergy MAE\n(3.31)"),
    "sheldon.n_failed": ("8", "Eight pairs yielded no usable answer"),
    "no_py.n_failed": ("13", "13 pairs left unanswered"),
    "no_py.mae_killing": ("19.4", "MAE 19.4"),
    "direct_none.mae_killing": ("18.7", "high (18.7)"),
    "coding.thioguanine.rho_killing": ("0.50", "$\\rhok = 0.50$"),
    "sheldon.thioguanine.rho_killing": ("0.435", "$\\rhok = 0.435$"),
}
bad = 0
# Intervals are quoted as "estimate ± h", with h half the width of the 95% bootstrap interval.
HALF = {
    "coding.rho_killing": "0.116",
    "sheldon-knn_expr.d_killing": "0.11", "sheldon-knn_expr.d_synergy": "0.12",
    "direct_tools-sheldon.d_killing": "0.114", "direct_none-sheldon.d_killing": "0.134",
    "hydrogen-sheldon.d_killing": "0.117", "hydrogen-knn_expr.d_killing": "0.115",
    "coding-knn_expr.d_killing": "0.106", "coding-sheldon.answered22.d_killing": "0.131",
    "knn_expr-sheldon.answered22.d_killing": "0.134",
}
for key, h in HALF.items():
    lo, hi = k[key + "_lo"], k[key + "_hi"]
    nd = len(h.split(".")[1])
    if abs(round((hi - lo) / 2, nd) - float(h)) > 10 ** -nd + 1e-9:
        bad += 1
        print("HALF-WIDTH MISMATCH", key, (hi - lo) / 2, h)
for key, (val, snip) in CHECKS.items():
    nd = len(val.split(".")[1]) if "." in val else 0
    if abs(round(k[key], nd) - float(val)) > 1e-9:
        bad += 1
        print("VALUE MISMATCH", key, k[key], val)
    if snip.replace("\n", " ") not in tex.replace("\n", " "):
        bad += 1
        print("NOT IN TEX", key, repr(snip))
print(f"checked {len(CHECKS)}; problems {bad}")
