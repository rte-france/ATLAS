"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.

Workflow hooks attached to the jobs when they are created.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from atlas.custom_errors import HookError
from atlas.orchestrator.hook import registry
from atlas.orchestrator.workflow.parameters import WorkflowParameters
from atlas.orchestrator.workflow.workflow import Workflow

TEMPORAL = {
    "start_date": "2028-01-02 00:00:00",
    "end_date": "2028-01-03 00:00:00",
    "execution_date": "2028-01-01 12:00:00",
    "timestep": "PT1H",
}


@pytest.fixture(autouse=True)
def registered_hook(empty_hook_registry):
    """Register the hook `h` used by the declarations."""
    registry.hook("h")(lambda context: None)


def _workflow(tmp_path: Path, hooks: list[dict]) -> Workflow:
    """Workflow with the steps `first`, `second`, `third`."""
    (tmp_path / "dataset").mkdir(exist_ok=True)
    parameters = WorkflowParameters.model_validate(
        {
            "dataset_path": str(tmp_path / "dataset"),
            "steps": [
                {"name": name, "module": "MarketClearing", "parameters": {"temporal": TEMPORAL}}
                for name in ("first", "second", "third")
            ],
            "hooks": hooks,
        }
    )
    return Workflow(parameters)


def _attached(workflow: Workflow) -> list[tuple[str | None, list[str], list[str]]]:
    """Return, for each job: step, names of its before hooks and of its after hooks."""
    return [
        (
            job.step.name if job.step else None,
            [hook.name for hook in job.hooks_before],
            [hook.name for hook in job.hooks_after],
        )
        for job in workflow.jobs
    ]


def test_jobs_have_no_hooks_without_declaration(tmp_path: Path):
    for _, before, after in _attached(_workflow(tmp_path, [])):
        assert before == after == []


def test_step_hook_is_attached_to_its_step_only(tmp_path: Path):
    hooks = [{"name": "second_after", "hook": "h", "when": "after", "at": {"step": "second"}}]

    assert _attached(_workflow(tmp_path, hooks)) == [
        ("first", [], []),
        ("second", [], ["second_after"]),
        ("third", [], []),
    ]


def test_global_hook_is_attached_to_every_job(tmp_path: Path):
    hooks = [{"name": "trace", "hook": "h", "when": "before"}]

    assert all(before == ["trace"] for _, before, _ in _attached(_workflow(tmp_path, hooks)))


@pytest.mark.parametrize(
    ("dates", "attached"),
    [
        ({"from": "2028-01-01 12:00:00", "until": "2028-01-01 12:00:00"}, True),
        ({"from": "2028-01-02 00:00:00", "until": "2028-01-03 00:00:00"}, False),
    ],
)
def test_dates_are_compared_to_the_execution_date(tmp_path: Path, dates: dict, attached: bool):
    hooks = [{"name": "dated", "hook": "h", "when": "before", "dates": dates}]

    assert all(bool(before) is attached for _, before, _ in _attached(_workflow(tmp_path, hooks)))


def test_unregistered_hook_raises(tmp_path: Path):
    hooks = [{"name": "typo", "hook": "not_registered", "when": "before"}]

    with pytest.raises(HookError, match="Hook 'typo': No hook registered under 'not_registered'"):
        _workflow(tmp_path, hooks)


def test_declared_hooks_are_reported_as_not_executed(tmp_path: Path):
    hooks = [{"name": "trace", "hook": "h", "when": "before"}]

    with patch("atlas.abstract_class.orchestrator.logger") as logger:
        _workflow(tmp_path, hooks)

    logger.warning.assert_called_once()
    assert "trace" in logger.warning.call_args.args[0]


def test_no_warning_without_hooks(tmp_path: Path):
    with patch("atlas.abstract_class.orchestrator.logger") as logger:
        _workflow(tmp_path, [])

    logger.warning.assert_not_called()
