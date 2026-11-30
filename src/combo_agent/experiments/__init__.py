"""One-off experiments built on the campaign runner (no LLM).

    endpoint.py          the five endpoint experiments behind one CLI (run / status / analyze / preflight)
    kernel_variants.py   synergy kernel variants and their calibration (experiment 3A)
    endpoint_metrics.py  candidate endpoint metrics, noise and power, the analysis report

Evaluation code: `endpoint_metrics` and `kernel_variants` read outcomes, but only through readers
that are already allowlisted (`eval/metrics.py:load`, `models/calibrate.py:load_selectable`), and
only after (or outside) campaigns. No selector imports this package.
"""
