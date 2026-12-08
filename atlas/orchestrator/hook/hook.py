"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator
from pydantic_extra_types.pendulum_dt import DateTime

from atlas.custom_errors import HookError
from atlas.orchestrator.hook.context import HookContext, HookResult
from atlas.orchestrator.hook.registry import get_hook

if TYPE_CHECKING:
    from atlas.orchestrator.job_reference import StepRef, TaskRef


class HookPosition(BaseModel):
    """Job a hook is attached to.

    In an action plan, ``task`` alone targets a module task, or a whole workflow task (before its first step, after
    its last one), and ``task`` with ``step`` targets one step of a workflow task. In a workflow, only ``step`` is
    allowed.

    :param task: Name of the action plan task.
    :type task: str | None
    :param step: Name of the workflow step.
    :type step: str | None
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    task: str | None = None
    step: str | None = None

    @model_validator(mode="after")
    def task_or_step(self) -> HookPosition:
        if self.task is None and self.step is None:
            raise ValueError("A hook position needs a 'task', a 'step' or both; omit 'at' for a global hook")
        return self


class HookDates(BaseModel):
    """Execution dates a hook is active on, both bounds included, as for a task.

    :param from_: First execution date the hook is active on (alias ``from``).
    :type from_: DateTime
    :param until: Last execution date the hook is active on.
    :type until: DateTime
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    from_: DateTime = Field(validation_alias=AliasChoices("from", "from_"))
    until: DateTime

    @model_validator(mode="after")
    def until_after_from(self) -> HookDates:
        if self.until < self.from_:
            raise ValueError(f"Hook 'until' date {self.until} is before its 'from' date {self.from_}")
        return self


class Hook(BaseModel):
    """Declaration of a hook in an orchestrator: which registered hook to call, where, when and with what.

    :param name: Name of this activation, unique in the orchestrator.
    :type name: str
    :param hook: Identifier of the hook function, as registered with ``@hook``.
    :type hook: str
    :param when: Whether the hook runs before or after the job.
    :type when: Literal["before", "after"]
    :param at: Job the hook is attached to; ``None`` for a global hook, attached to every job.
    :type at: HookPosition | None
    :param priority: Execution order among the hooks at the same point (lower runs first).
    :type priority: int | None
    :param dates: Execution dates the hook is active on; ``None`` for every execution date.
    :type dates: HookDates | None
    :param params: Arguments passed by keyword to the hook function.
    :type params: dict[str, Any]
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    hook: str
    when: Literal["before", "after"]
    at: HookPosition | None = None
    priority: int | None = None
    dates: HookDates | None = None
    params: dict[str, Any] = Field(default_factory=dict)

    def applies_to(self, task: TaskRef | None, step: StepRef | None, execution_date: DateTime) -> bool:
        """Return whether this hook is attached to the job at the given position and execution date.

        A hook targeting a ``task`` without a ``step`` is attached to a module task job, and, for a workflow task,
        before its first step and after its last one.

        :param task: Action plan task of the job, ``None`` outside an action plan.
        :type task: TaskRef | None
        :param step: Workflow step of the job, ``None`` for an action plan module task.
        :type step: StepRef | None
        :param execution_date: Execution date of the job.
        :type execution_date: DateTime
        :return: True if the hook runs before or after this job, as declared by its ``when``.
        :rtype: bool
        """
        if self.dates is not None and not self.dates.from_ <= execution_date <= self.dates.until:
            return False
        if self.at is None:
            return True
        if self.at.task is not None and (task is None or task.name != self.at.task):
            return False
        if self.at.step is not None:
            return step is not None and step.name == self.at.step
        if step is None:
            return True
        return step.is_first if self.when == "before" else step.is_last

    def run(self, context: HookContext) -> HookResult:
        """Call the registered hook function with *context* and the declared ``params``.

        :param context: What the hook receives about its job.
        :type context: HookContext
        :raises HookError: if the hook is not registered, fails, returns something else than a ``HookResult`` or
            ``None``, or returns parameters or a skip after the job, or parameters of another type than the job's.
        :return: What the hook returned, an empty result for ``None``.
        :rtype: HookResult
        """
        function = get_hook(self.hook)
        try:
            result = function(context, **self.params)
        except Exception as exc:
            raise HookError(
                f"Hook {self.name!r} ({self.hook!r}) failed {self.when} {context.job_name!r}: {exc}"
            ) from exc
        if result is None:
            return HookResult()
        if not isinstance(result, HookResult):
            raise HookError(f"Hook {self.name!r} returned {type(result).__name__}, expected HookResult or None")
        if self.when == "after" and (result.parameters is not None or result.skip):
            raise HookError(f"Hook {self.name!r} runs after its job: it cannot change its parameters nor skip it")
        if result.parameters is not None and not isinstance(result.parameters, type(context.parameters)):
            raise HookError(
                f"Hook {self.name!r} returned {type(result.parameters).__name__} parameters, "
                f"expected {type(context.parameters).__name__}"
            )
        return result
