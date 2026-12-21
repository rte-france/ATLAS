"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

import pytest

from atlas.enums import OrderType, Product, ReserveDirection, ReservesTypes
from atlas.math.forecasting_matrix import ForecastingMatrix
from atlas.math.timeseries import Timeseries
from atlas.modules.tso_reserve_procurement_orders.abstract_procurement_order import (
    AbstractProcurementOrders,
    FCRProcurementOrders,
    RRProcurementOrders,
    aFRRProcurementOrders,
    mFRRProcurementOrders,
)
from atlas.modules.tso_reserve_procurement_orders.input_dataset import TSOReserveProcurementOrdersInputDataset
from atlas.modules.tso_reserve_procurement_orders.input_objects.control_block import ControlBlockTSO
from atlas.modules.tso_reserve_procurement_orders.parameters import TSOReserveProcurementParameters
from tests.test_module.test_tso_reserve_procurement_orders.conftest import (
    PARAMETERS_DICT,
    TEST_DEFAULT_RESERVE_REQUIRED,
    make_atlas_data,
    make_market_area,
)


def test_input_dataset_sets_default_need_when_missing():
    """A control block without procurement need in the dataset gets the default need of the configuration"""
    parameters = TSOReserveProcurementParameters.model_validate(PARAMETERS_DICT)
    atlas_data = make_atlas_data(make_market_area(parameters, control_block_name="cb_a", market_area_name="ma_a"))

    dataset = TSOReserveProcurementOrdersInputDataset(atlas_data, parameters)
    (cb_a,) = dataset.control_blocks
    rr_up_required = cb_a.get_procurement(ReservesTypes.RR, ReserveDirection.Up)
    fcr_up_required = cb_a.get_procurement(ReservesTypes.FCR, ReserveDirection.Up)

    assert isinstance(rr_up_required, ForecastingMatrix)
    assert isinstance(fcr_up_required, ForecastingMatrix)

    forecast_rr = rr_up_required.get_forecast(
        parameters.temporal.execution_date,
        parameters.temporal.start_date,
        parameters.penultimate_date,
        parameters.temporal.timestep,
    )
    forecast_fcr = fcr_up_required.get_forecast(
        parameters.temporal.execution_date,
        parameters.temporal.start_date,
        parameters.penultimate_date,
        parameters.temporal.timestep,
    )
    expected_rr = TEST_DEFAULT_RESERVE_REQUIRED[ReservesTypes.RR]["cb_a"]["up"]
    expected_fcr = TEST_DEFAULT_RESERVE_REQUIRED[ReservesTypes.FCR]["cb_a"]["up"]
    assert forecast_rr.get_values(dataset.orders_time) == [expected_rr] * len(dataset.orders_time)
    assert forecast_fcr.get_values(dataset.orders_time) == [expected_fcr] * len(dataset.orders_time)


def test_input_dataset_sets_zero_when_empty_control_block_is_missing_in_defaults():
    """A control block without procurement need in the dataset and absent from the default configuration
    gets null procurement needs, for every reserve type and direction."""
    parameters = TSOReserveProcurementParameters.model_validate(PARAMETERS_DICT)
    assert all("cb_test" not in default_cbs for default_cbs in TEST_DEFAULT_RESERVE_REQUIRED.values())
    atlas_data = make_atlas_data(make_market_area(parameters, control_block_name="cb_test", market_area_name="ma_test"))

    dataset = TSOReserveProcurementOrdersInputDataset(atlas_data, parameters)
    (cb_test,) = dataset.control_blocks
    fcr_up_required = cb_test.get_procurement(ReservesTypes.FCR, ReserveDirection.Up)
    forecast_fcr = fcr_up_required.get_forecast(
        parameters.temporal.execution_date,
        parameters.temporal.start_date,
        parameters.penultimate_date,
        parameters.temporal.timestep,
    )

    assert forecast_fcr.get_values(dataset.orders_time) == [0.0] * len(dataset.orders_time)


def test_all_control_blocks_are_considered():
    """If the parameter for control blocks selection is 'all' then all control blocks are considered"""
    parameters = TSOReserveProcurementParameters.model_validate(PARAMETERS_DICT)
    assert parameters.control_block_names == "all"

    atlas_data = make_atlas_data(
        *[make_market_area(parameters, "cb_1", "ma_1"), make_market_area(parameters, "cb_2", "ma_2")]
    )

    dataset = TSOReserveProcurementOrdersInputDataset(atlas_data, parameters)
    assert {cb.name for cb in dataset.control_blocks} == {"cb_1", "cb_2"}


def test_one_control_block_is_considered():
    """If the parameter for control blocks selection is only one cb of all the cb that exists"""
    parameters = TSOReserveProcurementParameters.model_validate(PARAMETERS_DICT).evolve(control_block_names=["cb_1"])
    assert parameters.control_block_names == ["cb_1"]

    atlas_data = make_atlas_data(
        *[make_market_area(parameters, "cb_1", "ma_1"), make_market_area(parameters, "cb_2", "ma_2")]
    )

    dataset = TSOReserveProcurementOrdersInputDataset(atlas_data, parameters)
    assert {cb.name for cb in dataset.control_blocks} == {"cb_1"}


def test_incorrect_control_block_is_considered():
    """If the parameter for control blocks selection selects a cb that does not exist in the dataset"""
    parameters = TSOReserveProcurementParameters.model_validate(PARAMETERS_DICT).evolve(control_block_names=["cb_fake"])
    assert parameters.control_block_names == ["cb_fake"]

    atlas_data = make_atlas_data(
        *[make_market_area(parameters, "cb_1", "ma_1"), make_market_area(parameters, "cb_2", "ma_2")]
    )

    with pytest.raises(ValueError):
        TSOReserveProcurementOrdersInputDataset(atlas_data, parameters)


@pytest.mark.parametrize(
    ("reserve_type", "direction", "expected"),
    [
        (ReservesTypes.aFRR, ReserveDirection.Up, 10.0),
        (ReservesTypes.aFRR, ReserveDirection.Down, 15.0),
        (ReservesTypes.mFRR, ReserveDirection.Up, 20.0),
        (ReservesTypes.mFRR, ReserveDirection.Down, 25.0),
        (ReservesTypes.RR, ReserveDirection.Up, 30.0),
        (ReservesTypes.RR, ReserveDirection.Down, 35.0),
    ],
)
def test_dataset_procurement_overrides_default(
    minimal_input_dataset: TSOReserveProcurementOrdersInputDataset,
    parameters: TSOReserveProcurementParameters,
    reserve_type: ReservesTypes,
    direction: ReserveDirection,
    expected: float,
):
    """A procurement need given in the dataset is kept instead of the default need of the configuration."""
    (cb_a,) = minimal_input_dataset.control_blocks
    assert expected != TEST_DEFAULT_RESERVE_REQUIRED[reserve_type]["cb_a"][direction.lower()]

    procurement = cb_a.get_procurement(reserve_type, direction)
    assert isinstance(procurement, ForecastingMatrix)
    forecast = procurement.get_forecast(
        parameters.temporal.execution_date,
        parameters.temporal.start_date,
        parameters.penultimate_date,
        parameters.temporal.timestep,
    )
    assert forecast.get_values(minimal_input_dataset.orders_time) == [expected] * len(minimal_input_dataset.orders_time)


def test_no_order_when_need_is_null_or_negative(parameters: TSOReserveProcurementParameters):
    """An order is formulated only for strictly positive needs: no order for a null or negative need."""
    up_need = Timeseries.from_index(
        start_date=parameters.temporal.start_date,
        frequency=parameters.temporal.timestep,
        end_date=parameters.penultimate_date,
        default_value=0.0,
    )
    up_need.set_value(parameters.temporal.start_date, 10.0)  # [10.0, 0.0]: positive then null
    market_area = make_market_area(parameters, "cb_a", "ma_a", afrr_down_required=-5.0)
    market_area.control_block.afrr_up_required = ForecastingMatrix().add(
        up_need, index=parameters.temporal.execution_date
    )
    dataset = TSOReserveProcurementOrdersInputDataset(make_atlas_data(market_area), parameters)
    orders = aFRRProcurementOrders(parameters, dataset).get_procurement_orders()
    (order,) = orders
    assert order.product == Product.AFRRUpProcurement
    assert order.start_date == parameters.temporal.start_date
    assert order.qmax == 10.0


@pytest.mark.parametrize(
    ("orders_class", "direction", "expected_product", "expected_price"),
    [
        (RRProcurementOrders, ReserveDirection.Up, Product.RRUpProcurement, 412.0),
        (RRProcurementOrders, ReserveDirection.Down, Product.RRDownProcurement, 412.0),
        (mFRRProcurementOrders, ReserveDirection.Up, Product.MFRRUpProcurement, 49.0),
        (mFRRProcurementOrders, ReserveDirection.Down, Product.MFRRDownProcurement, 49.0),
        (aFRRProcurementOrders, ReserveDirection.Up, Product.AFRRUpProcurement, 47.0),
        (aFRRProcurementOrders, ReserveDirection.Down, Product.AFRRDownProcurement, 47.0),
        (FCRProcurementOrders, ReserveDirection.Up, Product.FCRUpProcurement, 45.0),
        (FCRProcurementOrders, ReserveDirection.Down, Product.FCRDownProcurement, 45.0),
    ],
)
def test_procurement_order_content(
    parameters: TSOReserveProcurementParameters,
    minimal_input_dataset: TSOReserveProcurementOrdersInputDataset,
    control_block_tso: ControlBlockTSO,
    orders_class: type[AbstractProcurementOrders],
    direction: ReserveDirection,
    expected_product: Product,
    expected_price: float,
):
    """The order is a TSO Buy order on the market area of the control block, for one timestep,
    with the need as maximum quantity and the price cap of its reserve type as price."""
    start_date = parameters.temporal.start_date.add(hours=1)

    order = orders_class(parameters, minimal_input_dataset).procurement_order_formulate(
        control_block_tso, 42.0, start_date, direction
    )

    assert order.order_type == OrderType.Buy
    assert order.is_agent_tso is True
    assert order.product == expected_product
    assert order.price == expected_price
    assert order.qmin == 0.0
    assert order.qmax == 42.0
    assert order.market_area == control_block_tso.associated_market_area
    assert order.execution_date == parameters.temporal.execution_date
    assert order.start_date == start_date
    assert order.end_date == start_date + parameters.temporal.timestep
