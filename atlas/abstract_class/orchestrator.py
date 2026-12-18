from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from pathlib import Path
from typing import Self

from atlas.abstract_class.dataset import AbstractDataset
from atlas.abstract_class.job import AbstractJob
from atlas.abstract_class.orchestrator_parameters import AbstractOrchestratorParameters
from atlas.config import logger
from atlas.custom_errors import InputLoaderError, WorkflowJobError
from atlas.io_utils.parameters import ContextParameters, RunPaths
from atlas.orchestrator.current_input_state import CurrentInputState
from atlas.orchestrator.handler.cis_handler import CISHandler
from atlas.timing import timer
from atlas.tracing import StepRecord, model_to_metadata, step


class AbstractOrchestrator[PO: AbstractOrchestratorParameters, J: AbstractJob](ABC):
    """Placeholder abstract class for orchestrator."""

    parameters: PO
    final_result: AbstractDataset | None = None
    run_record: StepRecord | None = None

    def __init__(self, parameters: PO):
        """Initialize a Orchestrator instance.

        :param parameters: orchestrator parameters
        :type parameters: AbstractOrchestratorParameters
        """
        self.parameters = parameters

    @property
    @abstractmethod
    def jobs(self) -> Iterator[J]:
        """
        Return jobs to execute.
        """

    @property
    @abstractmethod
    def jobs_count(self) -> int:
        """
        Return the number of jobs to execute.
        """

    @classmethod
    @abstractmethod
    def get_param_class(cls) -> type[PO]:
        """
        Return the parameter class
        """

    @classmethod
    def from_file(cls, file_path: str | Path, context: ContextParameters | None = None) -> Self:
        """
        :param file_path: path to the config file
        :type: str | Path
        :param context: context parameters to merge with the context from config file, this context parameters will
        take priority over the one existing in the config file.
        """
        file_path = Path(file_path)
        parameters = cls.get_param_class().from_file(file_path)
        if context is not None:
            parameters = parameters.evolve(
                orchestrator_path=file_path.parent, context=parameters.context.apply(context)
            )
        else:
            parameters = parameters.evolve(orchestrator_path=file_path.parent)
        return cls(parameters=parameters)

    def use_context(self, context: ContextParameters) -> None:
        """
        Merge the given context into this orchestrator's context, then re-resolve every parameters
        against the updated context, so they stop reflecting the parameters they were originally resolved with.

        If re-resolving against the new context fails (e.g. it produces invalid parameters), raise an exception and
        this Orchestrator context will be reverted.

        :param context: merge this context parameters to the existing one, overwriting any parameters if it exists.
        :type context: ContextParameters
        """
        previous_parameters = self.parameters
        self.parameters = self.parameters.evolve(context=self.parameters.context.apply(context))
        try:
            self._rebuild(previous_parameters.context, context)
        except Exception:
            self.parameters = previous_parameters
            raise

    @abstractmethod
    def _rebuild(self, previous_context: ContextParameters, attempted_context: ContextParameters) -> None:
        """
        Re-resolve any internally cached parameters against the current `self.parameters`
        (and its context). Called by `use_context()` after the context has been updated.

        If re-resolving fails (e.g. it produces invalid parameters), raise `UseContextError` (built from `previous_context` and `attempted_context`).

        :param previous_context: this orchestrator's context right before `use_context()` was called.
        :type previous_context: ContextParameters
        :param attempted_context: the context that was passed to `use_context()`.
        :type attempted_context: ContextParameters
        """
        pass

    @step(name=lambda self: self.parameters.name)
    def execute(self) -> CurrentInputState:
        """
        Execute the orchestrator

        Execute all orchestrator jobs sequentially.

        Each job receives as input the output of the previous job.
        The first job receives the orchestrator's initial dataset.

        If rollback_on_job_failure is enabled, the CIS will be automatically restored
        to its state before the failed job.
        """
        logger.info(f"Launching {self.__class__.__name__} : {self.parameters.name}")
        cis = CurrentInputState.from_directory(self.parameters.resolve_path(self.parameters.dataset_path))

        # Create initial snapshot if requested
        if self.parameters.create_job_snapshots:
            cis.create_snapshot(f"{self.__class__.__name__}_input")
            logger.debug(f"Created initial {self.__class__.__name__} snapshot")
        last_executed_job = None
        computed_first_job_index = self.parameters.compute_first_job_index(self.jobs_count)
        for job_idx, job in enumerate(self.jobs):
            if computed_first_job_index > job_idx:
                logger.info(f"Skipping :'{job.name}' ({job_idx + 1}/{self.jobs_count})")
                continue
            logger.info(f"Launching :'{job.name}' ({job_idx + 1}/{self.jobs_count})")

            # Create snapshot before job if requested
            if self.parameters.create_job_snapshots:
                snapshot_name = f"input_{job.name}"
                cis.create_snapshot(snapshot_name)
                logger.debug(f"Created snapshot: {snapshot_name}")

            try:
                self._execute_job(job, cis)
                last_executed_job = job
            except Exception as e:
                orchestrator_error = self.orchestrator_job_error_handler(error=e, job=job, job_idx=job_idx, cis=cis)
                raise orchestrator_error from orchestrator_error.__cause__

            logger.info(f"Finishing job :'{job.name}'")

        if last_executed_job is not None:
            self.final_result = last_executed_job.result

        if self.parameters.export_final_state:
            export_name = self.parameters.name or self.__class__.__name__.lower()
            export_dir = self.parameters.resolve_path(self.parameters.output_dir) / f"{export_name}-output"
            logger.info(f"Exporting final {self.__class__.__name__.lower()} state to {export_dir.resolve()}")
            cis.to_directory(export_dir)
            logger.info(
                f"Exporting final {self.__class__.__name__.lower()} state to {self.parameters.resolve_path(self.parameters.output_dir)}"
            )
            try:
                cis.to_directory(
                    self.parameters.resolve_path(self.parameters.output_dir)
                    / f"{self.__class__.__name__.lower()}_output"
                )

            except InputLoaderError:  # Issue when exporting dataset, this issue is not treated yet
                logger.error("Failed to export final Current Input State")
                raise

        logger.info(f"{self.__class__.__name__} '{self.parameters.name}' completed successfully")

        if self.parameters.create_job_snapshots:
            logger.info(f"Snapshots created: {cis.list_snapshots()}")

        return cis

    @step(
        name=lambda self, job, cis: job.name,
        metadata=lambda self, job, cis: model_to_metadata(job.parameters),
    )
    def _execute_job(self, job: AbstractJob, cis: CurrentInputState):
        """Execute a single job.

        :param job: The job to execute
        :type job: AbstractJob
        :param cis: The current input state
        :type cis: CurrentInputState
        """
        input_dataset = cis.get_data(copy=True)
        base_error_message = f"{self.__class__.__name__} failed at job '{job}'"
        try:
            with timer() as t:
                error_message = base_error_message + " during module execution"
                job.run(input_dataset)
            logger.info(f"'{job.name}' completed in {t()} seconds")

            result = job.result
            if result is None:
                error_message = base_error_message + ": did not produce a result"
                raise RuntimeError(f"{job} did not produce a result")

            logger.debug("Applying all change sets to the current input state")
            # CISHandler will use transaction internally based on rollback_on_job_failure parameter
            error_message = base_error_message + ": unable to apply changes"
            CISHandler.apply(result.change_sets, cis, rollback_on_error=self.parameters.rollback_on_job_failure)

            if job.parameters.export.export_dataset:
                error_message = base_error_message + ": unable to export changes"
                # if it fails here, the cis is already modified -> not the input one, but its export will fail anyway
                cis.to_directory(RunPaths(self.parameters.resolve_path(job.parameters.export.run_dir)).dataset)

        except Exception as e:
            error_message = error_message + f": {type(e).__name__}"
            raise WorkflowJobError(
                message=error_message,
                job_name=job.name,
                cis=cis,
                input_dataset=cis.get_data(copy=True),
            ) from e

    def orchestrator_job_error_handler(
        self, error: Exception, job: AbstractJob, job_idx: int, cis: CurrentInputState
    ) -> WorkflowJobError:
        """Handles job failure in an orchestrator: Exports orchestrator parameters with parameter to restart it where it stopped;
        Exports module parameters and module input dataset for debug; Writes the relaunch command in the log

        :param error: The error raised in job execution
        :type error: Exception
        :param job: The job to execute
        :type job: AbstractJob
        :param job_idx: The failed job index
        :type job_idx: int
        :param cis: The current input state
        :type cis: CurrentInputState

        :return: The error to raise, with the original error as cause and the relaunch commands as notes
        :rtype: WorkflowJobError
        """
        if self.parameters.rollback_on_job_failure:
            logger.info(f"Current Input State automatically rolled back to state before '{job}'")
        if self.parameters.create_job_snapshots:
            logger.info(f"Available snapshots: {cis.list_snapshots()}")

        job_name = job.name.replace(" ", "_").replace("'", "")
        debug_dir = (
            self.parameters.resolve_path(self.parameters.output_dir) / "failed_job" / f"{job_name}_job_{job_idx + 1}"
        )
        debug_dataset_dir = debug_dir / "input_dataset"
        parameters_job = job.parameters
        export_job_parameters_path = debug_dir / (job_name + "_parameters.yaml")

        if isinstance(error, WorkflowJobError):
            logger.error(
                f"Job {job_idx + 1}: {job_name} failed due to : {type(error.__cause__).__name__}: {error.__cause__}"
            )
            orchestrator_error = error

        else:
            logger.error(f"Job {job_name} failed due to: {type(error).__name__}: {error}")
            orchestrator_error = WorkflowJobError(
                f"{self.__class__.__name__} failed at job '{job}', Other exception, error not from module",
                job_name=job.name,
                cis=cis,
                input_dataset=cis.get_data(copy=True),
            )
            orchestrator_error.__cause__ = error

        dataset_before_crashing = orchestrator_error.input_dataset
        parameters = self.parameters.evolve(first_job_index=job_idx)

        if dataset_before_crashing is None:
            dataset_before_crashing = cis.get_data(copy=True)

        try:
            dataset_before_crashing.to_directory(debug_dataset_dir)
            logger.warning(f"Exported input dataset of failing '{job.name}' to folder {debug_dir}")
            parameters = parameters.evolve(dataset_path=debug_dataset_dir)

            try:
                parameters_job.to_file(export_job_parameters_path)
                relaunch_job_command = f"module relaunch command:\n atlas module run {job.module.__class__.__name__.removesuffix('Module')} --parameters {export_job_parameters_path} --dataset {debug_dataset_dir}"
                orchestrator_error.add_note(relaunch_job_command)

            except Exception as e:
                export_module_parameters_failure_message = f"unable to export module {job.module.__class__.__name__.removesuffix('Module')} parameters: {type(e).__name__}: {e}"
                orchestrator_error.add_note(export_module_parameters_failure_message)

            try:
                export_orchestrator_parameters_path = debug_dir / (
                    (self.__class__.__name__).lower() + "_parameters.yaml"
                )
                parameters.to_file(export_orchestrator_parameters_path)
                if self.__class__.__name__ == "ActionPlan":
                    orchestrator_name_command = "action-plan"
                else:
                    orchestrator_name_command = "workflow"
                relaunch_orchestrator_command = f"orchestrator relaunch command: atlas {orchestrator_name_command} run {export_orchestrator_parameters_path}"
                orchestrator_error.add_note(relaunch_orchestrator_command)

            except Exception as e:
                export_parameters_failure_message = (
                    f"unable to export {self.__class__.__name__} parameters: {type(e).__name__}: {e}"
                )
                orchestrator_error.add_note(export_parameters_failure_message)

        except Exception as e:
            # Issue when exporting dataset, this issue is not treated yet, can't relaunch module alone
            export_dataset_failure_message = (
                f"unable to export input dataset of failing job {job.name} due to {type(e).__name__}: {e}"
            )
            orchestrator_error.add_note(export_dataset_failure_message)

        return orchestrator_error
