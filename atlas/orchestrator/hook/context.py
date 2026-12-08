"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pydantic_extra_types.pendulum_dt import DateTime

    from atlas.abstract_class.parameters import AbstractModuleParameters
    from atlas.io_utils.atlas_dataset import AtlasDataset
    from atlas.orchestrator.change_set import ChangeSet
    from atlas.orchestrator.job_reference import StepRef, TaskRef


@dataclass(frozen=True)
class HookContext:
    """
    What a hook receives about the job it runs before or after.

    Like a module, the hook receives a copy of the current state and changes it only through the change sets it
    returns.

    :param job_name: Name of the job.
    :type job_name: str
    :param task: Action plan task of the job, ``None`` outside an action plan.
    :type task: TaskRef | None
    :param step: Workflow step of the job, ``None`` for an action plan module task.
    :type step: StepRef | None
    :param parameters: Parameters the module of the job runs with.
    :type parameters: AbstractModuleParameters
    :param dataset: Copy of the current state, with the changes of the previous hooks; after the job, it includes
        the changes of the job.
    :type dataset: AtlasDataset
    :param change_sets: Change sets of the job, already applied; ``None`` before the job.
    :type change_sets: list[ChangeSet] | None
    """

    job_name: str
    task: TaskRef | None
    step: StepRef | None
    parameters: AbstractModuleParameters
    dataset: AtlasDataset
    change_sets: list[ChangeSet] | None = None

    @property
    def execution_date(self) -> DateTime:
        """Execution date of the job.

        :return: The execution date of the job parameters.
        :rtype: DateTime
        """
        return self.parameters.temporal.execution_date


@dataclass(frozen=True)
class HookResult:
    """
    What a hook returns; a hook returning ``None`` changes nothing.

    :param change_sets: Change sets applied right after the hook, which the next hooks and, before the job, the job
        then see.
    :type change_sets: list[ChangeSet] | None
    :param parameters: ``before`` only: parameters the job runs with instead of its own.
    :type parameters: AbstractModuleParameters | None
    :param skip: ``before`` only: do not run the job, nor its next ``before`` hooks and its ``after`` hooks.
    :type skip: bool
    """

    change_sets: list[ChangeSet] | None = None
    parameters: AbstractModuleParameters | None = None
    skip: bool = False
