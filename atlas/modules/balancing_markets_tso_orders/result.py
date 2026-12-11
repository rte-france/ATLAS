"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from atlas import ControlBlock, Order, Timeseries
from atlas.abstract_class.dataset import ModuleResult
from atlas.modules.balancing_markets_tso_orders.parameters import TSOOrdersParameters
from atlas.orchestrator.change_set import AddObject, ChangeSet


class TSOOrdersResult(ModuleResult[TSOOrdersParameters]):
    def __init__(self) -> None:
        self.orders: dict[ControlBlock, Order] = {}
        self.total_needs_timeseries: dict[ControlBlock, Timeseries] = {}

    def build_change_sets(self) -> list[ChangeSet]:
        return [
            *(AddObject.from_object(order) for order in self.orders),
            *(AddObject.from_object(order_coupling) for order_coupling in self.total_needs_timeseries),
        ]
