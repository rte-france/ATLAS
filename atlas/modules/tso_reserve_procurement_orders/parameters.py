"""Copyright (c) 2025, RTE (www.rte-france.com)
See AUTHORS.txt
SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.

Module that implements BSPBalancingOrdersParameters.
"""

from pydantic import Field

from atlas.abstract_class.parameters import AbstractModuleParameters
from atlas.enums import ReservesTypes


class TSOReserveProcurementParameters(AbstractModuleParameters):
    """Parameters for the TSO Reserve Procurement module.

    need: reserve types to account for,
    price cap?
    markeat_areas to consider (default="All")

    already in AbstractModuleParameter:
        timestamps (start date, end date, due date)
        export dataset
    """

    reserve_types: list[ReservesTypes] = Field(
        default_factory=list,
        description=("Type of reserve whose procurement orders will be made by TSOs"),
    )

    price_caps: dict[ReservesTypes, float] = Field(
        default_factory=lambda: {
            ReservesTypes.RR: 1e5,
            ReservesTypes.FCR: 1e6,
            ReservesTypes.aFRR: 1e5,
            ReservesTypes.mFRR: 1e5,
        },
        description=("Price caps per reserve"),
    )

    market_area_names: str | list[str] = Field(
        "all",
        description=(
            "Market area names to include in order formulation. "
            "Accepts 'All' to include all available market areas, "
            "or a list like '[FR, BE]'."
        ),
    )
