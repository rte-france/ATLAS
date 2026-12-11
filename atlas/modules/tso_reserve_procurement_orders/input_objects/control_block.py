"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from pydantic import Field, ValidationInfo, field_validator

from atlas.math.forecasting_matrix import ForecastingMatrix, LazyForecastingMatrix
from atlas.objects.market.market_area import MarketArea
from atlas.objects.network_operator.control_block import ControlBlock

DEFAULT_FCR_RESERVE: dict[str, dict[str, float]] = {
    "cb_a": {"up": 18.0, "down": 18.5},
    "cb_b": {"up": 19.0, "down": 19.5},
}


class ControlBlockTSO(ControlBlock):
    """Control block with the FCR procurement needs specific to the TSO reserve procurement module."""

    fcr_up_required: ForecastingMatrix | LazyForecastingMatrix | float | None = Field(None, validate_default=True)
    fcr_down_required: ForecastingMatrix | LazyForecastingMatrix | float | None = Field(None, validate_default=True)
    associated_market_area: MarketArea

    @field_validator("fcr_up_required", "fcr_down_required", mode="after")
    @classmethod
    def _set_default_fcr(cls, value, info: ValidationInfo):
        if value is not None:
            return value
        name = info.data.get("name")
        if not isinstance(name, str):
            return None
        direction = "up" if info.field_name == "fcr_up_required" else "down"
        return DEFAULT_FCR_RESERVE.get(name, {}).get(direction)
