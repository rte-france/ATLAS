"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from atlas.abstract_class.module import AbstractModule
from atlas.abstract_class.parameters import AbstractModuleParameters
from atlas.modules.balancing_market_bsp_orders.module import BSPBalancingOrdersModule
from atlas.modules.day_ahead_orders.module import DayAheadOrdersModule
from atlas.modules.intraday_orders.module import IntradayOrdersModule
from atlas.modules.intraday_price_forecast.module import IntradayPriceForecastModule
from atlas.modules.market_clearing.module import MarketClearingModule
from atlas.modules.portfolio_optimisation.module import PortfolioOptimisationModule
from atlas.modules.tso_reserve_procurement_orders.module import TSOReserveProcurementOrdersModule


class ModuleRegistry(Enum):
    """Registry mapping module names to their implementation classes."""

    MarketClearing = MarketClearingModule
    PortfolioOptimisation = PortfolioOptimisationModule
    DayAheadOrders = DayAheadOrdersModule
    IntradayPriceForecast = IntradayPriceForecastModule
    BSPBalancingOrders = BSPBalancingOrdersModule
    IntradayOrders = IntradayOrdersModule
    TSOReserveProcurementOrders = TSOReserveProcurementOrdersModule

    @classmethod
    def get(cls, name: str) -> type[AbstractModule[AbstractModuleParameters, Any, Any]]:
        try:
            return cls[name].value
        except KeyError:
            valid = [m.name for m in cls]
            raise ValueError(f"Unknown module: '{name}'. Valid modules are: {valid}") from None

    @classmethod
    def get_names(cls) -> list[str]:
        """Return list of valid module names for CLI choices."""
        return [m.name for m in cls]
