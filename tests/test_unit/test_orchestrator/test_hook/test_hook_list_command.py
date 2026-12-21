"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from typer.testing import CliRunner

from atlas.app import app
from atlas.orchestrator.hook.registry import hook

# a wide terminal, so that rich does not wrap the table cells
runner = CliRunner(env={"COLUMNS": "200"})


def test_hook_list_shows_registered_hooks_with_their_description():
    @hook("add_noise")
    def add_noise(ctx):
        """Add a gaussian noise to a forecast.

        More details that must not be displayed.
        """

    result = runner.invoke(app, ["hook", "list"])

    assert result.exit_code == 0
    assert "Available hooks (1)" in result.output
    assert "add_noise" in result.output
    assert "Add a gaussian noise to a forecast." in result.output
    assert "More details" not in result.output


def test_hook_list_shows_a_hook_without_docstring():
    @hook("export")
    def export(ctx):
        return None

    result = runner.invoke(app, ["hook", "list"])

    assert result.exit_code == 0
    assert "export" in result.output


def test_hook_list_without_hooks():
    result = runner.invoke(app, ["hook", "list"])

    assert result.exit_code == 0
    assert "Available hooks (0)" in result.output
