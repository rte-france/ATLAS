import atlas.config as cfg
from atlas.abstract_class.module import AbstractModule
from atlas.enums import OrderType, Product, ReservesTypes
from atlas.io_utils.atlas_dataset import AtlasDataset
from atlas.math.forecasting_matrix import ForecastingMatrix
from atlas.modules.tso_reserve_procurement_orders.input_dataset import TSOReserveProcurementOrdersInputDataset
from atlas.modules.tso_reserve_procurement_orders.parameters import TSOReserveProcurementParameters
from atlas.modules.tso_reserve_procurement_orders.result import TSOReserveProcurementOrdersResult
from atlas.objects.market.market_area import MarketArea
from atlas.objects.market.order import Order
from atlas.objects.network_operator.control_block import ControlBlock
from atlas.timing import generate_datetimes

DEFAULT_RESERVE = {
    ReservesTypes.RR: {"cb_a": {"up": 12.0, "down": 12.5}, "cb_b": {"up": 13.0, "down": 13.5}},
    ReservesTypes.aFRR: {"cb_a": {"up": 14.0, "down": 14.5}, "cb_b": {"up": 15.0, "down": 15.5}},
}


class TSOReserveProcurementOrdersModule(
    AbstractModule[
        TSOReserveProcurementParameters, TSOReserveProcurementOrdersInputDataset, TSOReserveProcurementOrdersResult
    ]
):
    """Module that formulates the TSO reserve procurement orders for different types of reserve"""

    @classmethod
    def get_parameters_class(cls) -> type[TSOReserveProcurementParameters]:
        return TSOReserveProcurementParameters

    def import_data(
        self,
        input_data: AtlasDataset,
        parameters: TSOReserveProcurementParameters,
    ) -> TSOReserveProcurementOrdersInputDataset:
        return TSOReserveProcurementOrdersInputDataset(
            input_data.set_frequency_all(parameters.temporal.timestep, inplace=True), parameters
        )

    def validate_data(
        self,
        parameters: TSOReserveProcurementParameters,
        input_dataset: TSOReserveProcurementOrdersInputDataset,
    ) -> bool:
        return True

    def execute(
        self,
        parameters: TSOReserveProcurementParameters,
        input_dataset: TSOReserveProcurementOrdersInputDataset,
    ) -> TSOReserveProcurementOrdersResult:

        result = TSOReserveProcurementOrdersResult(input_dataset)

        reserve_types = parameters.reserve_types

        market_areas = input_dataset.market_areas

        price_caps = parameters.price_caps
        orders_time = generate_datetimes(
            parameters.temporal.start_date,
            parameters.temporal.end_date - parameters.temporal.timestep,
            parameters.temporal.timestep,
        )

        # cfg.logger.info(
        #     f"Formulating procurement needs for reserves {reserve_types} for ma : {market_areas}"
        # )

        for reserve_type in reserve_types:
            print(f" reserve type: {reserve_type} of type {type(reserve_type)}")
            for ma_name in market_areas:
                cfg.logger.info(f"Formulating procurement needs for reserve {reserve_type} for market area : {ma_name}")

                ma = market_areas.get(ma_name)
                cb = ma.control_block
                price_cap = price_caps.get(reserve_type)
                up_down = ["Up", "Down"]
                for way in up_down:
                    reserve_needs = self.get_reserve_procurement_need(
                        parameters, cb, reserve_type, orders_time, up_or_down=way
                    )  # qmax up and down

                    reserve_orders = []
                    for t in orders_time:
                        reserve_need_t = reserve_needs.get(t)
                        order_t = self.order_formulate(
                            reserve_need_t,
                            ma,
                            input_dataset,
                            cb,
                            reserve_type,
                            price_cap,
                            t,
                            parameters.temporal.timestep,
                            execution_date=parameters.temporal.execution_date,
                            up_or_down=way,
                        )
                        reserve_orders.append(order_t)
                    result.orders.extend(reserve_orders)

        return result

    def get_reserve_procurement_need(
        self,
        parameters: TSOReserveProcurementParameters,
        control_block: ControlBlock,
        reserve_type: ReservesTypes,
        orders_time,
        up_or_down: str = "Up",
    ):  # -> dict[pendulum.Datetime, float], verify type of Datetime

        procurement_name = f"{reserve_type.lower()}_{up_or_down.lower()}_required"
        reserve_procurement_from_dataset = getattr(control_block, procurement_name)

        # set values as default. Should consider the case where the cb is not in the default_reserve constant.
        defualt_reserve_procurement_needs = (
            DEFAULT_RESERVE.get(reserve_type).get(control_block.name).get(up_or_down.lower())
        )

        # try:
        orders_reserve_procurement_needs = dict.fromkeys(orders_time, defualt_reserve_procurement_needs)

        if isinstance(
            reserve_procurement_from_dataset, ForecastingMatrix
        ):  # remplacer par un try, atm est pour le debug
            reserve_procurement_forecast = reserve_procurement_from_dataset.get_forecast(
                parameters.temporal.execution_date,
                parameters.temporal.start_date,
                parameters.temporal.end_date,  # passer par la penultimate_date = end_date - timestep ?
                parameters.temporal.timestep,
            )
            for t in orders_time:
                try:
                    forecasted_reserve_procurement_needs = reserve_procurement_forecast.get_value(t)
                    if (
                        forecasted_reserve_procurement_needs is not None
                        and abs(forecasted_reserve_procurement_needs) > 0
                    ):
                        orders_reserve_procurement_needs[t] = forecasted_reserve_procurement_needs

                except ValueError:
                    cfg.logger.info("empty value")

        return orders_reserve_procurement_needs

    def order_formulate(
        self,
        needs,
        ma: MarketArea,
        input_data: TSOReserveProcurementOrdersInputDataset,
        cb: ControlBlock,
        reserve_type: ReservesTypes,
        price: float,
        t,
        timestep,
        execution_date,
        up_or_down: str = "Up",
    ) -> Order:
        """take the up and down/ the up OR down"""
        product_name = str(reserve_type).upper() + up_or_down + "Procurement"
        product = getattr(Product, product_name)

        order = Order(
            name=f"{cb.name}_{product_name}_{t}_order",
            order_type=OrderType("Buy"),
            product=product,
            market_area=ma,
            execution_date=execution_date,
            start_date=t,
            end_date=t + timestep,
            is_agent_tso=True,
            price=price,
            qmax=needs,
            qmin=0.0,
        )

        return order

    def validates_results(
        self,
        parameters: TSOReserveProcurementParameters,
        input_dataset: TSOReserveProcurementOrdersInputDataset,
        result: TSOReserveProcurementOrdersResult,
    ) -> bool:
        return True

    def export_results(
        self,
        parameters: TSOReserveProcurementParameters,
        input_dataset: TSOReserveProcurementOrdersInputDataset,
        result: TSOReserveProcurementOrdersResult,
    ) -> None:
        pass
