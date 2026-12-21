"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from atlas.enums import ReserveDirection, ReservesTypes
from atlas.math.forecasting_matrix import ForecastingMatrix, LazyForecastingMatrix
from atlas.objects.market.market_area import MarketArea
from atlas.objects.network_operator.control_block import ControlBlock


class ControlBlockTSO(ControlBlock):
    """Control block with the FCR procurement needs and the associated market area.
    Both are specific to the TSO reserve procurement module."""

    fcr_up_required: ForecastingMatrix | LazyForecastingMatrix | None = None
    fcr_down_required: ForecastingMatrix | LazyForecastingMatrix | None = None
    associated_market_area: MarketArea

    @staticmethod
    def procurement_attribute(reserve_type: ReservesTypes, direction: ReserveDirection) -> str:  # TO REMOVE
        """Name of the procurement attribute of the specified reseve type and direction

        :param reserve_type: Reserve type
        :type reserve_type: ReservesTypes
        :param direction: Direction of the reserve, Up or Down
        :type direction: ReserveDirection

        :return: Attribute name
        :rtype: str
        """
        return f"{reserve_type.lower()}_{direction.lower()}_required"

    def get_procurement(
        self, reserve_type: ReservesTypes, direction: ReserveDirection
    ) -> ForecastingMatrix | LazyForecastingMatrix | None:
        """Get the procurement need of a reserve type and direction

        :param reserve_type: Reserve type
        :type reserve_type: ReservesTypes
        :param direction: Direction of the reserve, Up or Down
        :type direction: ReserveDirection
        :return: Procurement need in the dataset
        :type procurement: ForecastingMatrix | LazyForecastingMatrix
        """
        return getattr(self, f"{reserve_type.lower()}_{direction.lower()}_required")

    def set_procurement(
        self,
        reserve_type: ReservesTypes,
        direction: ReserveDirection,
        procurement: ForecastingMatrix | LazyForecastingMatrix,
    ) -> None:
        """Set the procurement need of a reserve type and direction

        :param reserve_type: Reserve type
        :type reserve_type: ReservesTypes
        :param direction: Direction of the reserve, Up or Down
        :type direction: ReserveDirection
        :param procurement: Procurement need
        :type procurement: ForecastingMatrix | LazyForecastingMatrix
        """

        setattr(self, f"{reserve_type.lower()}_{direction.lower()}_required", procurement)
