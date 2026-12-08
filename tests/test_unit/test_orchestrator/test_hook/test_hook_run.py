"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.

`Hook.run`: call of the registered function and checks on what it returns.
"""

from typing import Any, cast

import pytest

from atlas.custom_errors import HookError
from atlas.objects.equipment.thermal import Thermal
from atlas.orchestrator.change_set import DeleteObject
from atlas.orchestrator.hook.context import HookContext, HookResult
from atlas.orchestrator.hook.hook import Hook
from atlas.orchestrator.hook.registry import hook


class _Parameters:
    """Stands for the job parameters: only their type is checked."""


class _OtherParameters:
    pass


def _context() -> HookContext:
    return HookContext("job", None, None, cast(Any, _Parameters()), cast(Any, object()))


def _declare(hook_id: str, when: str = "before", **params: Any) -> Hook:
    return Hook.model_validate({"name": "activation", "hook": hook_id, "when": when, "params": params})


def test_function_receives_the_context_and_the_declared_params():
    received = {}

    @hook("record")
    def record(ctx: HookContext, sigma: float, seed: int = 0) -> None:
        received.update(ctx=ctx, sigma=sigma, seed=seed)

    context = _context()
    _declare("record", sigma=0.05).run(context)

    assert received == {"ctx": context, "sigma": 0.05, "seed": 0}


def test_none_is_an_empty_result():
    hook("nothing")(lambda ctx: None)

    assert _declare("nothing").run(_context()) == HookResult()


def test_result_is_returned_as_is():
    expected = HookResult(change_sets=[DeleteObject("thermal_1", Thermal)])
    hook("delete")(lambda ctx: expected)

    assert _declare("delete", when="after").run(_context()) is expected


def test_unregistered_hook_raises():
    with pytest.raises(HookError, match="No hook registered under 'missing'"):
        _declare("missing").run(_context())


def test_failure_names_the_activation_and_the_job():
    @hook("broken")
    def broken(ctx: HookContext) -> None:
        raise ValueError("boom")

    with pytest.raises(HookError, match="Hook 'activation' \\('broken'\\) failed before 'job': boom") as info:
        _declare("broken").run(_context())
    assert isinstance(info.value.__cause__, ValueError)


def test_wrong_return_type_raises():
    hook("wrong")(lambda ctx: [])

    with pytest.raises(HookError, match="returned list, expected HookResult or None"):
        _declare("wrong").run(_context())


@pytest.mark.parametrize(
    "result", [HookResult(skip=True), HookResult(parameters=cast(Any, _Parameters()))], ids=["skip", "parameters"]
)
def test_after_hook_cannot_skip_nor_change_parameters(result: HookResult):
    hook("late")(lambda ctx: result)

    with pytest.raises(HookError, match="runs after its job"):
        _declare("late", when="after").run(_context())


def test_parameters_of_another_type_raise():
    hook("other")(lambda ctx: HookResult(parameters=cast(Any, _OtherParameters())))

    with pytest.raises(HookError, match="returned _OtherParameters parameters, expected _Parameters"):
        _declare("other").run(_context())
