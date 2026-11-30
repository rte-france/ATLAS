"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

import pytest

from atlas.orchestrator.hook import registry


@pytest.fixture(autouse=True)
def empty_hook_registry(monkeypatch):
    """Give each test an empty hook registry: the registry is global, hooks registered by a test must not leak."""
    monkeypatch.setattr(registry, "_REGISTRY", {})
    monkeypatch.setattr(registry, "_external_hooks_loaded", False)
