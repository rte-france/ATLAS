from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from pathlib import Path
from typing import Self

from atlas.abstract_class.dataset import AbstractDataset
from atlas.abstract_class.job import AbstractJob
from atlas.abstract_class.orchestrator_parameters import AbstractOrchestratorParameters
from atlas.config import logger
from atlas.custom_errors import WorkflowJobError
from atlas.io_utils.parameters import ContextParameters, RunPaths
from atlas.orchestrator.current_input_state import CurrentInputState
from atlas.orchestrator.handler.cis_handler import CISHandler, UndoLog
from atlas.orchestrator.hook.context import HookContext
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
                if job.result is not None:  # a job skipped by a hook has no result
                    last_executed_job = job
            except WorkflowJobError as e:
                logger.error(f"'{job}' failed: {e}")
                if self.parameters.rollback_on_job_failure:
                    logger.error(f"Current Input State automatically rolled back to state before '{job}'")
                if self.parameters.create_job_snapshots:
                    logger.info(f"Available snapshots: {cis.list_snapshots()}")
                raise
            except Exception as e:
                logger.error(f"'{job}' failed: {e}")
                if self.parameters.rollback_on_job_failure:
                    logger.error(f"Current Input State automatically rolled back to state before '{job}'")
                if self.parameters.create_job_snapshots:
                    logger.info(f"Available snapshots: {cis.list_snapshots()}")
                raise WorkflowJobError(
                    f"{self.__class__.__name__} failed at job '{job}'",
                    job_name=job.name,
                    cis=cis,
                ) from e

            logger.info(f"Finishing job :'{job.name}'")

        if last_executed_job is not None:
            self.final_result = last_executed_job.result

        if self.parameters.export_final_state:
            export_name = self.parameters.name or self.__class__.__name__.lower()
            export_dir = self.parameters.resolve_path(self.parameters.output_dir) / f"{export_name}-output"
            logger.info(f"Exporting final {self.__class__.__name__.lower()} state to {export_dir.resolve()}")
            cis.to_directory(export_dir)

        logger.info(f"{self.__class__.__name__} '{self.parameters.name}' completed successfully")

        if self.parameters.create_job_snapshots:
            logger.info(f"Snapshots created: {cis.list_snapshots()}")

        return cis

    @step(
        name=lambda self, job, cis: job.name,
        metadata=lambda self, job, cis: model_to_metadata(job.parameters),
    )
    def _execute_job(self, job: AbstractJob, cis: CurrentInputState):
        """Execute a single job, with its hooks.

        Like the module, each hook receives a copy of the current state and returns change sets, applied before the
        next hook runs. The ``before`` hooks run first; one of them can change the job parameters or skip the job.
        The ``after`` hooks run on the state produced by the job. With ``rollback_on_job_failure``, a failure
        restores the state from before the first hook.

        :param job: The job to execute
        :type job: AbstractJob
        :param cis: The current input state
        :type cis: CurrentInputState
        """
        undo_log = UndoLog(cis) if self.parameters.rollback_on_job_failure else None
        try:
            executed = self._run_job_and_hooks(job, cis, undo_log)
        except Exception:
            if undo_log is not None:
                undo_log.rollback()
            raise

        if executed and job.parameters.export.export_dataset:
            cis.to_directory(RunPaths(self.parameters.resolve_path(job.parameters.export.run_dir)).dataset)

    def _run_job_and_hooks(self, job: AbstractJob, cis: CurrentInputState, undo_log: UndoLog | None) -> bool:
        """Run the ``before`` hooks, the job and the ``after`` hooks of *job*, recording the changes in *undo_log*.

        :param job: The job to execute
        :type job: AbstractJob
        :param cis: The current input state
        :type cis: CurrentInputState
        :param undo_log: Undo log recording every change, ``None`` when nothing is rolled back.
        :type undo_log: UndoLog | None
        :return: False if a hook skipped the job, True otherwise.
        :rtype: bool
        """
        for hook in job.hooks_before:
            logger.info(f"Running hook {hook.name!r} before '{job.name}'")
            hook_result = hook.run(HookContext(job.name, job.task, job.step, job.parameters, cis.get_data(copy=True)))
            if hook_result.parameters is not None:
                job.parameters = hook_result.parameters
            if hook_result.change_sets:
                CISHandler.apply(hook_result.change_sets, cis, rollback_on_error=False, undo_log=undo_log)
            if hook_result.skip:
                logger.info(f"'{job.name}' skipped by hook {hook.name!r}")
                return False

        input_dataset = cis.get_data(copy=True)

        with timer() as t:
            try:
                job.run(input_dataset)
            except Exception as e:
                raise WorkflowJobError(
                    f"{self.__class__.__name__} failed at job '{job}' during module execution",
                    job_name=job.name,
                    cis=cis,
                    input_dataset=input_dataset,
                ) from e
        logger.info(f"'{job.name}' completed in {t()} seconds")

        result = job.result

        if not result:
            raise RuntimeError(f"{job} did not produce a result")

        logger.debug("Applying all change sets to the current input state")
        CISHandler.apply(result.change_sets, cis, rollback_on_error=False, undo_log=undo_log)

        for hook in job.hooks_after:
            logger.info(f"Running hook {hook.name!r} after '{job.name}'")
            hook_result = hook.run(
                HookContext(
                    job.name, job.task, job.step, job.parameters, cis.get_data(copy=True), list(result.change_sets)
                )
            )
            if hook_result.change_sets:
                CISHandler.apply(hook_result.change_sets, cis, rollback_on_error=False, undo_log=undo_log)
        return True
