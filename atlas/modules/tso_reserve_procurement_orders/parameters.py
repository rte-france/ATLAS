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

    # to change maybe
    reserve_types: ReservesTypes = Field(
        default_factory=list,  # me sort une emptylist?
        description=("Type of reserve whose procurement orders will be made by TSOs"),
    )

    market_area_names: str | list[str] = Field(
        "all",
        description=(
            "Market area names to include in order formulation. "
            "Accepts 'All' to include all available market areas, "
            "or a list like '[FR, BE]'."
        ),
    )
