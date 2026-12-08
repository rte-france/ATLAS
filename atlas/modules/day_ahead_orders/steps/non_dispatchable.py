"""
Copyright (c) 2025, RTE (www.rte-france.com)
 
SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""
 
import atlas.config as cfg
from atlas.enums import OrderType, Product
from atlas.modules.day_ahead_orders.input_objects.order import OrderDAO
from atlas.modules.day_ahead_orders.steps.abstract_step import AbstractOrderStep, StepResult
 
 
class NonDispatchableStep(AbstractOrderStep):
    def formulate(self) -> StepResult:
        result = StepResult()
 
        for unit in self.dataset.other_non_dispatchable:
            if unit.maximum_power_forecast is None:
                cfg.logger.warning(f"maximum_power_forecast is None for other_non_dispatchable {unit.name}")
            else:
                formulated_volume = unit.maximum_power_forecast.get_forecast(
                    self.parameters.temporal.execution_date,
                    self.parameters.temporal.start_date,
                    self.parameters.penultimate_date,
                    self.parameters.temporal.timestep,
                )
 
                if not formulated_volume:
                    cfg.logger.debug(
                        f"No maximum_power_forecast available for {unit.name}, hence no order is formulated"
                    )
                    continue
 
                if unit.da_sell_submitted_volume is None:
                    unit.da_sell_submitted_volume = formulated_volume
                else:
                    unit.da_sell_submitted_volume = unit.da_sell_submitted_volume.add_on_union(
                        formulated_volume, inplace=False
                    )
 
                for t in self.orders_time:
                    qmax = formulated_volume.get_value(t)
                    if qmax == 0:
                        continue
                    elif qmax > 0:
                        order_direction = OrderType.Sell
                    else:
                        order_direction = OrderType.Buy
                    result.orders.append(
                        OrderDAO(
                            name=f"other_nd_order_at_{t.format('DD_MM_YYYY_HH_mm_ss')}_for_unit_{unit.name}",
                            market_area=unit.portfolio.market_area if unit.portfolio is not None else None,
                            portfolio=unit.portfolio,
                            equipment=unit,
                            qmax=abs(qmax),
                            qmin=0,
                            price=0.0 if unit.variable_cost is None else unit.variable_cost.get_value(t),
                            product=Product.DayAhead,
                            order_type=order_direction,
                            is_agent_tso=False,
                            execution_date=self.parameters.temporal.execution_date,
                            start_date=t,  # type: ignore [arg-type]
                            end_date=t + self.parameters.temporal.timestep,  # type: ignore [arg-type]
                        )
                    )
 
        return result