"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from typing import Self

from pydantic import ValidationInfo, model_validator

from atlas.enums import MarketType
from atlas.math.forecasting_matrix import ForecastingMatrix, LazyForecastingMatrix
from atlas.objects.market.market_area import MarketArea


class MarketAreaPFOC(MarketArea):
    price_forecast_medium: ForecastingMatrix | LazyForecastingMatrix
