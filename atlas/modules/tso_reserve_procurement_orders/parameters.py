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
from atlas.validators import InclusionList


class TSOReserveProcurementParameters(AbstractModuleParameters):
    """Parameters for the TSO Reserve Procurement module.

    :param reserve_types: Type of reserves to formulate orders for.
        Accepted values: 'RR', 'mFRR', 'aFRR', 'FCR'. Default: []
    :type reserve_types: list[ReservesTypes]
    :param rr_price_cap: Price cap of RR procurement orders in euro/MW, used as the price of the orders.
        Default: 1e5
    :type rr_price_cap: float
    :param mfrr_price_cap: Price cap of mFRR procurement orders in euro/MW, used as the price of the orders.
        Default: 1e5
    :type mfrr_price_cap: float
    :param afrr_price_cap: Price cap of aFRR procurement orders in euro/MW, used as the price of the orders.
        Default: 1e5
    :type afrr_price_cap: float
    :param fcr_price_cap: Price cap of FCR procurement orders in euro/MW, used as the price of the orders.
        Default: 1e6
    :type fcr_price_cap: float
    :param market_area_names: Market area names to include. Accepts 'all' to include all,
        or a list like '[FR, BE]'. Default: 'all'
    :type market_area_names: str | list[str]

    """

    reserve_types: list[ReservesTypes] = Field(
        default_factory=list,
        description=("Type of reserve whose procurement orders will be made by TSOs"),
    )

    rr_price_cap: float = Field(
        default=1e5,
        ge=0,
        description="Price cap of RR procurement orders in euro/MW. Used as a symmetric cap and as the price of 'at all costs' bids. Default: 1e5",
    )
    mfrr_price_cap: float = Field(
        default=1e5,
        ge=0,
        description="Price cap of mFRR procurement orders in euro/MW. Used as a symmetric cap and as the price of 'at all costs' bids. Default: 1e5",
    )
    afrr_price_cap: float = Field(
        default=1e5,
        ge=0,
        description="Price cap of aFRR procurement orders in euro/MW. Used as a symmetric cap and as the price of 'at all costs' bids. Default: 1e5",
    )
    fcr_price_cap: float = Field(
        default=1e6,
        ge=0,
        description="Price cap of FCR procurement orders in euro/MW. Used as a symmetric cap and as the price of 'at all costs' bids. Default: 1e6",
    )

    market_area_names: InclusionList = Field(
        "all",
        description="Custom selection of market areas (list) to be included in the order formulation or string 'All' to select all "
        "market area. the default value is 'All'",
    )

    @cached_property
    def penultimate_date(self) -> DateTime:
        return self.temporal.end_date - self.temporal.timestep

    @cached_property
    def reserves_price_caps(self) -> dict[ReservesTypes, float]:
        """Price cap of the procurement orders for each reserve type.

        :return: Price cap in euro/MW, indexed by reserve type
        :rtype: dict[ReservesTypes, float]
        """
        reserves_price_caps = {
            ReservesTypes.RR: self.rr_price_cap,
            ReservesTypes.mFRR: self.mfrr_price_cap,
            ReservesTypes.aFRR: self.afrr_price_cap,
            ReservesTypes.FCR: self.fcr_price_cap,
        }
        return reserves_price_caps
