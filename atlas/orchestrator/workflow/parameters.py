"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, field_serializer, field_validator, model_validator

from atlas.abstract_class.orchestrator_parameters import AbstractOrchestratorParameters
from atlas.abstract_class.parameters import AbstractModuleParameters
from atlas.orchestrator.module_registry import ModuleRegistry
from atlas.validators import UniqueNamedList


class WorkflowParameters(AbstractOrchestratorParameters):
    steps: UniqueNamedList[Step]

    @model_validator(mode="after")
    def hooks_target_steps_only(self) -> WorkflowParameters:
        for hook in self.hooks:
            if hook.at is not None and hook.at.task is not None:
                raise ValueError(f"Hook {hook.name!r}: a workflow has no task, its hooks can only target a 'step'")
        return self

    @model_validator(mode="after")
    def hooks_target_existing_steps(self) -> WorkflowParameters:
        """Check that every hook targeting a ``step`` targets a step of this workflow: a hook targeting nothing would
        silently never run.

        :raises ValueError: if a hook targets an unknown step.
        """
        step_names = {step.name for step in self.steps}
        for hook in self.hooks:
            if hook.at is not None and hook.at.step is not None and hook.at.step not in step_names:
                raise ValueError(f"Hook {hook.name!r} targets an unknown step {hook.at.step!r}")
        return self


class Step(BaseModel):
    """Definition of a single step

    :param name: Name identifying the step. Defaults to the module name if not provided.
    :type name: str
    :param parameters: Path to the parameters file for the job, or inline parameters for the job. Mutually exclusive with `parameters`.
    :type parameters: Path | dict
    """

    name: str
    module: ModuleRegistry
    parameters: AbstractModuleParameters | Path | dict[str, Any]

    @field_serializer("module")
    def serialize_module(self, module: ModuleRegistry) -> str:
        return module.name

    @field_validator("module", mode="before")
    @classmethod
    def coerce_module(cls, v: Any) -> ModuleRegistry:
        if isinstance(v, str):
            return ModuleRegistry(ModuleRegistry.get(v))
        return v

    @field_validator("parameters", mode="before")
    @classmethod
    def validate_parameters_path_exist_if_absolute(cls, v: Any) -> Path | str:
        if isinstance(v, (Path, str)) and Path(v).is_absolute() and not Path(v).exists():
            raise ValueError(f"Workflow parameters file not found at {v}")
        return v

    @model_validator(mode="before")
    @classmethod
    def default_name(cls, data: Any) -> Any:
        if isinstance(data, dict) and not data.get("name"):
            data = {**data, "name": cls._compute_default_name(data)}
        return data

    @staticmethod
    def _compute_default_name(data: dict) -> str:
        return str(data.get("module", "unnamed"))


class ResolvedStep(Step):
    """A Step whose parameters have already been resolved against the workflow's context."""

    model_config = ConfigDict(frozen=True)

    parameters: AbstractModuleParameters
