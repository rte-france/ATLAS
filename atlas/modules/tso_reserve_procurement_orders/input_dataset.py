"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from pendulum import DateTime

import atlas.config as cfg
from atlas.abstract_class.dataset import AbstractDataset
from atlas.enums import ReserveDirection
from atlas.io_utils.atlas_dataset import AtlasDataset
from atlas.io_utils.container import Container
from atlas.math.forecasting_matrix import ForecastingMatrix
from atlas.math.timeseries import Timeseries
from atlas.modules.tso_reserve_procurement_orders.input_objects.control_block import ControlBlockTSO
from atlas.modules.tso_reserve_procurement_orders.parameters import TSOReserveProcurementParameters
from atlas.objects.market.market_area import MarketArea
from atlas.timing import generate_datetimes


class TSOReserveProcurementOrdersInputDataset(AbstractDataset[TSOReserveProcurementParameters]):
    """Input dataset for the TSO Reserve Procurement Orders module."""

    def __init__(self, input_data: AtlasDataset, parameters: TSOReserveProcurementParameters):
        self.parameters: TSOReserveProcurementParameters = parameters

        scoped_data = (
            input_data
            if parameters.control_block_names == "all"
            else input_data.include_zones(parameters.control_block_names)
        )
        self.control_blocks = self.get_control_blocks(market_areas=scoped_data.market_area)

        self.orders_time: list[DateTime] = generate_datetimes(
            parameters.temporal.start_date,
            parameters.penultimate_date,
            parameters.temporal.timestep,
        )

        self._set_reserve_default_values()

    def get_control_blocks(self, market_areas: Container[MarketArea]) -> dict[str, ControlBlockTSO]:
        """Build the control blocks of the selected market areas.

        :param market_areas: Market areas for which the control blocks are selected
        :type market_areas: Container[MarketArea]

        :return: Dict containing the selected control block names and control blocks
        :rtype: dict[str, ControlBlockTSO]
        """
        # supposedly, 1-1 between Market Areas and Control Block
        return {
            ma.control_block.name: ControlBlockTSO(**dict(ma.control_block), associated_market_area=ma)
            for ma in market_areas
        }

    def _set_reserve_default_values(self) -> None:
        """Set default reserve values if none are given in the input dataset. Only initiate for the concerned reserve types
        in the input dataset control blocks"""

        ts_unit = Timeseries.from_index(
            start_date=self.parameters.temporal.start_date,
            frequency=self.parameters.temporal.timestep,
            end_date=self.parameters.penultimate_date,
            default_value=1.0,
        )
        for reserve_type in self.parameters.reserve_types:
            for direction in ReserveDirection:
                for cb_name, cb in self.control_blocks.items():
                    procurement_name = cb.procurement_attribute(reserve_type, direction)
                    if getattr(cb, procurement_name) is not None:
                        continue
                    default_cb_procurement = (
                        cfg.DEFAULT_RESERVE_REQUIRED.get(reserve_type, {}).get(cb_name, {}).get(direction.lower())
                    )
                    if default_cb_procurement is None:
                        cfg.logger.warning(
                            f"No default {reserve_type} {direction} procurement for control block {cb_name}, set to 0"
                        )
                        default_cb_procurement = 0.0

                    default_procurement_matrix = ForecastingMatrix().add(
                        timeseries=ts_unit * default_cb_procurement,
                        index=self.parameters.temporal.execution_date,
                    )

                    setattr(cb, procurement_name, default_procurement_matrix)
