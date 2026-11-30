"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator
from pydantic_extra_types.pendulum_dt import DateTime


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
