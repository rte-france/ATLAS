"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from atlas import AbstractTimeseries, Thermal
from atlas.enums import ThermalStrategy


class ThermalPFOC(Thermal):
    strategy: ThermalStrategy
    variable_cost: AbstractTimeseries
    startup_cost: AbstractTimeseries
    minimum_power: AbstractTimeseries
    maximum_power: AbstractTimeseries
    # Antares outputs
    antares_dispatch: AbstractTimeseries
    antares_nodu: AbstractTimeseries
    antares_min_gen: AbstractTimeseries
    # Volume already sold on long term markets
    long_term_markets_commitment: AbstractTimeseries
    # Used to group units sharing a portfolio baseline generation (prefix of the baseline_generation index)
    fuel: str
