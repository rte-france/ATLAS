from unittest.mock import MagicMock

import pytest

from atlas import AtlasDataset
from atlas.orchestrator.actionplan.job import ActionPlanJob
from atlas.orchestrator.hook.hook import Hook
from atlas.orchestrator.workflow.job import WorkflowJob
from tests.test_unit.test_orchestrator.orchestrator_factory import ConcreteJob, MockModuleBuilder

CONCRETE_JOB_BUILDERS = [
    ConcreteJob,
    ActionPlanJob,
    WorkflowJob,
]


@pytest.fixture(params=CONCRETE_JOB_BUILDERS)
def job_builder(request):
    return request.param


class TestJobInit:
    @pytest.fixture(autouse=True)
    def set_up_mock_module(self):
        self.mock_instance = MockModuleBuilder().build()
        self.mock_class = MagicMock(return_value=self.mock_instance)

    def test_init_sets_name(self, job_builder):
        job = job_builder("my_job", self.mock_class, {})
        assert job.name == "my_job"

    def test_init_instantiates_module(self, job_builder):
        job = job_builder("my_job", self.mock_class, {})
        self.mock_class.assert_called_once()
        assert job.module is self.mock_instance

    def test_result_is_none_before_run(self, job_builder):
        job = job_builder("my_job", self.mock_class, {})
        assert job.result is None


class TestJobRun:
    @pytest.fixture
    def atlas_dataset(self):
        return AtlasDataset()

    @pytest.fixture(autouse=True)
    def set_up_module_and_job(self, job_builder):
        mock_output = MagicMock()
        self.mock_instance = MockModuleBuilder().with_output(mock_output).build()
        self.mock_class = MagicMock(return_value=self.mock_instance)
        self.mock_output = mock_output
        self.job = job_builder("job", self.mock_class, {})

    def test_run_calls_module_run(self, atlas_dataset, job_builder):
        job = job_builder("job", self.mock_class, {"param": 1})
        job.run(atlas_dataset)
        self.mock_instance.run.assert_called_once_with(atlas_dataset, job.parameters)

    def test_run_stores_result(self, atlas_dataset):
        self.job.run(atlas_dataset)
        assert self.job.result is self.mock_output

    def test_run_with_none_output_stores_none(self, atlas_dataset, job_builder):
        mock_instance = MockModuleBuilder().with_output(None).build()
        mock_class = MagicMock(return_value=mock_instance)
        job = job_builder("job", mock_class, {})
        job.run(atlas_dataset)
        assert job.result is None

    def test_run_overwrites_previous_output(self, atlas_dataset, job_builder):
        first_output = MagicMock(name="first")
        second_output = MagicMock(name="second")
        self.mock_instance.run.side_effect = [first_output, second_output]

        job = job_builder("job", self.mock_class, {})
        job.run(atlas_dataset)
        assert job.result is first_output

        job.run(atlas_dataset)
        assert job.result is second_output

    def test_run_propagates_module_exception(self, atlas_dataset, job_builder):
        self.mock_instance.run.side_effect = RuntimeError("module crashed")

        job = job_builder("job", self.mock_class, {})
        with pytest.raises(RuntimeError, match="module crashed"):
            job.run(atlas_dataset)


def _hook(name: str, when: str, priority: int | None = None) -> Hook:
    return Hook.model_validate({"name": name, "hook": name, "when": when, "priority": priority})


class TestJobHooks:
    @pytest.fixture(autouse=True)
    def set_up_job(self, job_builder):
        self.job = job_builder("job", MagicMock(return_value=MockModuleBuilder().build()), {})

    def test_job_has_no_hooks_by_default(self):
        assert self.job.hooks_before == []
        assert self.job.hooks_after == []

    def test_attach_hooks_splits_before_and_after(self):
        before, after = _hook("b", "before"), _hook("a", "after")

        self.job.attach_hooks([after, before])

        assert self.job.hooks_before == [before]
        assert self.job.hooks_after == [after]

    def test_lower_priority_runs_first_and_ties_keep_the_given_order(self):
        late, first_tie, second_tie, early = (
            _hook("late", "before", 5),
            _hook("first_tie", "before"),
            _hook("second_tie", "before", 0),
            _hook("early", "before", -1),
        )

        self.job.attach_hooks([late, first_tie, second_tie, early])

        assert self.job.hooks_before == [early, first_tie, second_tie, late]

    def test_enclosing_hooks_wrap_the_attached_ones(self):
        inner_before, inner_after = _hook("inner_before", "before"), _hook("inner_after", "after")
        outer_before, outer_after = _hook("outer_before", "before", 10), _hook("outer_after", "after", -10)
        self.job.attach_hooks([inner_before, inner_after])

        self.job.attach_hooks([outer_before, outer_after])

        assert self.job.hooks_before == [outer_before, inner_before]
        assert self.job.hooks_after == [inner_after, outer_after]
