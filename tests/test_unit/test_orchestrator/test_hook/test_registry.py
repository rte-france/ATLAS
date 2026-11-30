"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

import pytest

from atlas.custom_errors import HookError
from atlas.orchestrator.hook.registry import get_hook, hook, registered_hooks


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
