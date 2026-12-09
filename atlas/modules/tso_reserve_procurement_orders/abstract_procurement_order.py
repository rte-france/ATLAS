"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

from typing import ClassVar

from pendulum import DateTime

import atlas.config as cfg
from atlas.enums import OrderType, Product, ReserveDirection, ReservesTypes
from atlas.math.forecasting_matrix import ForecastingMatrix, LazyForecastingMatrix
from atlas.modules.tso_reserve_procurement_orders.input_dataset import TSOReserveProcurementOrdersInputDataset
from atlas.modules.tso_reserve_procurement_orders.input_objects.control_block import ControlBlockTSO
from atlas.modules.tso_reserve_procurement_orders.parameters import TSOReserveProcurementParameters
from atlas.objects.market.order import Order


class AbstractProcurementOrders:
    """Base class formulating the TSO procurement orders for one reserve type.

    For each control block, each direction (up and down) and each timestep,
    one Buy order is formulated by the TSO, with the procurement need as maximum quantity and
    the price cap of the reserve type as price.

    Subclasses must set the ``reserve_type`` class attribute.

    :param parameters: Parameters of the TSO reserve procurement module
    :type parameters: TSOReserveProcurementParameters
    :param input_dataset: Input dataset of the TSO reserve procurement module
    :type input_dataset: TSOReserveProcurementOrdersInputDataset
    """

    reserve_type: ClassVar[ReservesTypes]

    def __init__(
        self,
        parameters: TSOReserveProcurementParameters,
        input_dataset: TSOReserveProcurementOrdersInputDataset,
    ) -> None:
        self.parameters: TSOReserveProcurementParameters = parameters
        self.dataset: TSOReserveProcurementOrdersInputDataset = input_dataset
        self.price_cap: float | None = parameters.reserves_price_caps.get(self.reserve_type)

    def get_procurement_orders(self) -> list[Order]:
        """Formulate the procurement orders of all control blocks for the reserve type.

        :return: One Buy order per control block, direction (up and down) and timestep
        :rtype: list[Order]
        """
        reserve_orders: list[Order] = []
        for cb_name, cb in self.dataset.control_blocks.items():
            cfg.logger.info(
                f"Formulating procurement needs for reserve {self.reserve_type} for control block : {cb_name}"
            )

            for direction in (ReserveDirection.Up, ReserveDirection.Down):
                reserve_needs = self.get_reserve_procurement_need(cb, direction)

                for t in self.dataset.orders_time:
                    reserve_needs_t = reserve_needs.get(t)
                    if reserve_needs_t > 0:
                        order_t = self.procurement_order_formulate(cb, reserve_needs_t, t, direction)
                        reserve_orders.append(order_t)
        return reserve_orders

    def get_reserve_procurement_need(
        self,
        control_block: ControlBlockTSO,
        direction: ReserveDirection,
    ) -> dict[DateTime, float]:
        """Return the procurement need of a control block for each timestep of the orders.

        The need is read from the ``<reserve_type>_<direction>_required`` attribute of the control block:

        * a float is used as a constant need over all timesteps,
        * a forecasting matrix is read with the forecast available at the execution date,
        * a missing value sets the need to 0.

        :param control_block: Control block whose procurement need is read
        :type control_block: ControlBlockTSO
        :param direction: Direction of the reserve, Up or Down
        :type direction: ReserveDirection
        :return: Procurement need for each timestep of the orders
        :rtype: dict[DateTime, float]

        """
        orders_time = self.dataset.orders_time
        procurement_name = f"{self.reserve_type.lower()}_{direction.lower()}_required"
        reserve_procurement_from_dataset = getattr(control_block, procurement_name)

        if isinstance(reserve_procurement_from_dataset, float):
            orders_reserve_procurement_needs = dict.fromkeys(orders_time, abs(reserve_procurement_from_dataset))

        else:
            if reserve_procurement_from_dataset is None:
                cfg.logger.warning(
                    f"Control block {control_block.name} has no procurement value in dataset "
                    f"for reserve {self.reserve_type}. Set to 0"
                )

            orders_reserve_procurement_needs = dict.fromkeys(orders_time, 0.0)

        if isinstance(
            reserve_procurement_from_dataset, ForecastingMatrix | LazyForecastingMatrix
        ):  # remplacer par un try, atm est pour le debug
            reserve_procurement_forecast_from_dataset = reserve_procurement_from_dataset.get_forecast(
                self.parameters.temporal.execution_date,
                self.parameters.temporal.start_date,
                self.parameters.penultimate_date,
                self.parameters.temporal.timestep,
            )

            for t in orders_time:
                try:
                    forecasted_reserve_procurement_needs = abs(reserve_procurement_forecast_from_dataset.get_value(t))

                    orders_reserve_procurement_needs[t] = forecasted_reserve_procurement_needs

                except Exception:
                    cfg.logger.info("empty value")

        return orders_reserve_procurement_needs

    def procurement_order_formulate(
        self,
        control_block: ControlBlockTSO,
        needs: float,
        start_date: DateTime,
        direction: ReserveDirection,
    ) -> Order:
        """Formulate the Buy order of the TSO of a control block for one timestep and one direction.

        :param control_block: Control block whose TSO formulates the order
        :type control_block: ControlBlockTSO
        :param needs: Procurement need, used as maximum quantity of the order
        :type needs: float | None
        :param start_date: Start date of the order, its end date is one timestep later
        :type start_date: DateTime
        :param direction: Direction of the reserve, Up or Down
        :type direction: ReserveDirection
        :return: Buy order of the TSO on the market area associated to the control block
        :rtype: Order
        """
        product = Product[f"{self.reserve_type.upper()}{direction}Procurement"]

        return Order(
            name=f"{control_block.name}_{self.reserve_type.lower()}_{direction.lower()}_needs_at_{start_date}",
            order_type=OrderType.Buy,
            product=product,
            market_area=control_block.associated_market_area,
            execution_date=self.parameters.temporal.execution_date,
            start_date=start_date,
            end_date=start_date + self.parameters.temporal.timestep,
            is_agent_tso=True,
            price=self.price_cap,
            qmax=needs,
            qmin=0.0,
        )


class RRProcurementOrders(AbstractProcurementOrders):
    """Procurement orders for Replacement Reserve (RR)."""

    reserve_type = ReservesTypes.RR


class mFRRProcurementOrders(AbstractProcurementOrders):
    """Procurement orders for manual Frequency Restoration Reserve (mFRR)."""

    reserve_type = ReservesTypes.mFRR


class aFRRProcurementOrders(AbstractProcurementOrders):
    """Procurement orders for automatic Frequency Restoration Reserve (aFRR)."""

    reserve_type = ReservesTypes.aFRR


class FCRProcurementOrders(AbstractProcurementOrders):
    """Procurement orders for Frequency Containment Reserve (FCR)."""

    reserve_type = ReservesTypes.FCR
