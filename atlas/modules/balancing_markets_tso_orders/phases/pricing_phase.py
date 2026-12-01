from pendulum import DateTime

import atlas.config as cfg
from atlas import ControlBlock, Order, Timeseries
from atlas.enums import OrderType, Product, ReservesTypes
from atlas.modules.balancing_markets_tso_orders import utils
from atlas.modules.balancing_markets_tso_orders.input_dataset import TSOOrdersInputDataset
from atlas.modules.balancing_markets_tso_orders.parameters import TSOOrdersParameters
from atlas.modules.balancing_markets_tso_orders.pricings import mfrr_alt_pricing


class PricingPhase:
    """
    Price computation and Order instances creation
    """

    def __init__(self, parameters: TSOOrdersParameters, dataset: TSOOrdersInputDataset):
        self.parameters = parameters
        self.dataset = dataset

    def compute(
        self, control_block: ControlBlock, balancing_time_frame: list[DateTime], total_needs_timeseries: Timeseries
    ):
        # For each time of the balancing_time_frame, compute the price according to the pricing_type parameter
        # Then, store the results in Order instances in the dataset
        if self.parameters.verbose:
            cfg.logger.info("*** Pricing phase ***")

        # At all costs pricing
        if control_block.alternative_type == "None":
            for time in balancing_time_frame:
                total_need = total_needs_timeseries.get_value(time)

                if total_need > 1:
                    market_area = self.dataset.get_market_area_from_control_block(control_block)
                    order_price = self.parameters.market_price_cap
                    order_type = OrderType.Buy
                    order_qmax = round(total_need)
                    order_qmin = 0
                    if self.parameters.market == Product.RRActivation:
                        complete_market_type = "RR"
                    elif self.parameters.market == Product.MFRRActivation:
                        complete_market_type = "MFRR"
                    else:
                        complete_market_type = "Other"
                    is_agent_tso = True
                    order_name = (
                        str(control_block.name)
                        + "_"
                        + complete_market_type
                        + "_"
                        + utils.datetime_to_instance_name_string(time)[11:16]
                        + "_"
                        + utils.datetime_to_instance_name_string(time + self.parameters.temporal.timestep)[11:16]
                    )

                    if order_qmax > self.parameters.allowed_round_off_error:
                        order = Order(
                            name=order_name,
                            execution_date=self.parameters.temporal.execution_date,
                            start_date=time,
                            end_date=time + self.parameters.temporal.timestep,
                            product=self.parameters.market,
                            order_type=order_type,
                            price=order_price,
                            qmin=order_qmin,
                            qmax=order_qmax,
                            is_agent_tso=is_agent_tso,
                            market_area=market_area,
                            # TODO remove this part when the Clearing is adapted to balancing markets (i.e. with TSO orders)
                        )
                        self.dataset.bsp_order.append(order)

                elif total_need < 0:
                    market_area = self.dataset.get_market_area_from_control_block(control_block)

                    order_price = -self.parameters.market_price_cap
                    order_type = OrderType.Sell
                    order_qmax = abs(total_need)
                    order_qmin = 0
                    if self.parameters.market == Product.RRActivation:
                        complete_market_type = "RR"
                    elif self.parameters.market == Product.MFRRActivation:
                        complete_market_type = "MFRR"
                    else:
                        complete_market_type = "Other"

                    is_agent_tso = True
                    order_name = (
                        str(control_block.name)
                        + "_"
                        + complete_market_type
                        + "_"
                        + utils.datetime_to_instance_name_string(time)[11:16]
                        + "_"
                        + utils.datetime_to_instance_name_string(time + self.parameters.temporal.timestep)[11:16]
                    )

                    if order_qmax > self.parameters.allowed_round_off_error:
                        order = Order(
                            name=order_name,
                            execution_date=self.parameters.temporal.execution_date,
                            start_date=time,
                            end_date=time + self.parameters.temporal.timestep,
                            product=self.parameters.market,
                            order_type=order_type,
                            price=order_price,
                            qmin=order_qmin,
                            qmax=order_qmax,
                            is_agent_tso=is_agent_tso,
                            market_area=market_area,
                            # TODO remove this part when the Clearing is adapted to balancing markets (i.e. with TSO orders)
                        )
                        self.dataset.bsp_order.append(order)

        if control_block.alternative_type == ReservesTypes.mFRR:
            mfrr_alt_pricing.compute_mfrr_alt_pricing(
                self.dataset, control_block, total_needs_timeseries, self.parameters
            )

        if control_block.alternative_type == ReservesTypes.aFRR:
            cfg.logger.error("aFRR market alternative is not implemented yet")
