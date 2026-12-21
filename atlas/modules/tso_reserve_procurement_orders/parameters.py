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

    :param fcr: Price cap of FCR procurement orders, in euro/MW. Default: 1e6
    :type fcr: float
    :param afrr: Price cap of aFRR procurement orders, in euro/MW. Default: 1e5
    :type afrr: float
    :param mfrr: Price cap of mFRR procurement orders, in euro/MW. Default: 1e5
    :type mfrr: float
    :param rr: Price cap of RR procurement orders, in euro/MW. Default: 1e5
    :type rr: float
    """

    fcr: float = Field(
        default=1e6,
        ge=0,
        description="Price cap of FCR procurement orders",
    )
    afrr: float = Field(
        default=1e5,
        ge=0,
        description="Price cap of aFRR procurement orders",
    )
    mfrr: float = Field(
        default=1e5,
        ge=0,
        description="Price cap of mFRR procurement orders",
    )
    rr: float = Field(
        default=1e5,
        ge=0,
        description="Price cap of RR procurement orders",
    )

    def get(self, reserve_type: ReservesTypes) -> float:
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
        Accepted values: 'RR', 'mFRR', 'aFRR', 'FCR'. Requires at least one reserve type.
    :type reserve_types: list[ReservesTypes]
    :param reserve_price_caps: Price caps of the reserves procurements in euro/MW, used as the price of the orders
    :type reserve_price_caps: ReservePriceCaps
    :param control_block_names: Control blocks to include. Accepts 'all' to include all,
        or a list like '[cb_FR, cb_BE]'. Default: 'all'
    :type control_block_names: str | list[str]

    """

    reserve_types: list[ReservesTypes] = Field(
        min_length=1,
        default_factory=lambda: [ReservesTypes.RR, ReservesTypes.mFRR, ReservesTypes.aFRR, ReservesTypes.FCR],
        description="Type of reserve whose procurement orders will be made by TSOs",
    )

    reserve_price_caps: ReservePriceCaps = Field(
        default_factory=ReservePriceCaps,
        description="Price caps of the procurement orders for each reserve type, in euro/MW",
    )

    control_block_names: InclusionList = Field(
        "all",
        description="Custom selection of control blocks (list) to be included in the order formulation or string 'All' to select all "
        "control blocks. the default value is 'All'",
    )

    @cached_property
    def penultimate_date(self) -> DateTime:
        return self.temporal.end_date - self.temporal.timestep
