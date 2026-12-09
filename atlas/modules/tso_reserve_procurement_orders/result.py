"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from atlas.abstract_class.dataset import ModuleResult
from atlas.modules.tso_reserve_procurement_orders.input_dataset import TSOReserveProcurementOrdersInputDataset
from atlas.modules.tso_reserve_procurement_orders.parameters import TSOReserveProcurementParameters
from atlas.objects.market.order import Order
from atlas.orchestrator.change_set import AddObject, ChangeSet


class TSOReserveProcurementOrdersResult(ModuleResult[TSOReserveProcurementParameters]):
    """Result of the TSO reserve procurement orders module.

    Holds the procurement orders formulated by the TSOs, ready to be applied
    as change sets to the AtlasDataset.

    :param input_dataset: Input dataset of the TSO reserve procurement module
    :type input_dataset: TSOReserveProcurementOrdersInputDataset
    """

    def __init__(self, input_dataset: TSOReserveProcurementOrdersInputDataset):
        self.parameters: TSOReserveProcurementParameters = input_dataset.parameters
        self.change_sets: list[ChangeSet] = []
        self.orders: list[Order] = []

    def build_change_sets(self) -> list[ChangeSet]:
        return [
            *(AddObject.from_object(order) for order in self.orders),
        ]
