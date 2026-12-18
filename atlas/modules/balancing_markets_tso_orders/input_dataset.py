"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from typing import TypeVar

from atlas import (
    ControlBlock,
    Equipment,
    Hydro,
    Load,
    MarketArea,
    Node,
    Order,
    OrderCoupling,
    OtherNonDispatchable,
    Solar,
    Storage,
    Thermal,
    Wind,
)
from atlas.abstract_class.dataset import AbstractDataset
from atlas.io_utils.atlas_dataset import AtlasDataset
from atlas.modules.balancing_markets_tso_orders.parameters import TSOOrdersParameters

T = TypeVar("T")


class TSOOrdersInputDataset(AbstractDataset[TSOOrdersParameters]):
    def __init__(self, input_data: AtlasDataset, parameters: TSOOrdersParameters):
        self.parameters: TSOOrdersParameters = parameters

        self.control_block: list[ControlBlock] = input_data.control_block.all()
        self.market_area: list[MarketArea] = input_data.market_area.all()
        self.order_coupling: list[OrderCoupling] = input_data.order_coupling.all()
        self.bsp_order: list[Order] = input_data.order.all()
        self.nodes: list[Node] = input_data.node.all()

        # equipments
        self.thermal: list[Thermal] = input_data.thermal.all()
        self.storage: list[Storage] = input_data.storage.all()
        self.hydro: list[Hydro] = input_data.hydro.all()
        self.wind: list[Wind] = input_data.wind.all()
        self.solar: list[Solar] = input_data.solar.all()
        self.other_non_dispatchable: list[OtherNonDispatchable] = input_data.other_non_dispatchable.all()
        self.load: list[Load] = input_data.load.all()

    def get_all_equipments(self) -> list[Equipment]:
        """
        Return all equipment as a flat list.

        :return: List of all equipment across all types
        :rtype: list[Equipment]
        """
        return (
            self.thermal + self.storage + self.hydro + self.wind + self.solar + self.other_non_dispatchable + self.load
        )

    def get_equipment_from_node(self, node: Node) -> list[Equipment]:
        equipments: list[Equipment] = []
        for equipment in self.get_all_equipments():
            if equipment.name == node.name:
                equipments.append(equipment)
        return equipments

    def get_equipment_groups_from_node(
        self,
        node: Node,
    ) -> tuple[list[Load], list[Equipment], list[Equipment]]:
        loads = []
        wind_solar = []
        others = []

        for equipment in self.get_equipment_from_node(node):
            if isinstance(equipment, Load):
                loads.append(equipment)
            elif isinstance(equipment, (Wind, Solar)):
                wind_solar.append(equipment)
            else:
                others.append(equipment)

        return loads, wind_solar, others

    def get_market_area_from_control_block(self, control_block: ControlBlock) -> MarketArea:
        for market_area in self.market_area:
            if market_area.control_block == control_block:
                return market_area
        raise Exception("No market_area found for control block " + control_block.name)
