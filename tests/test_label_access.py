"""Label access (target_design.md §5, gap analysis §2.6, known issue A3): only allowlisted code may
name a file that holds measured outcomes, or reach into the oracle's private state.

The scan covers every Python file in `src/` and `scripts/`. It looks for every name in
`lab/outcomes.py:OUTCOME_FILES` (not just `labels.parquet`), the reveals suffix, the oracle's labels
constant and table key, and `_Oracle__` (Python's spelling of the oracle's private attributes from
outside the class). A new selector, model or tool that names any of them fails here until someone
consciously adds it to the allowlist, with a reason.

A text scan cannot see a name assembled at run time ("label" + "s.parquet"). That case is caught at
run time instead: campaigns run under `lab/outcomes.py:outcome_guard()` (tests/test_outcome_guard.py).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from combo_agent.lab.outcomes import OUTCOME_FILES, OUTCOME_SUFFIXES

ROOT = Path(__file__).resolve().parents[1]

#: path (relative to the repo root) -> why it may name an outcome file
ALLOWLIST = {
    # M1 data pipeline: builds the outcome tables
    "src/combo_agent/data/_tdc_pickle_convert.py": "converts the TDC download (M1 step 1a)",
    "src/combo_agent/data/ingest_tdc.py": "downloads the TDC table (M1 step 1a)",
    "src/combo_agent/data/build_experiments.py": "builds one row per experiment, with outcomes (M1 step 1e)",
    "src/combo_agent/data/build_features.py": "reads experiments.parquet for the drug and line lists only (M1 step 1f)",
    "src/combo_agent/data/freeze_pool.py": "writes labels.parquet (M1 step 1g)",
    # the oracle and the outcome list itself
    "src/combo_agent/lab/oracle.py": "the oracle: the only reader on the selector path",
    "src/combo_agent/lab/outcomes.py": "defines OUTCOME_FILES and the runtime guard",
    "src/combo_agent/lab/splits.py": "seed-set and pair-fame build: hit counts for the M2 card only",
    # evaluation code: reads outcomes or reveals after (or outside) the campaigns, never imported by selectors
    "src/combo_agent/eval/runner.py": "writes each campaign's reveals file (after the campaign)",
    "src/combo_agent/eval/metrics.py": "reads finished campaigns' reveals to compute metrics",
    "src/combo_agent/eval/compare.py": "surrogate comparison: top-k recall and probe calibration",
    "src/combo_agent/eval/memory_probe.py": "M5 memory-probe scoring (run after the probe)",
    "src/combo_agent/eval/leak_scan.py": "A4: checks logged tool outputs against the hidden outcomes",
    # M6 Step 6 (2026-12-01; known issue H37, to review): reads outcomes only through leak_scan
    "src/combo_agent/eval/agent_scan.py": "M6 Steps 6-7: leak scan of agent run folders (tool log and prompts), after the campaign",
    # M7/M8 (2026-12-01, D-23 to D-25): post-hoc scoring of finished grids, never during a campaign
    "src/combo_agent/eval/m7.py": "M7: scores frozen predictions on the held-out lines' outcomes (post hoc)",
    "src/combo_agent/eval/m8_report.py": "M8: report on finished campaigns' reveals and agent logs (post hoc)",
    "src/combo_agent/models/calibrate.py": "G1: GP calibration gate (evaluation code)",
    "src/combo_agent/models/legacy/calibrate.py": "legacy M3 calibration report (evaluation code)",
    # scripts
    "scripts/make_data_bundle.py": "packages the frozen files",
    "scripts/make_m1_figures.py": "M1 figures (outcome distributions)",
    "scripts/audit_drug_identity.py": "M1 drug-identity audit of the TDC table",
    "scripts/compare_reveals.py": "M6 gate check: compares finished campaigns' reveals (after the campaigns)",
    "scripts/verdict_replay.py": "M6 Step 4 gate: replays verdict rules on finished baseline campaigns' reveals",
    "scripts/m6_pilot_check.py": "M6 Step 8: judges finished pilot campaigns and compares their reveals with a cache replay (after the campaigns)",
}

#: Every way code can name outcome data: each outcome file, the reveals suffix, the oracle's labels
#: constant, the labels table key, and the oracle's private attributes.
PATTERN = re.compile("|".join(
    [re.escape(n) for n in sorted(OUTCOME_FILES)]
    + [re.escape(s) for s in OUTCOME_SUFFIXES]
    + [r"LABELS_FILE", r"[\"']labels[\"']", r"_Oracle__"]
))


def _sources() -> list[Path]:
    return sorted([*(ROOT / "src").rglob("*.py"), *(ROOT / "scripts").glob("*.py")])


def _offenders(files: list[Path], root: Path = ROOT) -> list[str]:
    return [str(p.relative_to(root)) for p in files
            if PATTERN.search(p.read_text()) and str(p.relative_to(root)) not in ALLOWLIST]


def test_only_allowlisted_code_names_an_outcome_file():
    offenders = _offenders(_sources())
    assert not offenders, f"code outside the label allowlist names an outcome file or _Oracle__: {offenders}"


def test_allowlist_has_no_stale_entries():
    for rel in ALLOWLIST:
        assert (ROOT / rel).exists(), f"allowlisted file {rel} no longer exists"


ROGUE = {
    "labels": 'import pandas as pd\nlab = pd.read_parquet("data_cache/processed/labels.parquet")\n',
    "experiments": 'df = pd.read_parquet(root / "interim" / "experiments.parquet")\n',
    "raw_pickle": 'raw = pickle.load(open("data_cache/raw/drugcomb_nci60.pkl", "rb"))\n',
    "self_pairs": 'pd.read_parquet("processed/self_pairs.parquet")\n',
    "overlap": 'pd.read_parquet("interim/cross_study_overlap.parquet")\n',
    "reveals": 'old = pd.concat(pd.read_parquet(f) for f in Path("runs").glob("*.reveals.parquet"))\n',
    "private": "y = oracle._Oracle__y['y_syn']\n",
    "table_key": "tables['labels']\n",
}


@pytest.mark.parametrize("case", sorted(ROGUE))
def test_scan_catches_a_rogue_selector_file(tmp_path, case):
    """The scan runs on a real file, the same way it runs on the source tree."""
    rogue = tmp_path / "src" / "combo_agent" / "selectors" / "rogue.py"
    rogue.parent.mkdir(parents=True)
    rogue.write_text(ROGUE[case])
    assert _offenders([rogue], tmp_path) == ["src/combo_agent/selectors/rogue.py"]


def test_scan_ignores_innocent_code(tmp_path):
    ok = tmp_path / "ok.py"
    ok.write_text("labels=list(TERTILES)\nfeatures = pd.read_parquet(root / 'processed' / 'cells.parquet')\n")
    assert _offenders([ok], tmp_path) == []
