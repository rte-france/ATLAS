"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from atlas.math.forecasting_matrix import ForecastingMatrix, LazyForecastingMatrix
from atlas.objects.market.market_area import MarketArea
from atlas.objects.network_operator.control_block import ControlBlock


class ControlBlockTSO(ControlBlock):
    """Control block with the FCR procurement needs and the associated_market area.
    Both are specific to the TSO reserve procurement module."""

    fcr_up_required: ForecastingMatrix | LazyForecastingMatrix | None = None
    fcr_down_required: ForecastingMatrix | LazyForecastingMatrix | None = None
    associated_market_area: MarketArea
