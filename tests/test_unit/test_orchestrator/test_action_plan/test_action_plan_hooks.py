"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.

Action plan hooks attached to the jobs when they are created.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from atlas.custom_errors import HookError
from atlas.orchestrator.actionplan.action_plan import ActionPlan
from atlas.orchestrator.hook import registry

# dates are overwritten per iteration by the action plan, only the timestep is kept
MODULE_PARAMETERS = {"temporal": {"timestep": "PT1H"}}
# two iterations, one day apart
SCHEDULE = {"from_": "2028-01-01 00:00:00", "until": "2028-01-02 00:00:00", "frequency": "1d"}


@pytest.fixture(autouse=True)
def registered_hook(monkeypatch):
    """Register the hook `h` used by the declarations, in a registry isolated from the other tests."""
    monkeypatch.setattr(registry, "_REGISTRY", {})
    monkeypatch.setattr(registry, "_hooks_loaded", False)
    registry.hook("h")(lambda context: None)


def _write_yaml(path: Path, content: dict) -> Path:
    path.write_text(yaml.safe_dump(content))
    return path


def _action_plan(tmp_path: Path, hooks: list[dict], workflow_hooks: list[dict] | None = None) -> ActionPlan:
    """Action plan with a module task `day_ahead` then a workflow task `intraday` (steps `first`, `second`, `third`),
    both over two iterations. *workflow_hooks* are declared in the workflow of the `intraday` task."""
    (tmp_path / "dataset").mkdir(exist_ok=True)
    parameters_file = str(_write_yaml(tmp_path / "module_parameters.yml", MODULE_PARAMETERS))
    workflow = {
        "dataset_path": str(tmp_path / "dataset"),
        "steps": [
            {"name": name, "module": "MarketClearing", "parameters": parameters_file}
            for name in ("first", "second", "third")
        ],
        "hooks": workflow_hooks or [],
    }
    workflow_file = _write_yaml(tmp_path / "workflow.yml", workflow)
    config = {
        "name": "test_action_plan",
        "dataset_path": str(tmp_path / "dataset"),
        "output_dir": str(tmp_path / "results"),
        "tasks": [
            {**SCHEDULE, "name": "day_ahead", "module": "MarketClearing", "parameters": parameters_file},
            {**SCHEDULE, "name": "intraday", "workflow": str(workflow_file), "priority": 1},
        ],
        "hooks": hooks,
    }
    return ActionPlan.from_file(_write_yaml(tmp_path / "action_plan.yaml", config))


def _attached(action_plan: ActionPlan) -> list[tuple[str, int, str | None, list[str], list[str]]]:
    """Return, for each job: task, iteration, step, names of its before hooks and of its after hooks."""
    return [
        (
            job.task.name if job.task else "",
            job.task.iteration if job.task else 0,
            job.step.name if job.step else None,
            [hook.name for hook in job.hooks_before],
            [hook.name for hook in job.hooks_after],
        )
        for job in action_plan.jobs
    ]


def test_jobs_have_no_hooks_without_declaration(tmp_path: Path):
    for *_, before, after in _attached(_action_plan(tmp_path, [])):
        assert before == after == []


def test_task_hooks_wrap_the_module_task_and_the_whole_workflow_task(tmp_path: Path):
    hooks = [
        {"name": "da_before", "hook": "h", "when": "before", "at": {"task": "day_ahead"}},
        {"name": "id_before", "hook": "h", "when": "before", "at": {"task": "intraday"}},
        {"name": "id_after", "hook": "h", "when": "after", "at": {"task": "intraday"}},
    ]

    assert _attached(_action_plan(tmp_path, hooks)) == [
        ("day_ahead", 1, None, ["da_before"], []),
        ("intraday", 1, "first", ["id_before"], []),
        ("intraday", 1, "second", [], []),
        ("intraday", 1, "third", [], ["id_after"]),
        ("day_ahead", 2, None, ["da_before"], []),
        ("intraday", 2, "first", ["id_before"], []),
        ("intraday", 2, "second", [], []),
        ("intraday", 2, "third", [], ["id_after"]),
    ]


def test_step_hook_is_attached_to_its_step_only(tmp_path: Path):
    hooks = [{"name": "second_after", "hook": "h", "when": "after", "at": {"task": "intraday", "step": "second"}}]

    attached = [(task, step) for task, _, step, _, after in _attached(_action_plan(tmp_path, hooks)) if after]

    assert attached == [("intraday", "second"), ("intraday", "second")]


def test_global_hook_is_attached_to_every_job(tmp_path: Path):
    hooks = [{"name": "trace", "hook": "h", "when": "after"}]

    assert all(after == ["trace"] for *_, after in _attached(_action_plan(tmp_path, hooks)))


def test_dates_select_the_iterations(tmp_path: Path):
    hooks = [
        {
            "name": "second_day",
            "hook": "h",
            "when": "before",
            "at": {"task": "day_ahead"},
            "dates": {"from": "2028-01-02 00:00:00", "until": "2028-01-02 00:00:00"},
        }
    ]

    attached = [
        (task, iteration) for task, iteration, _, before, _ in _attached(_action_plan(tmp_path, hooks)) if before
    ]

    assert attached == [("day_ahead", 2)]


def test_hooks_at_the_same_point_run_by_priority_then_declaration_order(tmp_path: Path):
    hooks = [
        {"name": "late", "hook": "h", "when": "before", "at": {"task": "day_ahead"}, "priority": 2},
        {"name": "global", "hook": "h", "when": "before"},
        {"name": "early", "hook": "h", "when": "before", "at": {"task": "day_ahead"}, "priority": -1},
    ]

    _, _, _, before, _ = _attached(_action_plan(tmp_path, hooks))[0]

    assert before == ["early", "global", "late"]


def test_step_hook_without_task_is_attached_in_the_workflow_task(tmp_path: Path):
    hooks = [{"name": "third_before", "hook": "h", "when": "before", "at": {"step": "third"}}]

    attached = [(task, step) for task, _, step, before, _ in _attached(_action_plan(tmp_path, hooks)) if before]

    assert attached == [("intraday", "third"), ("intraday", "third")]


@pytest.mark.parametrize(
    ("at", "message"),
    [
        ({"task": "balancing"}, "unknown task 'balancing'"),
        ({"task": "intraday", "step": "fourth"}, "step 'fourth' that is not in task 'intraday'"),
        ({"task": "day_ahead", "step": "first"}, "step 'first' that is not in task 'day_ahead'"),
        ({"step": "fourth"}, "step 'fourth' that is not in any workflow task"),
    ],
)
def test_hook_targeting_nothing_raises(tmp_path: Path, at: dict, message: str):
    hooks = [{"name": "lost", "hook": "h", "when": "before", "at": at}]

    with pytest.raises(ValueError, match=f"Hook 'lost' targets .*{message}"):
        _action_plan(tmp_path, hooks)


def test_workflow_task_hooks_are_enclosed_by_the_action_plan_hooks(tmp_path: Path):
    hooks = [
        {"name": "plan_before", "hook": "h", "when": "before", "at": {"task": "intraday"}},
        {"name": "plan_after", "hook": "h", "when": "after", "at": {"task": "intraday"}},
    ]
    workflow_hooks = [
        {"name": "workflow_before", "hook": "h", "when": "before", "at": {"step": "first"}},
        {"name": "workflow_after", "hook": "h", "when": "after", "at": {"step": "third"}},
    ]

    attached = _attached(_action_plan(tmp_path, hooks, workflow_hooks))

    assert attached[1] == ("intraday", 1, "first", ["plan_before", "workflow_before"], [])
    assert attached[3] == ("intraday", 1, "third", [], ["workflow_after", "plan_after"])


def test_unregistered_hook_raises(tmp_path: Path):
    hooks = [{"name": "typo", "hook": "not_registered", "when": "before"}]

    with pytest.raises(HookError, match="Hook 'typo': No hook registered under 'not_registered'"):
        _action_plan(tmp_path, hooks)
