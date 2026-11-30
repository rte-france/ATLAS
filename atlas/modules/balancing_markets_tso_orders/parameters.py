"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from pathlib import Path

from pydantic import Field

from atlas.abstract_class.parameters import AbstractModuleParameters


class TSOOrdersParameters(AbstractModuleParameters):
    market_price_cap: int = Field(
        15000,
        description="Price cap of the market (€/MW).",
    )

    market: str = Field(
        "RRActivation",
        description="Type of market (MFRRActivation or RRActivation).",
    )

    debug: bool = Field(
        False,
        description="Generate debug information.",
    )

    verbose: bool = Field(
        True,
        description="Print detailed information during execution.",
    )

    pricing_slices_size: float = Field(
        200.0,
        description="Size (MW) of pricing slices used during pricing computation.",
    )

    tso_forecast_error_quantiles: Path | None = Field(
        None,
        description="CSV containing forecast error quantiles for volume uncertainty pricing.",
    )

    mfrr_alternative_prices_spread: Path | None = Field(
        None,
        description="CSV containing price spreads for the mFRR alternative pricing strategy.",
    )

    day_ahead_execution_hour: int = Field(
        12,
        description="Hour at which the Day-Ahead Market is run.",
    )

    default_pricing_type: str = Field(
        "AtAllCosts",
        description='Default pricing type ("AtAllCosts", "FrBM", or "mFRR").',
    )

    use_res_forecasts: bool = Field(
        True,
        description="Use latest RES forecasts instead of latest measured output.",
    )

    apply_tso_volume_limit: bool = Field(
        True,
        description="Limit TSO demand by total BSP offer volume.",
    )

    lp_output_folder: str = Field(
        "TSOBalancingOrders",
        description="Output folder for LP files in debug mode.",
    )

    allowed_round_off_error: float = Field(
        0.01,
        description="Activated power below this threshold (MW) is considered zero.",
    )

    included_control_blocks: str = Field(
        "All",
        description='List of control blocks separated by ";" ("All" or "None" allowed).',
    )

    mfrr_alternative_prices_spread: Path | None = Field(
        None,
        description="CSV containing price spreads for the mFRR alternative pricing strategy.",
    )

    tso_error_quantiles: Path | None = Field(
        None,
        description="CSV containing price spreads for the mFRR alternative pricing strategy.",
    )
