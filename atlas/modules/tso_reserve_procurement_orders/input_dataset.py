"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from pendulum import DateTime

from atlas.abstract_class.dataset import AbstractDataset
from atlas.io_utils.atlas_dataset import AtlasDataset
from atlas.io_utils.container import Container
from atlas.modules.tso_reserve_procurement_orders.input_objects.control_block import ControlBlockTSO
from atlas.modules.tso_reserve_procurement_orders.parameters import TSOReserveProcurementParameters
from atlas.objects.market.market_area import MarketArea
from atlas.timing import generate_datetimes


class TSOReserveProcurementOrdersInputDataset(AbstractDataset[TSOReserveProcurementParameters]):
    """Input dataset for the TSO Reserve Procurement Orders module."""

    def __init__(self, input_data: AtlasDataset, parameters: TSOReserveProcurementParameters):
        self.parameters: TSOReserveProcurementParameters = parameters

        self.market_areas: dict[str, MarketArea] = self.get_market_areas(input_data.market_area)

        control_block_names = sorted({market_area.control_block.name for market_area in self.market_areas.values()})

        self.input_data = input_data.include_zones(control_block_names) if control_block_names else input_data

        self.orders_time: list[DateTime] = generate_datetimes(
            parameters.temporal.start_date,
            parameters.penultimate_date,
            parameters.temporal.timestep,
        )

        self.control_blocks = self.get_control_blocks()

    def get_market_areas(self, market_areas: Container[MarketArea]) -> dict[str, MarketArea]:
        """Filter and return market areas according to the 'market_area_names' parameter."""
        if self.parameters.market_area_names == "all":
            return {ma.name: ma for ma in market_areas}

        return {ma.name: ma for ma in market_areas if ma.name in self.parameters.market_area_names}

    def get_control_blocks(self) -> dict[str, ControlBlockTSO]:
        """Build the control blocks of the selected market areas, with their associated market area."""
        control_blocks: dict[str, ControlBlockTSO] = {}
        for ma in self.market_areas.values():
            cb = ma.control_block
            # supposedly, 1-1 between Market Areas and Control Block
            control_blocks[cb.name] = ControlBlockTSO(**dict(cb), associated_market_area=ma)
        return control_blocks
