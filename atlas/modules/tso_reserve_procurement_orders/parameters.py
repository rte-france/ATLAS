"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from functools import cached_property

from pendulum import DateTime
from pydantic import Field

from atlas.abstract_class.parameters import AbstractModuleParameters
from atlas.enums import ReservesTypes
from atlas.io_utils.utils import FrozenBaseModel
from atlas.validators import InclusionList


class ReservePriceCaps(FrozenBaseModel):
    """Price caps of the reserves procurements in euro/MW. All are used as a symmetric cap and as the price of 'at all costs' bids.

    :param fcr:
    :type fcr: float
    :param afrr:
    :type afrr: float
    :param mfrr:
    :type mfrr: float
    :param rr:
    :type rr: float
    """

    fcr: float = Field(
        default=1e6,
        ge=0,
        description="Price cap of FCR procurement orders. Default: 1e6",
    )
    afrr: float = Field(
        default=1e5,
        ge=0,
        description="Price cap of aFRR procurement orders. Default: 1e5",
    )
    mfrr: float = Field(
        default=1e5,
        ge=0,
        description="Price cap of mFRR procurement orders. Default: 1e5",
    )
    rr: float = Field(
        default=1e5,
        ge=0,
        description="Price cap of RR procurement orders. Default: 1e5",
    )

    def get_reserve_price_cap(self, reserve_type: ReservesTypes) -> float:
        """Return the price cap of a reserve type.

        :param reserve_type: Reserve type of the procurement orders
        :type reserve_type: ReservesTypes

        :return: Price cap in euro/MW
        :rtype: float
        """
        return getattr(self, reserve_type.lower())


class TSOReserveProcurementParameters(AbstractModuleParameters):
    """Parameters for the TSO Reserve Procurement module.

    :param reserve_types: Type of reserves to formulate orders for.
        Accepted values: 'RR', 'mFRR', 'aFRR', 'FCR'. Default: []
    :type reserve_types: list[ReservesTypes]
    :param reserve_price_caps: Price caps of the reserves procurements in euro/MW, used as the price of the orders
    :type reserve_price_caps: ReservePriceCaps
    :param market_area_names: Market area names to include. Accepts 'all' to include all,
        or a list like '[FR, BE]'. Default: 'all'
    :type market_area_names: str | list[str]

    """

    reserve_types: list[ReservesTypes] = Field(
        default_factory=list,
        min_length=1,
        description=("Type of reserve whose procurement orders will be made by TSOs"),
    )

    reserve_price_caps: ReservePriceCaps = Field(
        default_factory=ReservePriceCaps,
        description="Price caps of the procurement orders for each reserve type, in euro/MW",
    )

    market_area_names: InclusionList = Field(
        "all",
        description="Custom selection of market areas (list) to be included in the order formulation or string 'All' to select all "
        "market area. the default value is 'All'",
    )

    @cached_property
    def penultimate_date(self) -> DateTime:
        return self.temporal.end_date - self.temporal.timestep
