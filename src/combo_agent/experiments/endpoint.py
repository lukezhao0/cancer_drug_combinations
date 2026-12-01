"""The endpoint experiments: five baseline-only experiments behind one command (no LLM, no cost).

Why: `docs` explainer "synergy-endpoint-explained". Synergy hits at 320 over 10 seeds can barely
separate two methods; these experiments give the evidence to pre-register the endpoint, the seed
count and the per-pair-cap decision, and to decide whether to change the synergy kernel.

    exp1  more seeds:      bo_ucb, greedy, bo_qei, random x seeds 10-39 (0-9 reused from the reference grid)
    exp2  gaming:          spreader, sweeper x seeds 0-39 (no model, seconds each)
    exp3  kernel:          3A calibrate 4 synergy kernel variants; 3B bo_ucb with the chosen one x seeds 0-9
    exp4  agent stand-in:  standin_k4, standin_k8 x seeds 0-9
    exp5  per-pair cap:    bo_ucb_cap5, greedy_cap5 x seeds 0-9
    exp6  stand-ins under the 5-line rule (run on its own, `--only exp6`, into its own --out):
                           standin_k4, standin_k8, standin_k12 x seeds 0-39, bo_ucb x seeds 10-39
                           (seeds 0-9 of every baseline come from the capped grid `runs/m4_gp_cap5`)

exp6 (2026-12-01) is the baseline-only evidence for two open items (`docs/project-notes/m6-decisions.md`):
F-1, how many seeds the agent comparison needs once every strategy plays under the 5-line rule, and
O-12, how many of the 16 slots the agent should hand to bo_ucb (`min_model_slots`: k = 4, 8 or 12).
Every exp6 campaign runs with `max_lines_per_pair = 5` (the rule is in each folder's manifest), and
exp6 is refused together with exp1-exp5: their arms share names (`bo_ucb`) but play without the rule.

All campaigns are synergy, budget 320, batch 16, seed set 32, GP surrogate, through
`eval/runner.py:run_one` (its atomic rounds file marks a finished campaign, so a rerun resumes).

Seeds 10-39 are new: `seed_sets.json` in the output folder holds seeds 0-9 copied from the published
file (`data_cache/processed/m2/seed_sets.json`, never modified) and 10-39 drawn by the same generator
(`lab/splits.py:seed_sets`); the build checks that the generator reproduces 0-9 exactly.

Usage (from the code repo root):

    .venv/bin/python -m combo_agent.experiments.endpoint run       --out runs/endpoint_exp --workers 4
    .venv/bin/python -m combo_agent.experiments.endpoint status    --out runs/endpoint_exp
    .venv/bin/python -m combo_agent.experiments.endpoint analyze   --out runs/endpoint_exp
    .venv/bin/python -m combo_agent.experiments.endpoint preflight --out runs/endpoint_exp
    .venv/bin/python -m combo_agent.experiments.endpoint run --only exp6 --out runs/endpoint_cap5 --workers 4

`run` checks the real data first (`preflight`, a few minutes; it stops on any failure), then runs
every job in one process pool, highest priority first, and writes `analysis/report.md` at the end.
A failed job is logged to `errors/` and the others go on (exit code 1 at the end).

Output folder:

    seed_sets.json, experiment.json, code.{diff,status,untracked.tgz}, run.log, status.json, errors/
    exp1_seeds/ exp2_gaming/ exp4_standin/ exp5_cap/ exp3_kernel_<variant>/   (runner folders: runs/, manifest.json)
    exp6_capped/                                                                (its own --out)
    exp3_calibration/<variant>.json, exp3_calibration/chosen.json
    analysis/report.md, per_run_metrics.parquet, power.parquet
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import sys
import time
import traceback
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pandas as pd

from combo_agent.data import paths

TARGET = "syn"
BUDGET, BATCH = 320, 16
REFERENCE = Path("runs/m4_gp_main")
#: exp6: the capped baseline grid (seeds 0-9 under the 5-line rule) and the rule itself
CAPPED_REFERENCE = Path("runs/m4_gp_cap5")
CAPPED_RULE = 5
EXPERIMENTS = ("exp1", "exp2", "exp3", "exp4", "exp5")  # the default run (no per-pair rule)
CAPPED_EXP = "exp6"                                     # under the rule; runs on its own
ALL_EXPERIMENTS = (*EXPERIMENTS, CAPPED_EXP)
FOLDERS = {"exp1": "exp1_seeds", "exp2": "exp2_gaming", "exp4": "exp4_standin", "exp5": "exp5_cap",
           "exp6": "exp6_capped"}
ARMS = {"exp1": ("bo_ucb", "greedy", "bo_qei", "random"), "exp2": ("spreader", "sweeper"),
        "exp4": ("standin_k4", "standin_k8"), "exp5": ("bo_ucb_cap5", "greedy_cap5"),
        "exp6": ("bo_ucb", "standin_k4", "standin_k8", "standin_k12")}
SHORT_SEEDS = tuple(range(10))  # exp3B, exp4, exp5
MODEL_FREE = ("random", "spreader", "sweeper")


# -- environment: where oracles and features come from ---------------------------------------------

@dataclass
class Env:
    """How a worker builds oracles and features. Real data by default; tests pass a synthetic world
    (everything here must pickle, because workers are separate processes)."""

    seed_file: str | None = None                 # real data: the merged seed-set file
    pool: pd.DataFrame | None = None             # synthetic: the pool table
    labels_path: str | None = None
    thresholds: dict | None = None
    seed_sets: dict | None = None
    features: object | None = None               # synthetic: GPFeatures
    calib_df: pd.DataFrame | None = None         # synthetic: selectable rows with outcomes (3A)
    calib_sizes: tuple[int, ...] = (32, 96, 320)
    calib_repeats: int = 5
    calib_refit_repeats: int = 3
    model_kw: dict = field(default_factory=dict)  # tests only: smaller GP fits (merged into every model)
    budget: int = BUDGET
    batch: int = BATCH
    reference: str = str(REFERENCE)

    @property
    def synthetic(self) -> bool:
        return self.pool is not None

    def oracle_factory(self):
        from combo_agent.lab.oracle import Oracle

        if self.synthetic:
            return functools.partial(Oracle, self.pool, labels_path=self.labels_path, seed_sets=self.seed_sets,
                                     thresholds=self.thresholds)
        return functools.partial(Oracle.from_cache, seed_sets=_seed_sets(self.seed_file))


@functools.lru_cache(maxsize=4)
def _seed_sets(path: str) -> dict:
    return json.loads(Path(path).read_text())["seed_sets"]


# -- seed sets ---------------------------------------------------------------------------------------

def build_seed_file(out: Path, ext_seeds: tuple[int, ...]) -> Path:
    """Write `<out>/seed_sets.json`: published seeds 0-9 plus `ext_seeds` from the same generator.
    Raises if the generator does not reproduce the published seeds exactly."""
    from combo_agent.lab.splits import SEED_SET_SIZE, seed_sets

    published_path = paths.processed_dir() / "m2" / "seed_sets.json"
    published = json.loads(published_path.read_text())
    pub = published["seed_sets"]
    if set(map(str, ext_seeds)) & set(pub):
        raise ValueError(f"extra seeds {sorted(set(map(str, ext_seeds)) & set(pub))} overlap the published seed sets")
    pool = pd.read_parquet(paths.processed_dir() / "pool.parquet", columns=["drug_a", "drug_b", "cellosaurus_ac", "split"])
    regen = seed_sets(pool, seeds=[int(s) for s in pub] + list(ext_seeds), size=int(published["size"]))
    for s in pub:
        if regen[s] != pub[s]:
            raise RuntimeError(f"seed generator does not reproduce published seed {s}; refusing to extend")
    merged = {**pub, **{str(s): regen[str(s)] for s in ext_seeds}}
    path = out / "seed_sets.json"
    body = {"size": SEED_SET_SIZE, "seeds": sorted(int(s) for s in merged), "seed_sets": merged,
            "published_file": str(published_path), "extended_seeds": list(ext_seeds)}
    _write_text(path, json.dumps(body, indent=2, sort_keys=True) + "\n")
    return path


# -- jobs --------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Job:
    exp: str
    kind: str                  # "campaign" | "calibration"
    key: str                   # unique, used for status and error files
    priority: int
    folder: str = ""           # campaign: the runner output folder (relative to out)
    selector: str = ""
    seed: int = -1
    variant: str = "base"      # kernel variant (campaigns of exp3B, calibrations)
    rule: int | None = None    # the per-pair rule (max lines per drug pair); exp6 only

    @property
    def model_based(self) -> bool:
        return self.kind == "campaign" and self.selector not in MODEL_FREE


def plan_jobs(ext_seeds: tuple[int, ...], only: tuple[str, ...] = EXPERIMENTS,
              base_seeds: tuple[int, ...] = tuple(range(10)), short_seeds: tuple[int, ...] = SHORT_SEEDS) -> list[Job]:
    """Every job except 3B (which waits for 3A), in priority order (module docstring). `base_seeds`
    are the published seeds (exp2 runs them too); `short_seeds` are the seeds of exp4 and exp5."""
    from combo_agent.experiments.kernel_variants import VARIANTS

    jobs: list[Job] = []
    early = tuple(s for s in ext_seeds if s < min(ext_seeds, default=0) + 10)
    late = tuple(s for s in ext_seeds if s not in early)
    if "exp3" in only:
        jobs += [Job("exp3", "calibration", f"exp3A__{v}", 0, variant=v) for v in VARIANTS]

    def camp(exp, seeds, priority, arms=None, folder=None, rule=None):
        return [Job(exp, "campaign", f"{exp}__{sel}__s{s}", priority, folder or FOLDERS[exp], sel, s, rule=rule)
                for s in seeds for sel in (arms or ARMS[exp])]

    if CAPPED_EXP in only:
        if set(only) - {CAPPED_EXP}:
            raise ValueError("exp6 runs under the 5-line rule and must run on its own (--only exp6, its own --out)")
        k4, k8, k12 = ARMS["exp6"][1:]
        # 1st: every stand-in on the published seeds (O-12 at 10 seeds; bo_ucb there is the capped grid)
        jobs += camp("exp6", base_seeds, 0, arms=(k4, k8, k12), rule=CAPPED_RULE)
        # 2nd: bo_ucb and the default stand-in on the new seeds (F-1: noise and power under the rule)
        jobs += camp("exp6", ext_seeds, 1, arms=("bo_ucb", k4), rule=CAPPED_RULE)
        # 3rd: the other stand-ins on the new seeds (O-12 at 40 seeds)
        jobs += camp("exp6", ext_seeds, 2, arms=(k8, k12), rule=CAPPED_RULE)
        return jobs

    if "exp2" in only:
        jobs += camp("exp2", tuple(base_seeds) + tuple(ext_seeds), 1)
    if "exp1" in only:
        jobs += camp("exp1", early, 2)
    if "exp4" in only:
        jobs += camp("exp4", short_seeds, 3)
    if "exp5" in only:
        jobs += camp("exp5", short_seeds, 4)
    if "exp1" in only:
        jobs += camp("exp1", late, 6)
    return jobs


def kernel_jobs(variant: str, seeds: tuple[int, ...] = SHORT_SEEDS) -> list[Job]:
    from combo_agent.experiments.kernel_variants import slug

    return [Job("exp3", "campaign", f"exp3B__{slug(variant)}__s{s}", 5, f"exp3_kernel_{slug(variant)}", "bo_ucb", s, variant)
            for s in seeds]


def is_done(job: Job, out: Path) -> bool:
    if job.kind == "calibration":
        return (out / "exp3_calibration" / f"{_slug(job.variant)}.json").exists()
    return (out / job.folder / "runs" / f"{job.selector}__{TARGET}__s{job.seed}.parquet").exists()


def _slug(v: str) -> str:
    return v.replace("+", "_")


def execute(job: Job, out: str, env: Env) -> dict:
    """Run one job in a worker. Returns a small record; raises on failure."""
    t0 = time.time()
    out_p = Path(out)
    if job.kind == "calibration":
        from combo_agent.experiments import kernel_variants as kv

        lines: list[str] = []
        res = kv.calibrate_variant(job.variant, df=env.calib_df, fs=env.features if env.synthetic else None,
                                   sizes=env.calib_sizes, repeats=env.calib_repeats,
                                   refit_repeats=env.calib_refit_repeats, log=lines.append, extra_kw=env.model_kw)
        res["log"] = lines
        _write_text(out_p / "exp3_calibration" / f"{_slug(job.variant)}.json",
                    json.dumps(res, indent=2, sort_keys=True, default=float) + "\n")
        return {"key": job.key, "seconds": time.time() - t0, "msg": f"syn r {res['syn_pearson']:.3f}, gate "
                f"{'PASS' if res['gate']['pass'] else 'FAIL'}"}
    from combo_agent.eval import runner as rn
    from combo_agent.experiments.kernel_variants import model_kw

    spec = rn.CampaignSpec(job.selector, TARGET, job.seed, env.budget, env.batch, max_lines_per_pair=job.rule)
    msg = rn.run_one(spec, out_p / job.folder, "full", {**model_kw(job.variant), **env.model_kw},
                     features=env.features if env.synthetic else None, oracle_factory=env.oracle_factory(),
                     surrogate="gp", diagnostics=not env.synthetic)
    return {"key": job.key, "seconds": time.time() - t0, "msg": msg}


# -- bookkeeping ---------------------------------------------------------------------------------------

def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(text)
    tmp.replace(path)


@dataclass
class Tracker:
    out: Path
    jobs: dict[str, dict] = field(default_factory=dict)
    started: float = field(default_factory=time.time)
    workers: int = 1

    def add(self, job: Job, state: str) -> None:
        self.jobs[job.key] = {**asdict(job), "state": state, "start": None, "end": None, "seconds": None,
                              "model_based": job.model_based}

    def set(self, key: str, state: str, **kw) -> None:
        self.jobs[key].update(state=state, **kw)

    def save(self) -> None:
        _write_text(self.out / "status.json", json.dumps(
            {"started": self.started, "updated": time.time(), "workers": self.workers, "pid": os.getpid(),
             "jobs": self.jobs}, indent=1, default=str) + "\n")


def log_line(out: Path, msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}"
    print(line, flush=True)
    with (out / "run.log").open("a") as f:
        f.write(line + "\n")


def snapshot_code(out: Path) -> None:
    """Record the code the run used (known issues D2, H16): git status, the diff of tracked files in
    src/, tests/, scripts/ and configs/, and a tarball of the untracked files there."""
    import tarfile

    from combo_agent.eval.runner import _git

    dirs = ("src", "tests", "scripts", "configs")
    _write_text(out / "code.status", _git("status", "--porcelain") + "\n")
    _write_text(out / "code.diff", _git("rev-parse", "HEAD") + "\n" + _git("diff", "HEAD", "--", *dirs) + "\n")
    untracked = [f for f in _git("ls-files", "--others", "--exclude-standard", "--", *dirs).splitlines()
                 if f and "__pycache__" not in f]
    with tarfile.open(out / "code.untracked.tgz", "w:gz") as tar:
        for f in untracked:
            if (paths.REPO_ROOT / f).is_file():
                tar.add(paths.REPO_ROOT / f, arcname=f)


def write_manifests(out: Path, jobs: list[Job], env: Env) -> None:
    from combo_agent.eval.runner import write_manifest
    from combo_agent.experiments.kernel_variants import model_kw

    by_folder: dict[str, list[Job]] = {}
    for j in jobs:
        if j.kind == "campaign":
            by_folder.setdefault(j.folder, []).append(j)
    for folder, js in by_folder.items():
        if (out / folder / "manifest.json").exists():
            continue
        grid = {"selectors": sorted({j.selector for j in js}), "targets": [TARGET], "seeds": sorted({j.seed for j in js}),
                "budget": env.budget, "batch_size": env.batch, "seed_file": env.seed_file}
        rules = {j.rule for j in js}
        if len(rules) != 1:
            raise ValueError(f"{folder}: jobs under different per-pair rules {sorted(map(str, rules))}")
        if js[0].rule is not None:  # older folders keep their manifests exactly as they were
            grid["max_lines_per_pair"] = js[0].rule
        write_manifest(out / folder, grid, "full", model_kw(js[0].variant), "gp")


# -- the scheduler ---------------------------------------------------------------------------------------

def _chosen_variant(out: Path) -> tuple[str, dict] | None:
    from combo_agent.experiments.kernel_variants import VARIANTS, select_variant

    calib = load_calibrations(out)
    if set(calib) != set(VARIANTS):
        return None
    return select_variant(calib)


def load_calibrations(out: Path) -> dict[str, dict]:
    from combo_agent.experiments.kernel_variants import VARIANTS

    res = {}
    for v in VARIANTS:
        p = out / "exp3_calibration" / f"{_slug(v)}.json"
        if p.exists():
            res[v] = json.loads(p.read_text())
    return res


def schedule(out: Path, jobs: list[Job], env: Env, workers: int, log: Callable[[str], None],
             want_kernel: bool = True, short_seeds: tuple[int, ...] = SHORT_SEEDS) -> Tracker:
    """Run `jobs` (plus 3B once 3A is complete) with at most `workers` in flight, highest priority
    first. Finished jobs are skipped. With workers <= 1 everything runs in this process."""
    tr = Tracker(out, workers=workers)
    pending: list[Job] = []
    for j in jobs:
        done = is_done(j, out)
        tr.add(j, "done" if done else "pending")
        if not done:
            pending.append(j)
    kernel_added = False

    def maybe_add_kernel() -> None:
        nonlocal kernel_added
        if kernel_added or not want_kernel:
            return
        pick = _chosen_variant(out)
        if pick is None:
            return
        variant, why = pick
        _write_text(out / "exp3_calibration" / "chosen.json", json.dumps(why, indent=2, sort_keys=True, default=float) + "\n")
        log(f"exp3A complete: 3B runs bo_ucb with kernel variant '{variant}' (gate passed: {why['gate_passed']})")
        for j in kernel_jobs(variant, short_seeds):
            done = is_done(j, out)
            tr.add(j, "done" if done else "pending")
            if not done:
                pending.append(j)
        write_manifests(out, kernel_jobs(variant, short_seeds), env)
        kernel_added = True

    maybe_add_kernel()
    tr.save()
    total = len(tr.jobs)
    log(f"{sum(1 for v in tr.jobs.values() if v['state'] == 'done')} of {total} jobs already done; "
        f"{len(pending)} to run on {workers} worker(s)")

    def finish(job: Job, rec: dict | None, err: BaseException | None) -> None:
        if err is None:
            tr.set(job.key, "done", end=time.time(), seconds=rec["seconds"])
            log(f"done   {job.key} ({rec['seconds']:.0f}s): {rec['msg']}")
        else:
            tb = "".join(traceback.format_exception(type(err), err, err.__traceback__))
            _write_text(out / "errors" / f"{job.key}.txt", tb)
            tr.set(job.key, "failed", end=time.time(), error=f"{type(err).__name__}: {err}"[:300])
            log(f"FAILED {job.key}: {type(err).__name__}: {str(err)[:200]} (see errors/{job.key}.txt)")
        if job.kind == "calibration":
            if err is not None:
                log("a kernel calibration failed: experiment 3B will not run until it succeeds (rerun to retry)")
            maybe_add_kernel()
        tr.save()

    def next_job() -> Job | None:
        if not pending:
            return None
        pending.sort(key=lambda j: (j.priority, j.seed, j.key))
        return pending.pop(0)

    if workers <= 1:
        while (job := next_job()) is not None:
            tr.set(job.key, "running", start=time.time())
            tr.save()
            try:
                finish(job, execute(job, str(out), env), None)
            except Exception as e:  # noqa: BLE001 - recorded, the run goes on
                finish(job, None, e)
        return tr

    # One BLAS thread per worker process; set before the workers import numpy (as runner.run_grid).
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ[var] = "1"
    running: dict[Future, Job] = {}
    with ProcessPoolExecutor(workers) as pool:
        while pending or running:
            while len(running) < workers and (job := next_job()) is not None:
                tr.set(job.key, "running", start=time.time())
                running[pool.submit(execute, job, str(out), env)] = job
                tr.save()
            if not running:
                break
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for fut in done:
                job = running.pop(fut)
                try:
                    finish(job, fut.result(), None)
                except Exception as e:  # noqa: BLE001
                    finish(job, None, e)
    return tr


# -- analysis -------------------------------------------------------------------------------------------

def sources(out: Path, reference: Path) -> list[tuple[str, Path, str | None]]:
    src: list[tuple[str, Path, str | None]] = [("reference", reference, None)]
    src += [(exp, out / folder, None) for exp, folder in FOLDERS.items()]
    for d in sorted(out.glob("exp3_kernel_*")):
        src.append(("exp3", d, d.name.removeprefix("exp3_kernel_")))
    return src


def analyze(out: Path, reference: Path, truth=None, draws: int = 2000, log=print) -> Path:
    """Write `analysis/` from every finished campaign so far (works mid-run)."""
    from combo_agent.experiments import endpoint_metrics as em

    truth = truth or em.load_truth(TARGET)
    runs = em.per_run(sources(out, reference), truth, TARGET)
    pw = em.power_table(runs, draws=draws)
    calib = load_calibrations(out)
    chosen_path = out / "exp3_calibration" / "chosen.json"
    chosen = json.loads(chosen_path.read_text()) if chosen_path.exists() else None
    kernel_arm = f"bo_ucb[{_slug(chosen['variant'])}]" if chosen else None
    progress = status_text(out) if (out / "status.json").exists() else ""
    a = out / "analysis"
    a.mkdir(parents=True, exist_ok=True)
    runs.to_parquet(a / "per_run_metrics.parquet", index=False)
    pw.to_parquet(a / "power.parquet", index=False)
    _write_text(a / "report.md", em.report(runs, pw, calib or None, chosen, kernel_arm, progress))
    log(f"analysis: {len(runs)} campaigns -> {a / 'report.md'}")
    return a / "report.md"


# -- status -----------------------------------------------------------------------------------------------

def status_text(out: Path) -> str:
    p = out / "status.json"
    if not p.exists():
        return f"no status.json in {out}: not started"
    st = json.loads(p.read_text())
    jobs = st["jobs"].values()
    now = time.time()
    rows = {}
    for j in jobs:
        r = rows.setdefault(j["exp"], {"done": 0, "running": 0, "failed": 0, "pending": 0, "total": 0})
        r[j["state"]] += 1
        r["total"] += 1
    L = [f"Endpoint experiments in {out} (pid {st.get('pid')}, {st.get('workers')} workers); started "
         f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(st['started']))}, elapsed {(now - st['started']) / 3600:.1f} h, "
         f"last update {(now - st['updated']) / 60:.0f} min ago", "",
         "| Experiment | Done | Running | Failed | Pending | Total |", "|:--|--:|--:|--:|--:|--:|"]
    for exp in sorted(rows):
        r = rows[exp]
        L.append(f"| {exp} | {r['done']} | {r['running']} | {r['failed']} | {r['pending']} | {r['total']} |")
    timed = [j["seconds"] for j in jobs if j["model_based"] and j["state"] == "done" and j["seconds"]]
    left = sum(1 for j in jobs if j["model_based"] and j["state"] in ("pending", "running"))
    if "exp3" in rows and not any(j["key"].startswith("exp3B") for j in jobs):
        left += 10  # 3B is added when 3A completes
    per = (sum(timed) / len(timed)) if timed else 504.0
    eta = left * per / max(int(st.get("workers") or 1), 1)
    L += ["", f"Model campaigns left: {left} (mean {per / 60:.1f} min each{' measured' if timed else ', assumed'}); "
              f"ETA about {eta / 3600:.1f} h."]
    running = [j for j in jobs if j["state"] == "running"]
    if running:
        L.append("Running: " + ", ".join(f"{j['key']} ({(now - j['start']) / 60:.0f} min)" for j in running if j["start"]))
    failed = [j for j in jobs if j["state"] == "failed"]
    if failed:
        L.append("Failed: " + ", ".join(f"{j['key']} ({j.get('error', '')[:80]})" for j in failed))
    return "\n".join(L)


# -- preflight --------------------------------------------------------------------------------------------

#: what preflight 5/5 expects of the reference grid's bo_ucb (seeds 0-9, synergy): without and with the rule
REFERENCE_NUMBERS = {None: (("hits", 118.1), ("distinct", 31.8), ("confirmed", 17.5)),
                     CAPPED_RULE: (("hits", 99.1), ("capped3", 85.7), ("distinct", 46.1), ("confirmed", 23.7))}


def preflight(out: Path, env: Env, reference: Path, log=print, rule: int | None = None) -> None:
    """Real-data checks before hours of compute; raises on the first failure. `rule`: the per-pair
    rule of the campaigns to come (exp6: 5, with the capped reference grid)."""
    import numpy as np

    from combo_agent.eval import runner as rn
    from combo_agent.eval.metrics import load as load_campaigns
    from combo_agent.experiments import endpoint_metrics as em
    from combo_agent.experiments.kernel_variants import VARIANTS, model_kw
    from combo_agent.lab.oracle import KEY
    from combo_agent.selectors.baselines import EXPERIMENTAL_SELECTORS

    t0 = time.time()
    log("preflight 1/5: seed sets 0-9 reproduce the published file (checked when seed_sets.json was built)")
    seeds = _seed_sets(env.seed_file)
    pub = json.loads((paths.processed_dir() / "m2" / "seed_sets.json").read_text())["seed_sets"]
    assert all(seeds[s] == pub[s] for s in pub), "seed sets 0-9 differ from the published file"

    log(f"preflight 2/5: default GP + new oracle factory reproduce the reference bo_ucb syn s0 for 2 rounds "
        f"({'rule ' + str(rule) if rule else 'no rule'})")
    ref_manifest = json.loads((reference / "manifest.json").read_text())
    if ref_manifest.get("grid", {}).get("max_lines_per_pair") != rule:
        raise AssertionError(f"the reference grid {reference} was not made under the rule {rule}")
    _, ref_rv = load_campaigns(reference)
    ref = ref_rv[(ref_rv["run_id"] == "bo_ucb__syn__s0") & (ref_rv["round"] <= 2)].reset_index(drop=True)
    rounds, rv = rn.run_campaign(rn.CampaignSpec("bo_ucb", TARGET, 0, 2 * BATCH, BATCH, max_lines_per_pair=rule),
                                 rn._gp_features(), {}, env.oracle_factory(), surrogate="gp")
    cols = ["round", *KEY, "y_syn", "y_inh"]
    if len(ref) != len(rv) or not ref[cols].astype(str).equals(rv[cols].astype(str)):
        raise AssertionError("bo_ucb syn s0 does not reproduce the reference grid's first two rounds: "
                             "the default model or the oracle changed")

    log("preflight 3/5: every new selector runs one round on real data (under the outcome guard)")
    for name in EXPERIMENTAL_SELECTORS:
        _, rv = rn.run_campaign(rn.CampaignSpec(name, TARGET, 10, BATCH, BATCH, max_lines_per_pair=rule),
                                rn._gp_features(), {}, env.oracle_factory(), surrogate="gp")
        paid = rv[rv["round"] == 1]
        assert len(paid) == BATCH and not paid[KEY].duplicated().any(), f"{name}: bad first batch"

    log("preflight 4/5: every kernel variant fits on 32 real experiments and is swap-symmetric")
    from combo_agent.models import calibrate as cal
    df = cal.load_selectable()
    idx = np.random.default_rng(32).permutation(len(df))
    for v in VARIANTS:
        m = cal._fit(rn._gp_features(), df.iloc[idx[:32]], seed=0, **model_kw(v))
        test = df.iloc[idx[32:2032]]
        pred = m.predict(test)
        assert np.isfinite(pred.mean("syn")).all() and (pred.std("syn") > 0).all(), f"{v}: bad predictions"
        assert cal.swap_test(m, test) < 1e-8, f"{v}: swap test failed"

    log("preflight 5/5: the metrics reproduce the reference grid's known numbers")
    truth = em.truth_from(df, TARGET)
    runs = em.per_run([("reference", reference, None)], truth, TARGET)
    b = runs[runs["arm"] == "bo_ucb"]
    for m_, want in REFERENCE_NUMBERS[rule]:
        got = float(b[m_].mean())
        assert abs(got - want) < 0.051, f"reference bo_ucb {m_}: {got:.2f}, expected {want}"
    log(f"preflight passed in {time.time() - t0:.0f}s")


# -- CLI --------------------------------------------------------------------------------------------------

def _seed_range(text: str) -> tuple[int, ...]:
    from combo_agent.eval.runner import _seeds

    return _seeds(text)


def _check_out(out: Path, capped: bool) -> None:
    """One output folder holds either exp1-exp5 (no rule) or exp6 (the 5-line rule), never both: their
    arms share names, and the analysis pools every folder in `out`."""
    p = out / "experiment.json"
    if not p.exists():
        return
    was = json.loads(p.read_text()).get("max_lines_per_pair")
    if (was is not None) != capped:
        raise ValueError(f"{out} holds {'exp6 (rule ' + str(was) + ')' if was else 'exp1-exp5 (no rule)'}; "
                         f"give {'exp6' if capped else 'exp1-exp5'} its own --out")


def run(out: Path, workers: int = 4, ext_seeds: tuple[int, ...] = tuple(range(10, 40)),
        only: tuple[str, ...] = EXPERIMENTS, skip_preflight: bool = False, reference: Path | None = None,
        draws: int = 2000, env: Env | None = None, truth=None,
        base_seeds: tuple[int, ...] = tuple(range(10)), short_seeds: tuple[int, ...] = SHORT_SEEDS) -> int:
    capped = CAPPED_EXP in only
    if capped and set(only) - {CAPPED_EXP}:
        raise ValueError("exp6 runs under the 5-line rule and must run on its own (--only exp6, its own --out)")
    reference = reference or (CAPPED_REFERENCE if capped else REFERENCE)
    _check_out(out, capped)
    out.mkdir(parents=True, exist_ok=True)
    log = functools.partial(log_line, out)
    if env is None:
        env = Env(seed_file=str(build_seed_file(out, ext_seeds).resolve()), reference=str(reference))
    _write_text(out / "experiment.json", json.dumps(
        {"ext_seeds": list(ext_seeds), "only": list(only), "workers": workers, "reference": str(reference),
         "target": TARGET, "budget": env.budget, "batch": env.batch, "seed_file": env.seed_file,
         "max_lines_per_pair": CAPPED_RULE if capped else None,
         "started": time.strftime("%Y-%m-%d %H:%M:%S")}, indent=2) + "\n")
    snapshot_code(out)
    log(f"endpoint experiments -> {out} ({', '.join(only)}; extra seeds {ext_seeds[0] if ext_seeds else '-'}"
        f"-{ext_seeds[-1] if ext_seeds else '-'}; {workers} workers)")
    if not skip_preflight and not env.synthetic:
        preflight(out, env, reference, log=log, rule=CAPPED_RULE if capped else None)
    jobs = plan_jobs(ext_seeds, only, base_seeds, short_seeds)
    write_manifests(out, jobs, env)
    tr = schedule(out, jobs, env, workers, log, want_kernel="exp3" in only, short_seeds=short_seeds)
    failed = [k for k, v in tr.jobs.items() if v["state"] == "failed"]
    try:
        analyze(out, reference, truth=truth, draws=draws, log=log)
    except Exception as e:  # noqa: BLE001 - the campaigns are safe on disk; report and fail
        _write_text(out / "errors" / "analysis.txt", traceback.format_exc())
        log(f"FAILED analysis: {type(e).__name__}: {e} (see errors/analysis.txt)")
        return 1
    log(f"finished: {len(tr.jobs) - len(failed)} of {len(tr.jobs)} jobs done, {len(failed)} failed")
    return 1 if failed else 0


def _out_rule(out: Path) -> int | None:
    p = out / "experiment.json"
    return json.loads(p.read_text()).get("max_lines_per_pair") if p.exists() else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Endpoint experiments (exp1-exp5): run, monitor, analyze")
    ap.add_argument("command", choices=["run", "status", "analyze", "preflight"])
    ap.add_argument("--out", type=Path, default=Path("runs/endpoint_exp"))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--ext-seeds", type=_seed_range, default=tuple(range(10, 40)), help="new seeds, e.g. 10-39")
    ap.add_argument("--only", default=",".join(EXPERIMENTS),
                    help="comma list of exp1..exp5 (default: all five), or exp6 alone (the 5-line rule)")
    ap.add_argument("--skip-preflight", action="store_true")
    ap.add_argument("--reference", type=Path, default=None,
                    help=f"the finished 10-seed baseline grid (default {REFERENCE}; with exp6 {CAPPED_REFERENCE})")
    ap.add_argument("--power-draws", type=int, default=2000)
    args = ap.parse_args(argv)
    only = tuple(x.strip() for x in args.only.split(",") if x.strip())
    if set(only) - set(ALL_EXPERIMENTS):
        ap.error(f"--only takes {', '.join(ALL_EXPERIMENTS)}")
    if CAPPED_EXP in only and len(only) > 1:
        ap.error("exp6 (the 5-line rule) runs on its own: --only exp6 with its own --out")
    capped = CAPPED_EXP in only or _out_rule(args.out) is not None
    reference = args.reference or (CAPPED_REFERENCE if capped else REFERENCE)
    if args.command == "status":
        print(status_text(args.out))
        return 0
    if args.command == "analyze":
        analyze(args.out, reference, draws=args.power_draws)
        return 0
    if args.command == "preflight":
        args.out.mkdir(parents=True, exist_ok=True)
        env = Env(seed_file=str(build_seed_file(args.out, args.ext_seeds).resolve()))
        preflight(args.out, env, reference, rule=CAPPED_RULE if capped else None)
        return 0
    return run(args.out, args.workers, args.ext_seeds, only, args.skip_preflight, reference, args.power_draws)


if __name__ == "__main__":
    # Re-enter through the imported module so worker processes unpickle the same classes (Job, Env).
    from combo_agent.experiments.endpoint import main as _main

    sys.exit(_main())
