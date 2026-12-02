"""Campaign runner (target_design.md §11): selector x target x seed campaigns against the oracle.

One campaign:

    oracle = Oracle.from_cache(seed)            # 32 seed experiments revealed free (round 0)
    repeat until the budget (320) is spent:
        refit the shared response model on the history   (skipped for model-free selectors)
        predict every untested candidate
        selector picks a batch of 16                     -> oracle.run(batch)

Each campaign writes two files under `<out>/runs/`:

    <selector>__<target>__s<seed>.parquet           one row per round: cumulative hit counts, timings
    <selector>__<target>__s<seed>.reveals.parquet   every revealed experiment, with its values

The rounds file is written last and atomically, so its presence means the campaign finished; a
rerun skips it (resume). Hits use the oracle's public thresholds; `syn_strict` drops synergy hits
whose killing score is negative (`syn_hit_low_kill`, M1 decision 20). No hidden outcome is read.

Run a preset grid:

    python -m combo_agent.eval.runner --grid pilot --out runs/m4_pilot
    python -m combo_agent.eval.runner --grid main  --out runs/m4_main  [--workers 2]

Presets: `pilot` (5 selectors x 2 targets x seeds 0-1), `main` (5 x 2 x seeds 0-9), `ablation`
(bo_ucb beta and diversity variants, seeds 0-9), `gpcompare` (the 5 model-based selectors x 2
targets x seeds 0-4), `agent_pilot` (the M6 gate: agent x 2 targets x seeds 0-2; refused unless
the agent config sets `mode: llm`, H14), `agent_gate` (the skeleton gate, `scripts/m6_gate.sh`: agent
x synergy x seed 0), `agent_main` (M8: the four agent variants x 2 targets x seeds 0-9; refused unless
`mode: llm`, like `agent_pilot`). A preset's `mode` (full / compact features) applies to the legacy ensemble only;
the GP always uses its own features (`models/gp.py:GPFeatures`).

`--surrogate {gp,ensemble}` picks the response model. **Default: the Gaussian process.** The
ensemble is the legacy build (`models/legacy/`); `runs/m4_main` was made with it, so reproduce that
grid with `--surrogate ensemble`. Model-based
campaigns also write `<run_id>.preds.parquet`: per-round predictions for the batch and a fixed
probe set, for calibration diagnostics (eval/diagnostics.py).

    python -m combo_agent.eval.runner --grid gpcompare --surrogate gp --out runs/gp_compare/gp

**The per-pair game rule** (team decision 2026-11-30): every grid run here plays by at most
`--max-lines-per-pair` (default 5, `lab.oracle.CAMPAIGN_MAX_LINES_PER_PAIR`) tested lines per drug
pair, seed set included, for every selector; the oracle enforces it. `--max-lines-per-pair 0` turns
it off (to reproduce grids made before the rule, such as `runs/m4_gp_main`). The value is stored in
the manifest, and a grid folder made under a different value is refused: give every setting its own
`--out`. A `CampaignSpec` built directly (tests, the endpoint experiments) has no rule unless it sets
`max_lines_per_pair`.

**Agent campaigns** (M6; `selectors/agent/`). `--agent-config <yaml>` gives AgentConfig overrides,
applied to agent selectors only (baselines in the same grid ignore it); the file is copied into the
output folder. Each agent campaign also writes:

    <run_id>.settings.json   resolved settings (spec, surrogate, AgentConfig) and their digest; a
                             rerun into the same folder with different settings is refused (D3)
    <run_id>.agent/          the agent's own artifacts (config, picks) and the oracle's reveal log

    python -m combo_agent.eval.runner --grid agent_pilot --agent-config configs/agent_pilot.yaml --out runs/m6_pilot
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from combo_agent.data import paths
from combo_agent.lab.oracle import CAMPAIGN_MAX_LINES_PER_PAIR, KEY, Oracle, Result, is_hit_value
from combo_agent.lab.outcomes import outcome_guard
from combo_agent.eval.diagnostics import DistanceSpace, probe_keys, round_records
from combo_agent.models.gp import GPFeatures
from combo_agent.models.legacy.ensemble_features import FeatureSet
from combo_agent.models.surrogate import SURROGATES, make_surrogate
from combo_agent.selectors import SelectionContext, is_agent, make
from combo_agent.selectors.base import TARGETS

DEFAULT_SURROGATE = SURROGATES[0]  # "gp"; the ensemble is the legacy build

MAIN = ("random", "greedy", "uncertainty", "bo_ucb", "bo_qei")
ABLATION = ("bo_ucb", "bo_ucb_b1", "bo_ucb_b3", "bo_ucb_nodiv")
MODEL_SELECTORS = ("greedy", "uncertainty", "bo_ucb", "bo_qei", "bo_ts")
#: the agent and its three ablations (selectors/agent/config.py VARIANTS)
AGENT_GRID = ("agent", "agent_no_lit", "agent_single_hyp", "agent_masked")
GRIDS = {
    "pilot": {"selectors": MAIN, "targets": TARGETS, "seeds": (0, 1), "mode": "compact"},
    "main": {"selectors": MAIN, "targets": TARGETS, "seeds": tuple(range(10)), "mode": "full"},
    "ablation": {"selectors": ABLATION, "targets": TARGETS, "seeds": tuple(range(10)), "mode": "full"},
    # Surrogate comparison: run once with --surrogate ensemble and once with --surrogate gp.
    "gpcompare": {"selectors": MODEL_SELECTORS, "targets": TARGETS, "seeds": tuple(range(5)), "mode": "full"},
    # M6 gate: the 3-seed agent pilot (pass --agent-config).
    "agent_pilot": {"selectors": ("agent",), "targets": TARGETS, "seeds": (0, 1, 2), "mode": "full"},
    # the skeleton gate (scripts/m6_gate.sh): agent in `mode: ucb` == bo_ucb on synergy seed 0
    "agent_gate": {"selectors": ("agent",), "targets": ("syn",), "seeds": (0,), "mode": "full"},
    # M8: the full agent grid, every variant x 2 targets x seeds 0-9 (D-1; pass --agent-config). The
    # comparator is `runs/m4_gp_cap5`: score with `python -m combo_agent.eval.metrics <out> --with runs/m4_gp_cap5`
    "agent_main": {"selectors": AGENT_GRID, "targets": TARGETS, "seeds": tuple(range(10)), "mode": "full"},
    # the k0 experiment (2026-12-01): `agent` choosing all 16 slots, synergy, seeds 0-19. Seeds 10-19
    # need `--seed-file runs/endpoint_cap5/seed_sets.json`; pass --agent-config configs/agent_k0_hydrogen.yaml.
    # Comparators: `bo_ucb` in runs/m4_gp_cap5 (0-9) and runs/endpoint_cap5/exp6_capped (10-39)
    "agent_k0": {"selectors": ("agent",), "targets": ("syn",), "seeds": tuple(range(20)), "mode": "full"},
}
#: grids that must run the LLM round (`mode: llm`); the runner refuses the skeleton for them (H14)
LLM_GRIDS = frozenset({"agent_pilot", "agent_main", "agent_k0"})


@dataclass(frozen=True)
class CampaignSpec:
    selector: str
    target: str
    seed: int
    budget: int = 320
    batch_size: int = 16
    #: the per-pair game rule for this campaign (None: no rule); grids set CAMPAIGN_MAX_LINES_PER_PAIR
    max_lines_per_pair: int | None = None

    @property
    def run_id(self) -> str:
        return f"{self.selector}__{self.target}__s{self.seed}"


def _is_hit(r: Result, kind: str, thresholds: dict) -> bool:
    if kind == "syn":
        return is_hit_value(r.y_syn, thresholds["y_syn"])
    if kind == "syn_strict":
        return is_hit_value(r.y_syn, thresholds["y_syn"]) and r.y_inh >= 0
    return is_hit_value(r.y_inh, thresholds["y_inh"])


def _round_row(spec: CampaignSpec, oracle: Oracle, rnd: int, timings: dict) -> dict:
    hist = oracle.history()
    charged = [r for r in hist if r.round > 0]
    row = {"run_id": spec.run_id, "selector": spec.selector, "target": spec.target, "seed": spec.seed,
           "round": rnd, "n_charged": len(charged), "n_revealed": len(hist), **timings}
    lines = pd.Series([r.triplet.cellosaurus_ac for r in charged])
    row["top_line_share"] = float(lines.value_counts().iloc[0] / len(lines)) if len(lines) else 0.0
    for kind in ("syn", "syn_strict", "inh"):
        hits = [r for r in charged if _is_hit(r, kind, oracle.thresholds)]
        row[f"hits_{kind}"] = len(hits)
        row[f"hit_pairs_{kind}"] = len({(r.triplet.drug_a, r.triplet.drug_b) for r in hits})
        row[f"hit_lines_{kind}"] = len({r.triplet.cellosaurus_ac for r in hits})
        row[f"seed_hits_{kind}"] = sum(_is_hit(r, kind, oracle.thresholds) for r in hist if r.round == 0)
    return row


@contextmanager
def _closing(selector) -> Iterator[None]:
    """Call the selector's `close()` (if it has one) when the campaign ends, even on an error."""
    try:
        yield
    finally:
        close = getattr(selector, "close", None)
        if callable(close):
            close()


def run_campaign(spec: CampaignSpec, features: FeatureSet | GPFeatures | None = None, model_kw: dict | None = None,
                 oracle_factory: Callable[..., Oracle] | None = None,
                 log: Callable[[str], None] | None = None, surrogate: str = DEFAULT_SURROGATE,
                 space: DistanceSpace | None = None,
                 diagnostics: list[pd.DataFrame] | None = None,
                 selector_kw: dict | None = None,
                 artifacts_dir: Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run one campaign; return (rounds, reveals) frames.

    `surrogate` picks the response model ("ensemble" or "gp"); `features` must match it
    (FeatureSet or GPFeatures). With `space` and a `diagnostics` list, each round's predictions
    for the batch and the probe set are appended to the list (eval/diagnostics.py). Diagnostics
    draw no random numbers from the selection rng, so the picks are the same with or without them.

    Agent selectors only: `selector_kw` holds AgentConfig overrides, and with `artifacts_dir` the
    agent writes its artifacts there and the oracle logs every reveal to `oracle_log.jsonl` in it
    (known issue C13). Both are ignored for the numeric baselines.
    """
    if spec.target not in TARGETS:
        raise ValueError(f"target must be one of {TARGETS}")
    kw, oracle_kw = {}, {}
    if spec.max_lines_per_pair is not None:
        oracle_kw["max_lines_per_pair"] = int(spec.max_lines_per_pair)
    if is_agent(spec.selector):
        kw = dict(selector_kw or {})
        if artifacts_dir is not None:
            kw["artifacts_dir"] = Path(artifacts_dir)
            oracle_kw["log_path"] = Path(artifacts_dir) / "oracle_log.jsonl"
    selector = make(spec.selector, **kw)
    factory = oracle_factory or Oracle.from_cache
    oracle = factory(seed=spec.seed, selector=spec.selector, budget=spec.budget, batch_size=spec.batch_size,
                     **oracle_kw)
    model_kw = dict(model_kw or {})
    rng = np.random.default_rng([spec.seed, sum(map(ord, spec.selector)), TARGETS.index(spec.target)])
    rows = [_round_row(spec, oracle, 0, {"fit_s": 0.0, "predict_s": 0.0, "select_s": 0.0})]
    probe = None
    # From here on, no code in this process may open an outcome file: selectors, the surrogate and
    # the diagnostics work only from the oracle's reveals (known issue A3; lab/outcomes.py).
    with outcome_guard(), _closing(selector):
        while oracle.budget_left() > 0:
            rnd = oracle.round + 1
            cand = oracle.candidate_frame()
            if cand.empty:  # nothing left to run (only possible under the per-pair rule on a tiny pool)
                if log:
                    log(f"{spec.run_id}: no candidates left with {oracle.budget_left()} budget unspent")
                break
            model = pred = None
            t0 = t1 = time.perf_counter()
            if selector.needs_model:
                model = make_surrogate(surrogate, features, seed=spec.seed * 1000 + rnd, **model_kw).fit(oracle.history())
                t1 = time.perf_counter()
            t2 = t1
            if model is not None:
                pred = model.predict(cand)
                t2 = time.perf_counter()
            ctx = SelectionContext(candidates=cand, history=oracle.history(), model=model, pred=pred,
                                   thresholds=dict(oracle.thresholds),
                                   max_lines_per_pair=oracle.max_lines_per_pair, budget_left=oracle.budget_left())
            batch = selector.select(ctx, min(spec.batch_size, oracle.budget_left()), spec.target, rng)
            t3 = time.perf_counter()
            if diagnostics is not None and space is not None and pred is not None:
                if probe is None:
                    probe = probe_keys(cand, spec.seed)
                pos = {k: i for i, k in enumerate(map(tuple, cand[KEY].to_numpy().tolist()))}
                rows_b = np.array([pos[tuple(t)] for t in batch], dtype=int)
                diagnostics.append(round_records(rnd, cand, pred, rows_b, probe, oracle.history(), space))
            oracle.run(batch)
            rows.append(_round_row(spec, oracle, rnd, {"fit_s": t1 - t0, "predict_s": t2 - t1, "select_s": t3 - t2}))
            if log:
                r = rows[-1]
                log(f"{spec.run_id} round {rnd}: charged {r['n_charged']}, hits syn {r['hits_syn']} inh {r['hits_inh']}")
    reveals = pd.DataFrame([{"run_id": spec.run_id, "round": r.round, "drug_a": r.triplet.drug_a,
                             "drug_b": r.triplet.drug_b, "cellosaurus_ac": r.triplet.cellosaurus_ac,
                             "y_syn": r.y_syn, "y_inh": r.y_inh, "n_reps": r.n_reps,
                             "hit_syn": _is_hit(r, "syn", oracle.thresholds),
                             "hit_syn_strict": _is_hit(r, "syn_strict", oracle.thresholds),
                             "hit_inh": _is_hit(r, "inh", oracle.thresholds)} for r in oracle.history()])
    return pd.DataFrame(rows), reveals


# -- grids ----------------------------------------------------------------------------------------

_FEATURES: dict[str, FeatureSet | GPFeatures] = {}


def _features(mode: str) -> FeatureSet:
    if mode not in _FEATURES:
        _FEATURES[mode] = FeatureSet.from_cache(mode)
    return _FEATURES[mode]


def _gp_features() -> GPFeatures:
    if "gp" not in _FEATURES:
        _FEATURES["gp"] = GPFeatures.from_cache()
    return _FEATURES["gp"]


def _surrogate_features(surrogate: str, mode: str):
    return _gp_features() if surrogate == "gp" else _features(mode)


def _write_atomic(df: pd.DataFrame, path: Path) -> None:
    tmp = path.with_name(path.name + ".part")
    df.to_parquet(tmp, index=False)
    tmp.replace(path)


def campaign_settings(spec: CampaignSpec, surrogate: str, mode: str, model_kw: dict | None,
                      selector_kw: dict | None) -> dict:
    """An agent campaign's resolved settings (AgentConfig defaults filled in) and their digest."""
    from combo_agent.selectors.agent import make_config

    body = {"run_id": spec.run_id, "spec": asdict(spec), "surrogate": surrogate, "mode": mode,
            "model_kw": dict(model_kw or {}), "agent": make_config(spec.selector, **(selector_kw or {})).settings()}
    digest = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
    return {**body, "digest": digest}


def run_one(spec: CampaignSpec, out: Path, mode: str, model_kw: dict | None = None,
            features: FeatureSet | GPFeatures | None = None, oracle_factory=None, surrogate: str = DEFAULT_SURROGATE,
            space: DistanceSpace | None = None, diagnostics: bool = True, selector_kw: dict | None = None) -> str:
    """Run a campaign unless its rounds file exists; write reveals (and diagnostics), then rounds.

    Diagnostics need a DistanceSpace: given as `space`, or built from the cached feature tables
    when `features` also comes from the cache.

    Agent campaigns also write `<run_id>.settings.json` and the `<run_id>.agent/` folder. A finished
    agent campaign is skipped only if its stored settings match; otherwise this raises (D3)."""
    runs = out / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    rounds_path, reveals_path = runs / f"{spec.run_id}.parquet", runs / f"{spec.run_id}.reveals.parquet"
    preds_path = runs / f"{spec.run_id}.preds.parquet"
    agent = is_agent(spec.selector)
    settings = campaign_settings(spec, surrogate, mode, model_kw, selector_kw) if agent else None
    settings_path = runs / f"{spec.run_id}.settings.json"
    if rounds_path.exists():
        if settings is not None and settings_path.exists():
            stored = json.loads(settings_path.read_text()).get("digest")
            if stored != settings["digest"]:
                raise ValueError(f"{spec.run_id} already finished in {out} with different settings; "
                                 "use a fresh --out for a new configuration (known issue D3)")
        return f"skip {spec.run_id}"
    t0 = time.perf_counter()
    artifacts = None
    if agent:
        artifacts = runs / f"{spec.run_id}.agent"
        if artifacts.exists():  # left by an interrupted run: start clean, never append to it
            shutil.rmtree(artifacts)
        settings_path.write_text(json.dumps(settings, indent=2, sort_keys=True, default=str) + "\n")
    needs_model = True if agent else make(spec.selector).needs_model
    fs = features if features is not None else (_surrogate_features(surrogate, mode) if needs_model else None)
    if space is None and diagnostics and needs_model and features is None:
        space = DistanceSpace(_gp_features())
    diag: list[pd.DataFrame] | None = [] if (diagnostics and space is not None) else None
    rounds, reveals = run_campaign(spec, fs, model_kw, oracle_factory, surrogate=surrogate, space=space,
                                   diagnostics=diag, selector_kw=selector_kw, artifacts_dir=artifacts)
    if diag:
        _write_atomic(pd.concat(diag, ignore_index=True).assign(run_id=spec.run_id, surrogate=surrogate), preds_path)
    _write_atomic(reveals, reveals_path)
    _write_atomic(rounds, rounds_path)
    last = rounds.iloc[-1]
    return (f"done {spec.run_id} in {time.perf_counter() - t0:.0f}s: hits syn {last.hits_syn} "
            f"(strict {last.hits_syn_strict}), inh {last.hits_inh}")


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=paths.REPO_ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _sha(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def load_seed_file(path: Path, published: dict | None = None) -> dict:
    """The seed sets of a merged seed file (e.g. `runs/endpoint_cap5/seed_sets.json`: seeds 0-39). Every
    seed of the published file (`data_cache/processed/m2/seed_sets.json`, seeds 0-9) must be in it
    unchanged, so seeds 0-9 are the same campaigns with or without the file."""
    sets = json.loads(Path(path).read_text())["seed_sets"]
    if published is None:
        pub_path = paths.processed_dir() / "m2" / "seed_sets.json"
        published = json.loads(pub_path.read_text())["seed_sets"] if pub_path.exists() else {}
    for seed, rows in published.items():
        if json.dumps(sets.get(seed), sort_keys=True) != json.dumps(rows, sort_keys=True):
            raise ValueError(f"{path}: seed {seed} differs from the published seed sets; refusing it")
    return sets


def seed_file_record(path: Path | None) -> dict | None:
    return None if path is None else {"path": str(path), "sha256": _sha(Path(path))}


def seed_oracle_factory(path: Path | None):
    """`Oracle.from_cache` with a seed file's seed sets (None: the published file, as always)."""
    return None if path is None else functools.partial(Oracle.from_cache, seed_sets=load_seed_file(path))


def check_seed_file(out: Path, seed_file: Path | None) -> None:
    """Refuse to add campaigns to a grid folder made with a different seed file (or none)."""
    path = out / "manifest.json"
    if not path.exists():
        return
    stored = (json.loads(path.read_text()).get("seed_file") or {}).get("sha256")
    new = (seed_file_record(seed_file) or {}).get("sha256")
    if stored != new:
        raise ValueError(f"{out} was made with seed file {stored or 'none (published seeds)'}, this run uses "
                         f"{new or 'none (published seeds)'}; give each seed file its own --out")


def check_rule(out: Path, max_lines_per_pair: int | None) -> None:
    """Refuse to add campaigns to a grid folder made under a different per-pair rule. A manifest
    from before the rule (no `max_lines_per_pair` in its grid) counts as no rule."""
    path = out / "manifest.json"
    if not path.exists():
        return
    grid = json.loads(path.read_text()).get("grid", {})
    stored = grid.get("max_lines_per_pair")
    if stored != max_lines_per_pair:
        raise ValueError(f"{out} was made with max_lines_per_pair={stored}, this run uses {max_lines_per_pair}; "
                         "give each setting its own --out (a grid must not mix rules)")


def write_manifest(out: Path, grid: dict, mode: str, model_kw: dict, surrogate: str = DEFAULT_SURROGATE,
                   selector_kw: dict | None = None, seed_file: Path | None = None) -> None:
    proc = paths.processed_dir()
    manifest = {
        "grid": {k: list(v) if isinstance(v, tuple) else v for k, v in grid.items()}, "mode": mode,
        "model_kw": model_kw, "surrogate": surrogate, "git_commit": _git("rev-parse", "HEAD"), "git_dirty": bool(_git("status", "--porcelain")),
        "inputs": {name: _sha(proc / name) for name in ("pool.parquet", "splits.json", "m2/seed_sets.json",
                                                         "manifest.json", "m2/manifest.json")},
        "versions": _versions(),
        "started": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    if selector_kw:
        manifest["selector_kw"] = selector_kw
    if seed_file is not None:
        manifest["seed_file"] = seed_file_record(seed_file)
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def _versions() -> dict:
    v = {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__}
    for name in ("torch", "gpytorch", "botorch", "gauche"):
        try:
            v[name] = __import__(name).__version__
        except (ImportError, AttributeError):
            pass
    return v


def _worker(args):
    spec, out, mode, model_kw, surrogate, selector_kw, seed_file = args
    return run_one(spec, Path(out), mode, model_kw, surrogate=surrogate, selector_kw=selector_kw,
                   oracle_factory=seed_oracle_factory(Path(seed_file) if seed_file else None))


def run_grid(out: Path, selectors, targets, seeds, mode: str, model_kw: dict | None = None,
             workers: int = 1, budget: int = 320, batch_size: int = 16, log=print,
             surrogate: str = DEFAULT_SURROGATE, selector_kw: dict | None = None,
             max_lines_per_pair: int | None = CAMPAIGN_MAX_LINES_PER_PAIR, seed_file: Path | None = None) -> None:
    if surrogate not in SURROGATES:
        raise ValueError(f"surrogate must be one of {SURROGATES}")
    model_kw = dict(model_kw or {})
    check_rule(out, max_lines_per_pair)
    check_seed_file(out, seed_file)
    if seed_file is not None:
        load_seed_file(seed_file)  # refuse a file that changes the published seeds before any campaign runs
    specs = [CampaignSpec(s, t, seed, budget, batch_size, max_lines_per_pair)
             for seed in seeds for t in targets for s in selectors]
    write_manifest(out, {"selectors": tuple(selectors), "targets": tuple(targets), "seeds": tuple(seeds),
                         "budget": budget, "batch_size": batch_size, "max_lines_per_pair": max_lines_per_pair},
                   mode, model_kw, surrogate, selector_kw, seed_file)
    rule = f"at most {max_lines_per_pair} lines per pair" if max_lines_per_pair else "no per-pair rule"
    log(f"{len(specs)} campaigns ({surrogate}, {rule}) -> {out}")
    if workers <= 1:
        for spec in specs:
            log(run_one(spec, out, mode, model_kw, surrogate=surrogate, selector_kw=selector_kw,
                        oracle_factory=seed_oracle_factory(seed_file)))
        return
    # One BLAS thread per worker process; set before the workers import numpy.
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ[var] = "1"
    with ProcessPoolExecutor(workers) as pool:
        args = [(s, str(out), mode, model_kw, surrogate, selector_kw, str(seed_file) if seed_file else None)
                for s in specs]
        for msg in pool.map(_worker, args):
            log(msg)


def _seeds(text: str) -> tuple[int, ...]:
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b) + 1)) if b else [int(a)]
    return tuple(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--grid", choices=sorted(GRIDS), required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--mode", choices=["full", "compact"], default=None,
                    help="override the preset's features (legacy ensemble only; ignored by the GP)")
    ap.add_argument("--seeds", type=_seeds, default=None, help="e.g. 0-9 or 0,3,5")
    ap.add_argument("--selectors", nargs="+", default=None)
    ap.add_argument("--targets", nargs="+", choices=list(TARGETS), default=None)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--surrogate", choices=list(SURROGATES), default=DEFAULT_SURROGATE,
                    help="response model: the Gaussian process (default) or the legacy 5-network ensemble")
    ap.add_argument("--budget", type=int, default=320)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--max-lines-per-pair", type=int, default=CAMPAIGN_MAX_LINES_PER_PAIR,
                    help=f"game rule: lines tested per drug pair, seed set included (default "
                         f"{CAMPAIGN_MAX_LINES_PER_PAIR}; 0 = no rule, as in grids made before 2026-11-30)")
    ap.add_argument("--agent-config", type=Path, default=None,
                    help="YAML of AgentConfig overrides for agent selectors (copied into --out)")
    ap.add_argument("--seed-file", type=Path, default=None,
                    help="merged seed sets for seeds past 0-9 (e.g. runs/endpoint_cap5/seed_sets.json); "
                         "seeds 0-9 must match the published file; recorded in the manifest")
    args = ap.parse_args(argv)
    if args.max_lines_per_pair < 0:
        ap.error("--max-lines-per-pair must be >= 0")
    cap = args.max_lines_per_pair or None
    check_rule(args.out, cap)
    check_seed_file(args.out, args.seed_file)
    g = GRIDS[args.grid]
    selector_kw = None
    if args.agent_config is not None:
        from combo_agent.selectors.agent import load_config_file

        selector_kw = load_config_file(args.agent_config)
    if args.grid in LLM_GRIDS and (selector_kw or {}).get("mode", "ucb") != "llm":
        # the pilot must run the LLM round: in `mode: ucb` it would be the skeleton and pass trivially (H14)
        ap.error(f"--grid {args.grid} needs an --agent-config with mode: llm (e.g. configs/agent_pilot.yaml); "
                 "the skeleton gate is --grid agent_gate")
    if args.agent_config is not None:
        args.out.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(args.agent_config, args.out / "agent_config.yaml")
    run_grid(args.out, args.selectors or g["selectors"], args.targets or g["targets"], args.seeds or g["seeds"],
             args.mode or g["mode"], workers=args.workers, budget=args.budget, batch_size=args.batch_size,
             log=lambda m: print(m, flush=True), surrogate=args.surrogate, selector_kw=selector_kw,
             max_lines_per_pair=cap, seed_file=args.seed_file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
