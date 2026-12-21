"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

import pytest
from pendulum import DateTime, Duration
from pydantic import ValidationError

from atlas.io_utils.parameters import DateParameters
from atlas.modules.tso_reserve_procurement_orders.parameters import ReservePriceCaps, TSOReserveProcurementParameters


def test_default_parameters():
    params = TSOReserveProcurementParameters(
        temporal=DateParameters(start_date=DateTime.now(), end_date=DateTime.now(), execution_date=DateTime.now())
    )

    assert params.control_block_names == "all"
    assert params.reserve_types == ["RR", "mFRR", "aFRR", "FCR"]
    assert params.reserve_price_caps.fcr == 1e6
    assert params.reserve_price_caps.afrr == 1e5
    assert params.reserve_price_caps.mfrr == 1e5
    assert params.reserve_price_caps.rr == 1e5


def test_custom_parameters():
    params = TSOReserveProcurementParameters(
        temporal=DateParameters(
            timestep=Duration(minutes=15),
            start_date=DateTime.now(),
            end_date=DateTime.now(),
            execution_date=DateTime.now(),
        ),
        reserve_types=["FCR"],
        control_block_names=["test"],
        reserve_price_caps=ReservePriceCaps(
            fcr=1,
            afrr=2,
            mfrr=3,
            rr=4,
        ),
    )

    assert params.temporal.timestep == Duration(minutes=15)
    assert params.control_block_names == ["test"]
    assert params.reserve_types == ["FCR"]
    assert params.reserve_price_caps.fcr == 1
    assert params.reserve_price_caps.afrr == 2
    assert params.reserve_price_caps.mfrr == 3
    assert params.reserve_price_caps.rr == 4


def test_invalid_reserve_type_raises():
    with pytest.raises(ValidationError):
        TSOReserveProcurementParameters(reserve_types=["test"])
