"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic_extra_types.pendulum_dt import DateTime

from atlas.abstract_class.job import AbstractJob
from atlas.abstract_class.module import AbstractModule
from atlas.abstract_class.parameters import AbstractModuleParameters
from atlas.io_utils.parameters import DateParameters
from atlas.io_utils.utils import deep_update
from atlas.orchestrator.actionplan.parameters import Task, TaskModule, TaskWorkflow
from atlas.orchestrator.job_reference import TaskRef
from atlas.orchestrator.workflow.workflow import Workflow, WorkflowParameters

if TYPE_CHECKING:
    from atlas.orchestrator.hook.hook import Hook


class ActionPlanJob(AbstractJob):
    """
    A job in an action plan, responsible for executing a module using provided parameters plus an execution date
    and producing an output dataset from an input dataset.
    """

    def __repr__(self) -> str:
        """Return a detailed string representation of the action plan job."""
        module_name = self.module.__class__.__name__
        has_output = self._result is not None
        return f"ActionPlanStep(name={self.name!r}, module={module_name}, executed={has_output})"


class TaskIterationPriority:
    def __init__(self, execution_date: DateTime, task_priority: int):
        self.execution_date: DateTime = execution_date
        self.task_priority: int = task_priority

    def __lt__(self, other):
        if self.execution_date != other.execution_date:
            return self.execution_date < other.execution_date
        else:
            return self.task_priority < other.task_priority

    def __eq__(self, other):
        return self.execution_date == other.execution_date and self.task_priority == other.task_priority


class TaskJobsGenerator(ABC):
    """Generator associated to a Task to generate jobs based on an iteration number."""

    def __init__(self, task: Task, hooks: Sequence[Hook] = ()):
        """
        :param task: Task the jobs are generated for.
        :type task: Task
        :param hooks: Hooks of the action plan; each generated job gets the ones that apply to it.
        :type hooks: Sequence[Hook]
        """
        self._task: Task = task
        self._hooks: Sequence[Hook] = hooks

    def concurrent_with(self, task: Task) -> bool:
        """Return true if given task and this generator task have the same priority and, at some point, have to be executed with the same execution."""
        return Task.are_concurrent(self._task, task)

    def start_date(self, iteration: int):
        """Return the start date associated to the given iteration for the task"""
        return self.execution_date(iteration) + self._task.offset_start_date

    def execution_date(self, iteration: int):
        """Return the execution date associated to the given iteration for the task"""
        return self._task.from_ + (iteration - 1) * self._task.frequency

    def end_date(self, iteration: int):
        """Return the end date associated to the given iteration for the task"""
        return self.execution_date(iteration) + self._task.offset_end_date

    def priority(self, iteration: int) -> TaskIterationPriority:
        """Return the iteration priority associated to the given iteration for the task"""
        return TaskIterationPriority(self.execution_date(iteration), self._task.priority)

    def is_valid_iteration(self, iteration: int) -> bool:
        """Return true the task have the given iteration and false otherwise."""
        return 1 <= iteration <= len(self)

    def build_jobs(self, iteration: int) -> list[AbstractJob] | None:
        """
        Build and return the list of ActionPlanJob for the given iteration.
        Return None if no job for the given iteration exists.
        """
        if not self.is_valid_iteration(iteration):
            return None
        jobs = self._build_jobs(iteration)
        execution_date = self.execution_date(iteration)
        for job in jobs:
            job.attach_hooks(hook for hook in self._hooks if hook.applies_to(job.task, job.step, execution_date))
        return jobs

    @abstractmethod
    def _build_jobs(self, iteration: int) -> list[AbstractJob]:
        """Build and return the list of ActionPlanJob for the given, assumed valid, iteration."""
        pass

    @cached_property
    def _number_of_iteration(self) -> int:
        """Return the total number of valid iteration."""
        span_seconds = (self._task.until - self._task.from_).total_seconds()
        step_seconds = self._task.frequency.total_seconds()
        return int(span_seconds // step_seconds) + 1

    @property
    @abstractmethod
    def _jobs_by_iteration(self) -> int:
        """Return the number of job by iteration."""
        pass

    def jobs_count(self):
        """Return the total number of job generated through all iterations."""
        return self._number_of_iteration * self._jobs_by_iteration

    def __len__(self):
        return self._number_of_iteration


class ModuleTaskJobsGenerator(TaskJobsGenerator):
    def __init__(
        self,
        task: TaskModule,
        parameters: AbstractModuleParameters,
        root_run_dir: Path,
        hooks: Sequence[Hook] = (),
    ):
        super().__init__(task, hooks)
        if task.module is None:
            raise AttributeError(f"Task {task.name} must have a module.")

        self.module: type[AbstractModule] = task.module.value
        self.parameters: AbstractModuleParameters = parameters
        self.root_run_dir = root_run_dir

    def _build_jobs(self, iteration) -> list[AbstractJob]:
        """Build and return the list of ActionPlanJob for the given iteration."""
        return [
            ActionPlanJob(
                f"task {self._task.name!r} iteration {iteration}",
                self.module,
                self._build_parameters(iteration),
                task=TaskRef(self._task.name, iteration),
            )
        ]

    @property
    def _jobs_by_iteration(self) -> int:
        """Return the number of job by iteration."""
        return 1

    def _build_parameters(self, iteration) -> AbstractModuleParameters:
        """Build and return parameters to use for the module for the given iteration."""
        updates: dict = {
            "temporal": DateParameters(
                start_date=self.start_date(iteration),
                end_date=self.end_date(iteration),
                execution_date=self.execution_date(iteration),
                timestep=self.parameters.temporal.timestep,
            )
        }
        if self.parameters.export is not None:
            updates["export"] = self.parameters.export.model_copy(
                update={"run_dir": self.root_run_dir / str(self.execution_date(iteration).isoformat())}
            )
        return self.parameters.model_copy(update=updates, deep=True)


class WorkflowTaskJobsGenerator(TaskJobsGenerator):
    def __init__(
        self,
        task: TaskWorkflow,
        parameters: WorkflowParameters,
        root_run_dir: Path,
        hooks: Sequence[Hook] = (),
    ):
        super().__init__(task, hooks)
        if task.workflow is None:
            raise AttributeError(f"Task {task.name} must have a workflow.")
        self.parameters: WorkflowParameters = parameters
        self.root_run_dir = root_run_dir

    def _build_jobs(self, iteration) -> list[AbstractJob]:
        """Build and return the list of ActionPlanJob for the given iteration."""
        workflow = Workflow(self._build_parameters(iteration), f"task {self._task.name!r} iteration {iteration}")
        jobs: list[AbstractJob] = list(workflow.jobs)
        for job in jobs:
            job.task = TaskRef(self._task.name, iteration)
        return jobs

    @property
    def _jobs_by_iteration(self) -> int:
        """Return the number of job by iteration."""
        return len(self.parameters.steps)

    def _build_parameters(self, iteration) -> WorkflowParameters:
        """Build and return parameters to use for the workflow for the given iteration."""
        # The workflow derives each step's run_dir from its own output_dir, so redirect that rather than export.run_dir.
        parameters = self.parameters.model_copy(
            update={"output_dir": self.root_run_dir / str(self.execution_date(iteration).isoformat())}, deep=True
        )
        deep_update(  # Update only the forced context of parameters
            parameters.context.forced,
            {
                "temporal": {
                    "execution_date": self.execution_date(iteration),
                    "start_date": self.start_date(iteration),
                    "end_date": self.end_date(iteration),
                },
            },
            override=True,
            inplace=True,
        )
        return parameters
