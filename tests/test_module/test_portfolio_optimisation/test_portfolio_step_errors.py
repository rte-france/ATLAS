"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.

Errors raised while building the model part of an equipment must name that equipment.
"""

from unittest.mock import Mock, patch

import pytest

from atlas.custom_errors import EquipmentModelBuildError
from atlas.modules.portfolio_optimisation.steps.portfolio import PortfolioStep


def _failing_step(name: str, method: str) -> Mock:
    step = Mock()
    step.equipment.name = name
    getattr(step, method).side_effect = IndexError("index -1 is out of bounds for timeseries of length 0")
    return step


def _portfolio_step(*steps: Mock) -> PortfolioStep:
    portfolio = Mock()
    portfolio.equipments.iter_by_type_for_optimisation.return_value = [("thermal", [step.equipment for step in steps])]
    with patch("atlas.modules.portfolio_optimisation.steps.portfolio.create_po_step", side_effect=list(steps)):
        return PortfolioStep(portfolio)


def _ok_step(name: str) -> Mock:
    step = Mock()
    step.equipment.name = name
    return step


@pytest.mark.parametrize(
    ("method", "phase"),
    [
        ("add_variables", "adding variables"),
        ("add_constraints", "adding constraints"),
        ("add_objective", "adding objective terms"),
    ],
)
def test_equipment_error_names_the_equipment(method, phase):
    portfolio_step = _portfolio_step(_ok_step("th_ok"), _failing_step("th_broken", method))
    parameters = Mock()
    parameters.portfolio_time_window = []
    parameters.equipment_time_window.return_value = []

    with (
        patch.object(PortfolioStep, "_add_imbalance_variables"),
        patch.object(PortfolioStep, "_add_contract_difference_variables"),
        pytest.raises(EquipmentModelBuildError) as error,
    ):
        getattr(portfolio_step, method)(Mock(), parameters)

    assert error.value.equipment_name == "th_broken"
    assert error.value.phase == phase
    assert str(error.value) == (
        f"Error while {phase} for equipment th_broken: IndexError: index -1 is out of bounds for timeseries of length 0"
    )
    assert isinstance(error.value.__cause__, IndexError)
