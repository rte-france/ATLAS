"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.

Hooks declared in workflow and action plan parameters.
"""

import pytest
from pydantic import ValidationError

from atlas.orchestrator.actionplan.parameters import ActionPlanParameters
from atlas.orchestrator.hook.hook import HookPosition
from atlas.orchestrator.workflow.parameters import WorkflowParameters

WORKFLOW = {"dataset_path": "dataset", "steps": [{"name": "clearing", "module": "MarketClearing", "parameters": {}}]}
ACTION_PLAN = {
    "dataset_path": "dataset",
    "tasks": [
        {
            "name": "day_ahead",
            "module": "MarketClearing",
            "parameters": {},
            "from": "2028-01-01 00:00:00",
            "until": "2028-01-01 00:00:00",
        }
    ],
}


def test_orchestrators_have_no_hooks_by_default():
    assert WorkflowParameters.model_validate(WORKFLOW).hooks == []
    assert ActionPlanParameters.model_validate(ACTION_PLAN).hooks == []


def test_workflow_hook_targets_a_step():
    hooks = [{"name": "trace", "hook": "trace", "when": "before", "at": {"step": "clearing"}}]

    parameters = WorkflowParameters.model_validate({**WORKFLOW, "hooks": hooks})

    assert parameters.hooks[0].at == HookPosition(step="clearing")


def test_workflow_hook_targeting_a_task_raises():
    hooks = [{"name": "trace", "hook": "trace", "when": "before", "at": {"task": "day_ahead"}}]

    with pytest.raises(ValidationError, match="a workflow has no task"):
        WorkflowParameters.model_validate({**WORKFLOW, "hooks": hooks})


def test_action_plan_hook_targets_a_task_and_a_step():
    hooks = [{"name": "trace", "hook": "trace", "when": "after", "at": {"task": "intraday", "step": "clearing"}}]

    parameters = ActionPlanParameters.model_validate({**ACTION_PLAN, "hooks": hooks})

    assert parameters.hooks[0].at == HookPosition(task="intraday", step="clearing")


def test_hook_names_are_made_unique_in_an_orchestrator():
    hooks = [
        {"name": "noise", "hook": "add_noise", "when": "before"},
        {"name": "noise", "hook": "add_noise", "when": "after"},
    ]

    parameters = WorkflowParameters.model_validate({**WORKFLOW, "hooks": hooks})

    names = [hook.name for hook in parameters.hooks]
    assert len(set(names)) == 2
    assert all(name.startswith("noise") for name in names)


def test_workflow_hook_targeting_an_unknown_step_raises():
    hooks = [{"name": "lost", "hook": "trace", "when": "before", "at": {"step": "balancing"}}]

    with pytest.raises(ValidationError, match="Hook 'lost' targets an unknown step 'balancing'"):
        WorkflowParameters.model_validate({**WORKFLOW, "hooks": hooks})
