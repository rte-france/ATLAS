"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from atlas import AbstractScenarioMatrix, Portfolio


class PortfolioPFOC(Portfolio):
    baseline_generation: AbstractScenarioMatrix
