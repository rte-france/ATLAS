"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from __future__ import annotations

from collections.abc import Callable
from importlib import import_module
from importlib.metadata import entry_points
from typing import Any

from atlas.custom_errors import HookError

type HookFunction = Callable[..., Any]

BUILT_IN_HOOKS_PACKAGE = "atlas.hooks"
"""Package of the generic hooks provided by ATLAS."""
ENTRY_POINT_GROUP = "atlas.hooks"
"""Entry point group under which external packages declare the modules defining their hooks."""

_REGISTRY: dict[str, HookFunction] = {}
_hooks_loaded = False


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
    _load_hooks()
    try:
        return _REGISTRY[hook_id]
    except KeyError:
        available = ", ".join(sorted(_REGISTRY)) or "none"
        raise HookError(f"No hook registered under {hook_id!r} (available: {available})") from None


def registered_hooks() -> dict[str, HookFunction]:
    """Return every registered hook, by identifier.

    :return: A copy of the registry.
    """
    _load_hooks()
    return dict(_REGISTRY)


def _load_hooks() -> None:
    """Import, once, the generic hooks of ATLAS then every module declared in the ``atlas.hooks`` entry point group,
    which registers their hooks.

    An external package declares its hooks in its ``pyproject.toml``::

        [project.entry-points."atlas.hooks"]
        my_project = "my_project.hooks"

    :raises HookError: if a declared module cannot be imported.
    """
    global _hooks_loaded
    if _hooks_loaded:
        return
    _hooks_loaded = True  # set first: a loaded module may itself use the registry
    import_module(BUILT_IN_HOOKS_PACKAGE)
    for entry_point in entry_points(group=ENTRY_POINT_GROUP):
        try:
            entry_point.load()
        except Exception as exc:
            raise HookError(
                f"Unable to load the hooks of entry point {entry_point.name!r} ({entry_point.value}): {exc}"
            ) from exc
