"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from atlas.enums import Product, ReservesTypes
from atlas.modules.tso_reserve_procurement_orders.parameters import TSOReserveProcurementParameters
from atlas.modules.tso_reserve_procurement_orders.result import TSOReserveProcurementOrdersResult
from tests.test_module.test_tso_reserve_procurement_orders.conftest import TEST_DEFAULT_RESERVE_REQUIRED

PRODUCTS = {
    Product.RRUpProcurement: (ReservesTypes.RR, "up"),
    Product.RRDownProcurement: (ReservesTypes.RR, "down"),
    Product.MFRRUpProcurement: (ReservesTypes.mFRR, "up"),
    Product.MFRRDownProcurement: (ReservesTypes.mFRR, "down"),
    Product.AFRRUpProcurement: (ReservesTypes.aFRR, "up"),
    Product.AFRRDownProcurement: (ReservesTypes.aFRR, "down"),
    Product.FCRUpProcurement: (ReservesTypes.FCR, "up"),
    Product.FCRDownProcurement: (ReservesTypes.FCR, "down"),
}

CB_A_DATASET_NEEDS = {
    Product.RRUpProcurement: [150.0, 154.0],
    Product.RRDownProcurement: [151.0, 155.0],
    Product.AFRRUpProcurement: [152.0, 156.0],
    Product.AFRRDownProcurement: [153.0, 157.0],
}


class TestModuleOnTestDataset:
    """Run of the module on the test dataset: 'cb_a' has aFRR and RR needs in the dataset,
    'cb_b' has no need in the dataset and gets all its needs from the defaults."""

    def test_orders_quantities(
        self, tso_result: TSOReserveProcurementOrdersResult, parameters: TSOReserveProcurementParameters
    ):
        """One order per market area, product and timestep, with the need of the dataset or the default need."""
        timesteps = [parameters.temporal.start_date, parameters.temporal.start_date + parameters.temporal.timestep]
        expected = {}
        for product, (reserve_type, direction) in PRODUCTS.items():
            for i, start_date in enumerate(timesteps):
                # 'cb_a': need of the dataset if given (aFRR, RR), default need otherwise (mFRR, FCR)
                cb_a_default = TEST_DEFAULT_RESERVE_REQUIRED[reserve_type]["cb_a"][direction]
                expected["ma_a", product, start_date] = CB_A_DATASET_NEEDS.get(product, [cb_a_default] * 2)[i]
                # 'cb_b': default need for every reserve
                expected["ma_b", product, start_date] = TEST_DEFAULT_RESERVE_REQUIRED[reserve_type]["cb_b"][direction]

        actual = {(order.market_area.name, order.product, order.start_date): order.qmax for order in tso_result.orders}

        assert len(tso_result.orders) == 32
        assert actual == expected

    def test_orders_names_are_unique(self, tso_result: TSOReserveProcurementOrdersResult):
        """Each order has a unique name, so that the change sets can be applied."""
        names = [order.name for order in tso_result.orders]
        assert len(names) == len(set(names))
