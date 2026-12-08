"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.

`Hook.applies_to`: which jobs a hook is attached to.
"""

import pytest

from atlas.orchestrator.hook.hook import Hook
from atlas.orchestrator.job_reference import StepRef, TaskRef
from atlas.timing import build_datetime

DATE = build_datetime("2028-01-02 00:00:00")
DAY_AHEAD = TaskRef("day_ahead", 1)
FIRST = StepRef("first", is_first=True, is_last=False)
MIDDLE = StepRef("middle", is_first=False, is_last=False)
LAST = StepRef("last", is_first=False, is_last=True)


def _hook(when: str = "before", at: dict | None = None, dates: dict | None = None) -> Hook:
    return Hook.model_validate({"name": "h", "hook": "h", "when": when, "at": at, "dates": dates})


def test_global_hook_applies_to_every_job():
    hook = _hook()

    assert hook.applies_to(None, None, DATE)
    assert hook.applies_to(DAY_AHEAD, None, DATE)
    assert hook.applies_to(DAY_AHEAD, MIDDLE, DATE)


@pytest.mark.parametrize(
    ("task", "expected"),
    [(DAY_AHEAD, True), (TaskRef("intraday", 1), False), (None, False)],
)
def test_task_hook_applies_to_its_module_task_only(task: TaskRef | None, expected: bool):
    assert _hook(at={"task": "day_ahead"}).applies_to(task, None, DATE) is expected


@pytest.mark.parametrize(
    ("when", "step", "expected"),
    [
        ("before", FIRST, True),
        ("before", MIDDLE, False),
        ("before", LAST, False),
        ("after", FIRST, False),
        ("after", MIDDLE, False),
        ("after", LAST, True),
    ],
)
def test_task_hook_on_a_workflow_task_wraps_the_whole_workflow(when: str, step: StepRef, expected: bool):
    assert _hook(when=when, at={"task": "day_ahead"}).applies_to(DAY_AHEAD, step, DATE) is expected


def test_task_hook_on_a_single_step_workflow_applies_before_and_after():
    only = StepRef("only", is_first=True, is_last=True)

    assert _hook(when="before", at={"task": "day_ahead"}).applies_to(DAY_AHEAD, only, DATE)
    assert _hook(when="after", at={"task": "day_ahead"}).applies_to(DAY_AHEAD, only, DATE)


@pytest.mark.parametrize("when", ["before", "after"])
def test_step_hook_applies_to_its_step_only(when: str):
    hook = _hook(when=when, at={"task": "day_ahead", "step": "middle"})

    assert hook.applies_to(DAY_AHEAD, MIDDLE, DATE)
    assert not hook.applies_to(DAY_AHEAD, FIRST, DATE)
    assert not hook.applies_to(DAY_AHEAD, None, DATE)
    assert not hook.applies_to(TaskRef("intraday", 1), MIDDLE, DATE)


def test_step_hook_without_task_applies_to_that_step_in_any_task():
    hook = _hook(at={"step": "middle"})

    assert hook.applies_to(None, MIDDLE, DATE)
    assert hook.applies_to(DAY_AHEAD, MIDDLE, DATE)
    assert not hook.applies_to(DAY_AHEAD, FIRST, DATE)


@pytest.mark.parametrize(
    ("date", "expected"),
    [
        ("2028-01-01 00:00:00", True),
        ("2028-01-02 12:00:00", True),
        ("2028-01-03 00:00:00", True),
        ("2027-12-31 23:00:00", False),
        ("2028-01-03 01:00:00", False),
    ],
)
def test_dates_bounds_are_included(date: str, expected: bool):
    hook = _hook(dates={"from": "2028-01-01 00:00:00", "until": "2028-01-03 00:00:00"})

    assert hook.applies_to(DAY_AHEAD, None, build_datetime(date)) is expected


def test_dates_restrict_a_positioned_hook():
    hook = _hook(at={"task": "day_ahead"}, dates={"from": "2028-01-05 00:00:00", "until": "2028-01-06 00:00:00"})

    assert not hook.applies_to(DAY_AHEAD, None, DATE)
