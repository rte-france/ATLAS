"""
Copyright (c) 2026, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.

Level "resources" of Atlas profiling: samples the CPU and RAM usage of the process while an action plan runs, and
tags every sample with the job running at that instant.

This answers a different question than the workflow and module levels: not how long each job takes, but how
resource consumption (CPU, RAM) evolves as the dataset, the horizon or the number of modules grow, and which job
was running when it spiked — so the scaling trend (linear, logarithmic, exponential) can be compared across runs.
"""

from __future__ import annotations

import csv
import json
import os
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path

import psutil

from atlas.abstract_class.orchestrator import AbstractOrchestrator
from atlas.orchestrator.actionplan.action_plan import ActionPlan

DEFAULT_INTERVAL: float = 0.5
"""Default sampling interval, in seconds."""

CHILDREN_REFRESH_INTERVAL: float = 1.0
"""Minimum time between two scans for child processes, in seconds: a scan walks the whole process table of the
machine (tens of milliseconds with a few hundred processes), too slow to repeat at every sample."""


@dataclass
class Sample:
    """One CPU/RAM measurement, taken at ``elapsed_s`` after the sampler started, during ``job`` if any."""

    elapsed_s: float
    cpu_percent: float
    rss_mb: float
    vms_mb: float
    job: str | None = None


@dataclass
class _JobTracker:
    """
    Tracks which job is running, for :class:`ResourceSampler` to tag its samples.

    Jobs can nest (an action plan task that runs a workflow, whose own jobs run in turn): ``active_job`` is the
    innermost one, the most specific job actually executing when a sample is taken.
    """

    active_jobs: list[str] = field(default_factory=list)
    periods: list[dict] = field(default_factory=list)

    @property
    def active_job(self) -> str | None:
        """Name of the innermost job currently running, or ``None`` outside any job."""
        return self.active_jobs[-1] if self.active_jobs else None

    def enter(self, name: str) -> None:
        """Record that ``name`` started running."""
        self.active_jobs.append(name)

    def leave(self, name: str, start_s: float, end_s: float) -> None:
        """Record that ``name`` finished running, over ``[start_s, end_s]``."""
        self.active_jobs.pop()
        self.periods.append({"name": name, "start_s": round(start_s, 3), "end_s": round(end_s, 3)})


def _patch_execute_job(orchestrator_cls, tracker: _JobTracker, start: float) -> None:
    """Wraps ``AbstractOrchestrator._execute_job`` to track the active job and its ``[start_s, end_s]`` span."""
    original = orchestrator_cls._execute_job

    def patched_execute_job(self, job, cis):
        start_s = time.perf_counter() - start
        tracker.enter(job.name)
        try:
            return original(self, job, cis)
        finally:
            tracker.leave(job.name, start_s, time.perf_counter() - start)

    orchestrator_cls._execute_job = patched_execute_job


class ResourceSampler:
    """
    Sample the CPU and RAM usage of the current process and its children, at a fixed interval, in a background
    thread.

    Children are included so that a solver spawned as a subprocess is accounted for. ``cpu_percent`` is the sum of
    every process' share of a CPU core since the previous sample, so it can exceed 100% on multiple cores.

    :param interval: Sampling interval, in seconds
    :type interval: float
    :param active_job: Called at every sample to get the name of the job running at that instant, if any
    :type active_job: Callable[[], str | None]
    """

    def __init__(self, interval: float = DEFAULT_INTERVAL, active_job: Callable[[], str | None] = lambda: None) -> None:
        self._interval = interval
        self._active_job = active_job
        self._process = psutil.Process(os.getpid())
        self._children: dict[int, psutil.Process] = {}
        self._children_scanned_at = float("-inf")
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.samples: list[Sample] = []

    def _processes(self) -> list[psutil.Process]:
        """
        Return the process and its children. Known children keep their ``psutil.Process`` object: ``cpu_percent`` is
        measured since the previous call on the same object, so a fresh object would always read 0.0.
        """
        now = time.perf_counter()
        if now - self._children_scanned_at >= CHILDREN_REFRESH_INTERVAL:
            self._children_scanned_at = now
            with suppress(psutil.NoSuchProcess):
                current = {child.pid: child for child in self._process.children(recursive=True)}
                for pid, child in current.items():
                    if pid not in self._children:
                        child.cpu_percent(interval=None)  # primes the counter; its first reading is always 0.0
                        self._children[pid] = child
                for pid in self._children.keys() - current.keys():
                    del self._children[pid]
        return [self._process, *self._children.values()]

    def _sample_once(self, start: float) -> None:
        cpu = rss = vms = 0.0
        for process in self._processes():
            with suppress(psutil.NoSuchProcess):
                cpu += process.cpu_percent(interval=None)
                memory = process.memory_info()
                rss += memory.rss
                vms += memory.vms
        self.samples.append(
            Sample(
                elapsed_s=time.perf_counter() - start,
                cpu_percent=cpu,
                rss_mb=rss / 1e6,
                vms_mb=vms / 1e6,
                job=self._active_job(),
            )
        )

    def _run(self, start: float) -> None:
        self._process.cpu_percent(interval=None)  # primes the counter; its first reading is always 0.0
        while not self._stop_event.wait(self._interval):
            self._sample_once(start)

    def start(self, start: float | None = None) -> None:
        """
        Start sampling in a background thread.

        :param start: Reference time samples are relative to; ``time.perf_counter()`` when not given
        :type start: float | None
        """
        self._thread = threading.Thread(
            target=self._run, args=(start if start is not None else time.perf_counter(),), daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop sampling and wait for the background thread to finish."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join()


def _job_stats(samples: list[Sample], period: dict) -> tuple[float, float]:
    """Return the ``(peak_rss_mb, mean_cpu_percent)`` of the samples taken during ``period``."""
    in_span = [s for s in samples if period["start_s"] <= s.elapsed_s <= period["end_s"]]
    peak_rss = max((s.rss_mb for s in in_span), default=0.0)
    mean_cpu = sum(s.cpu_percent for s in in_span) / len(in_span) if in_span else 0.0
    return peak_rss, mean_cpu


def _print_report(wall: float, samples: list[Sample], job_periods: list[dict]) -> None:
    peak_rss = max((s.rss_mb for s in samples), default=0.0)
    peak_cpu = max((s.cpu_percent for s in samples), default=0.0)
    mean_cpu = sum(s.cpu_percent for s in samples) / len(samples) if samples else 0.0
    print(f"\n{'─' * 50}")
    print(f"  Atlas Action Plan — Resource Profile   wall={wall:.2f}s")
    print(f"{'─' * 50}")
    print(f"  samples        {len(samples)}")
    print(f"  peak RSS       {peak_rss:.1f} MB")
    print(f"  mean CPU       {mean_cpu:.1f} %")
    print(f"  peak CPU       {peak_cpu:.1f} %")
    if job_periods:
        print(f"{'─' * 50}")
        print(f"  {'job':<30}  {'span':>15}  {'peak RSS':>10}  {'mean CPU':>10}")
        for period in job_periods:
            job_peak_rss, job_mean_cpu = _job_stats(samples, period)
            span = f"{period['start_s']:.1f}-{period['end_s']:.1f}s"
            print(f"  {period['name']:<30}  {span:>15}  {job_peak_rss:>8.1f}MB  {job_mean_cpu:>8.1f}%")
    print(f"{'─' * 50}\n")


def _save_csv(samples: list[Sample], output_path: Path) -> None:
    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["elapsed_s", "cpu_percent", "rss_mb", "vms_mb", "job"])
        for s in samples:
            writer.writerow([round(s.elapsed_s, 3), s.cpu_percent, round(s.rss_mb, 1), round(s.vms_mb, 1), s.job or ""])
    print(f"  CSV saved: {output_path.resolve()}")


def _save_json(wall: float, samples: list[Sample], job_periods: list[dict], output_path: Path) -> None:
    peak_rss = max((s.rss_mb for s in samples), default=0.0)
    peak_cpu = max((s.cpu_percent for s in samples), default=0.0)
    mean_cpu = sum(s.cpu_percent for s in samples) / len(samples) if samples else 0.0
    data = {
        "wall_time_s": round(wall, 3),
        "n_samples": len(samples),
        "peak_rss_mb": round(peak_rss, 1),
        "mean_cpu_percent": round(mean_cpu, 1),
        "peak_cpu_percent": round(peak_cpu, 1),
        "job_periods": job_periods,
        "samples": [
            {
                "elapsed_s": round(s.elapsed_s, 3),
                "cpu_percent": s.cpu_percent,
                "rss_mb": round(s.rss_mb, 1),
                "job": s.job,
            }
            for s in samples
        ],
    }
    output_path.write_text(json.dumps(data, indent=2))
    print(f"  JSON saved: {output_path.resolve()}\n")


def run(parameters_path: Path, output: Path | None = None, interval: float = DEFAULT_INTERVAL) -> None:
    """
    Run an action plan while sampling CPU and RAM usage, and save the samples to disk.

    Every sample is tagged with the job running at that instant (see :class:`_JobTracker`), so the report and the
    saved files show not only the resource values but also where the action plan was in its jobs when they were
    taken.

    :param parameters_path: Path to the action plan configuration YAML
    :type parameters_path: Path
    :param output: Output path stem; saves ``<stem>.csv`` and ``<stem>.json``, ``profiling_resources`` by default
    :type output: Path | None
    :param interval: Sampling interval, in seconds
    :type interval: float
    """
    tracker = _JobTracker()
    t_start = time.perf_counter()
    _patch_execute_job(AbstractOrchestrator, tracker, t_start)

    sampler = ResourceSampler(interval, active_job=lambda: tracker.active_job)
    sampler.start(t_start)
    try:
        ActionPlan.from_file(parameters_path).execute()
    finally:
        wall = time.perf_counter() - t_start
        sampler.stop()

    stem = output.with_suffix("") if output else Path("profiling_resources")
    _print_report(wall, sampler.samples, tracker.periods)
    _save_csv(sampler.samples, stem.with_suffix(".csv"))
    _save_json(wall, sampler.samples, tracker.periods, stem.with_suffix(".json"))
