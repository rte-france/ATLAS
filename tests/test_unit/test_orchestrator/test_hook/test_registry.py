"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from importlib.metadata import EntryPoint
from unittest.mock import patch

import pytest

from atlas.custom_errors import HookError
from atlas.orchestrator.hook import registry
from atlas.orchestrator.hook.registry import BUILT_IN_HOOKS_PACKAGE, ENTRY_POINT_GROUP, get_hook, hook, registered_hooks


def test_registered_hook_is_found_by_its_id():
    @hook("add_noise")
    def add_noise(ctx):
        return None

    assert get_hook("add_noise") is add_noise


def test_decorator_returns_the_function_unchanged():
    def add_noise(ctx):
        return None

    assert hook("add_noise")(add_noise) is add_noise


def test_registering_an_id_twice_raises():
    @hook("add_noise")
    def add_noise(ctx):
        return None

    with pytest.raises(HookError, match="add_noise"):

        @hook("add_noise")
        def other(ctx):
            return None


def test_unknown_id_raises_and_lists_available_hooks():
    @hook("add_noise")
    def add_noise(ctx):
        return None

    with pytest.raises(HookError, match="'export'.*available: add_noise"):
        get_hook("export")


def test_registered_hooks_returns_a_copy():
    @hook("add_noise")
    def add_noise(ctx):
        return None

    hooks = registered_hooks()
    hooks.clear()

    assert registered_hooks() == {"add_noise": add_noise}


def _entry_point(name: str, value: str) -> EntryPoint:
    return EntryPoint(name=name, value=value, group=ENTRY_POINT_GROUP)


def test_external_hooks_are_loaded_from_their_entry_point():
    def load_external_module(entry_point):
        hook("external_hook")(lambda ctx: None)

    with (
        patch.object(registry, "entry_points", return_value=[_entry_point("my_project", "my_project.hooks")]),
        patch.object(EntryPoint, "load", load_external_module),
    ):
        assert "external_hook" in registered_hooks()


def test_external_hooks_are_loaded_only_once():
    with patch.object(registry, "entry_points", return_value=[]) as find_entry_points:
        registered_hooks()
        registered_hooks()

    find_entry_points.assert_called_once_with(group=ENTRY_POINT_GROUP)


def test_entry_point_failing_to_load_raises():
    with (
        patch.object(registry, "entry_points", return_value=[_entry_point("broken", "broken_project.hooks")]),
        pytest.raises(HookError, match="'broken'.*broken_project.hooks"),
    ):
        registered_hooks()


def test_built_in_hooks_are_loaded_before_external_ones():
    calls = []
    with (
        patch.object(registry, "import_module", side_effect=lambda name: calls.append(name)),
        patch.object(registry, "entry_points", side_effect=lambda group: calls.append(group) or []),
    ):
        registered_hooks()

    assert calls == [BUILT_IN_HOOKS_PACKAGE, ENTRY_POINT_GROUP]
