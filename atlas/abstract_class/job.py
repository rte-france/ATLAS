"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from atlas.abstract_class.dataset import ModuleResult
from atlas.abstract_class.module import AbstractModule
from atlas.abstract_class.parameters import AbstractModuleParameters
from atlas.io_utils.atlas_dataset import AtlasDataset

if TYPE_CHECKING:
    from collections.abc import Iterable

    from atlas.orchestrator.hook.hook import Hook
    from atlas.orchestrator.job_reference import StepRef, TaskRef


class AbstractJob:
    """
    A job in an orchestrator, responsible for executing a module using provided parameters
    and producing a result from an input dataset.
    """

    def __init__(
        self,
        name: str,
        module: type[AbstractModule],
        parameters: dict[str, Any] | str | Path | AbstractModuleParameters,
        task: TaskRef | None = None,
        step: StepRef | None = None,
    ):
        """
        Initialize an AbstractJob.

        :param name: Name of the job.
        :type name: str
        :param module: Module to be executed in this job.
        :type module: AbstractModule
        :param parameters: Typed parameters ; raw dict ; path to parameter file ; will be validated via the module's parameters class.
        :type parameters: dict or str or Path or AbstractModuleParameters
        :param task: Action plan task the job belongs to, ``None`` outside an action plan.
        :type task: TaskRef or None
        :param step: Workflow step the job runs, ``None`` for an action plan module task.
        :type step: StepRef or None
        """
        self.name: str = name
        self.task: TaskRef | None = task
        self.step: StepRef | None = step
        self.hooks_before: list[Hook] = []
        self.hooks_after: list[Hook] = []
        self.module = module()
        if isinstance(parameters, AbstractModuleParameters):
            self.parameters = parameters
        else:
            self.parameters = self.module.import_parameters(parameters)
        self._result: ModuleResult | None = None

    @property
    def result(self) -> ModuleResult | None:
        """
        Result produced after executing the job.

        :return: A ModuleResult, or None if the job has not been executed yet.
        """
        return self._result

    def attach_hooks(self, hooks: Iterable[Hook]) -> None:
        """
        Attach the hooks of an orchestrator enclosing the ones already attached: its ``before`` hooks run first,
        its ``after`` hooks run last. Among the given hooks, a lower ``priority`` runs first, a missing one counts
        as 0, and equal priorities keep the given order.

        :param hooks: Hooks to attach, already selected for this job.
        :type hooks: Iterable[Hook]
        """
        ordered = sorted(hooks, key=lambda hook: hook.priority or 0)
        self.hooks_before = [hook for hook in ordered if hook.when == "before"] + self.hooks_before
        self.hooks_after = self.hooks_after + [hook for hook in ordered if hook.when == "after"]

    def run(self, input_dataset: AtlasDataset) -> None:
        """
        Execute the job's module with the given parameters and input dataset.
        Stores the resulting ModuleResult.
        """
        self._result = self.module.run(input_dataset, self.parameters)
