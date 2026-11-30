"""Which files hold measured outcomes, and a runtime guard that refuses to open them mid-campaign.

Two layers protect the hidden outcomes (known issue A3):

1. **Static** (`tests/test_label_access.py`): only allowlisted source files may name any file in
   `OUTCOME_FILES`, or the oracle's private attributes (`_Oracle__`).
2. **Runtime** (`outcome_guard()`): while a campaign is selecting experiments, opening any file in
   `OUTCOME_FILES` or `GUARDED_DURING_SELECTION` raises `OutcomeAccessError`. This catches what a text
   scan cannot, such as a path assembled from pieces at run time.

The runtime guard watches two ways of reading a file:

* Python-level opens (`open`, `io.open`, `os.open`, and everything built on them: csv, json,
  pickle, numpy, pandas' text readers), through an audit hook (`sys.addaudithook`, PEP 578);
* parquet reads through pyarrow (`pyarrow.parquet.read_table`, `ParquetFile`, `ParquetDataset`,
  `pyarrow.dataset.dataset`), which open files in C++ and so raise no audit event. `pandas.read_parquet`
  goes through `read_table`.

It is a tripwire for our own code, not a security boundary: native code that opens files itself is
not seen, and neither is a subprocess. In particular, `run_python` snippets run in a subprocess the
guard does not cover, so they can still reach these files (known issue A2, open): don't offer
`run_python` in scored runs.

The oracle reads the labels when it is built, before the guard is armed, and keeps them in memory.
"""

from __future__ import annotations

import os
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

#: File names (anywhere on disk) whose contents include measured combination outcomes.
OUTCOME_FILES = frozenset({
    "labels.parquet",               # processed/: the hidden outcomes (read by the oracle)
    "experiments.parquet",          # interim/: one row per experiment, with every score
    "tdc_drugcomb.parquet",         # interim/: the converted TDC table
    "drugcomb_nci60.pkl",           # raw/: the TDC download
    "oneil_rows.parquet",           # interim/: O'Neil-study rows with their scores
    "self_pairs.parquet",           # interim/ and processed/: drug-with-itself rows, with scores
    "cross_study_overlap.parquet",  # interim/: ALMANAC vs O'Neil scores for shared triplets
    "m1-data-v1.tgz",               # bundles/: the shared data archive (contains labels.parquet)
})
#: File-name suffixes with outcomes: every campaign's revealed experiments.
OUTCOME_SUFFIXES = (".reveals.parquet",)
#: Directory-name suffixes whose files carry outcomes: an agent campaign's artifacts folder
#: (`runs/<run_id>.agent/`: the oracle's reveal log, the agent's memory snapshots). A campaign
#: writes its own folder; no campaign may read any such folder while selecting.
OUTCOME_DIR_SUFFIXES = (".agent",)
#: Not outcomes, but carry a hint (`pool.parquet` holds `n_reps`, known issue A1). Readable while
#: building features and the oracle; refused while a campaign is selecting.
GUARDED_DURING_SELECTION = frozenset({"pool.parquet"})


class OutcomeAccessError(PermissionError):
    """Raised when code tries to open an outcome file while the guard is armed."""


def is_outcome_path(path: str | os.PathLike | bytes, during_selection: bool = True) -> bool:
    """Whether opening `path` would expose outcomes (or, during selection, an outcome hint)."""
    if isinstance(path, bytes):
        path = os.fsdecode(path)
    p = Path(os.fspath(path))
    name = p.name
    if name in OUTCOME_FILES or name.endswith(OUTCOME_SUFFIXES):
        return True
    if any(part.endswith(OUTCOME_DIR_SUFFIXES) for part in p.parent.parts):
        return True
    return during_selection and name in GUARDED_DURING_SELECTION


# -- runtime guard ----------------------------------------------------------------------------------

_lock = threading.Lock()
_armed = 0
_hook_installed = False
_pyarrow_patched = False


def _reading(mode, flags) -> bool:
    """Whether an `open` audit event reads the file (writes, such as a run's own outputs, pass)."""
    if isinstance(mode, str):
        return "r" in mode or "+" in mode
    if isinstance(flags, int):
        return (flags & os.O_ACCMODE) != os.O_WRONLY
    return True


def _refuse(path) -> None:
    raise OutcomeAccessError(f"refused to open {os.fspath(path)!r} during a campaign: it holds measured "
                             "outcomes (or an outcome hint). Only the oracle reveals results.")


def _audit(event: str, args: tuple) -> None:
    if not _armed or event != "open":
        return
    path, mode, flags = (tuple(args) + (None, None, None))[:3]
    if isinstance(path, int) or path is None:  # an already-open file descriptor
        return
    if _reading(mode, flags) and is_outcome_path(path):
        _refuse(path)


def _source_path(source):
    if isinstance(source, (str, bytes, os.PathLike)):
        return source
    if isinstance(source, (list, tuple)):
        for s in source:
            if isinstance(s, (str, bytes, os.PathLike)) and is_outcome_path(s):
                return s
    return None


def _wrap(fn):
    def guarded(source, *args, **kwargs):
        p = _source_path(source)
        if _armed and p is not None and is_outcome_path(p):
            _refuse(p)
        return fn(source, *args, **kwargs)

    guarded.__wrapped__ = fn
    guarded.__name__ = getattr(fn, "__name__", "guarded")
    guarded.__doc__ = getattr(fn, "__doc__", None)
    return guarded


def _patch_pyarrow() -> None:
    global _pyarrow_patched
    if _pyarrow_patched:
        return
    try:
        import pyarrow.dataset as pads
        import pyarrow.parquet as pq
    except ImportError:  # pragma: no cover - pyarrow is a dependency
        _pyarrow_patched = True
        return
    pq.read_table = _wrap(pq.read_table)
    for cls in (pq.ParquetFile, pq.ParquetDataset):
        init = cls.__init__

        def guarded_init(self, source, *args, _init=init, **kwargs):
            p = _source_path(source)
            if _armed and p is not None and is_outcome_path(p):
                _refuse(p)
            return _init(self, source, *args, **kwargs)

        cls.__init__ = guarded_init
    pads.dataset = _wrap(pads.dataset)
    _pyarrow_patched = True


@contextmanager
def outcome_guard() -> Iterator[None]:
    """Refuse to open outcome files (and `pool.parquet`) inside this block. Re-entrant, thread-safe.

    The audit hook is installed once per process (hooks cannot be removed) and does nothing while
    no guard is armed."""
    global _armed, _hook_installed
    with _lock:
        if not _hook_installed:
            sys.addaudithook(_audit)
            _hook_installed = True
        _patch_pyarrow()
        _armed += 1
    try:
        yield
    finally:
        with _lock:
            _armed -= 1


def armed() -> bool:
    return _armed > 0
