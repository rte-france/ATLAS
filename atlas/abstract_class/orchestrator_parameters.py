"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import AliasChoices, Field, model_validator

from atlas.custom_errors import DataValidationError
from atlas.io_utils.parameters import ContextParameters, Parameters
from atlas.orchestrator.hook.hook import Hook
from atlas.validators import UniqueNamedList


class AbstractOrchestratorParameters(Parameters):
    """Parameters for the orchestrator.
    :param name: Name of the orchestrator
    :type name: str
    :param dataset_path: Path of the Dataset to use in the orchestrator
    :type dataset_path: str
    :param path_from_orchestrator: If True, resolve relative paths from orchestrator file location (i.e. orchestrator_path)
    :type path_from_orchestrator: bool
    :param orchestrator_path: Absolute path to use as a root path for any related path for this orchestrator.
    :type orchestrator_path: Path
    :param output_dir: Root path, relative or absolute, under which every run directory of this orchestrator is created
    :type output_dir: Path
    :param rollback_on_job_failure: If True, rollback CIS to previous job state when a job fails
    :type rollback_on_job_failure: bool
    :param create_job_snapshots: If True, create CIS snapshots before each job for debugging
    :type create_job_snapshots: bool
    :param export_final_state: If True, serialize the final Current Input State once every job has run
    :type export_final_state: bool
    :param context: Context for defaults and forced parameters values to use for all modules.
    :type context: ContextParameters
    :param hooks: Hooks to run before or after the jobs of the orchestrator.
    :type hooks: list[Hook]
    """

    name: str | None = None
    dataset_path: Path
    path_from_orchestrator: bool = Field(
        default=False,
        validation_alias=AliasChoices("path_from_orchestrator", "path_from_workflow", "path_from_action_plan"),
    )
    orchestrator_path: Path = Field(
        default=Path.cwd(),
        validation_alias=AliasChoices("orchestrator_path", "workflow_path", "action_plan_path"),
    )
    output_dir: Path = Path()
    rollback_on_job_failure: bool = True
    create_job_snapshots: bool = False
    export_final_state: bool = True
    context: ContextParameters = ContextParameters()
    first_job_index: int = 0
    hooks: UniqueNamedList[Hook] = []

    @model_validator(mode="after")
    def validate_use_of_relative_path(self) -> AbstractOrchestratorParameters:
        if not self.path_from_orchestrator:
            return self

        if self.orchestrator_path is None:
            raise DataValidationError(
                f"In orchestrator {self.name}\n"
                f"Parameter path_from_orchestrator (alias path_from_workflow or path_from_action_plan) is set to True.\n"
                f"Current parameter orchestrator_path (alias workflow_path or action_plan_path) is None and must be assigned.\n"
            )
        elif not self.orchestrator_path.is_absolute():
            raise DataValidationError(
                f"In orchestrator {self.name}\n"
                f"Parameter path_from_orchestrator (alias path_from_workflow or path_from_action_plan) is set to True.\n"
                f"Current parameter orchestrator_path (alias workflow_path or action_plan_path) is {self.orchestrator_path} and is not an absolute path.\n"
                f"If path_from_orchestrator is set to True, then orchestrator_path must be an absolute Path."
            )
        elif not self.orchestrator_path.exists():
            raise DataValidationError(
                f"Path {self.orchestrator_path} doesn't exist.\n"
                f"This path is used for orchestrator {self.name} parameter orchestrator_path (alias workflow_path or action_plan_path) and has to be an existing path."
            )
        return self

    @property
    def base_path(self) -> Path:
        """Returns the orchestrator base path if path_from_orchestrator is True, otherwise empty Path.

        This allows paths in parameters to be either:
        - Relative (resolved from orchestrator file location if path_from_orchestrator=True)
        - Absolute (used as-is regardless of path_from_orchestrator)

        :return: Base path for resolving relative paths
        :rtype: Path
        """
        return self.orchestrator_path if self.path_from_orchestrator else Path()

    def resolve_path(self, path: Path) -> Path:
        """Resolve a path based on path_from_orchestrator setting.

        :param path: Path to resolve (can be relative or absolute)
        :type path: Path
        :return: Resolved path (absolute paths returned as-is, relative paths resolved from base_path)
        :rtype: Path
        """
        if path.is_absolute():
            return path
        return self.base_path / path

    def compute_first_job_index(self, jobs_count: int) -> int:
        """Return the index of the first job to execute, computed from ``first_job_index``.
        matches python negative indexing: if ``first_job_index``=-1, the last job is started.
        A positive value skips that many jobs from the start unless it's greater than the job count

        :param jobs_count: Total number of jobs of the orchestrator.
        :type jobs_count: int
        :return: Index of the first job to execute, between 0 and ``jobs_count``.
        :rtype: int
        """
        return (
            min(self.first_job_index, jobs_count)
            if self.first_job_index >= 0
            else max(jobs_count + self.first_job_index, 0)
        )
