"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from atlas import ControlBlock, Order, Timeseries
from atlas.abstract_class.dataset import ModuleResult
from atlas.modules.balancing_markets_tso_orders.parameters import TSOOrdersParameters
from atlas.orchestrator.change_set import ChangeSet


class TSOOrdersResult(ModuleResult[TSOOrdersParameters]):
    def __init__(self) -> None:
        self.bsp_orders: dict[ControlBlock, Order] = {}
        self.total_needs_timeseries: dict[ControlBlock, Timeseries] = {}

        def build_change_sets(self) -> list[ChangeSet]:
            # TODO
            pass
