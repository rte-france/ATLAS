"""
Copyright (c) 2026, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

import json
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from atlas.profiling.resources import ResourceSampler, Sample, _job_stats, _JobTracker, _patch_execute_job, run


class TestResourceSampler:
    def test_collects_samples_while_running(self):
        sampler = ResourceSampler(interval=0.05)
        # scanning the machine's process table can alone exceed the sleep below on a busy host
        with patch.object(sampler._process, "children", return_value=[]):
            sampler.start()
            time.sleep(0.25)
            sampler.stop()

        assert len(sampler.samples) >= 2
        assert all(sample.rss_mb > 0 for sample in sampler.samples)
        assert all(sample.elapsed_s >= 0 for sample in sampler.samples)

    def test_collects_nothing_when_stopped_immediately(self):
        sampler = ResourceSampler(interval=10)
        sampler.start()
        sampler.stop()

        assert sampler.samples == []

    def test_scans_for_children_at_most_once_per_refresh_interval(self):
        sampler = ResourceSampler(interval=0.01)
        with patch.object(sampler._process, "children", return_value=[]) as children:
            for _ in range(5):
                sampler._sample_once(start=time.perf_counter())

        assert children.call_count == 1

    def test_counts_the_cpu_of_a_child_process(self):
        child = subprocess.Popen([sys.executable, "-c", "while True: pass"])
        try:
            sampler = ResourceSampler()
            sampler._sample_once(start=time.perf_counter())
            time.sleep(0.3)
            sampler._sample_once(start=time.perf_counter())
        finally:
            child.kill()
            child.wait()

        assert sampler.samples[-1].cpu_percent > 20

    def test_tags_every_sample_with_the_active_job(self):
        sampler = ResourceSampler(interval=0.05, active_job=lambda: "DayAheadOrders")
        sampler.start()
        time.sleep(0.12)
        sampler.stop()

        assert sampler.samples
        assert all(sample.job == "DayAheadOrders" for sample in sampler.samples)

    def test_samples_have_no_job_by_default(self):
        sampler = ResourceSampler(interval=0.05)
        sampler.start()
        time.sleep(0.12)
        sampler.stop()

        assert sampler.samples
        assert all(sample.job is None for sample in sampler.samples)


class TestJobTracker:
    def test_active_job_is_the_innermost_one(self):
        tracker = _JobTracker()
        assert tracker.active_job is None

        tracker.enter("Outer")
        assert tracker.active_job == "Outer"
        tracker.enter("Inner")
        assert tracker.active_job == "Inner"

        tracker.leave("Inner", start_s=0.0, end_s=1.0)
        assert tracker.active_job == "Outer"
        tracker.leave("Outer", start_s=0.0, end_s=2.0)
        assert tracker.active_job is None

        assert tracker.periods == [
            {"name": "Inner", "start_s": 0.0, "end_s": 1.0},
            {"name": "Outer", "start_s": 0.0, "end_s": 2.0},
        ]


class TestPatchExecuteJob:
    def test_tags_the_active_job_during_execution_and_records_its_span(self):
        observed = []

        class FakeOrchestrator:
            def _execute_job(self, job, cis):
                observed.append(tracker.active_job)
                return "result"

        tracker = _JobTracker()
        _patch_execute_job(FakeOrchestrator, tracker, start=time.perf_counter())
        job = SimpleNamespace(name="DayAheadOrders")

        result = FakeOrchestrator()._execute_job(job, cis=None)

        assert result == "result"
        assert observed == ["DayAheadOrders"]
        assert tracker.active_job is None
        assert len(tracker.periods) == 1
        assert tracker.periods[0]["name"] == "DayAheadOrders"
        assert tracker.periods[0]["end_s"] >= tracker.periods[0]["start_s"]

    def test_records_the_span_and_leaves_the_job_even_on_error(self):
        class FakeOrchestrator:
            def _execute_job(self, job, cis):
                raise RuntimeError("boom")

        tracker = _JobTracker()
        _patch_execute_job(FakeOrchestrator, tracker, start=time.perf_counter())
        job = SimpleNamespace(name="MarketClearing")

        try:
            FakeOrchestrator()._execute_job(job, cis=None)
        except RuntimeError:
            pass

        assert tracker.active_job is None
        assert [period["name"] for period in tracker.periods] == ["MarketClearing"]


class TestJobStats:
    def test_returns_peak_rss_and_mean_cpu_within_the_span(self):
        samples = [
            Sample(elapsed_s=0.0, cpu_percent=10.0, rss_mb=100.0, vms_mb=0.0),
            Sample(elapsed_s=1.0, cpu_percent=20.0, rss_mb=200.0, vms_mb=0.0),
            Sample(elapsed_s=2.0, cpu_percent=90.0, rss_mb=900.0, vms_mb=0.0),
        ]
        peak_rss, mean_cpu = _job_stats(samples, {"start_s": 0.0, "end_s": 1.0})
        assert peak_rss == 200.0
        assert mean_cpu == 15.0

    def test_returns_zero_for_an_empty_span(self):
        assert _job_stats([], {"start_s": 0.0, "end_s": 1.0}) == (0.0, 0.0)


class TestRun:
    def test_runs_the_action_plan_and_saves_the_samples(self, tmp_path: Path):
        action_plan = MagicMock()
        action_plan.execute.side_effect = lambda: time.sleep(0.15)
        output = tmp_path / "profile"

        with patch("atlas.profiling.resources.ActionPlan.from_file", return_value=action_plan):
            run(tmp_path / "action_plan.yml", output, interval=0.05)

        action_plan.execute.assert_called_once()
        assert output.with_suffix(".csv").exists()

        data = json.loads(output.with_suffix(".json").read_text())
        assert data["wall_time_s"] > 0
        assert data["n_samples"] == len(data["samples"])
        assert data["job_periods"] == []
        assert all(sample["job"] is None for sample in data["samples"])

    def test_stops_the_sampler_even_if_the_action_plan_raises(self, tmp_path: Path):
        action_plan = MagicMock()
        action_plan.execute.side_effect = RuntimeError("boom")
        output = tmp_path / "profile"

        with (
            patch("atlas.profiling.resources.ActionPlan.from_file", return_value=action_plan),
            patch("atlas.profiling.resources.ResourceSampler.stop") as stop,
        ):
            try:
                run(tmp_path / "action_plan.yml", output, interval=0.05)
            except RuntimeError:
                pass

        stop.assert_called_once()
