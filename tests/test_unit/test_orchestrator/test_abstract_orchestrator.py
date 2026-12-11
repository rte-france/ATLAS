"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.

Unit tests for Orchestrator.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from atlas import AtlasDataset, WorkflowParameters
from atlas.abstract_class.parameters import AbstractModuleParameters
from atlas.custom_errors import WorkflowJobError
from atlas.io_utils.parameters import ContextParameters
from atlas.orchestrator.actionplan.action_plan import ActionPlan
from atlas.orchestrator.actionplan.job import TaskJobsGenerator
from atlas.orchestrator.actionplan.parameters import ActionPlanParameters
from atlas.orchestrator.current_input_state import CurrentInputState
from atlas.orchestrator.module_registry import ModuleRegistry
from atlas.orchestrator.workflow.workflow import Workflow
from tests.test_unit.test_orchestrator.orchestrator_factory import (
    ConcreteOrchestrator,
    ConcreteOrchestratorParameters,
    ConcreteTaskGenerator,
    MockJobBuilder,
    MockOutPutBuilder,
    MockTaskBuilder,
    OrchestratorConfigBuilder,
    generate_step_from_job,
)

TEMPORAL = {
    "start_date": "2028-09-27T00:00:00+02:00",
    "end_date": "2028-09-28T00:00:00+02:00",
    "execution_date": "2028-09-26T12:00:00+02:00",
}


class _OrchestratorBuilder:
    @staticmethod
    def make_mock_orchestrator(
        tmp_path, jobs: list, yaml_context: str = "", overall_context: ContextParameters | None = None
    ) -> ConcreteOrchestrator:
        config = OrchestratorConfigBuilder().with_context(yaml_context).build(tmp_path)
        params = ConcreteOrchestratorParameters.from_file(config)
        orchestrator = ConcreteOrchestrator.__new__(ConcreteOrchestrator)
        if overall_context is not None:
            params = params.evolve(context=params.context.apply(overall_context))
        orchestrator.parameters = params
        orchestrator._jobs = jobs
        return orchestrator

    @staticmethod
    def make_mock_workflow(
        tmp_path, jobs: list, yaml_context: str = "", overall_context: ContextParameters | None = None
    ) -> Workflow:
        config = OrchestratorConfigBuilder().with_context(yaml_context).build_workflow_config(tmp_path)
        params = WorkflowParameters.from_file(config, overall_context)
        workflow = Workflow.__new__(Workflow)
        workflow.parameters = params
        workflow._resolved_steps = [generate_step_from_job(job) for job in jobs]
        return workflow

    @staticmethod
    def make_mock_action_plan(
        tmp_path, jobs: list, yaml_context: str = "", overall_context: ContextParameters | None = None
    ) -> ActionPlan:
        config = OrchestratorConfigBuilder().with_context(yaml_context).build_action_plan_config(tmp_path)
        params = ActionPlanParameters.from_file(config, overall_context)
        action_plan = ActionPlan.__new__(ActionPlan)
        action_plan.parameters = params
        job_generators: list[TaskJobsGenerator] = []
        for priority, job in enumerate(jobs):
            task = MockTaskBuilder().with_priority(priority).build()
            job_generators.append(ConcreteTaskGenerator(task, job))
        action_plan._task_job_generators = job_generators
        return action_plan


CONCRETE_ORCHESTRATOR_BUILDERS = [
    _OrchestratorBuilder.make_mock_orchestrator,
    _OrchestratorBuilder.make_mock_action_plan,
    _OrchestratorBuilder.make_mock_workflow,
]


@pytest.fixture(params=CONCRETE_ORCHESTRATOR_BUILDERS)
def orchestrator_builder(request):
    return request.param


class TestOrchestratorExecute:
    def test_execute_runs_all_steps_in_order(self, tmp_path, orchestrator_builder):
        call_order = []
        output1 = MockOutPutBuilder().build()
        output2 = MockOutPutBuilder().build()

        def run1(ds, params):
            call_order.append("job1")
            return output1

        def run2(ds, params):
            call_order.append("job2")
            return output2

        job1 = MockJobBuilder().with_name("job1").build()
        job1.module.run = MagicMock(side_effect=run1)

        job2 = MockJobBuilder().with_name("job2").build()
        job2.module.run = MagicMock(side_effect=run2)

        orchestrator = orchestrator_builder(tmp_path, [job1, job2])
        assert orchestrator.jobs_count == 2

        with (
            patch("atlas.io_utils.atlas_dataset.AtlasDataset.from_directory", return_value=AtlasDataset()),
            patch("atlas.orchestrator.handler.cis_handler.CISHandler.apply"),
            patch("atlas.orchestrator.current_input_state.CurrentInputState") as MockCIS,
            patch.object(AtlasDataset, "to_directory"),
        ):
            mock_cis_instance = MagicMock()
            mock_cis_instance.filter_dataset.return_value = AtlasDataset()
            mock_cis_instance.data = AtlasDataset()
            MockCIS.return_value = mock_cis_instance

            orchestrator.execute()

        assert call_order == ["job1", "job2"]

    def test_execute_raises_if_step_produces_no_output(self, tmp_path, orchestrator_builder):
        job = MockJobBuilder().with_name("bad_job").with_output(None).build()
        # job.run will set _result = None (the default)
        orchestrator = orchestrator_builder(tmp_path, [job])
        assert orchestrator.jobs_count == 1

        with (
            patch("atlas.io_utils.atlas_dataset.AtlasDataset.from_directory", return_value=AtlasDataset()),
            patch("atlas.orchestrator.current_input_state.CurrentInputState") as MockCIS,
        ):
            mock_cis_instance = MagicMock()
            mock_cis_instance.filter_dataset.return_value = AtlasDataset()
            MockCIS.return_value = mock_cis_instance

            with pytest.raises(RuntimeError, match="bad_job"):
                orchestrator.execute()

    def test_execute_logs_when_a_job_fails(self, tmp_path, orchestrator_builder):
        job = MockJobBuilder().with_name("failing_job").build()
        job.module.run = MagicMock(side_effect=ValueError("boom"))

        orchestrator = orchestrator_builder(tmp_path, [job])

        with (
            patch("atlas.io_utils.atlas_dataset.AtlasDataset.from_directory", return_value=AtlasDataset()),
            patch("atlas.orchestrator.current_input_state.CurrentInputState.from_directory") as MockFromDir,
            patch("atlas.abstract_class.orchestrator.logger") as mock_logger,
        ):
            mock_cis_instance = MagicMock()
            mock_cis_instance.data = AtlasDataset()
            MockFromDir.return_value = mock_cis_instance

            with pytest.raises(WorkflowJobError):
                orchestrator.execute()

        assert any("failing_job" in call.args[0] for call in mock_logger.error.call_args_list)

    def test_execute_logs_show_cause_when_a_job_fails(self, tmp_path, orchestrator_builder):
        job = MockJobBuilder().with_name("failing_job").build()
        job.module.run = MagicMock(side_effect=ValueError("boom"))

        orchestrator = orchestrator_builder(tmp_path, [job])

        with (
            patch("atlas.orchestrator.current_input_state.CurrentInputState.from_directory") as MockFromDir,
            patch("atlas.abstract_class.orchestrator.logger") as mock_logger,
        ):
            mock_cis_instance = MagicMock()
            mock_cis_instance.data = AtlasDataset()
            MockFromDir.return_value = mock_cis_instance

            with pytest.raises(WorkflowJobError) as exc_info:
                orchestrator.execute()

        assert isinstance(exc_info.value.__cause__, ValueError)
        assert any("ValueError: boom" in call.args[0] for call in mock_logger.error.call_args_list)

    def test_execute_applies_change_sets_after_each_step(self, tmp_path, orchestrator_builder):
        mock_change_set = MagicMock()
        output = MockOutPutBuilder().with_change_sets([mock_change_set]).build()

        job = MockJobBuilder().with_name("job").with_output(output).build()
        job._result = output
        job.run = lambda ds: None  # run is a no-op; _result is pre-set

        orchestrator = orchestrator_builder(tmp_path, [job])
        assert orchestrator.jobs_count == 1

        with (
            patch("atlas.orchestrator.handler.cis_handler.CISHandler.apply") as mock_apply,
            patch("atlas.orchestrator.current_input_state.CurrentInputState.from_directory") as MockFromDir,
            patch.object(AtlasDataset, "to_directory"),
        ):
            mock_cis_instance = MagicMock()
            mock_cis_instance.filter_dataset.return_value = AtlasDataset()
            mock_cis_instance.data = AtlasDataset()
            MockFromDir.return_value = mock_cis_instance

            orchestrator.execute()

        # Default rollback_on_job_failure is True
        mock_apply.assert_called_once_with([mock_change_set], mock_cis_instance, rollback_on_error=True)

    def test_execute_save_last_step_output(self, tmp_path, orchestrator_builder):
        mock_output = MockOutPutBuilder().build()
        mock_output.marker = str(uuid4())
        job1 = MockJobBuilder().with_name("job1").build()
        job2 = MockJobBuilder().with_name("job2").with_output(mock_output).build()
        orchestrator = orchestrator_builder(tmp_path, [job1, job2])

        assert orchestrator.final_result is None
        assert orchestrator.jobs_count == 2

        with (
            patch("atlas.io_utils.atlas_dataset.AtlasDataset.from_directory", return_value=AtlasDataset()),
            patch("atlas.orchestrator.handler.cis_handler.CISHandler.apply"),
            patch("atlas.orchestrator.current_input_state.CurrentInputState") as MockCIS,
            patch.object(AtlasDataset, "to_directory"),
        ):
            mock_cis_instance = MagicMock()
            mock_cis_instance.filter_dataset.return_value = AtlasDataset()
            mock_cis_instance.data = AtlasDataset()
            MockCIS.return_value = mock_cis_instance

            orchestrator.execute()

        result = orchestrator.final_result
        assert result is not None
        assert result.marker == mock_output.marker


class TestOrchestratorUseContext:
    def test_use_context_merges_into_the_existing_context(self, tmp_path):
        orchestrator = _OrchestratorBuilder.make_mock_orchestrator(tmp_path, [])
        orchestrator.parameters = orchestrator.parameters.evolve(
            context=ContextParameters(default={"kept": 1, "overridden": 1}, forced={"kept_forced": 1})
        )

        orchestrator.use_context(ContextParameters(default={"overridden": 2, "added": 3}))

        assert orchestrator.parameters.context.default == {"kept": 1, "overridden": 2, "added": 3}
        assert orchestrator.parameters.context.forced == {"kept_forced": 1}


class TestOrchestratorFirstJob:
    @pytest.mark.parametrize(
        ("first_job_idx", "expected_first_job_index"),
        [
            pytest.param(-1, 2, id="last_job"),
            pytest.param(-2, 1, id="last_two_jobs"),
            pytest.param(-3, 0, id="all_jobs"),
            pytest.param(-4, 0, id="more_than_jobs_count"),
        ],
    )
    def test_negative_first_job_index(self, first_job_idx, expected_first_job_index):
        parameters = ConcreteOrchestratorParameters(dataset_path=Path("dataset"), first_job_index=first_job_idx)

        assert parameters.compute_first_job_index(jobs_count=3) == expected_first_job_index

    @pytest.mark.parametrize("first_job_idx", [4, 10])
    def test_first_job_index_is_capped_to_jobs_count(self, first_job_idx):
        parameters = ConcreteOrchestratorParameters(dataset_path=Path("dataset"), first_job_index=first_job_idx)

        assert parameters.compute_first_job_index(jobs_count=3) == 3

    @pytest.mark.parametrize("first_job_idx", [0, 1, 2])
    def test_execute_skips_exactly_the_first_jobs(self, tmp_path, orchestrator_builder, first_job_idx):
        job_names = ["job1", "job2", "job3"]
        call_order = []
        jobs = []

        def job_called(name):
            def run1(ds, params):
                output1 = MockOutPutBuilder().build()
                call_order.append(name)
                return output1

            return run1

        for name in job_names:
            job = MockJobBuilder().with_name(name).build()
            job.module.run = MagicMock(side_effect=job_called(job.name))
            jobs.append(job)

        orchestrator = orchestrator_builder(tmp_path, jobs)
        orchestrator.parameters = orchestrator.parameters.evolve(first_job_index=first_job_idx)
        with (
            patch("atlas.io_utils.atlas_dataset.AtlasDataset.from_directory", return_value=AtlasDataset()),
            patch("atlas.orchestrator.handler.cis_handler.CISHandler.apply"),
            patch("atlas.orchestrator.current_input_state.CurrentInputState") as MockCIS,
            patch.object(AtlasDataset, "to_directory"),
        ):
            mock_cis_instance = MagicMock()
            mock_cis_instance.filter_dataset.return_value = AtlasDataset()
            mock_cis_instance.data = AtlasDataset()
            MockCIS.return_value = mock_cis_instance

            orchestrator.execute()
        assert call_order == job_names[first_job_idx:]


class TestOrchestratorErrorHandler:
    def test_execute_exports_debug_files_when_a_job_fails(self, tmp_path, orchestrator_builder):
        """The input dataset and parameters of the failed job, and the orchestrator parameters, are exported."""
        job_parameters = AbstractModuleParameters(temporal=TEMPORAL)
        job = MockJobBuilder().with_name("failing_job").with_module_parameters(job_parameters).build()
        job.module.run = MagicMock(side_effect=ValueError("boom"))
        orchestrator = orchestrator_builder(tmp_path, [job])
        orchestrator.parameters = orchestrator.parameters.evolve(output_dir=tmp_path / "output")

        with (
            patch("atlas.io_utils.atlas_dataset.AtlasDataset.from_directory", return_value=AtlasDataset()),
            pytest.raises(WorkflowJobError),
        ):
            orchestrator.execute()

        debug_dir = tmp_path / "output" / "failed_job" / "failing_job_job_1"
        assert (debug_dir / "failing_job_parameters.yaml").is_file()
        assert (debug_dir / f"{type(orchestrator).__name__}_parameters.yaml").is_file()
        dataset_dirs = [path for path in debug_dir.iterdir() if path.is_dir()]
        assert len(dataset_dirs) == 1
        assert (dataset_dirs[0] / "objects").is_dir()

    def test_execute_exports_correct_debug_parameters_when_a_job_fails(self, tmp_path, orchestrator_builder):
        """The debug exported orchestrator parameters have the correct debug dataset_path and first job index"""

        job1 = (
            MockJobBuilder()
            .with_name("job1")
            .with_module_parameters(AbstractModuleParameters(temporal=TEMPORAL))
            .build()
        )
        job1.module.run = MagicMock(side_effect=MockOutPutBuilder().build())

        failing_job = (
            MockJobBuilder()
            .with_name("failing_job")
            .with_module_parameters(AbstractModuleParameters(temporal=TEMPORAL))
            .build()
        )
        failing_job.module.run = MagicMock(side_effect=ValueError("boom"))

        orchestrator = orchestrator_builder(tmp_path, [job1, failing_job])
        orchestrator.parameters = orchestrator.parameters.evolve(
            dataset_path=Path("dataset"), output_dir=tmp_path / "output"
        )

        with (
            patch("atlas.io_utils.atlas_dataset.AtlasDataset.from_directory", return_value=AtlasDataset()),
            pytest.raises(WorkflowJobError),
        ):
            orchestrator.execute()

        debug_dir = tmp_path / "output" / "failed_job" / "failing_job_job_2"
        reloaded_parameters = type(orchestrator.parameters).from_file(
            debug_dir / f"{type(orchestrator).__name__}_parameters.yaml"
        )
        assert reloaded_parameters.first_job_index == 1
        debug_dataset_path = debug_dir / "input_Dataset"
        assert reloaded_parameters.dataset_path == debug_dataset_path

    @pytest.mark.parametrize(
        ("module_name"),
        [
            "DayAheadOrders",
            "MarketClearing",
            "PortfolioOptimisation",
            "PortfolioOptimisation",
            "IntradayOrders",
            "IntradayPriceForecast",
        ],
    )
    def test_execute_exports_job_relaunch_command_when_a_job_fails(self, tmp_path, orchestrator_builder, module_name):
        """The relaunch command is exported and the module name is in the module registry list"""
        job_parameters = AbstractModuleParameters(temporal=TEMPORAL)
        job_module = ModuleRegistry.get(module_name)()
        job = (
            MockJobBuilder()
            .with_module(job_module)
            .with_name(module_name)
            .with_module_parameters(job_parameters)
            .build()
        )
        job.module.run = MagicMock(side_effect=ValueError("boom"))
        orchestrator = orchestrator_builder(tmp_path, [job])
        orchestrator.parameters = orchestrator.parameters.evolve(output_dir=tmp_path / "output")

        with (
            patch("atlas.io_utils.atlas_dataset.AtlasDataset.from_directory", return_value=AtlasDataset()),
            pytest.raises(WorkflowJobError) as exc_info,
        ):
            orchestrator.execute()

        debug_dir = tmp_path / "output" / "failed_job" / (module_name + "_job_1")
        assert (debug_dir / (module_name + "_parameters.yaml")).is_file()
        relaunch_command = f"atlas module run {job.module.__class__.__name__.removesuffix('Module')} --parameters {debug_dir / (module_name + '_parameters.yaml')} --dataset {debug_dir / 'input_dataset'}"
        assert any(relaunch_command in note for note in exc_info.value.__notes__)
        assert (job.module.__class__.__name__.removesuffix("Module")) in ModuleRegistry.get_names()

    @pytest.mark.parametrize(
        ("builder", "orchestrator_name", "parameters_file_name"),
        [
            (_OrchestratorBuilder.make_mock_workflow, "workflow", "workflow_parameters.yaml"),
            (_OrchestratorBuilder.make_mock_action_plan, "action-plan", "actionplan_parameters.yaml"),
        ],
    )
    def test_execute_exports_orchestrator_relaunch_command_when_a_job_fails(
        self, tmp_path, builder, orchestrator_name, parameters_file_name
    ):
        """The orchestrator parameters are exported and the relaunch command is added to the error notes"""
        job_parameters = AbstractModuleParameters(temporal=TEMPORAL)
        job = MockJobBuilder().with_name("failing_job").with_module_parameters(job_parameters).build()
        job.module.run = MagicMock(side_effect=ValueError("boom"))
        orchestrator = builder(tmp_path, [job])
        orchestrator.parameters = orchestrator.parameters.evolve(output_dir=tmp_path / "output")

        with (
            patch("atlas.io_utils.atlas_dataset.AtlasDataset.from_directory", return_value=AtlasDataset()),
            pytest.raises(WorkflowJobError) as exc_info,
        ):
            orchestrator.execute()

        parameters_path = tmp_path / "output" / "failed_job" / "failing_job_job_1" / parameters_file_name
        assert parameters_path.is_file()
        relaunch_command = f"atlas {orchestrator_name} run {parameters_path}"
        assert any(relaunch_command in note for note in exc_info.value.__notes__)

    def test_error_handler_exports_correct_job_failure_cause(self, tmp_path, orchestrator_builder):
        job_parameters = AbstractModuleParameters(temporal=TEMPORAL)
        job = MockJobBuilder().with_name("failing_job").with_module_parameters(job_parameters).build()
        job.module.run = MagicMock(side_effect=ValueError("boom"))
        orchestrator = orchestrator_builder(tmp_path, [job])
        orchestrator.parameters = orchestrator.parameters.evolve(output_dir=tmp_path / "output")
        cis = CurrentInputState(AtlasDataset())

        with pytest.raises(WorkflowJobError) as exc_info:
            error_orchestrator = orchestrator.orchestrator_job_error_handler(
                error=ValueError("boom"), job=job, job_idx=0, cis=cis
            )
            raise error_orchestrator from error_orchestrator.__cause__

        assert isinstance(exc_info.value.__cause__, ValueError)

    def test_error_handler_failing_cis_export_raises_exception(self, tmp_path, orchestrator_builder):
        """The error handler fails to export cis so an exception is raised"""
        job_parameters = AbstractModuleParameters(temporal=TEMPORAL)
        job = MockJobBuilder().with_name("failing_job").with_module_parameters(job_parameters).build()
        job.module.run = MagicMock(side_effect=ValueError("boom"))
        orchestrator = orchestrator_builder(tmp_path, [job])
        orchestrator.parameters = orchestrator.parameters.evolve(output_dir=tmp_path / "output")
        cis = CurrentInputState(AtlasDataset())

        with (
            patch("atlas.io_utils.atlas_dataset.AtlasDataset.from_directory", return_value=AtlasDataset()),
            patch("atlas.io_utils.atlas_dataset.AtlasDataset.to_directory", side_effect=PermissionError),
            pytest.raises(WorkflowJobError),
        ):
            error_orchestrator = orchestrator.orchestrator_job_error_handler(
                error=Exception("boom"), job=job, job_idx=0, cis=cis
            )
            raise error_orchestrator from error_orchestrator.__cause__
        assert any("PermissionError" in note for note in error_orchestrator.__notes__)
