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

PROCUREMENT_ORDERS_CLASSES: dict[ReservesTypes, type[AbstractProcurementOrders]] = {
    ReservesTypes.RR: RRProcurementOrders,
    ReservesTypes.mFRR: mFRRProcurementOrders,
    ReservesTypes.aFRR: aFRRProcurementOrders,
    ReservesTypes.FCR: FCRProcurementOrders,
}


class TSOReserveProcurementOrdersModule(
    AbstractModule[
        TSOReserveProcurementParameters, TSOReserveProcurementOrdersInputDataset, TSOReserveProcurementOrdersResult
    ]
):
    """Module that formulates the TSO reserve procurement orders for different types of reserve

    The execute iterates over all selected control blocks and reserve types, and formulates the corresponding orders.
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

        result = TSOReserveProcurementOrdersResult()

        cfg.logger.info(
            f"Formulating procurement needs for reserves: {', '.join(parameters.reserve_types)} for selected control blocks"
        )
        for reserve_type in parameters.reserve_types:
            if reserve_type not in PROCUREMENT_ORDERS_CLASSES:
                raise ValueError(f"No procurement orders formulation for reserve type {reserve_type}")
            orders = PROCUREMENT_ORDERS_CLASSES[reserve_type](parameters, input_dataset).get_procurement_orders()
            result.orders.extend(orders)

        return result
