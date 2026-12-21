"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest

import atlas.config as cfg
from atlas.enums import ReservesTypes
from atlas.io_utils.atlas_dataset import AtlasDataset
from atlas.math.forecasting_matrix import ForecastingMatrix
from atlas.math.timeseries import Timeseries
from atlas.modules.tso_reserve_procurement_orders.input_dataset import TSOReserveProcurementOrdersInputDataset
from atlas.modules.tso_reserve_procurement_orders.input_objects.control_block import ControlBlockTSO
from atlas.modules.tso_reserve_procurement_orders.module import TSOReserveProcurementOrdersModule
from atlas.modules.tso_reserve_procurement_orders.parameters import TSOReserveProcurementParameters
from atlas.modules.tso_reserve_procurement_orders.result import TSOReserveProcurementOrdersResult
from atlas.objects.market.market_area import MarketArea
from atlas.objects.network_operator.control_block import ControlBlock

TSO_INPUT_DIR = Path("tests/dataset/reserves/tso_reserve_procurement_orders/input")

# Same temporal frame as tests/dataset/parameters/reserves/tso_reserve_procurement_orders.yml
PARAMETERS_DICT = {
    "temporal": {
        "start_date": "2028-07-01 00:00:00",
        "execution_date": "2028-06-30 12:00:00",
        "end_date": "2028-07-01 02:00:00",
        "timestep": "PT1H",
    },
    "reserve_types": ["RR", "mFRR", "aFRR", "FCR"],
    "reserve_price_caps": {"fcr": 45, "afrr": 47, "mfrr": 49, "rr": 412},
    "control_block_names": "all",
}

# ----------------------------------------------------------------------------------------------------------------------
# Fixtures on the test dataset (loaded once per session)
# ----------------------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="session")
def parameters() -> TSOReserveProcurementParameters:
    return TSOReserveProcurementParameters.model_validate(PARAMETERS_DICT)


@pytest.fixture(scope="session")
def tso_atlas_data(parameters: TSOReserveProcurementParameters) -> AtlasDataset:
    if not TSO_INPUT_DIR.exists():
        pytest.skip(f"TSO reserve procurement input dataset not found: {TSO_INPUT_DIR}")
    data = AtlasDataset.from_directory(TSO_INPUT_DIR)
    data.set_frequency_all(parameters.temporal.timestep, inplace=True)
    return data


@pytest.fixture(scope="class")
def tso_input_dataset(
    tso_atlas_data: AtlasDataset, parameters: TSOReserveProcurementParameters
) -> TSOReserveProcurementOrdersInputDataset:
    return TSOReserveProcurementOrdersInputDataset(tso_atlas_data, parameters)


@pytest.fixture(scope="class")
def tso_result(
    tso_input_dataset: TSOReserveProcurementOrdersInputDataset, parameters: TSOReserveProcurementParameters
) -> TSOReserveProcurementOrdersResult:
    return TSOReserveProcurementOrdersModule().execute(parameters, tso_input_dataset)


# ----------------------------------------------------------------------------------------------------------------------
# Helpers (not fixtures: import them explicitly in the test files)
# ----------------------------------------------------------------------------------------------------------------------


def make_forecasting_matrix(parameters: TSOReserveProcurementParameters, value: float) -> ForecastingMatrix:
    """Build a ForecastingMatrix with a single constant forecast at execution_date, from start_date to penultimate_date.

    :param parameters: Module parameters providing the temporal context
    :type parameters: TSOReserveProcurementParameters
    :param value: Constant value of the forecast
    :type value: float
    :return: A ForecastingMatrix with one forecast entry
    :rtype: ForecastingMatrix
    """
    ts = Timeseries.from_index(
        start_date=parameters.temporal.start_date,
        frequency=parameters.temporal.timestep,
        end_date=parameters.penultimate_date,
        default_value=value,
    )
    return ForecastingMatrix().add(ts, index=parameters.temporal.execution_date)


def make_market_area(
    parameters: TSOReserveProcurementParameters,
    control_block_name: str = "cb_test",
    market_area_name: str = "ma_test",
    **required: float,
) -> MarketArea:
    """Build a MarketArea and its ControlBlock, with constant procurement needs.

    Each keyword argument is a ControlBlock procurement attribute set to a constant ForecastingMatrix.
    Attributes not given are left to None, so the input dataset fills them with the default values.

    Example:

        >>> ma = make_market_area(parameters, "cb_a", "ma_a", afrr_up_required=10.0, afrr_down_required=0.0)

    :param parameters: Module parameters providing the temporal context
    :type parameters: TSOReserveProcurementParameters
    :param control_block_name: Name of the control block
    :type control_block_name: str
    :param market_area_name: Name of the market area
    :type market_area_name: str
    :param required: Constant procurement needs, e.g. ``rr_up_required=5.0``
    :type required: float
    :return: A MarketArea linked to its ControlBlock
    :rtype: MarketArea
    """
    control_block = ControlBlock(
        name=control_block_name,
        **{attribute: make_forecasting_matrix(parameters, value) for attribute, value in required.items()},
    )
    return MarketArea(name=market_area_name, control_block=control_block)


def make_atlas_data(*market_areas: MarketArea) -> AtlasDataset:
    """Build an in-memory AtlasDataset containing the given market areas and their control blocks.

    :param market_areas: Market areas to include in the dataset
    :type market_areas: MarketArea
    :return: An AtlasDataset with the market areas and control blocks
    :rtype: AtlasDataset
    """
    return AtlasDataset.from_dict(
        {
            "control_block": [ma.control_block for ma in market_areas],
            "market_area": list(market_areas),
        }
    )


# ----------------------------------------------------------------------------------------------------------------------
# Fixtures on a minimal in-memory dataset (unit tests)
# ----------------------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="session")
def minimal_atlas_data(parameters: TSOReserveProcurementParameters) -> AtlasDataset:
    """One control block 'cb_a' with known needs: aFRR/mFRR/RR given, FCR left to the defaults.

    'cb_a' has default needs in the configuration, so the given needs differ from the defaults.
    """
    return make_atlas_data(
        make_market_area(
            parameters,
            control_block_name="cb_a",
            market_area_name="ma_a",
            afrr_up_required=10.0,
            afrr_down_required=15.0,
            mfrr_up_required=20.0,
            mfrr_down_required=25.0,
            rr_up_required=30.0,
            rr_down_required=35.0,
        )
    )


@pytest.fixture(scope="function")
def minimal_input_dataset(
    minimal_atlas_data: AtlasDataset, parameters: TSOReserveProcurementParameters
) -> TSOReserveProcurementOrdersInputDataset:
    return TSOReserveProcurementOrdersInputDataset(minimal_atlas_data, parameters)


# facultatif
@pytest.fixture(scope="function")
def control_block_tso(parameters: TSOReserveProcurementParameters) -> ControlBlockTSO:
    """Return a real ControlBlockTSO linked to a real MarketArea, as required by Order validation."""
    market_area = make_market_area(parameters)
    return ControlBlockTSO(**dict(market_area.control_block), associated_market_area=market_area)


# Default needs of reserves so the tests don't depend on the default dict in atlas.config
TEST_DEFAULT_RESERVE_REQUIRED: dict[ReservesTypes, dict[str, dict[str, float]]] = {
    ReservesTypes.aFRR: {"cb_a": {"up": 16.0, "down": 16.5}, "cb_b": {"up": 17.0, "down": 17.5}},
    ReservesTypes.mFRR: {"cb_a": {"up": 14.0, "down": 14.5}, "cb_b": {"up": 15.0, "down": 15.5}},
    ReservesTypes.RR: {"cb_a": {"up": 12.0, "down": 12.5}, "cb_b": {"up": 13.0, "down": 13.5}},
    ReservesTypes.FCR: {"cb_a": {"up": 18.0, "down": 18.5}, "cb_b": {"up": 19.0, "down": 19.5}},
}


@pytest.fixture(scope="session", autouse=True)
def default_reserve_required() -> Iterator[dict[ReservesTypes, dict[str, dict[str, float]]]]:
    """Replace the default reserve needs of the configuration by the frozen test values."""
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(cfg, "DEFAULT_RESERVE_REQUIRED", TEST_DEFAULT_RESERVE_REQUIRED)
        yield TEST_DEFAULT_RESERVE_REQUIRED
