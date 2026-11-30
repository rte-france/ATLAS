"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from atlas.custom_errors import HookError

type HookFunction = Callable[..., Any]

_REGISTRY: dict[str, HookFunction] = {}


def hook[F: HookFunction](hook_id: str) -> Callable[[F], F]:
    """Register the decorated function as a hook, under *hook_id*.

    A hook is called by the orchestrator before or after a job, as declared in the orchestrator YAML. It receives
    a context as first argument, then the ``params`` declared in the YAML as keyword arguments, and returns the
    changes to apply, or ``None`` when it changes nothing::

        @hook("add_noise")
        def add_noise(ctx: HookContext, sigma: float, seed: int = 42) -> HookResult | None: ...

    :param hook_id: Identifier the hook is referenced by in the orchestrator YAML.
    :type hook_id: str
    :raises HookError: if a hook is already registered under *hook_id*.
    :return: The decorator, which returns the decorated function unchanged.
    """

    def decorator(function: F) -> F:
        if hook_id in _REGISTRY:
            raise HookError(f"A hook is already registered under {hook_id!r}: {_REGISTRY[hook_id]!r}")
        _REGISTRY[hook_id] = function
        return function

    return decorator


def get_hook(hook_id: str) -> HookFunction:
    """Return the hook registered under *hook_id*.

    :param hook_id: Identifier of the hook.
    :type hook_id: str
    :raises HookError: if no hook is registered under *hook_id*.
    :return: The registered hook function.
    """
    try:
        return _REGISTRY[hook_id]
    except KeyError:
        available = ", ".join(sorted(_REGISTRY)) or "none"
        raise HookError(f"No hook registered under {hook_id!r} (available: {available})") from None


def registered_hooks() -> dict[str, HookFunction]:
    """Return every registered hook, by identifier.

    :return: A copy of the registry.
    """
    return dict(_REGISTRY)
