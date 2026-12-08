"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.

Hooks run by the orchestrator before and after a job.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from atlas.custom_errors import HookError, WorkflowJobError
from atlas.io_utils.atlas_dataset import AtlasDataset
from atlas.objects.network_operator.control_block import ControlBlock
from atlas.orchestrator.change_set import AddObject, ChangeSet, DeleteObject
from atlas.orchestrator.current_input_state import CurrentInputState
from atlas.orchestrator.hook.context import HookContext, HookResult
from atlas.orchestrator.hook.hook import Hook
from atlas.orchestrator.hook.registry import hook
from tests.test_unit.test_orchestrator.orchestrator_factory import (
    ConcreteJob,
    ConcreteOrchestrator,
    ConcreteOrchestratorParameters,
)


def _add(name: str) -> AddObject:
    return AddObject({"name": name}, ControlBlock)


def _names(dataset: AtlasDataset) -> list[str]:
    return sorted(control_block.name for control_block in dataset.control_block.all())


class _Module:
    """Module stub: records what it ran on and returns the given change sets."""

    def __init__(self, change_sets: list[ChangeSet], fails: bool = False):
        self.change_sets = change_sets
        self.fails = fails
        self.runs: list[tuple[list[str], Any]] = []

    def import_parameters(self, parameters: Any) -> Any:
        return _parameters()

    def run(self, input_dataset: AtlasDataset, parameters: Any) -> Any:
        self.runs.append((_names(input_dataset), parameters))
        if self.fails:
            raise ValueError("module crashed")
        return MagicMock(change_sets=self.change_sets)


class _Parameters:
    """Stands for module parameters: the job reads only whether to export its dataset."""

    def __init__(self) -> None:
        self.export = SimpleNamespace(export_dataset=False)


def _parameters() -> Any:
    return _Parameters()


def _job(module: _Module, hooks: list[Hook]) -> ConcreteJob:
    job = ConcreteJob("job", MagicMock(return_value=module), {})
    job.parameters = _parameters()
    job.attach_hooks(hooks)
    return job


def _declare(hook_id: str, when: str, /, **params: Any) -> Hook:
    return Hook.model_validate({"name": hook_id, "hook": hook_id, "when": when, "params": params})


def _run(tmp_path: Path, job: ConcreteJob, rollback: bool = True) -> CurrentInputState:
    orchestrator = ConcreteOrchestrator([job])
    orchestrator.parameters = ConcreteOrchestratorParameters(dataset_path=tmp_path, rollback_on_job_failure=rollback)
    cis = CurrentInputState(AtlasDataset(control_block=[ControlBlock(name="initial")]))
    try:
        orchestrator._execute_job(job, cis)
    finally:
        job.cis = cis  # type: ignore[attr-defined]
    return cis


@pytest.fixture
def seen() -> dict[str, Any]:
    """What the hooks saw, by hook name."""
    return {}


@pytest.fixture(autouse=True)
def hooks(seen: dict[str, Any]) -> None:
    @hook("add")
    def add(ctx: HookContext, name: str) -> HookResult:
        seen.setdefault("add", []).append(_names(ctx.dataset))
        return HookResult(change_sets=[_add(name)])

    @hook("parameters")
    def parameters(ctx: HookContext, value: Any) -> HookResult:
        return HookResult(parameters=value)

    @hook("skip")
    def skip(ctx: HookContext) -> HookResult:
        return HookResult(change_sets=[_add("from_skip")], skip=True)

    @hook("look")
    def look(ctx: HookContext) -> None:
        seen.setdefault("look", []).append((_names(ctx.dataset), ctx.change_sets))

    @hook("mutate")
    def mutate(ctx: HookContext) -> None:
        ctx.dataset.control_block.add(ControlBlock(name="mutated"))

    @hook("broken")
    def broken(ctx: HookContext) -> None:
        raise ValueError("boom")


def test_without_hooks_the_job_change_sets_are_applied(tmp_path: Path):
    module = _Module([_add("from_module")])

    cis = _run(tmp_path, _job(module, []))

    assert _names(cis.data) == ["from_module", "initial"]


def test_before_hooks_see_the_previous_ones_and_the_job_sees_them_all(tmp_path: Path, seen: dict[str, Any]):
    module = _Module([_add("from_module")])
    job = _job(module, [_declare("add", "before", name="first"), _declare("look", "before")])

    cis = _run(tmp_path, job)

    assert seen["add"] == [["initial"]]
    assert seen["look"] == [(["first", "initial"], None)]
    assert module.runs[0][0] == ["first", "initial"]
    assert _names(cis.data) == ["first", "from_module", "initial"]


def test_before_hook_replaces_the_job_parameters(tmp_path: Path):
    module = _Module([])
    new_parameters = _parameters()
    job = _job(module, [_declare("parameters", "before", value=new_parameters)])

    _run(tmp_path, job)

    assert module.runs[0][1] is new_parameters
    assert job.parameters is new_parameters


def test_skip_stops_the_job_and_its_next_hooks_but_keeps_the_hook_changes(tmp_path: Path, seen: dict[str, Any]):
    module = _Module([_add("from_module")])
    job = _job(module, [_declare("skip", "before"), _declare("look", "before"), _declare("look", "after")])

    cis = _run(tmp_path, job)

    assert module.runs == []
    assert "look" not in seen
    assert job.result is None
    assert _names(cis.data) == ["from_skip", "initial"]


def test_after_hook_reads_the_state_produced_by_the_job_and_gets_its_change_sets(tmp_path: Path, seen: dict[str, Any]):
    module_change_sets: list[ChangeSet] = [_add("from_module")]
    job = _job(_Module(module_change_sets), [_declare("look", "after")])

    cis = _run(tmp_path, job)

    assert seen["look"] == [(["from_module", "initial"], module_change_sets)]
    assert _names(cis.data) == ["from_module", "initial"]


def test_after_hooks_add_their_change_sets_in_turn(tmp_path: Path, seen: dict[str, Any]):
    job = _job(_Module([_add("from_module")]), [_declare("add", "after", name="one"), _declare("look", "after")])

    cis = _run(tmp_path, job)

    assert seen["add"] == [["from_module", "initial"]]
    assert seen["look"][0][0] == ["from_module", "initial", "one"]
    assert _names(cis.data) == ["from_module", "initial", "one"]


@pytest.mark.parametrize("when", ["before", "after"])
def test_hook_receives_a_copy_of_the_state(tmp_path: Path, when: str):
    job = _job(_Module([_add("from_module")]), [_declare("mutate", when)])

    cis = _run(tmp_path, job)

    assert _names(cis.data) == ["from_module", "initial"]


@pytest.mark.parametrize(("rollback", "expected"), [(True, ["initial"]), (False, ["first", "initial"])])
def test_module_failure_rolls_back_the_before_hook_changes(
    tmp_path: Path, seen: dict[str, Any], rollback: bool, expected: list[str]
):
    job = _job(_Module([], fails=True), [_declare("add", "before", name="first")])

    with pytest.raises(WorkflowJobError):
        _run(tmp_path, job, rollback=rollback)

    assert seen["add"] == [["initial"]]
    assert _names(job.cis.data) == expected  # type: ignore[attr-defined]


def test_after_hook_failure_rolls_back_every_change_of_the_job(tmp_path: Path):
    job = _job(
        _Module([_add("from_module")]),
        [_declare("add", "before", name="first"), _declare("broken", "after")],
    )

    with pytest.raises(HookError, match="Hook 'broken' \\('broken'\\) failed after 'job': boom"):
        _run(tmp_path, job)

    assert _names(job.cis.data) == ["initial"]  # type: ignore[attr-defined]


def test_failing_change_sets_roll_back_the_before_hook_changes(tmp_path: Path, seen: dict[str, Any]):
    job = _job(_Module([DeleteObject("unknown", ControlBlock)]), [_declare("add", "before", name="first")])

    with pytest.raises(Exception, match="unknown"):
        _run(tmp_path, job)

    assert seen["add"] == [["initial"]]
    assert _names(job.cis.data) == ["initial"]  # type: ignore[attr-defined]


def test_a_skipped_job_is_not_the_last_executed_one(tmp_path: Path):
    ran = _job(_Module([_add("from_module")]), [])
    skipped = _job(_Module([]), [_declare("skip", "before")])
    skipped.name = "skipped"
    (tmp_path / "dataset").mkdir()
    AtlasDataset(control_block=[ControlBlock(name="initial")]).to_directory(tmp_path / "dataset")
    orchestrator = ConcreteOrchestrator([ran, skipped])
    orchestrator.parameters = ConcreteOrchestratorParameters(
        name="test", dataset_path=tmp_path / "dataset", export_final_state=False
    )

    orchestrator.execute()

    assert orchestrator.final_result is ran.result
