"""
Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

import atlas.config as cfg
from atlas import AbstractTimeseries
from atlas.enums import LoadType, OrderType
from atlas.modules.price_forecast_orders_creation.input_objects.load import LoadPFOC
from atlas.modules.price_forecast_orders_creation.steps.abstract_step import AbstractOrderStep, StepResult

FORECAST_LOAD_TYPES = (LoadType.BASE_LOAD, LoadType.OTHER_NON_DISPATCHABLE_LOAD)


class LoadStep(AbstractOrderStep):
    def formulate(self, thermal_demand) -> StepResult:
        result = StepResult()
        for equipment in self.dataset.load:
            local_power = self._local_power(equipment, thermal_demand)

            for time in self.orders_time:
                qmax = local_power.get_value(time)
                if qmax > 0:
                    if equipment.load_type == LoadType.BASE_LOAD:
                        cfg.logger.warning(
                            f"The volume of thermal base demand subtracted in area "
                            f"{equipment.portfolio.market_area.name} is greater than its baseload demand at {time}"
                        )
                else:
                    qmax = abs(qmax)

                if equipment.load_type in FORECAST_LOAD_TYPES:
                    price = self.parameters.market_price_cap
                else:
                    price = equipment.variable_cost.get_value(time)

                order = self.create_order(
                    time=time,
                    equipment=equipment,
                    order_type=OrderType.Buy,
                    price=price,
                    qmin=0,
                    qmax=qmax,
                    is_agent_tso=False,
                )
                if order is not None:
                    result.orders.append(order)
        return result

    def _local_power(self, equipment: LoadPFOC, thermal_demand) -> AbstractTimeseries:
        """Power to buy for this load, net of the thermal base demand for Base loads."""
        if equipment.load_type not in FORECAST_LOAD_TYPES:
            return equipment.antares_dispatch

        local_power = equipment.maximum_power_forecast.get_forecast(
            self.parameters.temporal.execution_date,
            self.parameters.temporal.start_date,
            self.parameters.penultimate_date,
            self.parameters.temporal.timestep,
        )

        if equipment.load_type == LoadType.BASE_LOAD and self.parameters.with_base_thermal_demand:
            local_power = local_power + thermal_demand.get(equipment.portfolio.market_area.name)

        return local_power