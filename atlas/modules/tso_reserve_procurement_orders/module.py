"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

import atlas.config as cfg
from atlas.abstract_class.module import AbstractModule
from atlas.enums import ReservesTypes
from atlas.io_utils.atlas_dataset import AtlasDataset
from atlas.modules.tso_reserve_procurement_orders.abstract_procurement_order import (
    AbstractProcurementOrders,
    FCRProcurementOrders,
    RRProcurementOrders,
    aFRRProcurementOrders,
    mFRRProcurementOrders,
)
from atlas.modules.tso_reserve_procurement_orders.input_dataset import TSOReserveProcurementOrdersInputDataset
from atlas.modules.tso_reserve_procurement_orders.parameters import TSOReserveProcurementParameters
from atlas.modules.tso_reserve_procurement_orders.result import TSOReserveProcurementOrdersResult


class TSOReserveProcurementOrdersModule(
    AbstractModule[
        TSOReserveProcurementParameters, TSOReserveProcurementOrdersInputDataset, TSOReserveProcurementOrdersResult
    ]
):
    """Module that formulates the TSO reserve procurement orders for different types of reserve

    The execute iterates over all market areas and reserve types selected in the parameters, and formulates the corresponding orders.
    """

    @classmethod
    def get_parameters_class(cls) -> type[TSOReserveProcurementParameters]:
        return TSOReserveProcurementParameters

    def import_data(
        self,
        input_data: AtlasDataset,
        parameters: TSOReserveProcurementParameters,
    ) -> TSOReserveProcurementOrdersInputDataset:
        return TSOReserveProcurementOrdersInputDataset(
            input_data.set_frequency_all(parameters.temporal.timestep, inplace=True), parameters
        )

    def validate_data(
        self,
        parameters: TSOReserveProcurementParameters,
        input_dataset: TSOReserveProcurementOrdersInputDataset,
    ) -> bool:
        """Check that at least one reserve type is selected.

        :return: True if the parameters are valid, False otherwise
        :rtype: bool
        """
        if not parameters.reserve_types:
            cfg.logger.error("No reserve type selected: 'reserve_types' parameter is empty")
            return False
        return True

    def validates_results(
        self,
        parameters: TSOReserveProcurementParameters,
        input_dataset: TSOReserveProcurementOrdersInputDataset,
        result: TSOReserveProcurementOrdersResult,
    ) -> bool:
        return True

    def export_results(
        self,
        parameters: TSOReserveProcurementParameters,
        input_dataset: TSOReserveProcurementOrdersInputDataset,
        result: TSOReserveProcurementOrdersResult,
    ) -> None:
        pass

    def execute(
        self,
        parameters: TSOReserveProcurementParameters,
        input_dataset: TSOReserveProcurementOrdersInputDataset,
    ) -> TSOReserveProcurementOrdersResult:

        result = TSOReserveProcurementOrdersResult(input_dataset)

        reserve_types = parameters.reserve_types

        Procurement_orders_classes: dict[ReservesTypes, type[AbstractProcurementOrders]] = {
            ReservesTypes.RR: RRProcurementOrders,
            ReservesTypes.mFRR: mFRRProcurementOrders,
            ReservesTypes.aFRR: aFRRProcurementOrders,
            ReservesTypes.FCR: FCRProcurementOrders,
        }

        for reserve_type in reserve_types:
            if reserve_type not in Procurement_orders_classes:
                raise ValueError(f"No procurement orders formulation for reserve type {reserve_type}")
            orders = Procurement_orders_classes[reserve_type](parameters, input_dataset).get_procurement_orders()
            result.orders.extend(orders)

        return result
