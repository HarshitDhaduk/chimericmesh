"""The demo scan engine (R5.5): the same matcher and suggestion list as a real scan, but the "process list" is
the list of sample apps the demo hub started. It runs no OS tool, reads no file and opens no connection, so a
demo scan is identical on every machine and never lists the visitor's real software.

It has the signature of ``discovery.engine.run_scan_sync``; ``runner``, ``procfs`` and ``fs`` are accepted and not used."""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

from chimericmesh.discovery.match import build_suggestions
from chimericmesh.discovery.models import (
    MAX_PROCESS_NAME,
    SCAN_TOTAL_SECONDS,
    ProcEntry,
    ScanInputs,
    ScanOutcome,
    Snapshot,
)

if TYPE_CHECKING:
    from chimericmesh.discovery.probe import FsProbe, ProcFs
    from chimericmesh.discovery.runner import CommandRunner

log = logging.getLogger("chimericmesh.demo")

SampleProc = ProcEntry | tuple[int | None, str]
Engine = Callable[..., ScanOutcome]


def _entries(procs: Sequence[SampleProc]) -> tuple[ProcEntry, ...]:
    out = []
    for item in procs:
        entry = item if isinstance(item, ProcEntry) else ProcEntry(item[0], item[1])
        out.append(ProcEntry(entry.pid, str(entry.name)[:MAX_PROCESS_NAME]))
    return tuple(out)


def run_demo_scan_sync(inputs: ScanInputs, runner: "CommandRunner", procfs: "ProcFs", fs: "FsProbe",
                       next_id: Callable[[], str], cancel: threading.Event,
                       *, procs: Sequence[SampleProc] = (),
                       clock: Callable[[], float] = time.monotonic) -> ScanOutcome:
    """Match ``procs`` (``demo-<app_id>`` with pids) against ``inputs.catalog``. The result carries ``demo=True``."""
    entries = _entries(procs)
    snapshot = Snapshot(procs=entries, listeners=(), limited=False, failed_tools=(), usable=True)
    result = build_suggestions(inputs.catalog, snapshot, inputs.os_name, env=inputs.env, fs=fs,
                               covered=inputs.covered, dismissed=inputs.dismissed, next_id=next_id,
                               service_ids=inputs.service_ids,
                               deadline=clock() + SCAN_TOTAL_SECONDS, cancel=cancel, clock=clock)
    return ScanOutcome("done", result.limited, result.reason, (), result.suggestions,
                       processes_seen=len(entries), listeners_seen=0, demo=True)


def make_demo_engine(sample_procs: Callable[[], Sequence[SampleProc]]) -> Engine:
    """An engine for ``ScanManager``. ``sample_procs`` is read at scan time, on the scan thread, so it must be
    cheap and thread-safe (a copy of the supervisor's list)."""
    def engine(inputs: ScanInputs, runner: "CommandRunner", procfs: "ProcFs", fs: "FsProbe",
               next_id: Callable[[], str], cancel: threading.Event) -> ScanOutcome:
        try:
            procs = tuple(sample_procs())
        except Exception:  # noqa: BLE001 - a supervisor that is shutting down must not break the scan manager
            log.warning("demo: the sample app list is not available")
            return ScanOutcome("failed", True, "the sample apps are not available", (), (), demo=True)
        return run_demo_scan_sync(inputs, runner, procfs, fs, next_id, cancel, procs=procs)
    return engine
